from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    latency_sec: float | None = None


class AttachedFileContext(BaseModel):
    filename: str
    chars: int
    truncated: bool = False
    content: str


class ChatRequest(BaseModel):
    model_id: str
    case_id: int
    messages: list[ChatMessage]
    files: list[AttachedFileContext] = Field(default_factory=list)
    temperature: float | None = Field(default=None, ge=0.0, le=1.5)


class ChatResponse(BaseModel):
    model_id: str
    model_tag: str
    provider: str
    reply: str
    latency_sec: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class EvaluationCreate(BaseModel):
    model_id: str
    case_id: int
    checklist_scores: list[int]
    russian_quality: int = Field(..., ge=1, le=5)
    critical_errors: int = Field(default=0, ge=0)
    avg_latency_sec: float = Field(default=0.0, ge=0.0)
    dialogue_minutes: float = Field(default=0.0, ge=0.0)
    comment: str = ""
    transcript: list[ChatMessage] = Field(default_factory=list)
    attached_filenames: list[str] = Field(default_factory=list)


class EvaluationRecord(EvaluationCreate):
    id: int
    total_score: int
    created_at: str


class PullModelRequest(BaseModel):
    model_id: str
