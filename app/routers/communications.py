from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Communication
from app.routers.candidates import existing_candidate
from app.schemas.communication import CommunicationCreate, CommunicationRead


router = APIRouter(
    prefix="/api/v1/candidates/{candidate_id}/communications", tags=["沟通记录"]
)


@router.get("", response_model=list[CommunicationRead], summary="获取候选人沟通记录")
def list_communications(candidate_id: int, db: Session = Depends(get_db)):
    existing_candidate(db, candidate_id)
    return db.scalars(
        select(Communication)
        .where(Communication.candidate_id == candidate_id)
        .order_by(Communication.occurred_at.desc(), Communication.id.desc())
    ).all()


@router.post("", response_model=CommunicationRead, status_code=201, summary="新增候选人沟通记录")
def create_communication(
    candidate_id: int, data: CommunicationCreate, db: Session = Depends(get_db),
):
    existing_candidate(db, candidate_id)
    communication = Communication(candidate_id=candidate_id, **data.model_dump())
    db.add(communication)
    db.flush()
    db.refresh(communication)
    db.commit()
    return communication


@router.delete(
    "/{communication_id}", status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response, summary="删除候选人沟通记录",
)
def delete_communication(
    candidate_id: int, communication_id: int, db: Session = Depends(get_db),
):
    existing_candidate(db, candidate_id)
    communication = db.get(Communication, communication_id)
    if communication is None or communication.candidate_id != candidate_id:
        raise HTTPException(status_code=404, detail="沟通记录不存在")
    db.delete(communication)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
