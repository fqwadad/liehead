from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.candidate import CandidateStage


class FollowupRead(BaseModel):
    candidate_id: int
    candidate_name: str
    current_position: str | None
    current_company: str | None
    job_title: str | None
    current_stage: str
    next_action: str | None
    due_at: datetime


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
