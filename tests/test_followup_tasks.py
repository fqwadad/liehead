import unittest
from datetime import datetime, time, timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Candidate, FollowupTask
from app.routers.followups import (
    candidate_task_router, dashboard_router, followup_router, task_router,
)


class FollowupTaskTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        app = FastAPI()
        for router in (candidate_task_router, task_router, followup_router, dashboard_router):
            app.include_router(router)

        def test_db():
            with self.sessions() as session:
                yield session

        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app)
        self.today = datetime.combine(datetime.now().date(), time(12))
        with self.sessions() as session:
            candidate = Candidate(
                name="甲", next_action="原有提醒", next_followup_at=self.today - timedelta(hours=2),
            )
            deleted = Candidate(name="已删除", deleted_at=datetime.now())
            session.add_all([candidate, deleted])
            session.commit()
            self.candidate_id, self.deleted_id = candidate.id, deleted.id

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def create(self, title: str, due_at: datetime, candidate_id: int | None = None):
        return self.client.post(
            f"/api/v1/candidates/{candidate_id or self.candidate_id}/followup-tasks",
            json={"title": title, "description": "  记录要点  ", "due_at": due_at.isoformat()},
        )

    def test_multiple_tasks_merge_with_legacy_reminder_and_complete_independently(self):
        first = self.create("联系候选人", self.today + timedelta(hours=2))
        overdue = self.create("催甲方反馈", self.today - timedelta(days=1))
        self.assertEqual(first.status_code, 201)
        self.assertEqual(overdue.status_code, 201)
        self.assertEqual(first.json()["description"], "记录要点")
        first_id, overdue_id = first.json()["id"], overdue.json()["id"]

        today = self.client.get("/api/v1/followups?period=today").json()
        self.assertEqual([item["next_action"] for item in today], ["原有提醒", "联系候选人"])
        self.assertEqual([item["task_id"] for item in today], [None, first_id])
        self.assertEqual(
            [item["task_id"] for item in self.client.get("/api/v1/followups?period=overdue").json()],
            [overdue_id],
        )
        summary = self.client.get("/api/v1/dashboard/summary").json()
        self.assertEqual(summary["today_count"], 2)
        self.assertEqual(summary["overdue_count"], 1)
        self.assertEqual(
            [item["task_id"] for item in self.client.get("/api/v1/dashboard/todos").json()],
            [overdue_id, None, first_id],
        )

        completed = self.client.post(
            f"/api/v1/followup-tasks/{first_id}/complete", json={"note": "  已联系  "},
        )
        self.assertEqual(completed.status_code, 200)
        self.assertEqual(completed.json()["status"], "completed")
        self.assertEqual(completed.json()["completion_note"], "已联系")
        self.assertIsNotNone(completed.json()["completed_at"])
        self.assertEqual(self.client.post(f"/api/v1/followup-tasks/{first_id}/complete").status_code, 409)
        self.assertEqual(self.client.post(f"/api/v1/followup-tasks/{overdue_id}/cancel").status_code, 200)
        self.assertEqual(self.client.post(f"/api/v1/followup-tasks/{overdue_id}/complete").status_code, 409)
        tasks = self.client.get(f"/api/v1/candidates/{self.candidate_id}/followup-tasks").json()
        self.assertEqual([item["status"] for item in tasks], ["cancelled", "completed"])
        self.assertEqual(self.client.get("/api/v1/dashboard/summary").json()["today_count"], 1)
        self.assertEqual(self.client.get("/api/v1/dashboard/summary").json()["overdue_count"], 0)
        with self.sessions() as session:
            self.assertIsNotNone(session.get(Candidate, self.candidate_id).next_followup_at)

    def test_validation_missing_candidate_and_soft_deleted_tasks(self):
        self.assertEqual(self.create("   ", self.today).status_code, 422)
        self.assertEqual(self.create("x" * 201, self.today).status_code, 422)
        aware = self.client.post(
            f"/api/v1/candidates/{self.candidate_id}/followup-tasks",
            json={"title": "时区错误", "due_at": self.today.isoformat() + "Z"},
        )
        self.assertEqual(aware.status_code, 422)
        self.assertEqual(self.create("事项", self.today, self.deleted_id).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/candidates/{self.deleted_id}/followup-tasks").status_code, 404)
        self.assertEqual(self.client.post("/api/v1/followup-tasks/999/complete").status_code, 404)

        with self.sessions() as session:
            hidden = FollowupTask(
                candidate_id=self.deleted_id, title="隐藏事项", due_at=self.today,
            )
            session.add(hidden)
            session.commit()
            hidden_id = hidden.id
        self.assertEqual(self.client.post(f"/api/v1/followup-tasks/{hidden_id}/complete").status_code, 404)
        self.assertEqual(len(self.client.get("/api/v1/followups?period=today").json()), 1)


if __name__ == "__main__":
    unittest.main()
