from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import FileOrganizationBatch, FileOrganizationMove
from app.services.file_organization import (
    OrganizationError, preview, rename_no_overwrite, sha256, take_plan, validate_plan,
)


router = APIRouter(prefix="/api/v1/file-organization", tags=["文件整理"])


class DirectoryRequest(BaseModel):
    directory: str = Field(min_length=1, max_length=800)


class ExecuteRequest(BaseModel):
    plan_id: str = Field(min_length=32, max_length=32)


@router.post("/preview", summary="扫描顶层文件并预览分类和重复项")
def preview_files(request: DirectoryRequest):
    try:
        return preview(request.directory)
    except (OrganizationError, OSError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/execute", status_code=201, summary="确认后执行文件整理")
def execute_files(request: ExecuteRequest, db: Session = Depends(get_db)):
    try:
        plan = take_plan(request.plan_id)
        validate_plan(plan)
    except (OrganizationError, OSError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not plan["rows"]:
        raise HTTPException(status_code=422, detail="没有可整理的文件")
    moved = []
    batch = FileOrganizationBatch(source_dir=plan["root"])
    try:
        db.add(batch)
        db.flush()
        for row in plan["rows"]:
            source, target = Path(row["source"]), Path(row["target"])
            rename_no_overwrite(source, target)
            moved.append((source, target))
            db.add(FileOrganizationMove(
                batch_id=batch.id, source_path=str(source), target_path=str(target), sha256=row["sha256"],
            ))
        db.commit()
        db.refresh(batch)
    except Exception as exc:
        db.rollback()
        for source, target in reversed(moved):
            if target.exists() and not source.exists():
                target.rename(source)
        raise HTTPException(status_code=409, detail="整理未完成，已尝试恢复原文件；请检查目录") from exc
    return {"batch_id": batch.id, "moved_count": len(moved), "status": batch.status}


@router.get("/history", summary="查看文件整理批次")
def list_batches(db: Session = Depends(get_db)):
    batches = db.scalars(select(FileOrganizationBatch).order_by(FileOrganizationBatch.id.desc())).all()
    return [{
        "id": item.id, "source_dir": item.source_dir, "status": item.status,
        "created_at": item.created_at, "undone_at": item.undone_at,
    } for item in batches]


@router.post("/{batch_id}/undo", summary="核验文件未修改后撤销整个批次")
def undo_batch(batch_id: int, db: Session = Depends(get_db)):
    batch = db.get(FileOrganizationBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="整理记录不存在")
    if batch.status != "applied":
        raise HTTPException(status_code=409, detail="该批次已撤销")
    rows = db.scalars(select(FileOrganizationMove).where(FileOrganizationMove.batch_id == batch_id)).all()
    try:
        for row in rows:
            source, target = Path(row.source_path), Path(row.target_path)
            if source.exists() or not target.is_file() or target.is_symlink() or sha256(target) != row.sha256:
                raise OrganizationError("文件已改变或原位置被占用，无法安全撤销整个批次")
    except (OrganizationError, OSError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    restored = []
    try:
        for row in reversed(rows):
            source, target = Path(row.source_path), Path(row.target_path)
            rename_no_overwrite(target, source)
            restored.append((source, target))
        batch.status = "undone"
        batch.undone_at = datetime.now()
        db.commit()
    except Exception as exc:
        db.rollback()
        for source, target in reversed(restored):
            if source.exists() and not target.exists():
                source.rename(target)
        raise HTTPException(status_code=409, detail="撤销未完成，已尝试恢复整理后的文件；请检查目录") from exc
    return {"batch_id": batch.id, "restored_count": len(restored), "status": batch.status}
