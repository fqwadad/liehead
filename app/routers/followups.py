"""兼容候选人原有提醒，并支持多条独立跟进事项。"""

from datetime import datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Candidate, FollowupHistory, FollowupTask, Job
from app.routers.candidates import STAGE_LABELS, existing_candidate
from app.schemas.followup import (
    DashboardStageCount, DashboardSummary, FollowupComplete,
    FollowupHistoryRead, FollowupRead, FollowupTaskCreate, FollowupTaskRead,
)


followup_router = APIRouter(prefix="/api/v1/followups", tags=["跟进"])
candidate_followup_router = APIRouter(
    prefix="/api/v1/candidates/{candidate_id}/followups", tags=["跟进"]
)
candidate_task_router = APIRouter(
    prefix="/api/v1/candidates/{candidate_id}/followup-tasks", tags=["跟进事项"]
)
task_router = APIRouter(prefix="/api/v1/followup-tasks", tags=["跟进事项"])
dashboard_router = APIRouter(prefix="/api/v1/dashboard", tags=["首页"])
FollowupPeriod = Literal["today", "week", "overdue", "all"]


def _day_bounds() -> tuple[datetime, datetime, datetime]:
    start = datetime.combine(datetime.now().date(), time.min)
    return start, start + timedelta(days=1), start + timedelta(days=7 - start.weekday())


def _followup_rows(db: Session, period: FollowupPeriod | Literal["due"], limit: int | None = None):
    today, tomorrow, next_week = _day_bounds()
    legacy = (
        select(Candidate, Job.title)
        .outerjoin(Job, Candidate.job_id == Job.id)
        .where(Candidate.deleted_at.is_(None), Candidate.next_followup_at.is_not(None))
    )
    tasks = (
        select(FollowupTask, Candidate, Job.title)
        .join(Candidate, FollowupTask.candidate_id == Candidate.id)
        .outerjoin(Job, Candidate.job_id == Job.id)
        .where(Candidate.deleted_at.is_(None), FollowupTask.status == "pending")
    )
    if period == "today":
        legacy = legacy.where(
            Candidate.next_followup_at >= today,
            Candidate.next_followup_at < tomorrow,
        )
        tasks = tasks.where(FollowupTask.due_at >= today, FollowupTask.due_at < tomorrow)
    elif period == "week":
        legacy = legacy.where(
            Candidate.next_followup_at >= today,
            Candidate.next_followup_at < next_week,
        )
        tasks = tasks.where(FollowupTask.due_at >= today, FollowupTask.due_at < next_week)
    elif period == "overdue":
        legacy = legacy.where(Candidate.next_followup_at < today)
        tasks = tasks.where(FollowupTask.due_at < today)
    elif period == "due":
        legacy = legacy.where(Candidate.next_followup_at < tomorrow)
        tasks = tasks.where(FollowupTask.due_at < tomorrow)
    items = [FollowupRead(
        candidate_id=candidate.id,
        candidate_name=candidate.name,
        current_position=candidate.current_position,
        current_company=candidate.current_company,
        job_title=job_title,
        current_stage=candidate.current_stage,
        next_action=candidate.next_action,
        due_at=candidate.next_followup_at,
    ) for candidate, job_title in db.execute(legacy)]
    items.extend(FollowupRead(
        task_id=task.id,
        candidate_id=candidate.id,
        candidate_name=candidate.name,
        current_position=candidate.current_position,
        current_company=candidate.current_company,
        job_title=job_title,
        current_stage=candidate.current_stage,
        next_action=task.title,
        due_at=task.due_at,
        description=task.description,
    ) for task, candidate, job_title in db.execute(tasks))
    items.sort(key=lambda item: (item.due_at, item.candidate_id, item.task_id or 0))
    return items[:limit] if limit is not None else items


@followup_router.get("", response_model=list[FollowupRead], summary="获取待跟进候选人")
def list_followups(period: FollowupPeriod = "today", db: Session = Depends(get_db)):
    return _followup_rows(db, period)


@followup_router.post(
    "/{candidate_id}/complete", response_model=FollowupHistoryRead,
    summary="完成候选人当前跟进",
    description="记录原定跟进时间与下一步动作，随后清除候选人当前跟进提醒。",
    responses={404: {"description": "候选人不存在"}, 409: {"description": "当前没有待跟进提醒"}},
)
def complete_followup(
    candidate_id: int,
    data: FollowupComplete | None = None,
    db: Session = Depends(get_db),
):
    candidate = existing_candidate(db, candidate_id)
    if candidate.next_followup_at is None:
        raise HTTPException(status_code=409, detail="当前没有待跟进提醒")
    history = FollowupHistory(
        candidate_id=candidate.id,
        action=candidate.next_action or "跟进候选人",
        due_at=candidate.next_followup_at,
        note=(data.note.strip() or None) if data and data.note else None,
    )
    candidate.next_followup_at = None
    candidate.next_action = None
    db.add(history)
    db.commit()
    db.refresh(history)
    return history


