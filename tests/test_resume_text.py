import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.database import get_db
from app.routers.attachments import attachment_router
from app.services.resume_text import ResumeTextError, extract_resume_text


class ResumeTextTests(unittest.TestCase):
    def test_txt_utf8_and_gb18030(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "resume.txt"
            for encoding in ("utf-8-sig", "gb18030"):
                path.write_bytes("张三\nPython 开发".encode(encoding))
                result = extract_resume_text(path)
                self.assertEqual(result.text, "张三\nPython 开发")
                self.assertFalse(result.truncated)

    def test_docx_paragraph_and_table(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "resume.docx"
            document = Document()
            document.add_paragraph("工作经历")
            document.add_table(rows=1, cols=1).cell(0, 0).text = "后端工程师"
            document.save(path)
            result = extract_resume_text(path)
            self.assertIn("工作经历", result.text)
            self.assertIn("后端工程师", result.text)

    def test_pdf_without_text_reports_ocr_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scan.pdf"
            writer = PdfWriter()
            writer.add_blank_page(width=595, height=842)
            with path.open("wb") as output:
                writer.write(output)
            with self.assertRaisesRegex(ResumeTextError, "OCR"):
                extract_resume_text(path)

    def test_pdf_text_is_extracted(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "resume.pdf"
            writer = PdfWriter()
            page = writer.add_blank_page(width=595, height=842)
            font = DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            })
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})
            })
            content = DecodedStreamObject()
            content.set_data(b"BT /F1 12 Tf 72 720 Td (PDF Resume) Tj ET")
            page[NameObject("/Contents")] = writer._add_object(content)
            with path.open("wb") as output:
                writer.write(output)
            result = extract_resume_text(path)
            self.assertIn("PDF Resume", result.text)
            self.assertEqual(result.page_count, 1)

    def test_txt_preview_is_limited(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "long.txt"
            path.write_text("A" * 30_001, encoding="utf-8")
            result = extract_resume_text(path)
            self.assertEqual(result.char_count, 30_000)
            self.assertTrue(result.truncated)

    def test_preview_api_response(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "resume.txt"
            path.write_text("后端工程师", encoding="utf-8")
            app = FastAPI()
            app.include_router(attachment_router)
            app.dependency_overrides[get_db] = lambda: object()
            attachment = SimpleNamespace(type="resume", stored_path="resume.txt")
            with (
                patch("app.routers.attachments.existing_attachment", return_value=attachment),
                patch("app.routers.attachments.stored_file_path", return_value=path),
            ):
                response = TestClient(app).get("/api/v1/attachments/7/text")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {
                "attachment_id": 7,
                "text": "后端工程师",
                "char_count": 5,
                "truncated": False,
                "page_count": None,
            })


if __name__ == "__main__":
    unittest.main()
