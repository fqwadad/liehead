from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class AttachmentRead(BaseModel):
    id: int
    candidate_id: int
    type: Literal["resume", "screenshot", "attachment"]
    original_name: str
    file_hash: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AttachmentTextRead(BaseModel):
    attachment_id: int
    text: str
    char_count: int
    truncated: bool
    page_count: int | None = None
