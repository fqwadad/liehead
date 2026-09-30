from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.candidate import CandidateStage


class StageChange(BaseModel):
    """修改招聘进度；未提供的跟进字段保留原值。"""

    model_config = ConfigDict(extra="forbid")

    stage: CandidateStage = Field(description="新的招聘阶段")
    next_action: str | None = Field(default=None, description="下一步动作")
    followup_at: datetime | None = Field(default=None, description="下次跟进时间")
    note: str | None = Field(default=None, description="本次进度变更说明")


class StageHistoryRead(BaseModel):
    id: int
    candidate_id: int
    from_stage: CandidateStage
    to_stage: CandidateStage
    note: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
