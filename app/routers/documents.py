"""Word 模板和推荐资料：人工填写、预览缺失字段后才生成。"""

from datetime import datetime
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import DATA_DIR, get_db
from app.models import AIDraft, Candidate, DocumentTemplate, GeneratedDocument, Job, Recommendation, StageHistory
from app.schemas.document import (
    DocumentGenerateRequest, DocumentPreviewRead, DocumentTemplateRead,
    DocumentTemplateUpdate, GeneratedDocumentRead, RecommendationCreate, RecommendationRead,
)
from app.services.documents import (
    MAX_TEMPLATE_BYTES, DocumentTemplateError, field_values, load_template,
    missing_fields, render_document, safe_filename_piece, stored_file, template_fields,
)


router = APIRouter(prefix="/api/v1/document-templates", tags=["Word 模板"])
document_router = APIRouter(prefix="/api/v1/generated-documents", tags=["生成文件"])
recommendation_router = APIRouter(prefix="/api/v1/recommendations", tags=["推荐记录"])


def get_document_data_dir() -> Path:
    return DATA_DIR


def ensure_builtin(db: Session) -> None:
    if db.scalar(select(DocumentTemplate.id).where(DocumentTemplate.is_builtin.is_(True))) is None:
        db.add(DocumentTemplate(name="基础候选人推荐资料", is_builtin=True, is_active=True))
        db.commit()


def get_template(db: Session, template_id: int, *, require_active: bool = False) -> DocumentTemplate:
    item = db.get(DocumentTemplate, template_id)
    if item is None or item.deleted_at is not None:
        raise HTTPException(status_code=404, detail="模板不存在")
    if require_active and not item.is_active:
        raise HTTPException(status_code=409, detail="模板已停用")
    return item


def template_document(item: DocumentTemplate, data_dir: Path):
    try:
        content = None if item.is_builtin else stored_file(data_dir, item.stored_path or "", "templates").read_bytes()
        return load_template(content)
    except DocumentTemplateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def document_inputs(db: Session, request: DocumentGenerateRequest):
    candidate = db.get(Candidate, request.candidate_id)
    job = db.get(Job, request.job_id)
    if candidate is None or candidate.deleted_at is not None:
        raise HTTPException(status_code=404, detail="候选人不存在")
    if job is None:
        raise HTTPException(status_code=404, detail="岗位不存在")
    item = get_template(db, request.template_id, require_active=True)
    return item, candidate, job


def selected_summary(db: Session, request: DocumentGenerateRequest) -> str | None:
    if request.ai_summary_draft_id is None:
        return None
    draft = db.get(AIDraft, request.ai_summary_draft_id)
    if (
        draft is None or draft.deleted_at is not None or draft.task != "summary"
        or draft.candidate_id != request.candidate_id
    ):
        raise HTTPException(status_code=422, detail="请选择当前候选人的有效摘要草稿")
    return draft.content


@router.get("", response_model=list[DocumentTemplateRead], summary="列出 Word 模板")
def list_templates(db: Session = Depends(get_db)):
    ensure_builtin(db)
    return db.scalars(
        select(DocumentTemplate).where(DocumentTemplate.deleted_at.is_(None)).order_by(DocumentTemplate.id)
    ).all()


@router.post("", response_model=DocumentTemplateRead, status_code=201, summary="导入 DOCX 模板")
async def upload_template(
    name: str = Form(min_length=1, max_length=100),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    data_dir: Path = Depends(get_document_data_dir),
):
    if Path(file.filename or "").suffix.lower() != ".docx":
        raise HTTPException(status_code=422, detail="请选择 .docx 文件")
    if not name.strip():
        raise HTTPException(status_code=422, detail="模板名称不能为空")
    content = await file.read(MAX_TEMPLATE_BYTES + 1)
    try:
        load_template(content)
    except DocumentTemplateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    relative = Path("templates") / f"{uuid4().hex}.docx"
    target = data_dir / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    item = DocumentTemplate(name=name.strip(), stored_path=relative.as_posix(), is_active=True)
    try:
        db.add(item)
        db.commit()
        db.refresh(item)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return item


@router.get("/{template_id}/fields", summary="查看模板占位字段")
def get_template_fields(
    template_id: int, db: Session = Depends(get_db), data_dir: Path = Depends(get_document_data_dir),
):
    item = get_template(db, template_id)
    return {"fields": template_fields(template_document(item, data_dir))}


@router.get("/{template_id}/download", summary="下载 Word 模板")
def download_template(
    template_id: int, db: Session = Depends(get_db), data_dir: Path = Depends(get_document_data_dir),
):
    item = get_template(db, template_id)
    if not item.is_builtin:
        try:
            path = stored_file(data_dir, item.stored_path or "", "templates")
        except DocumentTemplateError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return FileResponse(path, filename=f"{safe_filename_piece(item.name)}.docx")
    # 内置模板无需落盘保存，按需生成。
    from fastapi.responses import Response
    from io import BytesIO
    from app.services.documents import builtin_document

    output = BytesIO()
    builtin_document().save(output)
    return Response(
        output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": "attachment; filename=liehead-recommendation-template.docx"},
    )


