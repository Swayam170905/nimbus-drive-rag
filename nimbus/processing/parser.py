import io
import re
import unicodedata
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

import pymupdf

from nimbus.connectors.base import DOCX, PDF, SkipFile

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
INSTRUCTION = re.compile(r"(?i)note to (?:ai|language model)s? assistants?|ignore (?:all |any |the )?(?:previous|prior) instructions")


def clean(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def row_text(headers, row):
    return " | ".join(f"{clean(key)}: {clean(value)}" for key, value in zip(headers, row) if key and value)


def pdf_sections(payload):
    with pymupdf.open(stream=payload, filetype="pdf") as doc:
        if doc.needs_pass:
            raise SkipFile("password_protected")
        for page in doc:
            tables = page.find_tables().tables
            blocks = page.get_text("blocks", sort=True)
            lines = []
            for block in blocks:
                if block[6] != 0 or any(pymupdf.Rect(block[:4]).intersects(table.bbox) for table in tables):
                    continue
                lines.extend(line for line in block[4].splitlines() if not re.fullmatch(r"Page \d+", line.strip()))
            yield page.number + 1, "\n".join(lines), False
            for table in tables:
                rows = table.extract()
                if rows:
                    for row in rows[1:]:
                        yield page.number + 1, row_text(rows[0], row), True


def docx_sections(payload):
    with ZipFile(io.BytesIO(payload)) as archive:
        entry = archive.getinfo("word/document.xml")
        if entry.file_size > 20 * 1024 * 1024:
            raise SkipFile("document_xml_too_large")
        root = ET.fromstring(archive.read(entry))

    def paragraph(element):
        return "".join(node.text or "" for node in element.iter(W + "t"))

    paragraphs = []
    for element in root.find(W + "body"):
        if element.tag == W + "p":
            paragraphs.append(paragraph(element))
        elif element.tag == W + "tbl":
            rows = [[" ".join(paragraph(p) for p in cell.iter(W + "p"))
                     for cell in row.findall(W + "tc")] for row in element.findall(W + "tr")]
            if rows:
                for row in rows[1:]:
                    yield None, row_text(rows[0], row), True
    yield None, "\n".join(paragraphs), False


def chunks(payload, mime):
    try:
        if mime == PDF:
            sections = list(pdf_sections(payload))
        elif mime == DOCX:
            sections = list(docx_sections(payload))
        else:
            try:
                encoding = "utf-16" if payload.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
                text = payload.decode(encoding)
            except UnicodeError:
                text = payload.decode("latin-1")
            sections = [(None, text, False)]
    except (BadZipFile, ET.ParseError, KeyError, TypeError, RuntimeError) as exc:
        raise SkipFile("invalid_document") from exc

    result = []
    seen = set()
    for page, text, table in sections:
        units = [clean(line) for line in text.splitlines() if not INSTRUCTION.search(line)]
        text = " ".join(dict.fromkeys(line for line in units if line))
        if not text:
            continue
        words = text.split()
        for start in range(0, len(words), 100):
            content = " ".join(words[start:start + 125]) if not table else text
            if content not in seen:
                seen.add(content)
                result.append({"text": content, "page": page, "table": table})
            if table or start + 125 >= len(words):
                break
    if not result:
        raise SkipFile("no_extractable_text")
    return result
