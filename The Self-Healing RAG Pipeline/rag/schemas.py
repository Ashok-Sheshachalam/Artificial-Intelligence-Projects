"""Typed state and structured model outputs."""
from typing import TypedDict
from pydantic import BaseModel, Field

class Draft(BaseModel):
    answer: str = Field(description='Answer to the original user question; empty if unsupported')
    citations: list[str] = Field(description='IDs of chunks that support the answer')

class Verdict(BaseModel):
    grounded: bool = Field(description='Every material claim is supported by the cited evidence')
    relevant: bool = Field(description='Answer directly addresses the original question')
    complete: bool = Field(description='Answer covers all requested parts without guessing')
    reason: str = Field(description='Short explanation of the judgment')

class Reformulation(BaseModel):
    query: str = Field(description='Revised retrieval query preserving the original intent')

class Chunk(TypedDict):
    id: str
    source: str
    text: str

class State(TypedDict):
    question: str
    query: str
    chunks: list[Chunk]
    draft: Draft | None
    verdict: Verdict | None
    attempts: int
    queries: list[str]
    trace: list[dict]
    status: str
    answer: str
    citations: list[str]
