from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Candidate, Job, StageHistory
from app.schemas.candidate import (
    CandidateCreate, CandidateDuplicateCheck, CandidateDuplicateRead,
    CandidateRead, CandidateStage, CandidateUpdate,
)
from app.schemas.stage_history import StageChange, StageHistoryRead


router = APIRouter(prefix="/api/v1/candidates", tags=["候选人"])


def existing_candidate(db: Session, candidate_id: int) -> Candidate:
    candidate = db.get(Candidate, candidate_id)
    if candidate is None or candidate.deleted_at is not None:
        raise HTTPException(status_code=404, detail="候选人不存在")
    return candidate


def validate_job(db: Session, job_id: int | None) -> None:
    if job_id is not None and db.get(Job, job_id) is None:
        raise HTTPException(status_code=422, detail="目标岗位不存在")


@router.get("", response_model=list[CandidateRead], summary="获取候选人列表")
def list_candidates(
    keyword: str | None = None,
    stage: CandidateStage | None = None,
    job_id: int | None = None,
    city: str | None = None,
    db: Session = Depends(get_db),
):
    statement = select(Candidate).where(Candidate.deleted_at.is_(None))
    if keyword:
        pattern = f"%{keyword.strip()}%"
        statement = statement.where(or_(
            Candidate.name.ilike(pattern),
            Candidate.phone.ilike(pattern),
            Candidate.current_company.ilike(pattern),
            Candidate.current_position.ilike(pattern),
        ))
    if stage:
        statement = statement.where(Candidate.current_stage == stage)
    if job_id is not None:
        statement = statement.where(Candidate.job_id == job_id)
    if city:
        statement = statement.where(Candidate.city.ilike(f"%{city.strip()}%"))
    return db.scalars(statement.order_by(Candidate.id.desc())).all()


@router.post(
    "", response_model=CandidateRead, status_code=201,
    summary="新增候选人", responses={422: {"description": "字段无效或目标岗位不存在"}},
)
def create_candidate(data: CandidateCreate, db: Session = Depends(get_db)):
    validate_job(db, data.job_id)
    candidate = Candidate(**data.model_dump())
    db.add(candidate)
    db.commit()
    db.refresh(candidate)
    return candidate


def _normalized_phone(value: str | None) -> str:
    return "".join(char for char in (value or "") if not char.isspace() and char not in "-()（）")


@router.post(
    "/duplicate-check", response_model=list[CandidateDuplicateRead],
    summary="检查疑似重复候选人",
    description="按电话、微信或邮箱匹配未删除候选人；只提醒，不阻止创建。最多返回 20 条。",
)
def check_candidate_duplicates(data: CandidateDuplicateCheck, db: Session = Depends(get_db)):
    phone = _normalized_phone(data.phone)
    wechat = (data.wechat or "").strip().lower()
    email = (data.email or "").strip().lower()
    conditions = []
    if phone:
        normalized_phone = func.trim(Candidate.phone)
        for separator in (" ", "-", "(", ")", "（", "）"):
            normalized_phone = func.replace(normalized_phone, separator, "")
        conditions.append(normalized_phone == phone)
    if wechat:
        conditions.append(func.lower(func.trim(Candidate.wechat)) == wechat)
    if email:
        conditions.append(func.lower(func.trim(Candidate.email)) == email)
    if not conditions:
        return []
    candidates = db.scalars(
        select(Candidate)
        .where(Candidate.deleted_at.is_(None), or_(*conditions))
        .order_by(Candidate.id.desc())
        .limit(20)
    ).all()
    return [CandidateDuplicateRead(
        id=candidate.id,
        name=candidate.name,
        current_company=candidate.current_company,
        current_position=candidate.current_position,
        matched_fields=[field for field, matched in (
            ("phone", phone and _normalized_phone(candidate.phone) == phone),
            ("wechat", wechat and (candidate.wechat or "").strip().lower() == wechat),
            ("email", email and (candidate.email or "").strip().lower() == email),
        ) if matched],
    ) for candidate in candidates]


@router.get(
    "/{candidate_id}", response_model=CandidateRead,
    summary="获取候选人详情", responses={404: {"description": "候选人不存在"}},
)
def get_candidate(candidate_id: int, db: Session = Depends(get_db)):
    return existing_candidate(db, candidate_id)


@router.put(
    "/{candidate_id}", response_model=CandidateRead,
    summary="更新候选人资料", responses={404: {"description": "候选人不存在"}},
)
def update_candidate(
    candidate_id: int, data: CandidateUpdate, db: Session = Depends(get_db),
):
    candidate = existing_candidate(db, candidate_id)
    changes = data.model_dump(exclude_unset=True)
    if "job_id" in changes:
        validate_job(db, changes["job_id"])
    for key, value in changes.items():
        setattr(candidate, key, value)
    db.commit()
    db.refresh(candidate)
    return candidate


@router.post(
    "/{candidate_id}/stage", response_model=CandidateRead,
    summary="修改候选人招聘进度",
    description="更新当前阶段和可选跟进信息，同时保存一条进度历史。",
    responses={
        404: {"description": "候选人不存在"},
        409: {"description": "新进度与当前进度相同"},
    },
)
def change_stage(
    candidate_id: int, data: StageChange, db: Session = Depends(get_db),
):
    candidate = existing_candidate(db, candidate_id)
    if candidate.current_stage == data.stage:
        raise HTTPException(status_code=409, detail="新进度与当前进度相同")

    history = StageHistory(
        candidate_id=candidate_id,
        from_stage=candidate.current_stage,
        to_stage=data.stage,
        note=data.note.strip() if data.note else None,
    )
    candidate.current_stage = data.stage
    changes = data.model_dump(exclude_unset=True)
    if "next_action" in changes:
        candidate.next_action = changes["next_action"]
    if "followup_at" in changes:
        candidate.next_followup_at = changes["followup_at"]
    db.add(history)
    db.commit()
    db.refresh(candidate)
    return candidate


@router.get(
    "/{candidate_id}/stages", response_model=list[StageHistoryRead],
    summary="获取招聘进度历史",
    description="按时间倒序返回候选人的进度变更记录。",
    responses={404: {"description": "候选人不存在"}},
)
def list_stages(candidate_id: int, db: Session = Depends(get_db)):
    existing_candidate(db, candidate_id)
    statement = (
        select(StageHistory)
        .where(StageHistory.candidate_id == candidate_id)
        .order_by(StageHistory.id.desc())
    )
    return db.scalars(statement).all()


@router.delete(
    "/{candidate_id}", status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response, summary="删除候选人",
    description="软删除候选人；列表和详情将不再显示该记录。",
    responses={404: {"description": "候选人不存在"}},
)
def delete_candidate(candidate_id: int, db: Session = Depends(get_db)):
    candidate = existing_candidate(db, candidate_id)
    candidate.deleted_at = datetime.now()
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
