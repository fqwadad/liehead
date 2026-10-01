from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.schemas.backup import BackupRead
from app.services.backup import BackupError, create_backup, get_backup_path, list_backups


router = APIRouter(prefix="/api/v1/backups", tags=["数据备份"])


@router.get("", response_model=list[BackupRead], summary="列出本地备份")
def get_backups():
    return list_backups()


@router.post(
    "", response_model=BackupRead, status_code=201, summary="创建本地数据备份",
    description="使用 SQLite 一致性快照，连同已上传简历打包为 ZIP；不覆盖或删除现有数据。",
    responses={500: {"description": "数据库或附件备份失败"}},
)
def make_backup():
    try:
        return create_backup()
    except BackupError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get(
    "/{filename}/download", summary="下载本地备份",
    responses={404: {"description": "备份文件不存在"}},
)
def download_backup(filename: str):
    try:
        path = get_backup_path(filename)
    except BackupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path, media_type="application/zip", filename=path.name)
