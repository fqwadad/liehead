"""基于候选人现有跟进时间的轻量待办视图。"""

from datetime import datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Candidate, Job
from app.schemas.followup import DashboardSummary, FollowupRead


followup_router = APIRouter(prefix="/api/v1/followups", tags=["跟进"])
dashboard_router = APIRouter(prefix="/api/v1/dashboard", tags=["首页"])
FollowupPeriod = Literal["today", "week", "overdue", "all"]


def _day_bounds() -> tuple[datetime, datetime, datetime]:
    start = datetime.combine(datetime.now().date(), time.min)
    return start, start + timedelta(days=1), start + timedelta(days=7 - start.weekday())


def _followup_rows(db: Session, period: FollowupPeriod, limit: int | None = None):
    today, tomorrow, next_week = _day_bounds()
    statement = (
        select(Candidate, Job.title)
        .outerjoin(Job, Candidate.job_id == Job.id)
        .where(Candidate.deleted_at.is_(None), Candidate.next_followup_at.is_not(None))
    )
    if period == "today":
        statement = statement.where(
            Candidate.next_followup_at >= today,
            Candidate.next_followup_at < tomorrow,
        )
    elif period == "week":
        statement = statement.where(
            Candidate.next_followup_at >= today,
            Candidate.next_followup_at < next_week,
        )
    elif period == "overdue":
        statement = statement.where(Candidate.next_followup_at < today)
    statement = statement.order_by(Candidate.next_followup_at.asc(), Candidate.id.asc())
    if limit is not None:
        statement = statement.limit(limit)
    return [FollowupRead(
        candidate_id=candidate.id,
        candidate_name=candidate.name,
        current_position=candidate.current_position,
        current_company=candidate.current_company,
        job_title=job_title,
        current_stage=candidate.current_stage,
        next_action=candidate.next_action,
        due_at=candidate.next_followup_at,
    ) for candidate, job_title in db.execute(statement)]


@followup_router.get("", response_model=list[FollowupRead], summary="获取待跟进候选人")
def list_followups(period: FollowupPeriod = "today", db: Session = Depends(get_db)):
    return _followup_rows(db, period)


@dashboard_router.get("/summary", response_model=DashboardSummary, summary="获取首页统计")
def dashboard_summary(db: Session = Depends(get_db)):
    today, tomorrow, _ = _day_bounds()
    active = Candidate.deleted_at.is_(None)

    def count(*conditions) -> int:
        return db.scalar(select(func.count(Candidate.id)).where(active, *conditions)) or 0

    return DashboardSummary(
        today_count=count(
            Candidate.next_followup_at >= today,
            Candidate.next_followup_at < tomorrow,
        ),
        overdue_count=count(Candidate.next_followup_at < today),
        pending_recommendation_count=count(Candidate.current_stage == "pending_recommendation"),
        interviewing_count=count(Candidate.current_stage == "interviewing"),
    )


@dashboard_router.get("/todos", response_model=list[FollowupRead], summary="获取今日及逾期待办")
def dashboard_todos(db: Session = Depends(get_db)):
    _, tomorrow, _ = _day_bounds()
    statement = (
        select(Candidate, Job.title)
        .outerjoin(Job, Candidate.job_id == Job.id)
        .where(
            Candidate.deleted_at.is_(None),
            Candidate.next_followup_at.is_not(None),
            Candidate.next_followup_at < tomorrow,
        )
        .order_by(Candidate.next_followup_at.asc(), Candidate.id.asc())
        .limit(20)
    )
    return [FollowupRead(
        candidate_id=candidate.id,
        candidate_name=candidate.name,
        current_position=candidate.current_position,
        current_company=candidate.current_company,
        job_title=job_title,
        current_stage=candidate.current_stage,
        next_action=candidate.next_action,
        due_at=candidate.next_followup_at,
    ) for candidate, job_title in db.execute(statement)]
