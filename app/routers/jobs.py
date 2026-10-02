from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import and_, func, select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Candidate, Job
from app.schemas.job import JobCreate, JobOverviewRead, JobRead, JobStatus, JobUpdate


router = APIRouter(
    prefix="/api/v1/jobs",
    tags=["岗位"],
)


@router.post(
    "",
    response_model=JobRead,
    status_code=201,
    summary="新增岗位",
    description="保存一个新的招聘岗位。岗位名称为必填项。",
    response_description="新建后的岗位数据",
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
    summary="获取岗位列表",
    description="按创建顺序倒序返回全部岗位。",
    response_description="岗位列表",
)
def list_jobs(
    db: Session = Depends(get_db),
):
    statement = select(Job).order_by(
        Job.id.desc()
    )

    jobs = db.scalars(statement).all()

    return jobs


@router.get(
    "/overview", response_model=list[JobOverviewRead], summary="获取岗位列表汇总",
    description="按岗位名称和招聘状态筛选，统计每个岗位关联的未删除候选人人数。",
)
def list_job_overview(
    keyword: str | None = None,
    status: JobStatus | None = None,
    db: Session = Depends(get_db),
):
    statement = (
        select(Job, func.count(Candidate.id).label("candidate_count"))
        .outerjoin(Candidate, and_(
            Candidate.job_id == Job.id,
            Candidate.deleted_at.is_(None),
        ))
        .group_by(Job.id)
        .order_by(Job.id.desc())
    )
    if keyword and keyword.strip():
        statement = statement.where(Job.title.ilike(f"%{keyword.strip()}%"))
    if status:
        statement = statement.where(Job.status == status)
    return [JobOverviewRead(
        id=job.id,
        title=job.title,
        description=job.description,
        location=job.location,
        salary_range=job.salary_range,
        status=job.status,
        candidate_count=count,
    ) for job, count in db.execute(statement)]


@router.get(
    "/{job_id}",
    response_model=JobRead,
    summary="获取岗位详情",
    description="根据岗位 ID 获取单个岗位的完整信息。",
    response_description="岗位详情",
    responses={404: {"description": "岗位不存在"}},
)
def get_job(
    job_id: int,
    db: Session = Depends(get_db),
):
    job = db.get(Job, job_id)

    if job is None:
        raise HTTPException(status_code=404, detail="岗位不存在")

    return job


@router.put(
    "/{job_id}",
    response_model=JobRead,
    summary="更新岗位",
    description="根据岗位 ID 更新已提交的字段；未提交的字段会保持原值。",
    response_description="更新后的岗位数据",
    responses={404: {"description": "岗位不存在"}},
)
def update_job(
    job_id: int,
    job_data: JobUpdate,
    db: Session = Depends(get_db),
):
    job = db.get(Job, job_id)

    if job is None:
        raise HTTPException(status_code=404, detail="岗位不存在")

    for field_name, value in job_data.model_dump(exclude_unset=True).items():
        setattr(job, field_name, value)

    db.commit()
    db.refresh(job)

    return job


@router.delete(
    "/{job_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="删除岗位",
    description="根据岗位 ID 永久删除岗位。",
    responses={
        404: {"description": "岗位不存在"},
        409: {"description": "仍有未删除的候选人关联此岗位"},
    },
)
def delete_job(
    job_id: int,
    db: Session = Depends(get_db),
):
    job = db.get(Job, job_id)

    if job is None:
        raise HTTPException(status_code=404, detail="岗位不存在")

    linked_candidate = db.scalar(
        select(Candidate.id).where(
            Candidate.job_id == job_id,
            Candidate.deleted_at.is_(None),
        ).limit(1)
    )
    if linked_candidate is not None:
        raise HTTPException(
            status_code=409,
            detail="该岗位已关联候选人，请先处理候选人关联",
        )

    # 已软删除的候选人不会阻止岗位删除，先解除它们的旧关联。
    db.execute(
        update(Candidate)
        .where(Candidate.job_id == job_id, Candidate.deleted_at.is_not(None))
        .values(job_id=None)
    )
    db.delete(job)
    db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
