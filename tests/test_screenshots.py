import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Attachment, Candidate
from app.routers.attachments import attachment_router, candidate_router


def sample_png() -> bytes:
    def chunk(name: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + name + data
            + struct.pack(">I", zlib.crc32(name + data) & 0xffffffff)
        )

    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    pixels = zlib.compress(b"\x00\xff\x00\x00")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")


class ScreenshotTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.folder.name)
        self.data_patch = patch("app.routers.attachments.DATA_DIR", self.data_dir)
        self.data_patch.start()
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        app = FastAPI()
        app.include_router(candidate_router)
        app.include_router(attachment_router)

        def test_db():
            with self.sessions() as session:
                yield session

        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app)
        with self.sessions() as session:
            candidate = Candidate(name="测试候选人")
            session.add(candidate)
            session.commit()
            self.candidate_id = candidate.id

    def tearDown(self):
        self.client.close()
        self.engine.dispose()
        self.data_patch.stop()
        self.folder.cleanup()

    def upload(self, name: str, content: bytes, media_type: str = "image/png"):
        return self.client.post(
            f"/api/v1/candidates/{self.candidate_id}/attachments/screenshots",
            files={"file": (name, content, media_type)},
        )

    def test_upload_list_preview_download_and_delete(self):
        image = sample_png()
        response = self.upload("沟通.png", image)
        self.assertEqual(response.status_code, 201)
        attachment = response.json()
        self.assertEqual(attachment["type"], "screenshot")
        self.assertEqual(attachment["original_name"], "沟通.png")
        attachment_id = attachment["id"]
        with self.sessions() as session:
            path = self.data_dir / session.get(Attachment, attachment_id).stored_path
        self.assertEqual(path.read_bytes(), image)

        listing = self.client.get(f"/api/v1/candidates/{self.candidate_id}/attachments")
        self.assertEqual([item["id"] for item in listing.json()], [attachment_id])
        preview = self.client.get(f"/api/v1/attachments/{attachment_id}/view")
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.content, image)
        self.assertEqual(preview.headers["content-type"], "image/png")
        self.assertEqual(preview.headers["x-content-type-options"], "nosniff")
        self.assertIn("inline", preview.headers["content-disposition"])
        download = self.client.get(f"/api/v1/attachments/{attachment_id}/download")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download.content, image)

        self.assertEqual(self.client.delete(f"/api/v1/attachments/{attachment_id}").status_code, 204)
        self.assertFalse(path.exists())
        self.assertEqual(self.client.get(f"/api/v1/attachments/{attachment_id}/view").status_code, 404)

    def test_rejects_bad_type_content_and_oversize(self):
        self.assertEqual(self.upload("image.svg", b"<svg/>", "image/svg+xml").status_code, 422)
        self.assertEqual(self.upload("image.png", b"not an image").status_code, 422)
        self.assertEqual(self.upload("image.png", b"x" * (10 * 1024 * 1024 + 1)).status_code, 413)
        self.assertEqual(self.upload("image.jpg", sample_png(), "image/jpeg").status_code, 422)
        self.assertEqual(list(self.data_dir.rglob("*.part")), [])
        with self.sessions() as session:
            self.assertEqual(session.scalar(select(func.count(Attachment.id))), 0)

    def test_resume_endpoint_does_not_accept_images(self):
        response = self.client.post(
            f"/api/v1/candidates/{self.candidate_id}/attachments",
            files={"file": ("image.png", sample_png(), "image/png")},
        )
        self.assertEqual(response.status_code, 422)

    def test_unknown_candidate_and_non_screenshot_preview(self):
        response = self.client.post(
            "/api/v1/candidates/999/attachments/screenshots",
            files={"file": ("image.png", sample_png(), "image/png")},
        )
        self.assertEqual(response.status_code, 404)
        resume = self.client.post(
            f"/api/v1/candidates/{self.candidate_id}/attachments",
            files={"file": ("resume.txt", b"resume", "text/plain")},
        )
        self.assertEqual(resume.status_code, 201)
        self.assertEqual(
            self.client.get(f"/api/v1/attachments/{resume.json()['id']}/view").status_code,
            422,
        )


if __name__ == "__main__":
    unittest.main()
