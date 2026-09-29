from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Job
from app.schemas.job import JobCreate, JobRead


router = APIRouter(
    prefix="/api/v1/jobs",
    tags=["岗位"],
)


@router.post(
    "",
    response_model=JobRead,
    status_code=201,
)
def create_job(
    job_data: JobCreate,
    db: Session = Depends(get_db),
):
    job = Job(
        **job_data.model_dump()
    )

    db.add(job)

    db.commit()

    db.refresh(job)

    return job


@router.get(
    "",
    response_model=list[JobRead],
)
def list_jobs(
    db: Session = Depends(get_db),
):
    statement = select(Job).order_by(
        Job.id.desc()
    )

    jobs = db.scalars(statement).all()

    return jobs