import os
import re
from typing import Optional


def extract_txt(file_path: str) -> str:
    for enc in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            with open(file_path, "r", encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, LookupError):
            continue
    with open(file_path, "rb") as f:
        return f.read().decode("utf-8", errors="ignore")


def extract_docx(file_path: str) -> str:
    from docx import Document  # lazy import

    doc = Document(file_path)
    parts = []

    for para in doc.paragraphs:
        txt = para.text.strip()
        if txt:
            parts.append(txt)

    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_text:
                parts.append(row_text)

    return "\n".join(parts)


def extract_pdf(file_path: str) -> str:
    try:
        import fitz  # PyMuPDF
        text_parts = []
        with fitz.open(file_path) as doc:
            for page in doc:
                text_parts.append(page.get_text())
        out = "\n".join(text_parts)
        if out.strip():
            return out
    except Exception:
        pass

    # pypdf
    try:
        from pypdf import PdfReader
        reader = PdfReader(file_path)
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception:
        return ""


def extract_html(file_path: str) -> str:
    """Trích xuất text từ .html — bỏ thẻ, giữ nội dung."""
    raw = extract_txt(file_path)
    try:
        from bs4 import BeautifulSoup
        return BeautifulSoup(raw, "html.parser").get_text(separator=" ")
    except Exception:
        return re.sub(r"<[^>]+>", " ", raw)


_EXTRACTORS = {
    ".txt": extract_txt,
    ".docx": extract_docx,
    ".pdf": extract_pdf,
    ".html": extract_html,
    ".htm": extract_html,
}


def extract_text(file_path: str) -> str:
    if not file_path or not os.path.isfile(file_path):
        return ""
    ext = os.path.splitext(file_path)[1].lower()
    extractor = _EXTRACTORS.get(ext)
    if extractor is None:
        return ""
    try:
        return extractor(file_path) or ""
    except Exception:
        return ""


def detect_format(file_path: str) -> Optional[str]:
    ext = os.path.splitext(file_path)[1].lower().lstrip(".")
    return ext if f".{ext}" in _EXTRACTORS else None
