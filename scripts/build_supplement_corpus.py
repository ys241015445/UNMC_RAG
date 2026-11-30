#!/usr/bin/env python3
"""Turn the campus FAQ workbook and foundation regulations PDF into documents.jsonl."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

FAQ_COLUMNS = (
    "id",
    "title",
    "category",
    "answer",
    "confirm_with",
    "source_url",
    "owner",
    "test_questions",
)


def document_id(name: str) -> str:
    return hashlib.sha256(name.encode("utf-8")).hexdigest()[:16]


def clean_text(text: str) -> str:
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def _cell(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def faq_record(row: dict[str, object], *, filename: str = "rag_faq.xlsx") -> dict[str, str] | None:
    """One retrieval document per FAQ row, keeping the official page as the source link."""

    faq_id = _cell(row.get("id"))
    answer = _cell(row.get("answer"))
    if not faq_id or not answer:
        return None

    title = _cell(row.get("title")) or faq_id
    category = _cell(row.get("category"))
    parts = [title]
    if category:
        parts.append(f"Category: {category}")
    parts.append(answer)

    confirm = _cell(row.get("confirm_with"))
    if confirm and confirm.casefold() != "none":
        parts.append(f"Confirm with: {confirm}")
    owner = _cell(row.get("owner"))
    if owner and owner.casefold() not in {"n/a", "none"}:
        parts.append(f"Owner: {owner}")

    questions = [
        question.strip()
        for question in _cell(row.get("test_questions")).split("|")
        if question.strip()
    ]
    if questions:
        parts.append("Questions this answers: " + " | ".join(questions))

    source_url = _cell(row.get("source_url"))
    if not source_url.lower().startswith(("http://", "https://")):
        source_url = f"{filename}#{faq_id}"

    return {
        "id": f"faq-{faq_id}",
        "url": source_url,
        "title": title,
        "section": category or "FAQ",
        "text": "\n".join(parts),
        "fetched_at": datetime.now(UTC).isoformat(),
    }


def regulation_record(*, filename: str, text: str) -> dict[str, str] | None:
    cleaned = clean_text(text)
    if not cleaned:
        return None
    return {
        "id": document_id(filename),
        "url": filename,
        "title": "Academic Regulations for the UNM Foundation Programme",
        "section": "Foundation",
        "text": cleaned,
        "fetched_at": datetime.now(UTC).isoformat(),
    }


def load_faq_rows(path: Path) -> list[dict[str, object]]:
    import openpyxl

    workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        sheet = workbook.worksheets[0]
        rows = list(sheet.iter_rows(values_only=True))
    finally:
        workbook.close()
    if not rows:
        return []
    header = [_cell(cell).casefold() for cell in rows[0]]
    indexes = {name: header.index(name) for name in FAQ_COLUMNS if name in header}
    records: list[dict[str, object]] = []
    for row in rows[1:]:
        if not row or all(cell is None or _cell(cell) == "" for cell in row):
            continue
        records.append(
            {name: row[index] if index < len(row) else None for name, index in indexes.items()}
        )
    return records


def pdf_text(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def build_records(faq_path: Path, pdf_path: Path) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    for row in load_faq_rows(faq_path):
        record = faq_record(row, filename=faq_path.name)
        if record is not None:
            records.append(record)
    regulation = regulation_record(filename=pdf_path.name, text=pdf_text(pdf_path))
    if regulation is not None:
        records.append(regulation)
    return records


def write_records(records: list[dict[str, str]], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--faq", type=Path, required=True)
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("data/scraped/supplement/documents.jsonl"),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    records = build_records(args.faq, args.pdf)
    write_records(records, args.out)
    print(f"Wrote {len(records)} documents to {args.out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
