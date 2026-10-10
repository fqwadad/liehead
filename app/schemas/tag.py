from pydantic import BaseModel, Field, field_validator

from app.services.tags import normalize_tags


class TagUpdate(BaseModel):
    tags: list[str] = Field(max_length=10, description="完整标签列表；最多 10 个，空列表会清除全部标签")

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, values: list[str]) -> list[str]:
        return normalize_tags(values)


class TagRead(BaseModel):
    tags: list[str]
