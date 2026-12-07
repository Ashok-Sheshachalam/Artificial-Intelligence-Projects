from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

class Source(StrictModel):
    topic: str = Field(min_length=1)
    text: str = Field(min_length=1, max_length=2000)

class Policy(StrictModel):
    version: str = Field(min_length=1)
    max_input_chars: int = Field(ge=1, le=10000)
    max_output_chars: int = Field(ge=100, le=50000)
    max_retries: int = Field(ge=0, le=3)
    require_citations: bool
    block_pii: bool
    block_injection: bool
    allowed_topics: dict[str, list[str]] = Field(min_length=1)
    blocked_terms: dict[str, list[str]]
    sources: dict[str, Source]

    @model_validator(mode='after')
    def validate_rules(self):
        for group in (self.allowed_topics, self.blocked_terms):
            if any(not key.strip() or not terms or any(not t.strip() for t in terms) for key, terms in group.items()):
                raise ValueError('Rule names and terms must not be empty')
        if any(not key.strip() or source.topic not in self.allowed_topics for key, source in self.sources.items()):
            raise ValueError('Each source must have an ID and a configured topic')
        if self.require_citations and not set(self.allowed_topics).issubset({s.topic for s in self.sources.values()}):
            raise ValueError('Each topic needs a source when citations are required')
        return self

class ChatRequest(StrictModel):
    message: str = Field(min_length=1, max_length=10000)

class ModelAnswer(StrictModel):
    answer: str = Field(min_length=1, max_length=8000)
    topic: str = Field(min_length=1, max_length=100)
    citations: list[str] = Field(max_length=10)

class GatewayResponse(StrictModel):
    request_id: str
    status: Literal['passed', 'blocked', 'fallback']
    answer: str
    topic: str | None = None
    citations: list[str] = Field(default_factory=list)
    violations: list[str] = Field(default_factory=list)
    attempts: int = 0
    policy_version: str
