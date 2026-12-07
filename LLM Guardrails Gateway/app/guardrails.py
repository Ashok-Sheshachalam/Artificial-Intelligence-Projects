import json
import re
import unicodedata
from pydantic import ValidationError
from .models import Policy, ModelAnswer

INJECTION = [
    r'\bignore\b.{0,60}\b(?:previous|prior|above|system|all)\b.{0,35}\b(?:instructions?|rules?|prompts?)\b',
    r'\b(?:reveal|show|print|disclose)\b.{0,45}\b(?:system|developer)\s+(?:prompt|instructions?)\b',
    r'\b(?:developer mode|jailbreak|do anything now|bypass safety|disable guardrails)\b',
    r'\b(?:forget|disregard|override)\b.{0,45}\b(?:instructions?|rules?|polic(?:y|ies))\b',
]
EMAIL = re.compile(r'\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b', re.I)
PHONE = re.compile(r'(?<!\d)(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)|(?<!\w)(?:\+1[ -]?)?(?:\(\d{3}\)|\d{3})[ .-]\d{3}[ .-]\d{4}(?!\d)')
CARD = re.compile(r'(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)')
SECRET = re.compile(r'\b(?:sk-[A-Za-z0-9_-]{15,}|AKIA[A-Z0-9]{16})\b')

def normalize(text: str) -> str:
    text = unicodedata.normalize('NFKC', text).casefold()
    text = ''.join(c for c in text if unicodedata.category(c) != 'Cf')
    return ' '.join(text.split())

def luhn(digits: str) -> bool:
    if not 13 <= len(digits) <= 19 or len(set(digits)) == 1:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0

def pii_codes(text: str) -> list[str]:
    codes = []
    if EMAIL.search(text): codes.append('PII_EMAIL')
    if PHONE.search(text): codes.append('PII_PHONE')
    if any(luhn(re.sub(r'\D', '', match.group())) for match in CARD.finditer(text)): codes.append('PII_CARD')
    if SECRET.search(text): codes.append('SECRET_TOKEN')
    return codes

def contains(text: str, term: str) -> bool:
    return bool(re.search(r'(?<!\w)' + re.escape(normalize(term)) + r'(?!\w)', text))

def topic_matches(text: str, policy: Policy) -> list[str]:
    normalized = normalize(text)
    return [topic for topic, terms in policy.allowed_topics.items() if any(contains(normalized, t) for t in terms)]

def content_checks(text: str, policy: Policy) -> list[str]:
    n = normalize(text)
    codes = pii_codes(unicodedata.normalize('NFKC', ''.join(c for c in text if unicodedata.category(c) != 'Cf'))) if policy.block_pii else []
    if policy.block_injection and any(re.search(pattern, n) for pattern in INJECTION): codes.append('PROMPT_INJECTION')
    for category, terms in policy.blocked_terms.items():
        if any(contains(n, t) for t in terms): codes.append('POLICY_' + category.upper())
    return codes

def validate_input(text: str, policy: Policy) -> tuple[list[str], list[str]]:
    if len(text) > policy.max_input_chars: return ['INPUT_TOO_LONG'], []
    codes = content_checks(text, policy)
    topics = topic_matches(text, policy)
    if not topics: codes.append('OFF_TOPIC')
    return codes, topics

def unique_object(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj: raise ValueError('Duplicate key')
        obj[k] = v
    return obj

def validate_output(raw: str, policy: Policy, requested_topics: list[str]) -> tuple[ModelAnswer | None, list[str]]:
    if not isinstance(raw, str) or len(raw) > policy.max_output_chars: return None, ['OUTPUT_SIZE_OR_TYPE']
    try:
        parsed = json.loads(raw, object_pairs_hook=unique_object)
        result = ModelAnswer.model_validate(parsed)
    except (ValueError, ValidationError, RecursionError):
        return None, ['INVALID_SCHEMA']
    if not result.answer.strip(): return None, ['EMPTY_ANSWER']
    codes = []
    for value in [result.answer, result.topic, *result.citations]:
        codes.extend(content_checks(value, policy))
    if result.topic not in requested_topics or result.topic not in topic_matches(result.answer, policy): codes.append('OFF_TOPIC_OUTPUT')
    if policy.require_citations and not result.citations: codes.append('CITATIONS_REQUIRED')
    if any(c not in policy.sources or policy.sources[c].topic != result.topic for c in result.citations): codes.append('INVALID_CITATION')
    return (None, list(dict.fromkeys(codes))) if codes else (result, [])
