from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


CandidateStage = Literal[
    "pending_contact", "communicating", "pending_recommendation",
    "recommended", "client_screening", "pending_interview",
    "interviewing", "pending_feedback", "offer", "onboarded",
    "paused", "rejected", "candidate_withdrawn",
]


class CandidateFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100, description="姓名")
    gender: str | None = Field(default=None, max_length=30, description="性别")
    phone: str | None = Field(default=None, max_length=50, description="电话")
    wechat: str | None = Field(default=None, max_length=100, description="微信")
    email: str | None = Field(default=None, max_length=255, description="邮箱")
    city: str | None = Field(default=None, max_length=100, description="城市")
    current_company: str | None = Field(default=None, max_length=200, description="当前公司")
    current_position: str | None = Field(default=None, max_length=200, description="当前职位")
    work_years: float | None = Field(default=None, ge=0, description="工作年限")
    education: str | None = Field(default=None, max_length=100, description="学历")
    current_salary: str | None = Field(default=None, max_length=100, description="当前薪资")
    expected_salary: str | None = Field(default=None, max_length=100, description="期望薪资")
    job_id: int | None = Field(default=None, gt=0, description="目标岗位 ID")
    next_action: str | None = Field(default=None, description="下一步动作")
    next_followup_at: datetime | None = Field(default=None, description="下次跟进时间")
    notes: str | None = Field(default=None, description="备注")

    @field_validator("name")
    @classmethod
    def name_cannot_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("姓名不能为空")
        return value


class CandidateCreate(CandidateFields):
    """创建候选人；默认进度由系统设置为待沟通。"""


class CandidateDuplicateCheck(BaseModel):
    """只用于新增前的联系人去重提醒，不会阻止保存。"""

    model_config = ConfigDict(extra="forbid")

    phone: str | None = Field(default=None, max_length=50)
    wechat: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=255)


class CandidateDuplicateRead(BaseModel):
    id: int
    name: str
    current_company: str | None
    current_position: str | None
    matched_fields: list[Literal["phone", "wechat", "email"]]


class CandidateImportSample(BaseModel):
    row: int
    name: str
    phone: str | None
    current_position: str | None
    job_title: str | None
    stage: CandidateStage
    tags: list[str] = Field(default_factory=list)


class CandidateImportPreview(BaseModel):
    file_hash: str
    total_rows: int
    valid_rows: int
    errors: list[str]
    warnings: list[str]
    sample: list[CandidateImportSample]


class CandidateImportResult(BaseModel):
    created_count: int
    candidate_ids: list[int]


class CandidateUpdate(BaseModel):
    """只更新明确传入的字段。招聘进度通过专用接口修改。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    gender: str | None = Field(default=None, max_length=30)
    phone: str | None = Field(default=None, max_length=50)
    wechat: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=100)
    current_company: str | None = Field(default=None, max_length=200)
    current_position: str | None = Field(default=None, max_length=200)
    work_years: float | None = Field(default=None, ge=0)
    education: str | None = Field(default=None, max_length=100)
    current_salary: str | None = Field(default=None, max_length=100)
    expected_salary: str | None = Field(default=None, max_length=100)
    job_id: int | None = Field(default=None, gt=0)
    next_action: str | None = None
    next_followup_at: datetime | None = None
    notes: str | None = None

    @field_validator("name")
    @classmethod
    def name_cannot_be_blank(cls, value: str | None) -> str:
        if value is None or not value.strip():
            raise ValueError("姓名不能为空")
        return value.strip()


class CandidateRead(CandidateFields):
    id: int
    current_stage: CandidateStage
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CandidateListRead(CandidateRead):
    tags: list[str] = Field(default_factory=list)
