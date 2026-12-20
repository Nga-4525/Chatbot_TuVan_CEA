"""Kiểm tra đường đi của câu hỏi và bảo toàn kết quả Retriever."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from src.domain_filter import filter_domain, retrieve_filtered


@pytest.mark.parametrize(("question", "expected"), [
    ("", "unknown"),
    ("Cái này thì sao?", "unknown"),
    ("Xin chào!", "greeting"),
    ("Đổi mật khẩu Wi-Fi bằng cách nào?", "out_of_scope"),
])
def test_special_routes_skip_retrieval(question, expected):
    retriever = Mock()
    decision, hits = retrieve_filtered(retriever, question)
    assert decision.domain == expected and decision.message
    assert not decision.allow_retrieval and hits == []
    retriever.retrieve.assert_not_called()


def test_in_scope_passes_original_query_and_options():
    retriever = Mock()
    hits = [{"content": "Chưa tìm thấy thông tin chính thức", "source_ids": ["S01"]}]
    retriever.retrieve.return_value = hits
    query = "  Học phí bao nhiêu? "
    decision, result = retrieve_filtered(retriever, query, top_k=2, min_score=0.2)
    assert (decision.intent, decision.domain, decision.allow_retrieval) == ("tuition", "in_scope", True)
    assert result is hits
    retriever.retrieve.assert_called_once_with(query, top_k=2, min_score=0.2)


def test_follows_context_without_storing_it():
    assert filter_domain("Bao nhiêu?", {"active_course": "TOEIC"}).allow_retrieval
    assert filter_domain("Bao nhiêu?").domain == "unknown"


def test_evaluation_splits_and_chunk_labels_are_consistent():
    path = Path(__file__).with_name("domain_questions.json")
    items = json.loads(path.read_text(encoding="utf-8"))
    chunks = json.loads((path.parents[1] / "data/processed/chunks.json").read_text(encoding="utf-8"))
    chunk_ids = {chunk["chunk_id"] for chunk in chunks}
    assert 40 <= len(items) <= 60
    assert len({item["id"] for item in items}) == len(items)
    assert len({item["question"] for item in items}) == len(items)
    assert {item["split"] for item in items} == {"development", "holdout"}
    for item in items:
        assert set(item["relevant_chunk_ids"]) <= chunk_ids
        assert bool(item["relevant_chunk_ids"]) == (item["domain"] == "in_scope")
