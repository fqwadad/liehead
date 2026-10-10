"""本地文件整理：预览后执行，保留 SHA-256 供撤销前核验。"""

import hashlib
import os
import re
import threading
import time
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

from app.database import PROJECT_DIR


MAX_FILES = 200
MAX_FILE_BYTES = 100 * 1024 * 1024
PREVIEW_SECONDS = 600
ORGANIZED_DIR = "LieHead-已整理"
_plans: dict[str, dict] = {}
_plan_lock = threading.Lock()


class OrganizationError(ValueError):
    pass


def source_directory(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute() or not path.is_dir() or path.is_symlink():
        raise OrganizationError("请选择已存在的本机绝对目录")
    path = path.resolve()
    project = PROJECT_DIR.resolve()
    if path == Path(path.anchor) or path.is_relative_to(project) or project.is_relative_to(path):
        raise OrganizationError("不能整理磁盘根目录、项目目录或其上级目录")
    if str(path).startswith("\\\\"):
        raise OrganizationError("暂不支持网络共享目录")
    return path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _text_hint(path: Path) -> str:
    if path.stat().st_size > 10 * 1024 * 1024:
        return ""
    try:
        if path.suffix.lower() == ".txt":
            return path.read_text(encoding="utf-8", errors="ignore")[:3000]
        if path.suffix.lower() == ".docx":
            from docx import Document
            with ZipFile(path) as archive:
                if len(archive.infolist()) > 500 or sum(item.file_size for item in archive.infolist()) > 30 * 1024 * 1024:
                    return ""
            return " ".join(p.text for p in Document(path).paragraphs)[:3000]
        if path.suffix.lower() == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            return " ".join(p.extract_text() or "" for p in reader.pages[:2])[:3000]
    except Exception:
        return ""
    return ""


def category(path: Path) -> str:
    name = path.stem.lower()
    content = _text_hint(path).lower()
    if re.search(r"简历|resume|curriculum vitae", name):
        return "候选人简历"
    if re.search(r"推荐|recommendation", name):
        return "推荐文档"
    if re.search(r"聊天|微信|chat|screenshot", name):
        return "聊天截图"
    if re.search(r"甲方|客户|client|company", name):
        return "甲方资料"
    if path.suffix.lower() in {".pdf", ".docx", ".txt"} and re.search(
        r"工作经历|教育经历|求职意向|work experience|education", content,
    ):
        return "候选人简历"
    if path.suffix.lower() in {".pdf", ".docx", ".txt", ".xlsx", ".xls"}:
        return "其他文档"
    return "待整理"


def preview(raw_directory: str) -> dict:
    root = source_directory(raw_directory)
    files = [p for p in root.iterdir() if p.is_file() and not p.is_symlink() and not p.name.startswith(".")]
    if len(files) > MAX_FILES:
        raise OrganizationError(f"单次最多扫描 {MAX_FILES} 个顶层文件，请先分批整理")
    rows = []
    hashes: dict[str, str] = {}
    occupied: set[str] = set()
    for path in sorted(files, key=lambda p: p.name.casefold()):
        stat = path.stat()
        if stat.st_size > MAX_FILE_BYTES:
            continue
        digest = sha256(path)
        group = "重复文件待确认" if digest in hashes else category(path)
        hashes.setdefault(digest, path.name)
        target = root / ORGANIZED_DIR / group / path.name
        stem, suffix = path.stem, path.suffix
        number = 2
        while target.exists() or str(target).casefold() in occupied:
            target = root / ORGANIZED_DIR / group / f"{stem}_{number}{suffix}"
            number += 1
        occupied.add(str(target).casefold())
        rows.append({
            "source": str(path), "target": str(target), "name": path.name,
            "category": group, "size_bytes": stat.st_size, "sha256": digest,
            "mtime_ns": stat.st_mtime_ns,
            "duplicate_of": hashes[digest] if group == "重复文件待确认" else None,
        })
    token = uuid4().hex
    with _plan_lock:
        now = time.monotonic()
        for key in list(_plans):
            if _plans[key]["expires"] <= now:
                del _plans[key]
        _plans[token] = {"root": str(root), "rows": rows, "expires": now + PREVIEW_SECONDS}
    return {"plan_id": token, "directory": str(root), "files": [
        {k: value for k, value in row.items() if k != "mtime_ns"} for row in rows
    ], "skipped_large": len(files) - len(rows)}


def take_plan(token: str) -> dict:
    with _plan_lock:
        plan = _plans.pop(token, None)
    if plan is None or plan["expires"] <= time.monotonic():
        raise OrganizationError("预览已过期，请重新扫描")
    return plan


def validate_plan(plan: dict) -> None:
    root = source_directory(plan["root"])
    for row in plan["rows"]:
        source = Path(row["source"])
        target = Path(row["target"])
        if source.parent != root or source.is_symlink() or not source.is_file():
            raise OrganizationError("源文件已变化，请重新扫描")
        stat = source.stat()
        if stat.st_size != row["size_bytes"] or stat.st_mtime_ns != row["mtime_ns"] or sha256(source) != row["sha256"]:
            raise OrganizationError("源文件已变化，请重新扫描")
        if target.exists() or target.is_symlink() or not target.is_relative_to(root / ORGANIZED_DIR):
            raise OrganizationError("目标位置已被占用，请重新扫描")
        if target.parent.exists() and target.parent.resolve() != target.parent:
            raise OrganizationError("目标目录含有链接，请重新扫描")


def rename_no_overwrite(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        raise OrganizationError("目标文件已存在，已停止操作")
    os.rename(source, target)
