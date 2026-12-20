"""Kiểm tra cửa sổ trượt, metadata và tính toàn vẹn của dữ liệu."""

import hashlib
import json

import pytest

from src.chunking import INPUT, ROOT, make_chunks, run_chunking, split_section
from src.preprocessing import WORD


def test_short_and_empty_sections():
    text = "Tên mục\nChưa tìm thấy thông tin chính thức."
    assert list(split_section(text, 20, 4)) == [(0, len(text), 9)]
    assert list(split_section(" \n\t", 20, 4)) == []


def test_sliding_window_size_overlap_and_lossless_offsets():
    text = " ".join(f"từ{i}" for i in range(83)) + ".\n"
    spans = list(split_section(text, 25, 7))
    assert [count for _, _, count in spans] == [25, 25, 25, 25, 11]
    assert spans[0][0] == 0 and spans[-1][1] == len(text)
    for (start, end, count), (next_start, next_end, _) in zip(spans, spans[1:]):
        assert start < next_start < end < next_end
        assert len(WORD.findall(text[next_start:end])) == 7
        assert len(WORD.findall(text[start:end])) == count


def test_prefers_paragraph_then_sentence_boundary():
    first = "một hai ba bốn năm sáu bảy tám"
    last = "chín mười mười-một mười-hai mười-ba"
    for separator in ("\n", ". "):
        text = first + separator + last
        spans = list(split_section(text, 10, 2))
        assert spans[0] == (0, len(first + separator), 8)


def test_protects_citations_and_url():
    url = "https://qnu.edu.vn/vi/khoa-hoc?q=1"
    citation = "[S01, S03]"
    text = f"một hai ba bốn năm sáu {citation} bảy tám {url} chín mười"
    spans = list(split_section(text, 9, 4))
    for token in (url, citation):
        token_start = text.index(token)
        token_end = token_start + len(token)
        assert any(start <= token_start < token_end <= end for start, end, _ in spans)
        assert all(not token_start < offset < token_end for start, end, _ in spans
                   for offset in (start, end))
    with pytest.raises(ValueError, match="Chunk size"):
        list(split_section(text, 3, 1))
    with pytest.raises(ValueError, match="overlap"):
        make_chunks([], size=9, overlap=9)


def test_project_chunks_keep_scope_content_and_metadata():
    documents = json.loads(INPUT.read_text(encoding="utf-8"))
    chunks = make_chunks(documents)
    assert len(chunks) == len({chunk["chunk_id"] for chunk in chunks})
    assert chunks == make_chunks(documents)
    assert any("Nên chọn lớp VSTEP" in c["content"] and
               "loại giấy tờ" in c["content"] for c in chunks)
    assert any(c["missing_information_mentions"] for c in chunks)
    for doc in documents:
        for index, section in enumerate(doc["sections"], 1):
            group = [c for c in chunks if c["document_id"] == doc["document_id"]
                     and c["section_id"] == f"s{index:03}"]
            assert group and group[0]["start_char"] == 0
            assert group[-1]["end_char"] == len(section["content"])
            for c in group:
                assert c["section_title"] == section["title"]
                assert c["content"] == section["content"][c["start_char"]:c["end_char"]]
                assert 0 < c["word_count"] == len(WORD.findall(c["content"])) <= 250
                assert c["section_metadata"]["sources"] == section["sources"]
                assert c["collected_date"] == doc["collected_date"]
                assert set(c["source_ids"]) <= set(section["source_ids"])
    courses = [c for c in chunks if c["category"] == "courses"]
    for name in ("VSTEP", "chứng nhận năng lực ngoại ngữ của QNU", "IELTS", "APTIS",
                 "TOEIC", "TOEFL", "Tiếng Anh theo yêu cầu"):
        assert any(name in (c["section_title"] or "") for c in courses)
    assert any("Tư liệu lịch sử" in c["content"] for c in courses)


def test_chunk_sources_are_local_and_section_sources_are_context():
    source = {"id": "S01", "url": "https://qnu.edu.vn/"}
    document = {
        "document_id": "sample", "filename": "sample.docx", "file_path": "sample.docx",
        "category": "courses", "collected_date": None, "source_ids": ["S01"],
        "sources": [source], "sections": [{
            "section_id": "course", "title": "Tiêu đề", "content": "[S01] " + "từ " * 30,
            "source_ids": ["S01"], "sources": [source],
        }],
    }
    first, *others = make_chunks([document], size=12, overlap=2)
    assert first["section_id"] == "course"
    assert first["citation_scope"] == "chunk" and first["sources"] == [source]
    assert others and all(c["citation_scope"] == "section" and not c["sources"] for c in others)
    assert all(c["section_metadata"]["sources"] == [source] for c in others)


def test_round_trip_and_input_hashes(tmp_path):
    paths = [INPUT, INPUT.with_name("documents.json"),
             *(p for p in (ROOT / "data/raw").rglob("*") if p.is_file())]
    before = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    output, report = tmp_path / "chunks.json", tmp_path / "report.json"
    summary = run_chunking(INPUT, output, report)
    first = (output.read_bytes(), report.read_bytes())
    assert json.loads(first[1]) == summary
    assert len(json.loads(first[0])) == summary["total_chunks"]
    with pytest.raises(ValueError, match="ba tệp riêng"):
        run_chunking(INPUT, INPUT, report)
    run_chunking(INPUT, output, report)
    assert first == (output.read_bytes(), report.read_bytes())
    assert before == {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
