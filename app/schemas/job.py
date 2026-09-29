from datetime import datetime

from pydantic import BaseModel, ConfigDict


class JobCreate(BaseModel):
    """创建岗位时允许用户提交的数据。"""

    title: str
    description: str | None = None
    location: str | None = None
    salary_range: str | None = None
    experience_requirement: str | None = None
    education_requirement: str | None = None
    keywords: str | None = None
    status: str = "active"
    notes: str | None = None


class JobRead(JobCreate):
    """返回给前端的岗位数据。"""

    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )