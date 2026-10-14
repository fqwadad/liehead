import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import AIDraft, Candidate, Job
from app.routers.documents import (
    document_router, get_document_data_dir, recommendation_router, router as template_router,
)


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.folder.name)
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)
        with self.session_factory() as db:
            db.add(Job(title="算法工程师", location="上海", salary_range="30K-40K"))
            db.add(Candidate(name="张三", current_company="示例公司", job_id=1))
            db.commit()

        app = FastAPI()
        app.include_router(template_router)
        app.include_router(document_router)
        app.include_router(recommendation_router)

        def test_db():
            with self.session_factory() as db:
                yield db

        app.dependency_overrides[get_db] = test_db
        app.dependency_overrides[get_document_data_dir] = lambda: self.data_dir
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()
        self.folder.cleanup()

    def test_builtin_preview_generate_and_download(self):
        templates = self.client.get("/api/v1/document-templates").json()
        self.assertEqual(len(templates), 1)
        template_id = templates[0]["id"]
        body = {"template_id": template_id, "candidate_id": 1, "job_id": 1,
                "recommendation_reason": "岗位经验匹配"}
        preview = self.client.post("/api/v1/generated-documents/preview", json=body)
        self.assertEqual(preview.status_code, 200)
        self.assertIn("学历", preview.json()["missing_fields"])
        self.assertEqual(self.client.post("/api/v1/generated-documents", json=body).status_code, 422)
        body["allow_blank_fields"] = True
        result = self.client.post("/api/v1/generated-documents", json=body)
        self.assertEqual(result.status_code, 201)
        document_id = result.json()["id"]
        downloaded = self.client.get(f"/api/v1/generated-documents/{document_id}/download")
        self.assertEqual(downloaded.status_code, 200)
        docx = Document(BytesIO(downloaded.content))
        text = "\n".join(paragraph.text for paragraph in docx.paragraphs)
        self.assertIn("张三", text)
        self.assertIn("算法工程师", text)
        self.assertIn("岗位经验匹配", text)
        self.assertNotIn("{{", text)
        records = self.client.get("/api/v1/generated-documents?candidate_id=1").json()
        self.assertEqual(len(records), 1)

    def test_custom_template_split_field_and_soft_remove(self):
        document = Document()
        paragraph = document.add_paragraph()
        paragraph.add_run("候选人 {{姓")
        paragraph.add_run("名}} 应聘 {{目标岗位}}")
        table = document.add_table(rows=1, cols=1)
        table.cell(0, 0).text = "推荐：{{推荐理由}}"
        output = BytesIO()
        document.save(output)
        upload = self.client.post(
            "/api/v1/document-templates", data={"name": "客户模板"},
            files={"file": ("custom.docx", output.getvalue(),
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        )
        self.assertEqual(upload.status_code, 201)
        template_id = upload.json()["id"]
        fields = self.client.get(f"/api/v1/document-templates/{template_id}/fields").json()
        self.assertEqual(fields["fields"], ["姓名", "目标岗位", "推荐理由"])
        result = self.client.post("/api/v1/generated-documents", json={
            "template_id": template_id, "candidate_id": 1, "job_id": 1,
            "recommendation_reason": "沟通顺畅",
        })
        self.assertEqual(result.status_code, 201)
        downloaded = self.client.get(
            f"/api/v1/generated-documents/{result.json()['id']}/download"
        )
        filled = Document(BytesIO(downloaded.content))
        self.assertEqual(filled.paragraphs[0].text, "候选人 张三 应聘 算法工程师")
        self.assertEqual(filled.tables[0].cell(0, 0).text, "推荐：沟通顺畅")
        self.assertEqual(self.client.delete(f"/api/v1/document-templates/{template_id}").status_code, 204)
        self.assertEqual(self.client.get(f"/api/v1/document-templates/{template_id}/fields").status_code, 404)
        self.assertEqual(self.client.get(
            f"/api/v1/generated-documents/{result.json()['id']}/download"
        ).status_code, 200)

    def test_rejects_invalid_and_unknown_field_templates(self):
        bad = self.client.post(
            "/api/v1/document-templates", data={"name": "坏模板"},
            files={"file": ("bad.docx", b"not a docx")},
        )
        self.assertEqual(bad.status_code, 422)
        document = Document()
        document.add_paragraph("{{未知字段}}")
        output = BytesIO()
        document.save(output)
        unknown = self.client.post(
            "/api/v1/document-templates", data={"name": "未知"},
            files={"file": ("unknown.docx", output.getvalue())},
        )
        self.assertEqual(unknown.status_code, 422)

    def test_confirm_send_only_after_manual_action_and_optional_stage_change(self):
        template_id = self.client.get("/api/v1/document-templates").json()[0]["id"]
        generated = self.client.post("/api/v1/generated-documents", json={
            "template_id": template_id, "candidate_id": 1, "job_id": 1,
            "recommendation_reason": "经验匹配", "allow_blank_fields": True,
        })
        self.assertEqual(generated.status_code, 201)
        document_id = generated.json()["id"]
        with self.session_factory() as db:
            self.assertEqual(db.get(Candidate, 1).current_stage, "pending_contact")
        self.assertEqual(self.client.get("/api/v1/recommendations").json(), [])
        sent = self.client.post("/api/v1/recommendations", json={
            "document_id": document_id, "channel": "邮件", "update_stage": True,
        })
        self.assertEqual(sent.status_code, 201)
        self.assertEqual(sent.json()["channel"], "邮件")
        with self.session_factory() as db:
            self.assertEqual(db.get(Candidate, 1).current_stage, "recommended")
        self.assertEqual(len(self.client.get("/api/v1/recommendations?candidate_id=1").json()), 1)
        self.assertEqual(self.client.post("/api/v1/recommendations", json={
            "document_id": document_id, "channel": "邮件",
        }).status_code, 409)

    def test_selected_candidate_summary_fills_custom_template(self):
        with self.session_factory() as db:
            db.add(AIDraft(candidate_id=1, job_id=1, task="summary", content="已核对的候选人摘要"))
            db.add(Candidate(name="其他候选人"))
            db.commit()
        template = Document()
        template.add_paragraph("候选人：{{姓名}}")
        template.add_paragraph("摘要：{{AI候选人摘要}}")
        output = BytesIO()
        template.save(output)
        uploaded = self.client.post(
            "/api/v1/document-templates", data={"name": "含摘要的模板"},
            files={"file": ("summary.docx", output.getvalue())},
        )
        self.assertEqual(uploaded.status_code, 201)
        body = {"template_id": uploaded.json()["id"], "candidate_id": 1, "job_id": 1}
        self.assertIn("AI候选人摘要", self.client.post(
            "/api/v1/generated-documents/preview", json=body,
        ).json()["missing_fields"])
        body["ai_summary_draft_id"] = 1
        self.assertEqual(self.client.post(
            "/api/v1/generated-documents/preview", json=body,
        ).json()["missing_fields"], [])
        generated = self.client.post("/api/v1/generated-documents", json=body)
        self.assertEqual(generated.status_code, 201)
        downloaded = self.client.get(
            f"/api/v1/generated-documents/{generated.json()['id']}/download"
        )
        filled = Document(BytesIO(downloaded.content))
        self.assertIn("已核对的候选人摘要", filled.paragraphs[1].text)
        builtin_id = self.client.get("/api/v1/document-templates").json()[0]["id"]
        builtin = self.client.post("/api/v1/generated-documents", json={
            **body, "template_id": builtin_id, "allow_blank_fields": True,
        })
        self.assertEqual(builtin.status_code, 201)
        builtin_file = self.client.get(
            f"/api/v1/generated-documents/{builtin.json()['id']}/download"
        )
        builtin_text = "\n".join(p.text for p in Document(BytesIO(builtin_file.content)).paragraphs)
        self.assertIn("已核对的候选人摘要", builtin_text)
        body["candidate_id"] = 2
        self.assertEqual(self.client.post("/api/v1/generated-documents/preview", json=body).status_code, 422)


if __name__ == "__main__":
    unittest.main()
