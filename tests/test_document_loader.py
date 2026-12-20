"""Kiểm thử bộ đọc bằng tài liệu dự án và tệp tạo trong thư mục tạm."""

import hashlib
import json
from pathlib import Path
import re
import sys

from docx import Document
from pypdf import PdfWriter

# Cho phép chạy pytest từ thư mục dự án bằng Python trong .venv.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.document_loader import RAW, REQUIRED_DOCUMENTS, load_documents, load_sources, write_documents


def raw_hashes():
    """Tạo dấu vân tay cho từng tệp gốc để so sánh trước và sau khi đọc."""
    return {path: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in RAW.rglob("*") if path.is_file()}


def test_read_source_manifest():
    sources, collected_date = load_sources(RAW / "sources.json")
    assert len(sources) == 7
    assert collected_date == "2026-12-01"
    assert sources["S01"]["url"] == "https://ttnn.qnu.edu.vn/"
    assert "Tư liệu lịch sử" in sources["S04"]["status_at_collection"]
    assert sources["S03"]["published_or_updated_on"] == "2026-03-30"


def test_load_project_and_write_utf8_json(tmp_path):
    before = raw_hashes()
    documents, errors = load_documents(RAW, REQUIRED_DOCUMENTS)
    assert not errors
    assert len(documents) == 3
    assert {item["category"] for item in documents} == {"courses", "center_info"}
    assert all(item["collected_date"] == "2026-12-01" for item in documents)

    courses = next(item for item in documents if item["category"] == "courses")
    for name in ("VSTEP", "chứng nhận năng lực ngoại ngữ của QNU", "IELTS", "APTIS",
                 "TOEIC", "TOEFL", "Tiếng Anh theo yêu cầu"):
        assert any(name in (section["title"] or "") for section in courses["sections"])
    assert "Tư liệu lịch sử" in courses["content"]
    assert "Chưa tìm thấy thông tin chính thức" in courses["content"]

    sources, _ = load_sources(RAW / "sources.json")
    for document in documents:
        original = Document(RAW / Path(document["file_path"]).relative_to("data/raw"))
        assert document["content"] == "\n".join(p.text for p in original.paragraphs)
        cited = {key for group in re.findall(r"\[([S\d,\s]+)\]", document["content"])
                 for key in re.findall(r"S\d{2,}", group)}
        assert cited <= set(document["source_ids"])
        assert not document["unresolved_source_ids"]
        for section in document["sections"]:
            assert section["sources"] == [sources[key] for key in section["source_ids"]]
    ielts = next(section for section in courses["sections"] if section["title"] == "3. IELTS")
    assert ielts["source_ids"] == ["S01", "S04"]

    output = tmp_path / "documents.json"
    write_documents(documents, output)
    text = output.read_text(encoding="utf-8")
    assert "Tiếng Anh theo yêu cầu" in text
    assert json.loads(text) == documents
    assert raw_hashes() == before


def test_table_order_temporary_files_and_unknown_source(tmp_path):
    (tmp_path / "sources.json").write_text('{"sources": []}', encoding="utf-8")
    doc = Document()
    doc.add_heading("Tiêu đề", level=1)
    doc.add_paragraph("Trước bảng")
    row = doc.add_table(rows=1, cols=2).rows[0]
    row.cells[0].text = "Ô thứ nhất"
    row.cells[1].text = "Ô thứ hai [S99]"
    doc.add_paragraph("Sau bảng")
    doc.save(tmp_path / "bang.docx")
    (tmp_path / "~$bang.docx").write_bytes(b"not a document")

    documents, errors = load_documents(tmp_path)
    assert not errors
    assert len(documents) == 1
    assert documents[0]["content"].splitlines() == [
        "Tiêu đề", "Trước bảng", "Ô thứ nhất", "Ô thứ hai [S99]", "Sau bảng"
    ]
    assert documents[0]["unresolved_source_ids"] == ["S99"]
    assert documents[0]["sections"][0]["unresolved_source_ids"] == ["S99"]


def test_missing_corrupt_and_textless_files(tmp_path):
    (tmp_path / "sources.json").write_text('{"sources": []}', encoding="utf-8")
    (tmp_path / "hong.docx").write_bytes(b"not a document")
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.write(tmp_path / "trang_trong.pdf")

    documents, errors = load_documents(tmp_path, required=["thieu.docx"])
    assert not documents
    assert {error.split(":")[0] for error in errors} == {
        "thieu.docx", "hong.docx", "trang_trong.pdf"
    }
