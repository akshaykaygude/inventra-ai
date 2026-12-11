"""Bounded parsing of approved file types without executing document content."""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from pathlib import PureWindowsPath
from zipfile import BadZipFile, ZipFile

from inventra_ai.genai.contracts.types import Unavailable


@dataclass(frozen=True)
class Block:
    text: str
    page: int | None = None
    section: str | None = None


def title_and_format(filename):
    name = PureWindowsPath(filename)
    if name.name != filename or ":" in filename or len(name.stem) > 180:
        raise Unavailable("Invalid upload filename")
    fmt = name.suffix.lower().lstrip(".")
    if fmt not in {"pdf", "docx", "txt", "md", "csv"} or not name.stem.strip():
        raise Unavailable("Unsupported document format")
    return name.stem.strip(), fmt


def clean(text):
    text = unicodedata.normalize("NFC", text)
    return "\n".join(
        normalized
        for line in text.splitlines()
        if (normalized := re.sub(r"[^\S\n]+", " ", line).strip())
    )


def parse_pdf(blob, config):
    if not blob.startswith(b"%PDF-"):
        raise Unavailable("Invalid PDF signature")
    import pymupdf

    with pymupdf.open(stream=blob, filetype="pdf") as pdf:
        if pdf.needs_pass or pdf.page_count > config.max_pages:
            raise Unavailable("Encrypted PDF or page limit exceeded")
        blocks, size = [], 0
        for page in pdf:
            records = list(page.get_text("blocks", sort=True))
            text = clean("\n".join(record[4] for record in records if record[6] == 0))
            size += len(text)
            if size > config.max_document_bytes:
                raise Unavailable("Extracted PDF text exceeds configured limits")
            blocks.append(Block(text, page.number + 1))
    if sum(len(b.text) for b in blocks) < 20:
        raise Unavailable("OCR required to extract PDF text")
    return blocks


def parse_docx(blob, config):
    if not blob.startswith(b"PK\x03\x04"):
        raise Unavailable("Invalid DOCX signature")
    with ZipFile(io.BytesIO(blob)) as archive:
        records = archive.infolist()
        names = {item.filename for item in records}
        if (
            len(records) > 500
            or len(names) != len(records)
            or sum(item.file_size for item in records) > 3 * config.max_document_bytes
            or any(
                item.flag_bits & 1 or item.file_size > 200 * max(item.compress_size, 1)
                for item in records
            )
            or any(
                "vbaproject" in name.lower()
                or name.startswith("word/embeddings/")
                or ".." in name.split("/")
                for name in names
            )
            or not {"[Content_Types].xml", "word/document.xml"} <= names
        ):
            raise Unavailable(
                "DOCX archive exceeds limits or contains unsupported content"
            )
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(io.BytesIO(blob))
    blocks, section = [], None
    for item in doc.iter_inner_content():
        if isinstance(item, Paragraph):
            if item.style is not None and item.style.name.startswith("Heading"):
                section = clean(item.text)[:200]
            blocks.append(Block(clean(item.text), section=section))
        elif isinstance(item, Table):
            for row in item.rows:
                blocks.append(
                    Block(
                        clean(" | ".join(cell.text for cell in row.cells)),
                        section=section,
                    )
                )
    return blocks


def text_blocks(blob, fmt, config):
    text = blob.decode("utf-8-sig")
    if any(ord(char) < 32 and char not in "\n\r\t" for char in text):
        raise Unavailable("Invalid control characters in text document")
    if fmt == "csv":
        records = csv.reader(io.StringIO(text), strict=True)
        header = next(records, [])
        if not 1 <= len(header) <= 40:
            raise Unavailable("Invalid CSV headers")
        blocks = []
        for i, row in enumerate(records):
            if i >= config.max_chunks * 4 or len(row) != len(header):
                raise Unavailable("CSV shape or row limit exceeded")
            blocks.append(
                Block(
                    clean(
                        " | ".join(
                            f"{key}: {value}"
                            for key, value in zip(header, row, strict=True)
                        )
                    ),
                    section="CSV",
                )
            )
        return blocks
    section, blocks, lines = None, [], []
    for line in text.splitlines():
        if fmt == "md" and re.match(r"^#{1,6}\s", line):
            blocks.append(Block(clean("\n".join(lines)), section=section))
            lines = []
            section = clean(line.lstrip("# "))[:200]
        lines.append(line)
    blocks.append(Block(clean("\n".join(lines)), section=section))
    return blocks


def parse(blob, filename, config):
    if not blob or len(blob) > config.max_document_bytes:
        raise Unavailable("Document size exceeds configured limits or file is empty")
    title, fmt = title_and_format(filename)
    try:
        if fmt == "pdf":
            blocks = parse_pdf(blob, config)
        elif fmt == "docx":
            blocks = parse_docx(blob, config)
        else:
            blocks = text_blocks(blob, fmt, config)
    except Unavailable:
        raise
    except (
        ValueError,
        RuntimeError,
        UnicodeError,
        OSError,
        BadZipFile,
        csv.Error,
        ImportError,
        KeyError,
        TypeError,
    ):
        raise Unavailable("Malformed document or parser unavailable") from None
    blocks = [block for block in blocks if block.text]
    if (
        not blocks
        or sum(len(block.text) for block in blocks) > config.max_document_bytes
    ):
        raise Unavailable("Extracted document content is empty or oversized")
    return title, fmt, blocks
