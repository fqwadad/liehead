import unittest
from datetime import datetime, time, timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Candidate
from app.routers.followups import dashboard_router, followup_router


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

    def test_unknown_period_is_rejected(self):
        response = self.client.get("/api/v1/followups?period=tomorrow")
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
