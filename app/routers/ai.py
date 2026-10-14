from urllib.parse import urlsplit

from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AIDraft, Candidate, Job
from app.schemas.ai import AIConfigRead, AIConfigWrite, AIDraftRead, AIDraftRequest, AIDraftSave, AIDraftSavedRead, AITestRead
from app.services.ai_config_store import AIConfigStore
from app.services.ai_provider import (
    AIConfig,
    AIConfigurationError,
    AIProviderError,
    OpenAICompatibleProvider,
)
from app.services.ai_service import AIService


router = APIRouter(prefix="/api/v1/ai", tags=["AI 配置"])


def get_ai_config_store() -> AIConfigStore:
    return AIConfigStore()


def public_config(config: AIConfig, source: str) -> AIConfigRead:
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
        configured=configured, base_url=public_url, model=config.model,
        key_configured=bool(config.api_key), source=source,
    )


@router.get("/config", response_model=AIConfigRead, summary="查看 AI 配置状态")
def ai_config_status(store: AIConfigStore = Depends(get_ai_config_store)):
    try:
        config = store.load()
    except AIConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return public_config(config, "saved" if store.path.exists() else "environment")


@router.put("/config", response_model=AIConfigRead, summary="在本机保存 AI 模型配置")
def save_ai_config(data: AIConfigWrite, store: AIConfigStore = Depends(get_ai_config_store)):
    key = (data.api_key or "").strip()
    if not key:
        try:
            key = store.load().api_key
        except AIConfigurationError:
            key = ""
    config = AIConfig(data.base_url.strip(), data.model.strip(), key)
    try:
        store.save(config)
    except (AIConfigurationError, OSError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return public_config(config, "saved")


@router.delete("/config", status_code=204, summary="清除网页保存的 AI 配置")
def clear_ai_config(store: AIConfigStore = Depends(get_ai_config_store)):
    store.clear()


@router.post(
    "/test", response_model=AITestRead, summary="测试 AI 模型连接",
    description="仅发送一条不含候选人或简历信息的短消息；实际调用可能产生费用。",
    responses={503: {"description": "AI 配置缺失或无效"}, 502: {"description": "模型服务调用失败"}},
)
def test_ai_connection(store: AIConfigStore = Depends(get_ai_config_store)):
    try:
        service = AIService(OpenAICompatibleProvider(store.load()))
        return AITestRead(ok=True, reply=service.test_connection())
    except AIConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/draft", response_model=AIDraftRead, summary="人工确认后生成 AI 草稿")
def generate_draft(
    data: AIDraftRequest,
    x_liehead_request: str | None = Header(default=None),
    store: AIConfigStore = Depends(get_ai_config_store),
):
    if x_liehead_request != "ai-draft" or not data.consent:
        raise HTTPException(status_code=403, detail="请先预览并确认发送给模型的资料")
    if data.task != "summary" and not (data.job_text or "").strip():
        raise HTTPException(status_code=422, detail="岗位匹配和推荐理由需要岗位要求")
    try:
        service = AIService(OpenAICompatibleProvider(store.load()))
        return AIDraftRead(draft=service.draft(data.task, data.candidate_text.strip(),
                                               data.job_text.strip() if data.job_text else None))
    except AIConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def validate_draft_links(db: Session, data: AIDraftSave) -> None:
    if data.candidate_id is not None:
        candidate = db.get(Candidate, data.candidate_id)
        if candidate is None or candidate.deleted_at is not None:
            raise HTTPException(status_code=404, detail="候选人不存在")
    if data.job_id is not None and db.get(Job, data.job_id) is None:
        raise HTTPException(status_code=404, detail="岗位不存在")
    if not data.content.strip():
        raise HTTPException(status_code=422, detail="草稿内容不能为空")


def existing_draft(db: Session, draft_id: int) -> AIDraft:
    draft = db.get(AIDraft, draft_id)
    if draft is None or draft.deleted_at is not None:
        raise HTTPException(status_code=404, detail="草稿不存在")
    return draft


@router.get("/drafts", response_model=list[AIDraftSavedRead], summary="查看本地 AI 草稿")
def list_saved_drafts(candidate_id: int | None = Query(default=None, gt=0), db: Session = Depends(get_db)):
    query = select(AIDraft).where(AIDraft.deleted_at.is_(None))
    if candidate_id is not None:
        query = query.where(AIDraft.candidate_id == candidate_id)
    return db.scalars(query.order_by(AIDraft.id.desc()).limit(100)).all()


@router.post("/drafts", response_model=AIDraftSavedRead, status_code=201, summary="保存人工核对后的 AI 草稿")
def save_draft(data: AIDraftSave, db: Session = Depends(get_db)):
    validate_draft_links(db, data)
    draft = AIDraft(**data.model_dump(exclude={"content"}), content=data.content.strip())
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft


@router.put("/drafts/{draft_id}", response_model=AIDraftSavedRead, summary="更新本地 AI 草稿")
def update_draft(draft_id: int, data: AIDraftSave, db: Session = Depends(get_db)):
    draft = existing_draft(db, draft_id)
    validate_draft_links(db, data)
    for key, value in data.model_dump().items():
        setattr(draft, key, value.strip() if key == "content" else value)
    db.commit()
    db.refresh(draft)
    return draft


@router.delete("/drafts/{draft_id}", status_code=204, summary="移除本地 AI 草稿")
def delete_draft(draft_id: int, db: Session = Depends(get_db)):
    draft = existing_draft(db, draft_id)
    draft.deleted_at = datetime.now()
    db.commit()
