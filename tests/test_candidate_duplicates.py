import unittest
from datetime import datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Candidate
from app.routers.candidates import router


class CandidateDuplicateTests(unittest.TestCase):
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

    def test_contacts_match_and_soft_deleted_records_are_ignored(self):
        with self.sessions() as session:
            session.add_all([
                Candidate(name="已有记录", phone="138-0000 0000", wechat=" FooBar ", email=" A@Example.com "),
                Candidate(name="不相关", phone="13900000000"),
                Candidate(name="已删除", phone="13800000000", deleted_at=datetime.now()),
            ])
            session.commit()

        response = self.client.post("/api/v1/candidates/duplicate-check", json={
            "phone": "138 (0000) 0000", "wechat": "foobar", "email": "a@example.com",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        self.assertEqual(response.json()[0]["name"], "已有记录")
        self.assertEqual(response.json()[0]["matched_fields"], ["phone", "wechat", "email"])

    def test_empty_contact_and_creation_not_blocked(self):
        self.assertEqual(self.client.post("/api/v1/candidates/duplicate-check", json={}).json(), [])
        first = self.client.post("/api/v1/candidates", json={"name": "甲", "phone": "13800000000"})
        second = self.client.post("/api/v1/candidates", json={"name": "乙", "phone": "13800000000"})
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertNotEqual(first.json()["id"], second.json()["id"])

    def test_each_contact_field_can_match_independently(self):
        with self.sessions() as session:
            session.add_all([
                Candidate(name="电话", phone="13800000000"),
                Candidate(name="邮箱", email="person@example.com"),
            ])
            session.commit()

        response = self.client.post("/api/v1/candidates/duplicate-check", json={
            "phone": "13800000000", "email": "PERSON@example.com",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {item["name"]: item["matched_fields"] for item in response.json()},
            {"电话": ["phone"], "邮箱": ["email"]},
        )

    def test_invalid_contact_input(self):
        response = self.client.post("/api/v1/candidates/duplicate-check", json={"phone": "1" * 51})
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
