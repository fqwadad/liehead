"""候选人 CSV 的只读预检；确认后由路由一次性写入。"""

import csv
import hashlib
import io
from dataclasses import dataclass

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Candidate, Job
from app.schemas.candidate import CandidateCreate
from app.services.tags import normalize_tags


MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_IMPORT_ROWS = 500
CSV_COLUMNS = {
    "姓名": "name", "性别": "gender", "电话": "phone", "微信": "wechat",
    "邮箱": "email", "城市": "city", "当前公司": "current_company",
    "当前职位": "current_position", "工作年限": "work_years",
    "学历": "education", "当前薪资": "current_salary",
    "期望薪资": "expected_salary", "下一步动作": "next_action",
    "下次跟进时间": "next_followup_at", "备注": "notes",
}
STAGE_CODES = {
    "待沟通": "pending_contact", "沟通中": "communicating",
    "待推荐": "pending_recommendation", "已推荐": "recommended",
    "甲方筛选": "client_screening", "待面试": "pending_interview",
    "面试中": "interviewing", "待反馈": "pending_feedback",
    "Offer": "offer", "已入职": "onboarded", "暂缓": "paused",
    "淘汰": "rejected", "候选人放弃": "candidate_withdrawn",
}


@dataclass
class ImportRow:
    number: int
    candidate: CandidateCreate
    stage: str
    job_title: str | None
    tags: list[str]


@dataclass
class ImportPlan:
    file_hash: str
    total_rows: int
    rows: list[ImportRow]
    errors: list[str]
    warnings: list[str]

    def preview(self) -> dict:
        return {
            "file_hash": self.file_hash,
            "total_rows": self.total_rows,
            "valid_rows": len(self.rows),
            "errors": self.errors,
            "warnings": self.warnings,
            "sample": [
                {
                    "row": item.number,
                    "name": item.candidate.name,
                    "phone": item.candidate.phone,
                    "current_position": item.candidate.current_position,
                    "job_title": item.job_title,
                    "stage": item.stage,
                    "tags": item.tags,
                }
                for item in self.rows[:20]
            ],
        }


def _contact_key(field: str, value: str | None) -> str:
    if field == "phone":
        return "".join(char for char in (value or "") if not char.isspace() and char not in "-()（）")
    return (value or "").strip().lower()


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("gb18030")


def _restore_exported_cell(value: str) -> str:
    """还原本系统 CSV 导出时为防公式执行而加的单引号。"""
    if value.startswith("'") and value[1:].lstrip().startswith(("=", "+", "-", "@")):
        return value[1:]
    return value


def prepare_candidate_import(raw: bytes, db: Session) -> ImportPlan:
    file_hash = hashlib.sha256(raw).hexdigest()
    plan = ImportPlan(file_hash=file_hash, total_rows=0, rows=[], errors=[], warnings=[])
    if not raw:
        plan.errors.append("CSV 文件为空")
        return plan
    if len(raw) > MAX_CSV_BYTES:
        plan.errors.append("CSV 文件不能超过 2 MB")
        return plan
    try:
        text = _decode(raw)
    except UnicodeDecodeError:
        plan.errors.append("文件编码不受支持，请保存为 UTF-8 或 GB18030 CSV")
        return plan

    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        headers = [header.strip() for header in (reader.fieldnames or [])]
        if "姓名" not in headers:
            plan.errors.append("缺少必需的“姓名”列")
            return plan
        if len(headers) != len(set(headers)) or any(not header for header in headers):
            plan.errors.append("CSV 表头为空或有重复列名")
            return plan
        ignored = set(headers) - set(CSV_COLUMNS) - {"目标岗位", "招聘进度", "标签", "编号", "创建时间"}
        if ignored:
            plan.warnings.append("以下列会被忽略：" + "、".join(sorted(ignored)))

        jobs_by_title: dict[str, list[Job]] = {}
        for job in db.scalars(select(Job)):
            jobs_by_title.setdefault(job.title, []).append(job)

        seen: dict[tuple[str, str], str] = {}
        for candidate in db.scalars(select(Candidate).where(Candidate.deleted_at.is_(None))):
            for field in ("phone", "wechat", "email"):
                key = _contact_key(field, getattr(candidate, field))
                if key:
                    seen.setdefault((field, key), f"已有候选人 {candidate.name}（ID {candidate.id}）")

        for number, raw_row in enumerate(reader, start=2):
            if None in raw_row:
                plan.errors.append(f"第 {number} 条数据的列数超过表头")
                continue
            row = {key.strip(): (value or "").strip() for key, value in raw_row.items()}
            if not any(row.values()):
                continue
            plan.total_rows += 1
            if plan.total_rows > MAX_IMPORT_ROWS:
                plan.errors.append(f"最多导入 {MAX_IMPORT_ROWS} 条数据")
                break
            payload = {
                field: _restore_exported_cell(row[column])
                for column, field in CSV_COLUMNS.items() if row.get(column)
            }
            job_title = _restore_exported_cell(row.get("目标岗位") or "") or None
            if job_title:
                matches = jobs_by_title.get(job_title, [])
                if len(matches) != 1:
                    plan.errors.append(f"第 {number} 条：目标岗位“{job_title}”不存在或名称不唯一")
                    continue
                payload["job_id"] = matches[0].id
            stage_value = row.get("招聘进度") or "待沟通"
            stage = STAGE_CODES.get(stage_value, stage_value)
            if stage not in STAGE_CODES.values():
                plan.errors.append(f"第 {number} 条：招聘进度“{stage_value}”无效")
                continue
            try:
                tag_text = _restore_exported_cell(row.get("标签") or "")
                tags = normalize_tags(tag_text.split("|")) if tag_text else []
            except ValueError as exc:
                plan.errors.append(f"第 {number} 条：标签无效：{exc}")
                continue
            try:
                candidate_data = CandidateCreate.model_validate(payload)
            except ValidationError as exc:
                detail = "；".join(f"{'.'.join(map(str, issue['loc']))}：{issue['msg']}" for issue in exc.errors())
                plan.errors.append(f"第 {number} 条：{detail}")
                continue
            for field, label in (("phone", "电话"), ("wechat", "微信"), ("email", "邮箱")):
                key = _contact_key(field, getattr(candidate_data, field))
                if key:
                    previous = seen.get((field, key))
                    if previous:
                        plan.warnings.append(f"第 {number} 条：{label}与{previous}相同")
                    else:
                        seen[(field, key)] = f"本文件第 {number} 条"
            plan.rows.append(ImportRow(number, candidate_data, stage, job_title, tags))
    except csv.Error as exc:
        plan.errors.append(f"CSV 格式无效：{exc}")
    if plan.total_rows == 0 and not plan.errors:
        plan.errors.append("CSV 中没有可导入的数据行")
    return plan
