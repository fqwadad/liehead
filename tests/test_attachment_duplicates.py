import hashlib
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Attachment, Candidate
from app.routers.attachments import candidate_router


class AttachmentDuplicateTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.folder.name)
        self.data_patch = patch("app.routers.attachments.DATA_DIR", self.data_dir)
        self.data_patch.start()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        app = FastAPI()
        app.include_router(candidate_router)

        def test_db():
            with self.sessions() as session:
                yield session

        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()
        self.data_patch.stop()
        self.folder.cleanup()

    def _candidate(self, name: str, deleted_at: datetime | None = None) -> int:
        with self.sessions() as session:
            candidate = Candidate(name=name, deleted_at=deleted_at)
            session.add(candidate)
            session.commit()
            return candidate.id

    def _upload(self, candidate_id: int, content: bytes, allow_duplicate: bool = False):
        return self.client.post(
            f"/api/v1/candidates/{candidate_id}/attachments",
            files={"file": ("resume.txt", content, "text/plain")},
            data={"allow_duplicate": "true"} if allow_duplicate else {},
        )

    def test_duplicate_warning_does_not_save_second_file_until_confirmed(self):
        first_id = self._candidate("甲")
        second_id = self._candidate("乙")
        first = self._upload(first_id, "同一份简历".encode())
        self.assertEqual(first.status_code, 201)

        duplicate = self._upload(second_id, "同一份简历".encode())
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.json()["detail"]["matches"][0]["candidate_name"], "甲")
        with self.sessions() as session:
            self.assertEqual(session.scalar(select(func.count(Attachment.id))), 1)
        self.assertEqual(len(list(self.data_dir.rglob("*.txt"))), 1)
        self.assertEqual(list(self.data_dir.rglob("*.part")), [])

        confirmed = self._upload(second_id, "同一份简历".encode(), allow_duplicate=True)
        self.assertEqual(confirmed.status_code, 201)
        with self.sessions() as session:
            self.assertEqual(session.scalar(select(func.count(Attachment.id))), 2)
        self.assertEqual(len(list(self.data_dir.rglob("*.txt"))), 2)

    def test_different_content_and_soft_deleted_candidate_do_not_warn(self):
        first_id = self._candidate("已删除", deleted_at=datetime.now())
        second_id = self._candidate("仍在使用")
        with self.sessions() as session:
            session.add(Attachment(
                candidate_id=first_id, type="resume", original_name="resume.txt",
                stored_path="old/resume.txt",
                file_hash=hashlib.sha256(b"same").hexdigest(),
            ))
            session.commit()

        self.assertEqual(self._upload(second_id, b"same").status_code, 201)
        self.assertEqual(self._upload(second_id, b"different").status_code, 201)


if __name__ == "__main__":
    unittest.main()
