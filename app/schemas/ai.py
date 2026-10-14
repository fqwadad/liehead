from typing import Literal

from pydantic import BaseModel, Field


class AIConfigRead(BaseModel):
    configured: bool
    base_url: str
    model: str
    key_configured: bool
    source: str


class AIConfigWrite(BaseModel):
    base_url: str = Field(min_length=1, max_length=500)
    model: str = Field(min_length=1, max_length=100)
    api_key: str | None = Field(default=None, max_length=500)


class AITestRead(BaseModel):
    ok: bool
    reply: str


class AIDraftRequest(BaseModel):
    task: Literal["summary", "match", "recommendation"]
    candidate_text: str = Field(min_length=1, max_length=12000)
    job_text: str | None = Field(default=None, max_length=8000)
    consent: bool = False


class AIDraftRead(BaseModel):
    draft: str
