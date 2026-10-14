from typing import Literal
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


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


AIDraftTask = Literal["summary", "match", "recommendation"]


class AIDraftSave(BaseModel):
    candidate_id: int | None = Field(default=None, gt=0)
    job_id: int | None = Field(default=None, gt=0)
    task: AIDraftTask
    content: str = Field(min_length=1, max_length=20000)


class AIDraftSavedRead(AIDraftSave):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime
