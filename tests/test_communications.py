import unittest
from datetime import datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Candidate
from app.routers.communications import router


class CommunicationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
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
        with self.sessions() as session:
            first = Candidate(name="甲")
            second = Candidate(name="乙")
            deleted = Candidate(name="已删除", deleted_at=datetime.now())
            session.add_all([first, second, deleted])
            session.commit()
            self.first_id, self.second_id, self.deleted_id = first.id, second.id, deleted.id

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def create(self, candidate_id: int, content: str, occurred_at: str):
        return self.client.post(
            f"/api/v1/candidates/{candidate_id}/communications",
            json={
                "communication_type": "wechat",
                "occurred_at": occurred_at,
                "content": content,
            },
        )

    def test_create_list_sort_and_delete(self):
        first = self.create(self.first_id, "  已确认求职意向\n可约面试  ", "2026-10-01T10:00:00")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json()["content"], "已确认求职意向\n可约面试")
        later = self.create(self.first_id, "后来通话", "2026-10-02T09:30:00")
        self.assertEqual(later.status_code, 201)
        self.assertEqual(self.create(self.second_id, "其他候选人", "2026-10-02T08:00:00").status_code, 201)

        listing = self.client.get(f"/api/v1/candidates/{self.first_id}/communications")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual([item["id"] for item in listing.json()], [later.json()["id"], first.json()["id"]])
        self.assertEqual(
            self.client.delete(
                f"/api/v1/candidates/{self.second_id}/communications/{first.json()['id']}"
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.delete(
                f"/api/v1/candidates/{self.first_id}/communications/{first.json()['id']}"
            ).status_code,
            204,
        )
        self.assertEqual(len(self.client.get(f"/api/v1/candidates/{self.first_id}/communications").json()), 1)

    def test_validation_and_deleted_candidate(self):
        self.assertEqual(self.create(self.first_id, "   ", "2026-10-01T10:00:00").status_code, 422)
        self.assertEqual(self.create(self.first_id, "x" * 5001, "2026-10-01T10:00:00").status_code, 422)
        self.assertEqual(self.create(self.first_id, "内容", "2026-10-01T10:00:00Z").status_code, 422)
        invalid_type = self.client.post(
            f"/api/v1/candidates/{self.first_id}/communications",
            json={"communication_type": "email", "occurred_at": "2026-10-01T10:00:00", "content": "内容"},
        )
        self.assertEqual(invalid_type.status_code, 422)
        self.assertEqual(self.create(self.deleted_id, "内容", "2026-10-01T10:00:00").status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/candidates/{self.deleted_id}/communications").status_code, 404)

    def test_update_record_validates_ownership_and_preserves_created_at(self):
        first = self.create(self.first_id, "原内容", "2026-10-01T10:00:00")
        later = self.create(self.first_id, "第二条", "2026-10-02T09:00:00")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(later.status_code, 201)
        record_id = first.json()["id"]
        url = f"/api/v1/candidates/{self.first_id}/communications/{record_id}"
        payload = {
            "communication_type": "phone",
            "occurred_at": "2026-10-03T15:30:00",
            "content": "  更正后的内容  ",
        }

        wrong_owner = self.client.put(
            f"/api/v1/candidates/{self.second_id}/communications/{record_id}", json=payload,
        )
        self.assertEqual(wrong_owner.status_code, 404)
        invalid = self.client.put(url, json={**payload, "content": "   "})
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(self.client.get(f"/api/v1/candidates/{self.first_id}/communications").json()[-1]["content"], "原内容")

        changed = self.client.put(url, json=payload)
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.json()["communication_type"], "phone")
        self.assertEqual(changed.json()["content"], "更正后的内容")
        self.assertEqual(changed.json()["created_at"], first.json()["created_at"])
        records = self.client.get(f"/api/v1/candidates/{self.first_id}/communications").json()
        self.assertEqual([item["id"] for item in records], [record_id, later.json()["id"]])
        self.assertEqual(self.client.put(
            f"/api/v1/candidates/{self.deleted_id}/communications/{record_id}", json=payload,
        ).status_code, 404)
        self.assertEqual(self.client.put(
            f"/api/v1/candidates/{self.first_id}/communications/999", json=payload,
        ).status_code, 404)


if __name__ == "__main__":
    unittest.main()
