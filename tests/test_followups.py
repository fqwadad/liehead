import unittest
from datetime import datetime, time, timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Candidate
from app.routers.followups import candidate_followup_router, dashboard_router, followup_router


class FollowupTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        app = FastAPI()
        app.include_router(followup_router)
        app.include_router(candidate_followup_router)
        app.include_router(dashboard_router)

        def test_db():
            with self.sessions() as session:
                yield session

        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def test_filters_summary_and_soft_deleted_candidates(self):
        today = datetime.combine(datetime.now().date(), time(12, 0))
        with self.sessions() as session:
            session.add_all([
                Candidate(name="今天", current_stage="pending_recommendation", next_action="电话沟通", next_followup_at=today),
                Candidate(name="逾期", current_stage="interviewing", next_followup_at=today - timedelta(days=1)),
                Candidate(name="未来", current_stage="pending_contact", next_followup_at=today + timedelta(days=1)),
                Candidate(name="已删除", current_stage="interviewing", next_followup_at=today, deleted_at=datetime.now()),
            ])
            session.commit()

        today_items = self.client.get("/api/v1/followups?period=today")
        self.assertEqual(today_items.status_code, 200)
        self.assertEqual([item["candidate_name"] for item in today_items.json()], ["今天"])
        self.assertEqual(today_items.json()[0]["next_action"], "电话沟通")

        overdue = self.client.get("/api/v1/followups?period=overdue").json()
        self.assertEqual([item["candidate_name"] for item in overdue], ["逾期"])
        all_items = self.client.get("/api/v1/followups?period=all").json()
        self.assertEqual(len(all_items), 3)

        summary = self.client.get("/api/v1/dashboard/summary").json()
        self.assertEqual(summary, {
            "today_count": 1,
            "overdue_count": 1,
            "pending_recommendation_count": 1,
            "interviewing_count": 1,
        })
        todos = self.client.get("/api/v1/dashboard/todos").json()
        self.assertEqual([item["candidate_name"] for item in todos], ["逾期", "今天"])
        stages = self.client.get("/api/v1/dashboard/stages")
        self.assertEqual(stages.status_code, 200)
        stage_counts = {item["stage"]: item["count"] for item in stages.json()}
        self.assertEqual(stage_counts["pending_recommendation"], 1)
        self.assertEqual(stage_counts["interviewing"], 1)
        self.assertEqual(stage_counts["pending_contact"], 1)
        self.assertEqual(stage_counts["offer"], 0)
        self.assertEqual(len(stage_counts), 13)

    def test_unknown_period_is_rejected(self):
        response = self.client.get("/api/v1/followups?period=tomorrow")
        self.assertEqual(response.status_code, 422)

    def test_complete_followup_clears_reminder_and_keeps_history(self):
        due_at = datetime.now() + timedelta(days=1)
        with self.sessions() as session:
            candidate = Candidate(
                name="待完成", current_stage="communicating",
                next_action="电话联系", next_followup_at=due_at,
            )
            session.add(candidate)
            session.commit()
            candidate_id = candidate.id

        response = self.client.post(
            f"/api/v1/followups/{candidate_id}/complete",
            json={"note": "  已联系  "},
        )
        self.assertEqual(response.status_code, 200)
        history = response.json()
        self.assertEqual(history["candidate_id"], candidate_id)
        self.assertEqual(history["action"], "电话联系")
        self.assertEqual(history["note"], "已联系")
        self.assertEqual(datetime.fromisoformat(history["due_at"]), due_at)
        self.assertIsNotNone(history["completed_at"])
        with self.sessions() as session:
            saved = session.get(Candidate, candidate_id)
            self.assertIsNone(saved.next_followup_at)
            self.assertIsNone(saved.next_action)

        self.assertEqual(self.client.get("/api/v1/followups?period=all").json(), [])
        records = self.client.get(f"/api/v1/candidates/{candidate_id}/followups")
        self.assertEqual(records.status_code, 200)
        self.assertEqual(records.json(), [history])
        self.assertEqual(self.client.post(f"/api/v1/followups/{candidate_id}/complete").status_code, 409)

    def test_completion_without_action_and_missing_candidate(self):
        with self.sessions() as session:
            candidate = Candidate(
                name="未写动作", current_stage="pending_contact",
                next_followup_at=datetime.now(),
            )
            session.add(candidate)
            session.commit()
            candidate_id = candidate.id

        response = self.client.post(f"/api/v1/followups/{candidate_id}/complete")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["action"], "跟进候选人")
        self.assertIsNone(response.json()["note"])
        self.assertEqual(self.client.get("/api/v1/candidates/99999/followups").status_code, 404)
        self.assertEqual(self.client.post("/api/v1/followups/99999/complete").status_code, 404)


if __name__ == "__main__":
    unittest.main()
