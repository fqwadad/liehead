import hashlib
import struct
import zipfile
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import DATA_DIR, get_db
from app.models import Attachment, Candidate
from app.routers.candidates import existing_candidate
from app.schemas.attachment import AttachmentRead, AttachmentTextRead
from app.services.resume_text import ResumeTextError, extract_resume_text


candidate_router = APIRouter(
    prefix="/api/v1/candidates/{candidate_id}/attachments", tags=["候选人附件"]
)
attachment_router = APIRouter(prefix="/api/v1/attachments", tags=["候选人附件"])

MAX_RESUME_BYTES = 20 * 1024 * 1024
MAX_SCREENSHOT_BYTES = 10 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024
RESUME_SUFFIXES = {".pdf", ".docx", ".txt"}
SCREENSHOT_SUFFIXES = {".png", ".jpg", ".jpeg"}
MEDIA_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


def stored_file_path(stored_path: str) -> Path:
    """仅允许访问本地数据目录内的附件文件。"""
    path = Path(stored_path)
    if path.is_absolute():
        raise HTTPException(status_code=500, detail="附件存储路径无效")
    resolved = (DATA_DIR / path).resolve()
    if not resolved.is_relative_to(DATA_DIR.resolve()):
        raise HTTPException(status_code=500, detail="附件存储路径无效")
    return resolved


def existing_attachment(db: Session, attachment_id: int) -> Attachment:
    attachment = db.get(Attachment, attachment_id)
    if attachment is None:
        raise HTTPException(status_code=404, detail="附件不存在")
    existing_candidate(db, attachment.candidate_id)
    return attachment


def validate_resume_file(path: Path, suffix: str) -> None:
    if suffix == ".pdf":
        with path.open("rb") as source:
            if source.read(5) != b"%PDF-":
                raise HTTPException(status_code=422, detail="文件内容不是有效的 PDF")
    elif suffix == ".docx":
        try:
            with zipfile.ZipFile(path) as document:
                names = set(document.namelist())
                if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                    raise ValueError("缺少 Word 文档结构")
        except (OSError, ValueError, zipfile.BadZipFile):
            raise HTTPException(status_code=422, detail="文件内容不是有效的 DOCX") from None


def validate_screenshot_file(path: Path, suffix: str) -> None:
    with path.open("rb") as source:
        header = source.read(24)
        source.seek(-min(path.stat().st_size, 12), 2)
        tail = source.read()
    if suffix == ".png":
        valid = (
            len(header) == 24
            and header[:8] == b"\x89PNG\r\n\x1a\n"
            and header[8:16] == b"\x00\x00\x00\rIHDR"
            and all(0 < size <= 10000 for size in struct.unpack(">II", header[16:24]))
            and tail == b"\x00\x00\x00\x00IEND\xaeB`\x82"
        )
    else:
        valid = len(header) >= 4 and header[:3] == b"\xff\xd8\xff" and tail[-2:] == b"\xff\xd9"
    if not valid:
        raise HTTPException(status_code=422, detail="文件内容不是有效的 PNG 或 JPG 图片")


