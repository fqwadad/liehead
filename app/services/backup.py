"""创建包含 SQLite 一致性快照和候选人附件的本地 ZIP 备份。"""

import json
import re
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from uuid import uuid4

from app.database import DATA_DIR


BACKUP_DIR = DATA_DIR / "backups"
BACKUP_NAME = re.compile(r"^liehead-backup-\d{8}-\d{6}-[0-9a-f]{8}\.zip$")


class BackupError(RuntimeError):
    pass


@dataclass(frozen=True)
class BackupInfo:
    filename: str
    size_bytes: int
    created_at: datetime


def _backup_info(path: Path) -> BackupInfo:
    stat = path.stat()
    return BackupInfo(
        filename=path.name,
        size_bytes=stat.st_size,
        created_at=datetime.fromtimestamp(stat.st_mtime),
    )


def list_backups(backup_dir: Path = BACKUP_DIR) -> list[BackupInfo]:
    if not backup_dir.is_dir():
        return []
    paths = (
        path for path in backup_dir.iterdir()
        if path.is_file() and BACKUP_NAME.fullmatch(path.name) and not path.is_symlink()
    )
    return sorted((_backup_info(path) for path in paths), key=lambda item: item.filename, reverse=True)


def get_backup_path(filename: str, backup_dir: Path = BACKUP_DIR) -> Path:
    if not BACKUP_NAME.fullmatch(filename):
        raise BackupError("备份文件名无效")
    path = backup_dir / filename
    if not path.is_file() or path.is_symlink():
        raise BackupError("备份文件不存在")
    return path


