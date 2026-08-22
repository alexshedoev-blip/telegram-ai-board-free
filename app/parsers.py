
from pathlib import Path
from pypdf import PdfReader
from docx import Document as DocxDocument
from openpyxl import load_workbook
import csv

SUPPORTED = {".pdf", ".docx", ".xlsx", ".txt", ".csv"}

def parse_file(path: str) -> str:
    p = Path(path)
    ext = p.suffix.lower()
    if ext not in SUPPORTED:
        raise ValueError(f"Неподдерживаемый формат: {ext}")

    if ext == ".pdf":
        reader = PdfReader(path)
        parts = []
        for i, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            if text.strip():
                parts.append(f"[Страница {i}]\n{text}")
        return "\n\n".join(parts)

    if ext == ".docx":
        doc = DocxDocument(path)
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())

    if ext == ".xlsx":
        wb = load_workbook(path, data_only=True, read_only=True)
        chunks = []
        for ws in wb.worksheets:
            chunks.append(f"[Лист: {ws.title}]")
            for row in ws.iter_rows(values_only=True):
                vals = ["" if v is None else str(v) for v in row]
                if any(v.strip() for v in vals):
                    chunks.append("\t".join(vals))
        return "\n".join(chunks)

    if ext == ".csv":
        chunks = []
        with open(path, "r", encoding="utf-8-sig", errors="ignore", newline="") as f:
            for row in csv.reader(f):
                chunks.append("\t".join(row))
        return "\n".join(chunks)

    return Path(path).read_text(encoding="utf-8", errors="ignore")
