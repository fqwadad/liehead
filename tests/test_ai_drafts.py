import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Candidate, Job
from app.routers.ai import router


class AIDraftTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine)
        with self.factory() as db:
            db.add(Job(title="数据分析师"))
            db.add(Candidate(name="测试候选人", job_id=1))
            db.commit()
        app = FastAPI()
        app.include_router(router)

        def test_db():
            with self.factory() as db:
                yield db

        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def test_create_edit_filter_and_soft_remove_without_model_call(self):
        body = {"candidate_id": 1, "job_id": 1, "task": "recommendation", "content": "  需要人工核对  "}
        result = self.client.post("/api/v1/ai/drafts", json=body)
        self.assertEqual(result.status_code, 201)
        draft_id = result.json()["id"]
        self.assertEqual(result.json()["content"], "需要人工核对")
        self.assertEqual(len(self.client.get("/api/v1/ai/drafts?candidate_id=1").json()), 1)
        self.assertEqual(self.client.get("/api/v1/ai/drafts?candidate_id=999").json(), [])
        body["content"] = "修改后的理由"
        updated = self.client.put(f"/api/v1/ai/drafts/{draft_id}", json=body)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["content"], "修改后的理由")
        self.assertEqual(self.client.delete(f"/api/v1/ai/drafts/{draft_id}").status_code, 204)
        self.assertEqual(self.client.get("/api/v1/ai/drafts").json(), [])
        self.assertEqual(self.client.put(f"/api/v1/ai/drafts/{draft_id}", json=body).status_code, 404)

    def test_invalid_links_and_blank_content_rejected(self):
        body = {"candidate_id": 999, "job_id": 1, "task": "summary", "content": "草稿"}
        self.assertEqual(self.client.post("/api/v1/ai/drafts", json=body).status_code, 404)
        body["candidate_id"] = 1
        body["content"] = "   "
        self.assertEqual(self.client.post("/api/v1/ai/drafts", json=body).status_code, 422)


if __name__ == "__main__":
    unittest.main()
