import csv
import io
import unittest
from datetime import datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Candidate, Job
from app.routers.candidates import router


class CandidateExportTests(unittest.TestCase):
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

    @staticmethod
    def csv_rows(response):
        assert response.content.startswith(b"\xef\xbb\xbf")
        return list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))

    def test_export_uses_same_filters_and_excludes_deleted_candidates(self):
        with self.sessions() as session:
            job = Job(title="Python 工程师")
            session.add(job)
            session.flush()
            job_id = job.id
            session.add_all([
                Candidate(name="张三", phone="13800000000", city="上海", job_id=job_id,
                          current_stage="communicating", notes="第一行\n第二行"),
                Candidate(name="李四", city="北京", job_id=job_id,
                          current_stage="communicating"),
                Candidate(name="张已删", city="上海", job_id=job_id,
                          current_stage="communicating", deleted_at=datetime.now()),
            ])
            session.commit()

        query = f"keyword=张&stage=communicating&job_id={job_id}&city=上海"
        response = self.client.get(f"/api/v1/candidates/export.csv?{query}")
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment; filename=", response.headers["content-disposition"])
        self.assertEqual(response.headers["cache-control"], "no-store")
        rows = self.csv_rows(response)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["姓名"], "张三")
        self.assertEqual(rows[0]["目标岗位"], "Python 工程师")
        self.assertEqual(rows[0]["招聘进度"], "沟通中")
        self.assertEqual(rows[0]["备注"], "第一行\n第二行")
        listed = self.client.get(f"/api/v1/candidates?{query}").json()
        self.assertEqual([int(row["编号"]) for row in rows], [item["id"] for item in listed])

    def test_formula_like_values_are_escaped_without_changing_stored_data(self):
        with self.sessions() as session:
            job = Job(title="-风险岗位")
            session.add(job)
            session.flush()
            session.add(Candidate(name="  =HYPERLINK(1)", phone="+8613800000000",
                                  job_id=job.id, next_action="@SUM(1,2)"))
            session.commit()

        response = self.client.get("/api/v1/candidates/export.csv")
        row = self.csv_rows(response)[0]
        self.assertEqual(row["姓名"], "'  =HYPERLINK(1)")
        self.assertEqual(row["电话"], "'+8613800000000")
        self.assertEqual(row["目标岗位"], "'-风险岗位")
        self.assertEqual(row["下一步动作"], "'@SUM(1,2)")
        with self.sessions() as session:
            self.assertEqual(session.query(Candidate).one().name, "  =HYPERLINK(1)")

    def test_empty_export_keeps_header_and_invalid_stage_is_rejected(self):
        response = self.client.get("/api/v1/candidates/export.csv")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.content.decode("utf-8-sig").splitlines()), 1)
        self.assertEqual(
            self.client.get("/api/v1/candidates/export.csv?stage=unknown").status_code,
            422,
        )


if __name__ == "__main__":
    unittest.main()
