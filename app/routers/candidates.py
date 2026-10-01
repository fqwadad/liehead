import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Candidate, Job, StageHistory
from app.schemas.candidate import (
    CandidateCreate, CandidateDuplicateCheck, CandidateDuplicateRead,
    CandidateImportPreview, CandidateImportResult, CandidateRead,
    CandidateStage, CandidateUpdate,
)
from app.schemas.stage_history import StageChange, StageHistoryRead
from app.services.candidate_import import MAX_CSV_BYTES, prepare_candidate_import


router = APIRouter(prefix="/api/v1/candidates", tags=["候选人"])
STAGE_LABELS = {
    "pending_contact": "待沟通", "communicating": "沟通中",
    "pending_recommendation": "待推荐", "recommended": "已推荐",
    "client_screening": "甲方筛选", "pending_interview": "待面试",
    "interviewing": "面试中", "pending_feedback": "待反馈",
    "offer": "Offer", "onboarded": "已入职", "paused": "暂缓",
    "rejected": "淘汰", "candidate_withdrawn": "候选人放弃",
}


def existing_candidate(db: Session, candidate_id: int) -> Candidate:
    candidate = db.get(Candidate, candidate_id)
    if candidate is None or candidate.deleted_at is not None:
        raise HTTPException(status_code=404, detail="候选人不存在")
    return candidate


def validate_job(db: Session, job_id: int | None) -> None:
    if job_id is not None and db.get(Job, job_id) is None:
        raise HTTPException(status_code=422, detail="目标岗位不存在")


def candidate_filters(
    keyword: str | None = None,
    stage: CandidateStage | None = None,
    job_id: int | None = None,
    city: str | None = None,
):
    conditions = [Candidate.deleted_at.is_(None)]
    if keyword:
        pattern = f"%{keyword.strip()}%"
        conditions.append(or_(
            Candidate.name.ilike(pattern),
            Candidate.phone.ilike(pattern),
            Candidate.current_company.ilike(pattern),
            Candidate.current_position.ilike(pattern),
        ))
    if stage:
        conditions.append(Candidate.current_stage == stage)
    if job_id is not None:
        conditions.append(Candidate.job_id == job_id)
    if city:
        conditions.append(Candidate.city.ilike(f"%{city.strip()}%"))
    return conditions


@router.get("", response_model=list[CandidateRead], summary="获取候选人列表")
def list_candidates(
    keyword: str | None = None,
    stage: CandidateStage | None = None,
    job_id: int | None = None,
    city: str | None = None,
    db: Session = Depends(get_db),
):
    statement = select(Candidate).where(*candidate_filters(keyword, stage, job_id, city))
    return db.scalars(statement.order_by(Candidate.id.desc())).all()


def _csv_cell(value: object) -> str:
    """防止用户填写的内容被 Excel 等表格软件当作公式执行。"""
    if value is None:
        return ""
    text = str(value)
    if text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


@router.get(
    "/export.csv", summary="按筛选条件导出候选人 CSV",
    description="UTF-8 BOM 编码，可由 Excel 打开；包含个人信息，请妥善保管。",
    response_class=Response,
)
def export_candidates_csv(
    keyword: str | None = None,
    stage: CandidateStage | None = None,
    job_id: int | None = None,
    city: str | None = None,
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Candidate, Job.title)
        .outerjoin(Job, Candidate.job_id == Job.id)
        .where(*candidate_filters(keyword, stage, job_id, city))
        .order_by(Candidate.id.desc())
    )
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow([
        "编号", "姓名", "性别", "电话", "微信", "邮箱", "城市",
        "当前公司", "当前职位", "工作年限", "学历", "当前薪资", "期望薪资",
        "目标岗位", "招聘进度", "下一步动作", "下次跟进时间", "备注", "创建时间",
    ])
    for candidate, job_title in rows:
        writer.writerow([_csv_cell(value) for value in (
            candidate.id, candidate.name, candidate.gender, candidate.phone,
            candidate.wechat, candidate.email, candidate.city,
            candidate.current_company, candidate.current_position,
            candidate.work_years, candidate.education, candidate.current_salary,
            candidate.expected_salary, job_title,
            STAGE_LABELS.get(candidate.current_stage, candidate.current_stage),
            candidate.next_action,
            candidate.next_followup_at.strftime("%Y-%m-%d %H:%M") if candidate.next_followup_at else None,
            candidate.notes,
            candidate.created_at.strftime("%Y-%m-%d %H:%M") if candidate.created_at else None,
        )])
    filename = f"liehead_candidates_{datetime.now():%Y%m%d_%H%M%S}.csv"
    return Response(
        content=b"\xef\xbb\xbf" + output.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


async def _read_candidate_csv(file: UploadFile) -> bytes:
    try:
        if not (file.filename or "").lower().endswith(".csv"):
            raise HTTPException(status_code=422, detail="请选择 CSV 文件")
        raw = await file.read(MAX_CSV_BYTES + 1)
        if len(raw) > MAX_CSV_BYTES:
            raise HTTPException(status_code=413, detail="CSV 文件不能超过 2 MB")
        return raw
    finally:
        await file.close()


@router.post(
    "/import/preview", response_model=CandidateImportPreview,
    summary="预览候选人 CSV 导入",
    description="只解析与校验，不写入数据库；最多 500 条、2 MB。",
)
async def preview_candidate_import(
    file: UploadFile = File(description="候选人 CSV 文件"),
    db: Session = Depends(get_db),
):
    raw = await _read_candidate_csv(file)
    return prepare_candidate_import(raw, db).preview()


@router.post(
    "/import", response_model=CandidateImportResult, status_code=201,
    summary="确认导入候选人 CSV",
    description="重新校验同一文件；全部有效才一次性新增，不覆盖已有候选人。",
    responses={409: {"description": "文件与预览时不同"}, 422: {"description": "CSV 存在错误"}},
)
async def import_candidates(
    file: UploadFile = File(description="与预览时相同的 CSV 文件"),
    expected_hash: str = Form(description="预览接口返回的 file_hash"),
    db: Session = Depends(get_db),
):
    raw = await _read_candidate_csv(file)
    plan = prepare_candidate_import(raw, db)
    if plan.file_hash != expected_hash:
        raise HTTPException(status_code=409, detail="文件已改变，请重新预览")
    if plan.errors:
        raise HTTPException(status_code=422, detail=plan.errors)
    candidates = [Candidate(**row.candidate.model_dump(), current_stage=row.stage) for row in plan.rows]
    try:
        db.add_all(candidates)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return CandidateImportResult(
        created_count=len(candidates),
        candidate_ids=[candidate.id for candidate in candidates],
    )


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
