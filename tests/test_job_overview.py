import unittest
from datetime import datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Candidate, Job
from app.routers.jobs import router


class JobOverviewTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        app = FastAPI()
        app.include_router(router)

        def test_db():
            with self.sessions() as session:
                yield session

        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def test_overview_filters_and_counts_only_active_candidates(self):
        with self.sessions() as session:
            active = Job(title="Python 工程师", status="active")
            paused = Job(title="Java 工程师", status="paused")
            closed = Job(title="产品经理", status="closed")
            session.add_all([active, paused, closed])
            session.flush()
            active_id = active.id
            paused_id = paused.id
            session.add_all([
                Candidate(name="甲", job_id=active.id),
                Candidate(name="乙", job_id=active.id),
                Candidate(name="丙", job_id=active.id, deleted_at=datetime.now()),
                Candidate(name="丁", job_id=paused.id),
            ])
            session.commit()

        response = self.client.get("/api/v1/jobs/overview")
        self.assertEqual(response.status_code, 200)
        counts = {item["id"]: item["candidate_count"] for item in response.json()}
        self.assertEqual(counts[active_id], 2)
        self.assertEqual(counts[paused_id], 1)
        self.assertIn(0, counts.values())

        filtered = self.client.get("/api/v1/jobs/overview?keyword=python&status=active")
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual([item["title"] for item in filtered.json()], ["Python 工程师"])
        self.assertEqual(self.client.get("/api/v1/jobs/overview?status=unknown").status_code, 422)
        self.assertEqual(self.client.get("/api/v1/jobs/overview?keyword=不存在").json(), [])

    def test_original_job_list_response_is_unchanged(self):
        with self.sessions() as session:
            session.add(Job(title="保留原接口"))
            session.commit()
        response = self.client.get("/api/v1/jobs")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["title"], "保留原接口")
        self.assertNotIn("candidate_count", response.json()[0])


if __name__ == "__main__":
    unittest.main()