@candidate_router.post(
    "", response_model=AttachmentRead, status_code=201,
    summary="上传候选人简历",
    description="支持 PDF、DOCX、TXT，单个文件最大 20 MB。文件保存在本地数据目录。",
    responses={
        404: {"description": "候选人不存在"},
        409: {"description": "文件内容与已有简历相同；可确认后重新上传"},
        413: {"description": "文件超过 20 MB"},
        422: {"description": "文件类型或内容无效"},
    },
)
def upload_resume(
    candidate_id: int,
    file: UploadFile = File(description="简历文件（PDF、DOCX 或 TXT）"),
    allow_duplicate: bool = Form(default=False, description="确认重复内容后仍然上传"),
    db: Session = Depends(get_db),
):
    existing_candidate(db, candidate_id)

    original_name = (file.filename or "").replace("\\", "/").split("/")[-1].strip()
    if (
        not original_name
        or len(original_name) > 255
        or any(ord(char) < 32 for char in original_name)
    ):
        raise HTTPException(status_code=422, detail="文件名无效")
    suffix = Path(original_name).suffix.lower()
    if suffix not in RESUME_SUFFIXES or not Path(original_name).stem:
        raise HTTPException(status_code=422, detail="仅支持 PDF、DOCX、TXT 简历")

    relative_path = Path("candidates") / str(candidate_id) / "resumes" / f"{uuid4().hex}{suffix}"
    target = stored_file_path(relative_path.as_posix())
    part = target.with_name(target.name + ".part")
    target.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0

    try:
        with part.open("xb") as output:
            while chunk := file.file.read(CHUNK_BYTES):
                size += len(chunk)
                if size > MAX_RESUME_BYTES:
                    raise HTTPException(status_code=413, detail="简历文件不能超过 20 MB")
                digest.update(chunk)
                output.write(chunk)
        if size == 0:
            raise HTTPException(status_code=422, detail="不能上传空文件")
        validate_resume_file(part, suffix)
        if not allow_duplicate:
            matches = db.execute(
                select(Attachment, Candidate.name)
                .join(Candidate, Attachment.candidate_id == Candidate.id)
                .where(
                    Attachment.type == "resume",
                    Attachment.file_hash == digest.hexdigest(),
                    Candidate.deleted_at.is_(None),
                )
                .order_by(Attachment.id.desc())
                .limit(10)
            ).all()
            if matches:
                raise HTTPException(status_code=409, detail={
                    "message": "发现内容相同的已有简历，请核对后决定是否仍然上传",
                    "matches": [
                        {
                            "attachment_id": attachment.id,
                            "candidate_id": attachment.candidate_id,
                            "candidate_name": candidate_name,
                            "original_name": attachment.original_name,
                        }
                        for attachment, candidate_name in matches
                    ],
                })
        part.replace(target)

        attachment = Attachment(
            candidate_id=candidate_id,
            type="resume",
            original_name=original_name,
            stored_path=relative_path.as_posix(),
            file_hash=digest.hexdigest(),
        )
        db.add(attachment)
        db.flush()
        db.refresh(attachment)
        db.commit()
        return attachment
    except Exception:
        db.rollback()
        part.unlink(missing_ok=True)
        target.unlink(missing_ok=True)
        raise
    finally:
        file.file.close()


@candidate_router.post(
    "/screenshots", response_model=AttachmentRead, status_code=201,
    summary="上传候选人沟通截图",
    description="仅支持 PNG、JPG，单个文件最大 10 MB；文件保存在本地数据目录。",
    responses={
        404: {"description": "候选人不存在"},
        413: {"description": "截图超过 10 MB"},
        422: {"description": "文件类型或内容无效"},
    },
)
def upload_screenshot(
    candidate_id: int,
    file: UploadFile = File(description="PNG 或 JPG 沟通截图"),
    db: Session = Depends(get_db),
):
    existing_candidate(db, candidate_id)
    original_name = (file.filename or "").replace("\\", "/").split("/")[-1].strip()
    if (
        not original_name
        or len(original_name) > 255
        or any(ord(char) < 32 for char in original_name)
    ):
        raise HTTPException(status_code=422, detail="文件名无效")
    suffix = Path(original_name).suffix.lower()
    if suffix not in SCREENSHOT_SUFFIXES or not Path(original_name).stem:
        raise HTTPException(status_code=422, detail="仅支持 PNG、JPG 截图")

    relative_path = Path("candidates") / str(candidate_id) / "screenshots" / f"{uuid4().hex}{suffix}"
    target = stored_file_path(relative_path.as_posix())
    part = target.with_name(target.name + ".part")
    target.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    try:
        with part.open("xb") as output:
            while chunk := file.file.read(CHUNK_BYTES):
                size += len(chunk)
                if size > MAX_SCREENSHOT_BYTES:
                    raise HTTPException(status_code=413, detail="截图文件不能超过 10 MB")
                digest.update(chunk)
                output.write(chunk)
        if size == 0:
            raise HTTPException(status_code=422, detail="不能上传空文件")
        validate_screenshot_file(part, suffix)
        part.replace(target)
        attachment = Attachment(
            candidate_id=candidate_id,
            type="screenshot",
            original_name=original_name,
            stored_path=relative_path.as_posix(),
            file_hash=digest.hexdigest(),
        )
        db.add(attachment)
        db.flush()
        db.refresh(attachment)
        db.commit()
        return attachment
    except Exception:
        db.rollback()
        part.unlink(missing_ok=True)
        target.unlink(missing_ok=True)
        raise
    finally:
        file.file.close()


