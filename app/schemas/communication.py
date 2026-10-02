from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


CommunicationType = Literal["boss", "wechat", "phone", "other"]


class CommunicationCreate(BaseModel):
    communication_type: CommunicationType
    occurred_at: datetime
    content: str = Field(min_length=1, max_length=5000)

    @field_validator("content", mode="before")
    @classmethod
    def strip_content(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            raise ValueError("沟通内容不能为空")
        return value

    @field_validator("occurred_at")
    @classmethod
    def require_local_time(cls, value: datetime) -> datetime:
        if value.tzinfo is not None:
            raise ValueError("请填写本地时间，不带时区")
        return value


class CommunicationRead(BaseModel):
    id: int
    candidate_id: int
    communication_type: CommunicationType
    occurred_at: datetime
    content: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
