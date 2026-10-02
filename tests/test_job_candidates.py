import unittest
from datetime import datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Candidate, Job
from app.routers.candidates import router as candidate_router
from app.routers.jobs import router as job_router


class JobCandidatesTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        app = FastAPI()
        app.include_router(job_router)
        app.include_router(candidate_router)

        def test_db():
            with self.sessions() as session:
                yield session

        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def test_job_filter_only_returns_active_linked_candidates(self):
        with self.sessions() as session:
            first = Job(title="岗位一")
            second = Job(title="岗位二")
            session.add_all([first, second])
            session.flush()
            first_id = first.id
            session.add_all([
                Candidate(name="关联中", job_id=first.id, current_stage="interviewing", next_action="等反馈"),
                Candidate(name="其他岗位", job_id=second.id),
                Candidate(name="已删除", job_id=first.id, deleted_at=datetime.now()),
            ])
            session.commit()

        response = self.client.get(f"/api/v1/candidates?job_id={first_id}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["name"] for item in response.json()], ["关联中"])
        self.assertEqual(response.json()[0]["current_stage"], "interviewing")
        self.assertEqual(response.json()[0]["next_action"], "等反馈")

        created = self.client.post("/api/v1/candidates", json={"name": "新关联", "job_id": first_id})
        self.assertEqual(created.status_code, 201)
        self.assertEqual(
            [item["name"] for item in self.client.get(f"/api/v1/candidates?job_id={first_id}").json()],
            ["新关联", "关联中"],
        )


if __name__ == "__main__":
    unittest.main()