@router.patch("/{template_id}", response_model=DocumentTemplateRead, summary="修改模板名称或状态")
def update_template(template_id: int, change: DocumentTemplateUpdate, db: Session = Depends(get_db)):
    item = get_template(db, template_id)
    if change.name is not None:
        if not change.name.strip():
            raise HTTPException(status_code=422, detail="模板名称不能为空")
        item.name = change.name.strip()
    if change.is_active is not None:
        item.is_active = change.is_active
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{template_id}", status_code=204, summary="移除自定义模板")
def delete_template(template_id: int, db: Session = Depends(get_db)):
    item = get_template(db, template_id)
    if item.is_builtin:
        raise HTTPException(status_code=409, detail="内置模板不能删除")
    item.deleted_at = datetime.now()
    item.is_active = False
    db.commit()


@document_router.post("/preview", response_model=DocumentPreviewRead, summary="预览推荐资料缺失字段")
def preview_document(
    request: DocumentGenerateRequest, db: Session = Depends(get_db),
    data_dir: Path = Depends(get_document_data_dir),
):
    item, candidate, job = document_inputs(db, request)
    document = template_document(item, data_dir)
    values = field_values(candidate, job, request.recommendation_reason, selected_summary(db, request))
    return DocumentPreviewRead(fields=template_fields(document), missing_fields=missing_fields(document, values))


@document_router.post("", response_model=GeneratedDocumentRead, status_code=201, summary="生成候选人推荐 DOCX")
def generate_document(
    request: DocumentGenerateRequest, db: Session = Depends(get_db),
    data_dir: Path = Depends(get_document_data_dir),
):
    item, candidate, job = document_inputs(db, request)
    document = template_document(item, data_dir)
    values = field_values(candidate, job, request.recommendation_reason, selected_summary(db, request))
    missing = missing_fields(document, values)
    if missing and not request.allow_blank_fields:
        raise HTTPException(status_code=422, detail="请补充或确认留空：" + "、".join(missing))
    output = render_document(document, values)
    unique = uuid4().hex[:8]
    filename = (
        f"{safe_filename_piece(candidate.name)}_{safe_filename_piece(job.title)}"
        f"_推荐资料_{datetime.now():%Y%m%d}_{unique}.docx"
    )
    relative = Path("generated") / f"{uuid4().hex}.docx"
    target = data_dir / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(output)
    record = GeneratedDocument(
        candidate_id=candidate.id, job_id=job.id, template_id=item.id,
        filename=filename, stored_path=relative.as_posix(),
        recommendation_reason=request.recommendation_reason.strip() if request.recommendation_reason else None,
    )
    try:
        db.add(record)
        db.commit()
        db.refresh(record)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return record


@document_router.get("", response_model=list[GeneratedDocumentRead], summary="列出已生成推荐资料")
def list_documents(candidate_id: int | None = Query(default=None), db: Session = Depends(get_db)):
    query = select(GeneratedDocument)
    if candidate_id is not None:
        query = query.where(GeneratedDocument.candidate_id == candidate_id)
    return db.scalars(query.order_by(GeneratedDocument.id.desc())).all()


@document_router.get("/{document_id}/download", summary="下载生成的 DOCX")
def download_document(
    document_id: int, db: Session = Depends(get_db), data_dir: Path = Depends(get_document_data_dir),
):
    record = db.get(GeneratedDocument, document_id)
    if record is None:
        raise HTTPException(status_code=404, detail="生成文件不存在")
    try:
        path = stored_file(data_dir, record.stored_path, "generated")
    except DocumentTemplateError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path, filename=record.filename)


@recommendation_router.get("", response_model=list[RecommendationRead], summary="查看人工确认的推荐历史")
def list_recommendations(candidate_id: int | None = Query(default=None), db: Session = Depends(get_db)):
    query = select(Recommendation)
    if candidate_id is not None:
        query = query.where(Recommendation.candidate_id == candidate_id)
    return db.scalars(query.order_by(Recommendation.id.desc())).all()


@recommendation_router.post("", response_model=RecommendationRead, status_code=201, summary="确认推荐资料已由人工发送")
def confirm_recommendation(request: RecommendationCreate, db: Session = Depends(get_db)):
    document = db.get(GeneratedDocument, request.document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="生成文件不存在")
    if db.scalar(select(Recommendation.id).where(Recommendation.document_id == document.id)) is not None:
        raise HTTPException(status_code=409, detail="这份文件已确认发送，请勿重复登记")
    candidate = db.get(Candidate, document.candidate_id)
    if candidate is None or candidate.deleted_at is not None:
        raise HTTPException(status_code=404, detail="候选人不存在")
    channel = request.channel.strip()
    if not channel:
        raise HTTPException(status_code=422, detail="请填写发送方式")
    if request.update_stage and candidate.current_stage not in {
        "pending_contact", "communicating", "pending_recommendation", "recommended",
    }:
        raise HTTPException(status_code=409, detail="候选人已处于后续或结束阶段，请单独调整进度")
    record = Recommendation(
        candidate_id=document.candidate_id, job_id=document.job_id,
        document_id=document.id, channel=channel, note=request.note.strip() if request.note else None,
    )
    db.add(record)
    if request.update_stage and candidate.current_stage != "recommended":
        db.add(StageHistory(
            candidate_id=candidate.id, from_stage=candidate.current_stage,
            to_stage="recommended", note=f"人工确认已发送推荐资料（{channel}）",
        ))
        candidate.current_stage = "recommended"
    db.commit()
    db.refresh(record)
    return record