@candidate_router.get(
    "", response_model=list[AttachmentRead], summary="获取候选人附件列表",
    responses={404: {"description": "候选人不存在"}},
)
def list_attachments(candidate_id: int, db: Session = Depends(get_db)):
    existing_candidate(db, candidate_id)
    statement = (
        select(Attachment)
        .where(Attachment.candidate_id == candidate_id)
        .order_by(Attachment.id.desc())
    )
    return db.scalars(statement).all()


@attachment_router.get(
    "/{attachment_id}/download", summary="下载候选人附件",
    responses={404: {"description": "附件或本地文件不存在"}},
)
def download_attachment(attachment_id: int, db: Session = Depends(get_db)):
    attachment = existing_attachment(db, attachment_id)
    path = stored_file_path(attachment.stored_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="本地附件文件不存在")
    return FileResponse(
        path,
        media_type=MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream"),
        filename=attachment.original_name,
        content_disposition_type="attachment",
    )


@attachment_router.get(
    "/{attachment_id}/view", summary="在浏览器预览候选人截图",
    responses={404: {"description": "截图或本地文件不存在"}, 422: {"description": "附件不是截图"}},
)
def view_screenshot(attachment_id: int, db: Session = Depends(get_db)):
    attachment = existing_attachment(db, attachment_id)
    if attachment.type != "screenshot":
        raise HTTPException(status_code=422, detail="仅支持预览截图")
    path = stored_file_path(attachment.stored_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="本地截图文件不存在")
    return FileResponse(
        path,
        media_type=MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream"),
        filename=attachment.original_name,
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@attachment_router.get(
    "/{attachment_id}/text", response_model=AttachmentTextRead,
    summary="提取并预览简历文字",
    description="从本地 PDF、DOCX 或 TXT 简历提取文字；最多返回 30000 字，不做 OCR 或 AI 分析。",
    responses={
        404: {"description": "附件或本地文件不存在"},
        422: {"description": "加密、损坏、无可提取文字或不支持的格式"},
    },
)
def preview_attachment_text(attachment_id: int, db: Session = Depends(get_db)):
    attachment = existing_attachment(db, attachment_id)
    if attachment.type != "resume":
        raise HTTPException(status_code=422, detail="仅支持提取简历文字")
    path = stored_file_path(attachment.stored_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="本地附件文件不存在")
    try:
        result = extract_resume_text(path)
    except ResumeTextError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return AttachmentTextRead(attachment_id=attachment_id, **vars(result))


@attachment_router.delete(
    "/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response, summary="删除候选人附件",
    responses={404: {"description": "附件不存在"}},
)
def delete_attachment(attachment_id: int, db: Session = Depends(get_db)):
    attachment = existing_attachment(db, attachment_id)
    path = stored_file_path(attachment.stored_path)
    pending_delete = path.with_name(path.name + f".deleting.{uuid4().hex}")
    moved = False
    if path.is_file():
        path.replace(pending_delete)
        moved = True
    try:
        db.delete(attachment)
        db.commit()
    except Exception:
        db.rollback()
        if moved:
            pending_delete.replace(path)
        raise
    if moved:
        pending_delete.unlink(missing_ok=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
