from datetime import datetime

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.candidate import CandidateStage


class FollowupRead(BaseModel):
    task_id: int | None = None
    candidate_id: int
    candidate_name: str
    current_position: str | None
    current_company: str | None
    job_title: str | None
    current_stage: str
    next_action: str | None
    due_at: datetime
    description: str | None = None


class FollowupTaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    due_at: datetime
    description: str | None = Field(default=None, max_length=1000)

    @field_validator("title", mode="before")
    @classmethod
    def strip_title(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            raise ValueError("跟进事项名称不能为空")
        return value

    @field_validator("description", mode="before")
    @classmethod
    def strip_description(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("due_at")
    @classmethod
    def require_local_time(cls, value: datetime) -> datetime:
        if value.tzinfo is not None:
            raise ValueError("请填写本地时间，不带时区")
        return value


class FollowupTaskRead(BaseModel):
    id: int
    candidate_id: int
    title: str
    description: str | None
    due_at: datetime
    status: Literal["pending", "completed", "cancelled"]
    completed_at: datetime | None
    completion_note: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DashboardSummary(BaseModel):
    today_count: int
    overdue_count: int
    pending_recommendation_count: int
    interviewing_count: int


class DashboardStageCount(BaseModel):
    stage: CandidateStage
    label: str
    count: int


class FollowupComplete(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class FollowupHistoryRead(BaseModel):
    id: int
    candidate_id: int
    action: str
    due_at: datetime
    completed_at: datetime
    note: str | None

    model_config = ConfigDict(from_attributes=True)
