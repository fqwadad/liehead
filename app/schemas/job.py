from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


JobStatus = Literal["active", "paused", "closed"]


class JobCreate(BaseModel):
    """创建岗位时允许用户提交的数据。"""

    title: str = Field(
        min_length=1,
        max_length=100,
        description="岗位名称",
        examples=["Java 高级开发"],
    )
    description: str | None = Field(
        default=None,
        description="岗位 JD",
    )
    location: str | None = Field(default=None, max_length=100, description="工作地点")
    salary_range: str | None = Field(default=None, max_length=100, description="薪资范围")
    experience_requirement: str | None = Field(
        default=None,
        max_length=100,
        description="工作经验要求",
    )
    education_requirement: str | None = Field(
        default=None,
        max_length=100,
        description="学历要求",
    )
    keywords: str | None = Field(default=None, description="岗位关键词，建议用逗号分隔")
    status: JobStatus = Field(default="active", description="招聘状态")
    notes: str | None = Field(default=None, description="备注")


class JobUpdate(BaseModel):
    """更新岗位时允许修改的数据；未传入的字段会保持原值。"""

    title: str | None = Field(default=None, min_length=1, max_length=100, description="岗位名称")
    description: str | None = Field(default=None, description="岗位 JD")
    location: str | None = Field(default=None, max_length=100, description="工作地点")
    salary_range: str | None = Field(default=None, max_length=100, description="薪资范围")
    experience_requirement: str | None = Field(
        default=None,
        max_length=100,
        description="工作经验要求",
    )
    education_requirement: str | None = Field(
        default=None,
        max_length=100,
        description="学历要求",
    )
    keywords: str | None = Field(default=None, description="岗位关键词，建议用逗号分隔")
    status: JobStatus | None = Field(default=None, description="招聘状态")
    notes: str | None = Field(default=None, description="备注")

    @field_validator("title", "status")
    @classmethod
    def required_fields_cannot_be_null(cls, value: str | None) -> str | None:
        """允许省略字段，但不允许把数据库必填字段更新为 null。"""
        if value is None:
            raise ValueError("该字段不能为 null")
        return value


class JobRead(JobCreate):
    """返回给前端的岗位数据。"""

    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )


class JobOverviewRead(BaseModel):
    id: int
    title: str
    description: str | None
    location: str | None
    salary_range: str | None
    status: JobStatus
    candidate_count: int