@candidate_followup_router.get(
    "", response_model=list[FollowupHistoryRead], summary="获取候选人已完成跟进记录",
    responses={404: {"description": "候选人不存在"}},
)
def list_completed_followups(candidate_id: int, db: Session = Depends(get_db)):
    existing_candidate(db, candidate_id)
    return db.scalars(
        select(FollowupHistory)
        .where(FollowupHistory.candidate_id == candidate_id)
        .order_by(FollowupHistory.id.desc())
    ).all()


@candidate_task_router.get(
    "", response_model=list[FollowupTaskRead], summary="获取候选人独立跟进事项",
)
def list_candidate_tasks(candidate_id: int, db: Session = Depends(get_db)):
    existing_candidate(db, candidate_id)
    return db.scalars(
        select(FollowupTask)
        .where(FollowupTask.candidate_id == candidate_id)
        .order_by(FollowupTask.id.desc())
    ).all()


@candidate_task_router.post(
    "", response_model=FollowupTaskRead, status_code=201, summary="新增独立跟进事项",
)
def create_candidate_task(
    candidate_id: int, data: FollowupTaskCreate, db: Session = Depends(get_db),
):
    existing_candidate(db, candidate_id)
    task = FollowupTask(candidate_id=candidate_id, **data.model_dump())
    db.add(task)
    db.flush()
    db.refresh(task)
    db.commit()
    return task


def existing_task(db: Session, task_id: int) -> FollowupTask:
    task = db.get(FollowupTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="跟进事项不存在")
    existing_candidate(db, task.candidate_id)
    return task


@task_router.post(
    "/{task_id}/complete", response_model=FollowupTaskRead, summary="完成独立跟进事项",
)
def complete_task(
    task_id: int, data: FollowupComplete | None = None, db: Session = Depends(get_db),
):
    task = existing_task(db, task_id)
    if task.status != "pending":
        raise HTTPException(status_code=409, detail="该跟进事项已处理")
    task.status = "completed"
    task.completed_at = datetime.now()
    task.completion_note = (data.note.strip() or None) if data and data.note else None
    db.commit()
    db.refresh(task)
    return task


@task_router.post(
    "/{task_id}/cancel", response_model=FollowupTaskRead, summary="取消独立跟进事项",
)
def cancel_task(task_id: int, db: Session = Depends(get_db)):
    task = existing_task(db, task_id)
    if task.status != "pending":
        raise HTTPException(status_code=409, detail="该跟进事项已处理")
    task.status = "cancelled"
    db.commit()
    db.refresh(task)
    return task


@dashboard_router.get("/summary", response_model=DashboardSummary, summary="获取首页统计")
def dashboard_summary(db: Session = Depends(get_db)):
    today, tomorrow, _ = _day_bounds()
    active = Candidate.deleted_at.is_(None)

    def count(*conditions) -> int:
        return db.scalar(select(func.count(Candidate.id)).where(active, *conditions)) or 0

    def task_count(*conditions) -> int:
        return db.scalar(
            select(func.count(FollowupTask.id))
            .join(Candidate, FollowupTask.candidate_id == Candidate.id)
            .where(active, FollowupTask.status == "pending", *conditions)
        ) or 0

    return DashboardSummary(
        today_count=count(
            Candidate.next_followup_at >= today,
            Candidate.next_followup_at < tomorrow,
        ) + task_count(FollowupTask.due_at >= today, FollowupTask.due_at < tomorrow),
        overdue_count=count(Candidate.next_followup_at < today) + task_count(FollowupTask.due_at < today),
        pending_recommendation_count=count(Candidate.current_stage == "pending_recommendation"),
        interviewing_count=count(Candidate.current_stage == "interviewing"),
    )


@dashboard_router.get(
    "/stages", response_model=list[DashboardStageCount], summary="获取各招聘阶段人数",
    description="只统计未删除的候选人，包含人数为零的阶段。",
)
def dashboard_stages(db: Session = Depends(get_db)):
    counts = dict(db.execute(
        select(Candidate.current_stage, func.count(Candidate.id))
        .where(Candidate.deleted_at.is_(None))
        .group_by(Candidate.current_stage)
    ).all())
    return [DashboardStageCount(stage=stage, label=label, count=counts.get(stage, 0))
            for stage, label in STAGE_LABELS.items()]


@dashboard_router.get("/todos", response_model=list[FollowupRead], summary="获取今日及逾期待办")
def dashboard_todos(db: Session = Depends(get_db)):
    return _followup_rows(db, "due", limit=20)
