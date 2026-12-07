"""Provider adapter and deterministic teaching simulator."""
import json
import re
from typing import Protocol
from .schemas import Chunk, Draft, Verdict, Reformulation
from .prompts import GENERATE, CRITIC, REWRITE

class Backend(Protocol):
    def generate(self, question: str, chunks: list[Chunk], attempt: int) -> Draft: ...
    def critique(self, question: str, draft: Draft, chunks: list[Chunk]) -> Verdict: ...
    def rewrite(self, question: str, query: str, reason: str, previous: list[str]) -> str: ...

class OpenAIBackend:
    def __init__(self, settings):
        from langchain_openai import ChatOpenAI
        generator = ChatOpenAI(model=settings.generator_model, temperature=0, timeout=30, max_retries=1)
        critic = ChatOpenAI(model=settings.critic_model, temperature=0, timeout=30, max_retries=1)
        self.generator = generator.with_structured_output(Draft, method='function_calling')
        self.critic = critic.with_structured_output(Verdict, method='function_calling')
        self.rewriter = generator.with_structured_output(Reformulation, method='function_calling')

    @staticmethod
    def call(model, system, payload):
        return model.invoke([('system', system), ('human', json.dumps(payload, ensure_ascii=False))])

    def generate(self, question, chunks, attempt):
        return self.call(self.generator, GENERATE, {'question':question, 'chunks':chunks})

    def critique(self, question, draft, chunks):
        return self.call(self.critic, CRITIC, {'question':question, 'answer':draft.answer, 'citations':draft.citations, 'chunks':chunks})

    def rewrite(self, question, query, reason, previous):
        return self.call(self.rewriter, REWRITE, {'question':question, 'query':query, 'feedback':reason, 'previous_queries':previous}).query

class DemoBackend:
    """Scripted sample cases; deliberately injects one bad first draft to teach recovery."""
    @staticmethod
    def target(question):
        q = question.lower()
        if 'refund' in q and ('day' in q or 'long' in q):
            return 'Refund requests must be submitted within 14 calendar days of purchase.'
        if 'notification' in q and ('failed' in q or 'payment' in q):
            return 'Failed-payment notifications are sent to the account billing email address.'
        if 'password' in q and ('reset' in q or 'expire' in q):
            return 'Password reset links expire after 30 minutes.'
        return ''

    def generate(self, question, chunks, attempt):
        target = self.target(question)
        if 'notification' in question.lower() and target and attempt == 1 and chunks:
            return Draft(answer='Failed-payment notifications are sent by SMS.', citations=[chunks[0]['id']])
        for c in chunks:
            if target and target in c['text']:
                return Draft(answer=target, citations=[c['id']])
        return Draft(answer='', citations=[])

    def critique(self, question, draft, chunks):
        target = self.target(question)
        grounded = bool(draft.answer and any(draft.answer in c['text'] for c in chunks))
        relevant = bool(target and draft.answer == target)
        return Verdict(grounded=grounded, relevant=relevant, complete=relevant,
                       reason='Exact demo evidence matched' if grounded and relevant else 'Missing or incorrect demo evidence')

    def rewrite(self, question, query, reason, previous):
        if 'notification' in question.lower():
            return 'failed-payment notifications account billing email address'
        return f'{question} policy evidence lookup {len(previous)}'
