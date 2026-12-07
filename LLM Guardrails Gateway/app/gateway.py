import logging
import time
import uuid
from pathlib import Path
import yaml
from .models import Policy, GatewayResponse
from .guardrails import validate_input, validate_output
from .providers import Provider, build_system_prompt

logger = logging.getLogger('guardlayer')

def load_policy(path: str | Path) -> Policy:
    with open(path, encoding='utf-8') as f:
        return Policy.model_validate(yaml.safe_load(f))

class Gateway:
    def __init__(self, policy: Policy, provider: Provider):
        self.policy, self.provider = policy, provider

    def chat(self, message: str) -> GatewayResponse:
        rid, start = str(uuid.uuid4()), time.monotonic()
        policy = self.policy
        history = []
        def finish(status, answer, attempts=0, violations=None, topic=None, citations=None):
            codes = list(dict.fromkeys(violations or []))
            logger.info('request_id=%s status=%s attempts=%d codes=%s policy=%s latency_ms=%d', rid, status, attempts, codes, policy.version, (time.monotonic()-start)*1000)
            return GatewayResponse(request_id=rid, status=status, answer=answer, attempts=attempts, violations=codes, topic=topic, citations=citations or [], policy_version=policy.version)
        errors, topics = validate_input(message, policy)
        if errors: return finish('blocked', 'Your request cannot be processed under the current safety policy.', violations=errors)
        for attempt in range(1, policy.max_retries + 2):
            try:
                raw = self.provider.generate(build_system_prompt(policy, topics, errors), message, topics, policy)
            except Exception:
                # Never log provider exceptions: they can contain sensitive payloads.
                return finish('fallback', 'The service is temporarily unavailable. Please try again later.', attempt, history + ['PROVIDER_ERROR'])
            result, errors = validate_output(raw, policy, topics)
            if result is not None:
                return finish('passed', result.answer, attempt, history, result.topic, result.citations)
            history.extend(errors)
        return finish('fallback', 'A safe response could not be generated. Please contact support.', policy.max_retries + 1, history)
