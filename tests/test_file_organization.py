import tempfile
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, PROJECT_DIR, get_db
from app.routers.file_organization import router


class FileOrganizationTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        factory = sessionmaker(bind=self.engine)
        app = FastAPI()
        app.include_router(router)

        def test_db():
            with factory() as session:
                yield session

        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()
        self.folder.cleanup()

    def test_preview_execute_duplicate_and_undo(self):
        (self.root / "张三简历.txt").write_text("工作经历 示例", encoding="utf-8")
        (self.root / "副本.txt").write_text("工作经历 示例", encoding="utf-8")
        result = self.client.post("/api/v1/file-organization/preview", json={"directory": str(self.root)})
        self.assertEqual(result.status_code, 200)
        files = result.json()["files"]
        self.assertEqual(len(files), 2)
        self.assertIn("重复文件待确认", {file["category"] for file in files})
        self.assertTrue((self.root / "张三简历.txt").exists())
        applied = self.client.post("/api/v1/file-organization/execute", json={
            "plan_id": result.json()["plan_id"],
        })
        self.assertEqual(applied.status_code, 201)
        self.assertEqual(applied.json()["moved_count"], 2)
        self.assertEqual(self.client.get("/api/v1/file-organization/history").json()[0]["status"], "applied")
        self.assertFalse((self.root / "张三简历.txt").exists())
        undone = self.client.post(f"/api/v1/file-organization/{applied.json()['batch_id']}/undo")
        self.assertEqual(undone.status_code, 200)
        self.assertTrue((self.root / "张三简历.txt").exists())
        self.assertTrue((self.root / "副本.txt").exists())

    def test_changed_file_blocks_execute_and_undo(self):
        source = self.root / "资料.txt"
        source.write_text("版本一", encoding="utf-8")
        result = self.client.post("/api/v1/file-organization/preview", json={"directory": str(self.root)}).json()
        source.write_text("版本二", encoding="utf-8")
        self.assertEqual(self.client.post("/api/v1/file-organization/execute", json={
            "plan_id": result["plan_id"],
        }).status_code, 409)
        result = self.client.post("/api/v1/file-organization/preview", json={"directory": str(self.root)}).json()
        applied = self.client.post("/api/v1/file-organization/execute", json={
            "plan_id": result["plan_id"],
        }).json()
        target = Path(result["files"][0]["target"])
        target.write_text("整理后改动", encoding="utf-8")
        self.assertEqual(self.client.post(
            f"/api/v1/file-organization/{applied['batch_id']}/undo"
        ).status_code, 409)
        self.assertTrue(target.exists())

    def test_rejects_project_directory(self):
        response = self.client.post("/api/v1/file-organization/preview", json={
            "directory": str(PROJECT_DIR),
        })
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
