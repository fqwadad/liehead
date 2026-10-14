"""DOCX 模板检查、字段预览与生成；不调用 AI，也不自动发送资料。"""

import re
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from docx import Document
from docx.document import Document as DocxDocument
from docx.shared import Inches, Pt, RGBColor


MAX_TEMPLATE_BYTES = 5 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 30 * 1024 * 1024
FIELD_PATTERN = re.compile(r"\{\{\s*([^{}\s]{1,30})\s*\}\}")
SUPPORTED_FIELDS = (
    "姓名", "性别", "电话", "微信", "邮箱", "城市", "当前公司", "当前职位",
    "工作年限", "学历", "当前薪资", "期望薪资", "目标岗位", "岗位地点",
    "岗位薪资", "推荐理由", "AI候选人摘要",
)


class DocumentTemplateError(ValueError):
    pass


def _paragraphs(container):
    yield from container.paragraphs
    for table in container.tables:
        for row in table.rows:
            for cell in row.cells:
                yield from _paragraphs(cell)


def all_paragraphs(document: DocxDocument):
    yield from _paragraphs(document)
    for section in document.sections:
        yield from _paragraphs(section.header)
        yield from _paragraphs(section.footer)


def builtin_document() -> DocxDocument:
    document = Document()
    section = document.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    normal = document.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(8)
    title = document.styles["Title"]
    title.font.name = "Microsoft YaHei"
    title.font.color.rgb = RGBColor(0, 0, 0)
    title.font.size = Pt(19)
    for heading_name in ("Heading 1", "Heading 2"):
        heading = document.styles[heading_name]
        heading.font.name = "Microsoft YaHei"
        heading.font.color.rgb = RGBColor(0, 0, 0)
    document.add_paragraph("候选人推荐资料", style="Title")
    document.add_paragraph("{{姓名}} 申请 {{目标岗位}}。以下信息供招聘方评估，发送前请核对内容。")
    document.add_heading("候选人概况", level=1)
    for label in ("当前公司", "当前职位", "工作年限", "学历", "城市", "当前薪资", "期望薪资"):
        document.add_paragraph(f"{label}：{{{{{label}}}}}")
    document.add_heading("候选人摘要", level=1)
    document.add_paragraph("{{AI候选人摘要}}")
    document.add_heading("目标岗位", level=1)
    document.add_paragraph("{{目标岗位}} · {{岗位地点}} · {{岗位薪资}}")
    document.add_heading("推荐说明", level=1)
    document.add_paragraph("{{推荐理由}}")
    return document


def load_template(content: bytes | None) -> DocxDocument:
    if content is None:
        return builtin_document()
    if len(content) > MAX_TEMPLATE_BYTES:
        raise DocumentTemplateError("模板不能超过 5 MB")
    try:
        with ZipFile(BytesIO(content)) as archive:
            if len(archive.infolist()) > 500 or sum(item.file_size for item in archive.infolist()) > MAX_UNCOMPRESSED_BYTES:
                raise DocumentTemplateError("模板内容过大")
            if "word/document.xml" not in archive.namelist():
                raise DocumentTemplateError("文件不是有效的 DOCX 模板")
        document = Document(BytesIO(content))
    except (BadZipFile, KeyError, ValueError, OSError) as exc:
        raise DocumentTemplateError("文件不是有效的 DOCX 模板") from exc
    unsupported = set(template_fields(document)) - set(SUPPORTED_FIELDS)
    if unsupported:
        raise DocumentTemplateError("不支持的模板字段：" + "、".join(sorted(unsupported)))
    return document


def template_fields(document: DocxDocument) -> list[str]:
    found: dict[str, None] = {}
    for paragraph in all_paragraphs(document):
        text = "".join(run.text for run in paragraph.runs)
        for match in FIELD_PATTERN.finditer(text):
            found[match.group(1)] = None
    return list(found)


def field_values(candidate, job, recommendation_reason: str | None, ai_summary: str | None = None) -> dict[str, str]:
    def value(item):
        return "" if item is None else str(item).strip()

    years = candidate.work_years
    return {
        "姓名": value(candidate.name), "性别": value(candidate.gender),
        "电话": value(candidate.phone), "微信": value(candidate.wechat),
        "邮箱": value(candidate.email), "城市": value(candidate.city),
        "当前公司": value(candidate.current_company), "当前职位": value(candidate.current_position),
        "工作年限": f"{years:g} 年" if years is not None else "",
        "学历": value(candidate.education), "当前薪资": value(candidate.current_salary),
        "期望薪资": value(candidate.expected_salary), "目标岗位": value(job.title),
        "岗位地点": value(job.location), "岗位薪资": value(job.salary_range),
        "推荐理由": value(recommendation_reason), "AI候选人摘要": value(ai_summary),
    }


def missing_fields(document: DocxDocument, values: dict[str, str]) -> list[str]:
    return [field for field in template_fields(document) if not values.get(field)]


def _replace_paragraph(paragraph, values: dict[str, str]) -> None:
    runs = paragraph.runs
    if not runs:
        return
    text = "".join(run.text for run in runs)
    matches = list(FIELD_PATTERN.finditer(text))
    if not matches:
        return
    for match in reversed(matches):
        starts = []
        offset = 0
        for run in runs:
            starts.append(offset)
            offset += len(run.text)
        first = next(index for index, start in enumerate(starts)
                     if start <= match.start() < start + len(runs[index].text))
        last = next(index for index, start in enumerate(starts)
                    if start < match.end() <= start + len(runs[index].text))
        before = runs[first].text[:match.start() - starts[first]]
        after = runs[last].text[match.end() - starts[last]:]
        if first == last:
            runs[first].text = before + values[match.group(1)] + after
        else:
            runs[first].text = before + values[match.group(1)]
            for index in range(first + 1, last):
                runs[index].text = ""
            runs[last].text = after


def render_document(document: DocxDocument, values: dict[str, str]) -> bytes:
    for paragraph in all_paragraphs(document):
        _replace_paragraph(paragraph, values)
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def safe_filename_piece(value: str, limit: int = 30) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", value).strip(" .")
    return cleaned[:limit] or "未命名"


def stored_file(data_dir: Path, stored_path: str, prefix: str) -> Path:
    relative = Path(stored_path)
    if relative.is_absolute() or len(relative.parts) != 2 or relative.parts[0] != prefix or ".." in relative.parts:
        raise DocumentTemplateError("文件路径无效")
    path = (data_dir / relative).resolve()
    if not path.is_relative_to(data_dir.resolve()) or not path.is_file() or path.is_symlink():
        raise DocumentTemplateError("文件不存在")
    return path