def create_backup(data_dir: Path = DATA_DIR, backup_dir: Path = BACKUP_DIR) -> BackupInfo:
    database = data_dir / "liehead.db"
    if not database.is_file() or database.is_symlink():
        raise BackupError("本地数据库不存在，无法备份")
    backup_dir.mkdir(parents=True, exist_ok=True)
    created_at = datetime.now()
    filename = f"liehead-backup-{created_at:%Y%m%d-%H%M%S}-{uuid4().hex[:8]}.zip"
    target = backup_dir / filename

    try:
        with tempfile.TemporaryDirectory(prefix="liehead-backup-", dir=backup_dir) as temp:
            snapshot = Path(temp) / "liehead.db"
            partial = Path(temp) / "backup.zip"
            database_uri = f"file:{quote(database.as_posix(), safe='/:')}?mode=ro"
            with closing(sqlite3.connect(database_uri, uri=True)) as source:
                with closing(sqlite3.connect(snapshot)) as destination:
                    source.backup(destination)
                    check = destination.execute("PRAGMA integrity_check").fetchone()
                    if check != ("ok",):
                        raise BackupError("数据库快照完整性检查失败")

            with closing(sqlite3.connect(snapshot)) as saved_database:
                stored_paths = [row[0] for row in saved_database.execute(
                    "SELECT stored_path FROM attachments ORDER BY id"
                )]
                tables = {row[0] for row in saved_database.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )}
                if "document_templates" in tables:
                    stored_paths += [row[0] for row in saved_database.execute(
                        "SELECT stored_path FROM document_templates WHERE stored_path IS NOT NULL"
                    )]
                if "generated_documents" in tables:
                    stored_paths += [row[0] for row in saved_database.execute(
                        "SELECT stored_path FROM generated_documents"
                    )]

            attachment_count = 0
            with zipfile.ZipFile(partial, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.write(snapshot, "data/liehead.db")
                for stored_path in dict.fromkeys(stored_paths):
                    relative = Path(stored_path)
                    if (
                        relative.is_absolute() or len(relative.parts) < 2
                        or relative.parts[0] not in {"candidates", "templates", "generated"}
                        or ".." in relative.parts
                    ):
                        raise BackupError("数据库中存在无效的附件路径，备份已停止")
                    path = (data_dir / relative).resolve()
                    if not path.is_relative_to(data_dir.resolve()) or not path.is_file():
                        raise BackupError("有附件文件丢失或超出数据目录，备份已停止")
                    archive.write(path, (Path("data") / relative).as_posix())
                    if relative.parts[0] == "candidates":
                        attachment_count += 1
                archive.writestr("manifest.json", json.dumps({
                    "format_version": 2,
                    "created_at": created_at.isoformat(timespec="seconds"),
                    "attachment_count": attachment_count,
                    "contents": ["data/liehead.db", "data/candidates/", "data/templates/", "data/generated/"],
                }, ensure_ascii=False, indent=2))
            with zipfile.ZipFile(partial) as archive:
                bad_file = archive.testzip()
                if bad_file is not None:
                    raise BackupError(f"备份文件校验失败：{bad_file}")
            partial.replace(target)
    except BackupError:
        raise
    except (OSError, sqlite3.Error, zipfile.BadZipFile) as exc:
        raise BackupError("创建备份失败，请检查磁盘空间和数据文件") from exc
    return _backup_info(target)


def restore_backup(archive_path: Path, data_dir: Path = DATA_DIR) -> Path:
    """离线恢复备份，返回保留原数据的目录；调用前必须停止服务。"""
    if archive_path.is_symlink() or data_dir.is_symlink():
        raise BackupError("不能从符号链接备份恢复到符号链接目录")
    archive_path = archive_path.resolve()
    data_dir = data_dir.resolve()
    if not archive_path.is_file() or archive_path.is_symlink():
        raise BackupError("备份文件不存在或不是普通文件")
    if not data_dir.is_dir() or data_dir.is_symlink():
        raise BackupError("当前数据目录不存在或不是普通目录")

    stage = Path(tempfile.mkdtemp(prefix=".liehead-restore-", dir=data_dir.parent))
    old_data = data_dir.with_name(f"{data_dir.name}-pre-restore-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}")
    try:
        with zipfile.ZipFile(archive_path) as archive:
            names = set()
            for entry in archive.infolist():
                name = entry.filename
                parts = PurePosixPath(name).parts
                if (name in names or "\\" in name or name.startswith("/")
                        or any(part in {"", ".", ".."} for part in name.rstrip("/").split("/"))
                        or not parts or parts[0] not in {"data", "manifest.json"}
                        or (parts[0] == "data" and (len(parts) < 2 or
                            parts[1] not in {"liehead.db", "candidates", "templates", "generated"}))
                        or (parts[:2] == ("data", "liehead.db") and len(parts) != 2)
                        or (parts[0] == "manifest.json" and len(parts) != 1)
                        or ((entry.external_attr >> 16) & 0o170000) == 0o120000):
                    raise BackupError("备份包含不安全或重复的文件路径")
                names.add(name)
            if "manifest.json" not in names or "data/liehead.db" not in names:
                raise BackupError("备份缺少清单或数据库")
            manifest = json.loads(archive.read("manifest.json"))
            if manifest.get("format_version") != 2:
                raise BackupError("不支持的备份格式")
            if archive.testzip() is not None:
                raise BackupError("备份压缩包校验失败")
            for entry in archive.infolist():
                if entry.is_dir():
                    continue
                target = stage.joinpath(*PurePosixPath(entry.filename).parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as source, target.open("wb") as destination:
                    shutil.copyfileobj(source, destination)

        restored = stage / "data"
        with closing(sqlite3.connect(f"file:{quote((restored / 'liehead.db').as_posix(), safe='/:')}?mode=ro", uri=True)) as db:
            if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise BackupError("备份中的数据库完整性检查失败")
            for table in ("attachments", "document_templates", "generated_documents"):
                if table not in {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}:
                    continue
                for (stored_path,) in db.execute(f"SELECT stored_path FROM {table} WHERE stored_path IS NOT NULL"):
                    relative = PurePosixPath(stored_path)
                    if (relative.is_absolute() or ".." in relative.parts or
                            not (restored / Path(*relative.parts)).is_file()):
                        raise BackupError("备份缺少数据库引用的附件")

        for name in ("ai-config.bin",):
            source = data_dir / name
            if source.is_file() and not source.is_symlink():
                shutil.copy2(source, restored / name)
        if (data_dir / "backups").is_dir():
            if (data_dir / "backups").is_symlink() or any(
                item.is_symlink() for item in (data_dir / "backups").rglob("*")
            ):
                raise BackupError("现有备份目录包含符号链接，已停止恢复")
            shutil.copytree(data_dir / "backups", restored / "backups", symlinks=False)

        data_dir.rename(old_data)
        try:
            restored.rename(data_dir)
        except OSError:
            old_data.rename(data_dir)
            raise
        return old_data
    except BackupError:
        raise
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, zipfile.BadZipFile, json.JSONDecodeError) as exc:
        raise BackupError("恢复失败；原数据未被替换或已回退，请检查备份与磁盘空间") from exc
    finally:
        if stage.exists():
            shutil.rmtree(stage)
