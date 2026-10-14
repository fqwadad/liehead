from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentTemplateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    is_builtin: bool
    is_active: bool
    created_at: datetime


class DocumentTemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None


class DocumentGenerateRequest(BaseModel):
    template_id: int
    candidate_id: int
    job_id: int
    recommendation_reason: str | None = Field(default=None, max_length=5000)
    ai_summary_draft_id: int | None = Field(default=None, gt=0)
    allow_blank_fields: bool = False


class DocumentPreviewRead(BaseModel):
    fields: list[str]
    missing_fields: list[str]


class GeneratedDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    candidate_id: int
    job_id: int
    template_id: int
    filename: str
    recommendation_reason: str | None
    created_at: datetime


class RecommendationCreate(BaseModel):
    document_id: int = Field(gt=0)
    channel: str = Field(min_length=1, max_length=50)
    note: str | None = Field(default=None, max_length=2000)
    update_stage: bool = False


class RecommendationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    candidate_id: int
    job_id: int
    document_id: int
    channel: str
    note: str | None
    sent_at: datetime
