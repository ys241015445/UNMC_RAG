import importlib.util
import json
import sys
from pathlib import Path

from app.rag.retrievers import LocalKeywordRetriever

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_supplement_corpus.py"
CORPUS = ROOT / "data" / "scraped" / "supplement" / "documents.jsonl"


def _load_module():
    spec = importlib.util.spec_from_file_location("build_supplement_corpus", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


supplement = _load_module()


def test_faq_record_keeps_answer_and_official_link() -> None:
    record = supplement.faq_record(
        {
            "id": "C001",
            "title": "How to read a UNM room code",
            "category": "Campus navigation",
            "answer": "F1A32 is Block F1, ground floor, unit 32.",
            "confirm_with": None,
            "source_url": "https://www.nottingham.edu.my/map.aspx",
            "owner": "N/A",
            "test_questions": "Where is room B1B32? | F1A32教室在哪里?",
        }
    )
    assert record is not None
    assert record["id"] == "faq-C001"
    assert record["url"] == "https://www.nottingham.edu.my/map.aspx"
    assert record["title"] == "How to read a UNM room code"
    assert "ground floor" in record["text"]
    assert "Where is room B1B32?" in record["text"]
    assert "Owner:" not in record["text"]


def test_faq_record_without_url_uses_spreadsheet_anchor() -> None:
    record = supplement.faq_record(
        {
            "id": "C012",
            "title": "Lost property",
            "category": "Campus",
            "answer": "Ask the Estates Office.",
            "confirm_with": "Estates Office",
            "source_url": None,
            "owner": "Estates Office",
            "test_questions": "",
        }
    )
    assert record is not None
    assert record["url"] == "rag_faq.xlsx#C012"
    assert "Confirm with: Estates Office" in record["text"]


def test_faq_record_skips_blank_answer() -> None:
    assert supplement.faq_record({"id": "C099", "answer": "  "}) is None


def test_regulation_record_uses_pdf_filename() -> None:
    record = supplement.regulation_record(
        filename="academic-regulations-for-foundation-unm.pdf",
        text="FM1. Entry requirements\n\nFM2. Pass mark is 40%.\n",
    )
    assert record is not None
    assert record["title"] == "Academic Regulations for the UNM Foundation Programme"
    assert record["url"] == "academic-regulations-for-foundation-unm.pdf"
    assert "Pass mark is 40%" in record["text"]
    assert "\n\n" not in record["text"]


def test_supplement_corpus_is_retrievable() -> None:
    lines = [json.loads(line) for line in CORPUS.read_text(encoding="utf-8").splitlines() if line]
    ids = {line["id"] for line in lines}
    assert "faq-C001" in ids
    assert any(line["title"].startswith("Academic Regulations") for line in lines)

    from app.ingestion.loaders import load_documents_jsonl

    retriever = LocalKeywordRetriever.from_documents(
        load_documents_jsonl(CORPUS),
        chunk_size=500,
        overlap=80,
        top_k=5,
    )
    room_hits = retriever.search("Where is the Foundation Programme Office Orange Building")
    assert room_hits
    assert room_hits[0].source_id.startswith("faq-")
    rule_hits = retriever.search("foundation reassessment August September resit")
    assert rule_hits
    assert any("Academic Regulations" in hit.title for hit in rule_hits)
