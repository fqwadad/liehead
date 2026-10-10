import csv
import io
import unittest
from datetime import datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Candidate, CandidateTag
from app.routers.candidates import router, tag_router


class CandidateTagTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        app = FastAPI()
        app.include_router(router)
        app.include_router(tag_router)

        def test_db():
            with self.sessions() as session:
                yield session

        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app)
        with self.sessions() as session:
            candidates = [
                Candidate(name="甲", city="上海"),
                Candidate(name="乙", city="北京"),
                Candidate(name="已删除", deleted_at=datetime.now()),
            ]
            session.add_all(candidates)
            session.commit()
            self.first_id, self.second_id, self.deleted_id = [candidate.id for candidate in candidates]

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def save(self, candidate_id: int, tags: list[str]):
        return self.client.put(f"/api/v1/candidates/{candidate_id}/tags", json={"tags": tags})

    def test_save_filter_export_and_replace(self):
        saved = self.save(self.first_id, ["  高优先级 ", "异地可考虑", "高优先级"])
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["tags"], ["高优先级", "异地可考虑"])
        self.assertEqual(self.save(self.second_id, ["高优先级"]).status_code, 200)
        self.assertEqual(self.save(self.deleted_id, ["历史标签"]).status_code, 404)

        self.assertEqual(
            self.client.get(f"/api/v1/candidates/{self.first_id}/tags").json()["tags"],
            ["高优先级", "异地可考虑"],
        )
        self.assertEqual(self.client.get("/api/v1/tags").json(), ["异地可考虑", "高优先级"])
        listing = self.client.get("/api/v1/candidates?tag=异地可考虑")
        self.assertEqual([item["id"] for item in listing.json()], [self.first_id])
        self.assertEqual(listing.json()[0]["tags"], ["高优先级", "异地可考虑"])
        combined = self.client.get("/api/v1/candidates?tag=高优先级&city=上海")
        self.assertEqual([item["id"] for item in combined.json()], [self.first_id])

        exported = self.client.get("/api/v1/candidates/export.csv?tag=异地可考虑")
        rows = list(csv.DictReader(io.StringIO(exported.content.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["标签"], "高优先级|异地可考虑")

        self.assertEqual(self.save(self.first_id, ["已联系"]).json()["tags"], ["已联系"])
        self.assertEqual(self.client.get("/api/v1/candidates?tag=异地可考虑").json(), [])
        self.assertEqual(self.save(self.first_id, []).json()["tags"], [])
        with self.sessions() as session:
            self.assertEqual(session.scalars(
                select(CandidateTag).where(CandidateTag.candidate_id == self.first_id)
            ).all(), [])

    def test_validation_and_csv_roundtrip(self):
        self.assertEqual(self.save(self.first_id, ["  "]).status_code, 422)
        self.assertEqual(self.save(self.first_id, ["x" * 31]).status_code, 422)
        self.assertEqual(self.save(self.first_id, ["a|b"]).status_code, 422)
        self.assertEqual(self.save(self.first_id, [str(number) for number in range(11)]).status_code, 422)
        self.assertEqual(self.save(999, ["人才"]).status_code, 404)

        self.assertEqual(self.save(self.first_id, ["C++", "高优先级"]).status_code, 200)
        raw = self.client.get("/api/v1/candidates/export.csv?city=上海").content
        preview = self.client.post(
            "/api/v1/candidates/import/preview", files={"file": ("people.csv", raw, "text/csv")},
        )
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.json()["errors"], [])
        imported = self.client.post(
            "/api/v1/candidates/import",
            files={"file": ("people.csv", raw, "text/csv")},
            data={"expected_hash": preview.json()["file_hash"]},
        )
        self.assertEqual(imported.status_code, 201)
        new_id = imported.json()["candidate_ids"][0]
        self.assertEqual(
            self.client.get(f"/api/v1/candidates/{new_id}/tags").json()["tags"],
            ["C++", "高优先级"],
        )

        invalid = "姓名,标签\n丙,标签1|\n".encode()
        preview = self.client.post(
            "/api/v1/candidates/import/preview",
            files={"file": ("people.csv", invalid, "text/csv")},
        )
        self.assertTrue(preview.json()["errors"])


if __name__ == "__main__":
    unittest.main()
