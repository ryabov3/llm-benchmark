from __future__ import annotations

import io
from pathlib import Path

import docx
import pypdf

from .config import settings
from .schemas import AttachedFileContext


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


def _read_docx_bytes(raw: bytes) -> str:
    document = docx.Document(io.BytesIO(raw))
    parts: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if text:
            parts.append(text)
    for idx, table in enumerate(document.tables, start=1):
        parts.append(f"\n[Таблица {idx}]")
        for row in table.rows:
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def _read_pdf_bytes(raw: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(raw))
    parts: list[str] = []
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            parts.append(f"--- Страница {idx} ---\n{text}")
    return "\n".join(parts)


def _read_txt_bytes(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_file_bytes(filename: str, raw: bytes) -> AttachedFileContext:
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Неподдерживаемый формат файла '{filename}'. Допустимы: PDF, DOCX, TXT."
        )

    if ext == ".pdf":
        text = _read_pdf_bytes(raw)
    elif ext == ".docx":
        text = _read_docx_bytes(raw)
    else:
        text = _read_txt_bytes(raw)

    text = text.strip()
    truncated = False
    if len(text) > settings.max_file_chars:
        text = (
            text[: settings.max_file_chars]
            + "\n\n[...текст файла сокращён для соблюдения лимита контекста модели...]"
        )
        truncated = True

    return AttachedFileContext(
        filename=filename,
        chars=len(text),
        truncated=truncated,
        content=text,
    )


def parse_local_file(path: Path) -> AttachedFileContext:
    if not path.exists():
        raise FileNotFoundError(f"Файл не найден: {path.name}")
    return parse_file_bytes(path.name, path.read_bytes())
