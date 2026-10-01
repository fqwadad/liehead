from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException

from app.schemas.ai import AIConfigRead, AITestRead
from app.services.ai_provider import (
    AIConfig,
    AIConfigurationError,
    AIProviderError,
    OpenAICompatibleProvider,
)
from app.services.ai_service import AIService


router = APIRouter(prefix="/api/v1/ai", tags=["AI 配置"])


@router.get("/config", response_model=AIConfigRead, summary="查看 AI 配置状态")
def ai_config_status():
    config = AIConfig.from_env()
    try:
        parsed_url = urlsplit(config.base_url)
        public_url = "" if (
            parsed_url.username or parsed_url.password or parsed_url.query or parsed_url.fragment
        ) else config.base_url
    except ValueError:
        public_url = ""
    try:
        config.validate()
        configured = True
    except AIConfigurationError:
        configured = False
    return AIConfigRead(
        configured=configured,
        base_url=public_url,
        model=config.model,
        key_configured=bool(config.api_key),
    )


@router.post(
    "/test", response_model=AITestRead, summary="测试 AI 模型连接",
    description="仅发送一条不含候选人或简历信息的短消息；实际调用可能产生费用。",
    responses={503: {"description": "AI 配置缺失或无效"}, 502: {"description": "模型服务调用失败"}},
)
def test_ai_connection():
    try:
        service = AIService(OpenAICompatibleProvider(AIConfig.from_env()))
        return AITestRead(ok=True, reply=service.test_connection())
    except AIConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
