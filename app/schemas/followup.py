from datetime import datetime

from pydantic import BaseModel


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
