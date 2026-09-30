"""从本地简历提取可复制的文字，不进行 OCR 或模型调用。"""

from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.table import Table
from pypdf import PdfReader


MAX_TEXT_CHARS = 30_000
MAX_PDF_PAGES = 100


class ResumeTextError(ValueError):
    """可向用户展示的简历文字提取错误。"""


@dataclass(frozen=True)
class ResumeText:
    text: str
    char_count: int
    truncated: bool
    page_count: int | None = None


def _limit_text(parts, page_count: int | None = None) -> ResumeText:
    chunks: list[str] = []
    length = 0
    truncated = False
    for part in parts:
        part = part.strip()
        if not part:
            continue
        prefix = "\n" if chunks else ""
        remaining = MAX_TEXT_CHARS - length
        if len(prefix) + len(part) > remaining:
            chunks.append((prefix + part)[:remaining])
            truncated = True
            break
        chunks.append(prefix + part)
        length += len(prefix) + len(part)
    text = "".join(chunks).strip()
    if not text:
        raise ResumeTextError("未提取到文字；扫描版或图片版简历暂不支持 OCR")
    return ResumeText(text=text, char_count=len(text), truncated=truncated, page_count=page_count)


def _docx_parts(document):
    for block in document.iter_inner_content():
        if isinstance(block, Table):
            for row in block.rows:
                for cell in row.cells:
                    yield cell.text
        else:
            yield block.text


def extract_resume_text(path: Path) -> ResumeText:
    suffix = path.suffix.lower()
    if suffix == ".txt":
        raw = path.read_bytes()
        for encoding in ("utf-8-sig", "gb18030"):
            try:
                decoded = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ResumeTextError("TXT 文件编码无法识别，请保存为 UTF-8 后重试")
        if "\x00" in decoded:
            raise ResumeTextError("TXT 文件似乎包含二进制内容")
        return _limit_text(decoded.splitlines())

    if suffix == ".pdf":
        try:
            reader = PdfReader(path)
            if reader.is_encrypted:
                raise ResumeTextError("加密 PDF 暂不支持文字提取")
            page_count = len(reader.pages)
            if page_count > MAX_PDF_PAGES:
                raise ResumeTextError(f"PDF 超过 {MAX_PDF_PAGES} 页，暂不支持提取")
            return _limit_text((page.extract_text() or "" for page in reader.pages), page_count)
        except ResumeTextError:
            raise
        except Exception as exc:
            raise ResumeTextError("PDF 解析失败，请检查文件是否损坏") from exc

    if suffix == ".docx":
        try:
            return _limit_text(_docx_parts(Document(path)))
        except ResumeTextError:
            raise
        except Exception as exc:
            raise ResumeTextError("DOCX 解析失败，请检查文件是否损坏") from exc

    raise ResumeTextError("仅支持提取 PDF、DOCX、TXT 简历")
