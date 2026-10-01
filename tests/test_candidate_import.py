import hashlib
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Candidate, Job
from app.routers.candidates import router


class CandidateImportTests(unittest.TestCase):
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

    def _preview(self, raw: bytes):
        return self.client.post(
            "/api/v1/candidates/import/preview",
            files={"file": ("people.csv", raw, "text/csv")},
        )

    def _import(self, raw: bytes, expected_hash: str):
        return self.client.post(
            "/api/v1/candidates/import",
            files={"file": ("people.csv", raw, "text/csv")},
            data={"expected_hash": expected_hash},
        )

    def test_preview_does_not_write_and_confirm_imports_all_rows(self):
        with self.sessions() as session:
            session.add(Job(title="Python 工程师"))
            session.commit()
        raw = ("姓名,电话,目标岗位,招聘进度,城市,备注\n"
               "张三,13800000000,Python 工程师,沟通中,上海,待约面试\n"
               "李四,13900000000,,待沟通,北京,\n").encode("utf-8-sig")
        preview = self._preview(raw)
        self.assertEqual(preview.status_code, 200)
        data = preview.json()
        self.assertEqual(data["total_rows"], 2)
        self.assertEqual(data["valid_rows"], 2)
        self.assertEqual(data["errors"], [])
        with self.sessions() as session:
            self.assertEqual(session.scalar(select(func.count(Candidate.id))), 0)

        result = self._import(raw, data["file_hash"])
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.json()["created_count"], 2)
        with self.sessions() as session:
            saved = session.scalars(select(Candidate).order_by(Candidate.id)).all()
            self.assertEqual([item.name for item in saved], ["张三", "李四"])
            self.assertEqual(saved[0].current_stage, "communicating")
            self.assertIsNotNone(saved[0].job_id)
            self.assertEqual(saved[1].current_stage, "pending_contact")

    def test_errors_block_entire_batch_and_changed_file_requires_repreview(self):
        raw = "姓名,工作年限\n张三,2\n李四,-1\n".encode("utf-8")
        preview = self._preview(raw).json()
        self.assertEqual(preview["total_rows"], 2)
        self.assertEqual(preview["valid_rows"], 1)
        self.assertTrue(preview["errors"])
        self.assertEqual(self._import(raw, preview["file_hash"]).status_code, 422)
        self.assertEqual(self._import(raw + b"\n", preview["file_hash"]).status_code, 409)
        with self.sessions() as session:
            self.assertEqual(session.scalar(select(func.count(Candidate.id))), 0)

    def test_duplicate_contacts_warn_but_do_not_overwrite(self):
        with self.sessions() as session:
            session.add(Candidate(name="已有", phone="13800000000"))
            session.commit()
        raw = "姓名,电话\n新甲,13800000000\n新乙,13800000000\n".encode("utf-8")
        preview = self._preview(raw).json()
        self.assertEqual(preview["errors"], [])
        self.assertEqual(len(preview["warnings"]), 2)
        self.assertIn("已有候选人", preview["warnings"][0])
        result = self._import(raw, hashlib.sha256(raw).hexdigest())
        self.assertEqual(result.status_code, 201)
        with self.sessions() as session:
            self.assertEqual(session.scalar(select(func.count(Candidate.id))), 3)
            self.assertEqual(session.scalars(select(Candidate).order_by(Candidate.id)).first().name, "已有")

    def test_exported_csv_can_be_previewed_again(self):
        with self.sessions() as session:
            session.add(Candidate(name="=王五", city="杭州", current_stage="interviewing"))
            session.commit()
        exported = self.client.get("/api/v1/candidates/export.csv").content
        preview = self._preview(exported)
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.json()["errors"], [])
        self.assertEqual(preview.json()["sample"][0]["name"], "=王五")
        self.assertEqual(preview.json()["sample"][0]["stage"], "interviewing")

    def test_gb18030_and_blank_rows(self):
        raw = "姓名,城市\n\n赵六,苏州\n".encode("gb18030")
        preview = self._preview(raw)
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.json()["total_rows"], 1)
        self.assertEqual(preview.json()["sample"][0]["name"], "赵六")

    def test_missing_name_column_and_unsupported_file_type(self):
        preview = self._preview("电话\n13800000000\n".encode("utf-8"))
        self.assertIn("姓名", preview.json()["errors"][0])
        response = self.client.post(
            "/api/v1/candidates/import/preview",
            files={"file": ("people.txt", b"name", "text/plain")},
        )
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
