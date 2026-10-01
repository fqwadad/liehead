from pydantic import BaseModel


class AIConfigRead(BaseModel):
    configured: bool
    base_url: str
    model: str
    key_configured: bool


class AITestRead(BaseModel):
    ok: bool
    reply: str
