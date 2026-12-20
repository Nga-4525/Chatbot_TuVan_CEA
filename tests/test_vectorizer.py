"""Kiểm thử văn bản tìm kiếm và ma trận TF-IDF."""

from copy import deepcopy
import json

import numpy as np
import pytest
from scipy import sparse

from src.indexer import CHUNKS
from src.vectorizer import make_search_text, vectorize


def test_search_text_preserves_vietnamese_and_input():
    chunk = {
        "section_title": "Bồi dưỡng VSTEP tiếng Anh",
        "content": "Bồi dưỡng VSTEP tiếng Anh\nHọc phí — Chưa tìm thấy thông tin chính thức\n"
                   "Lịch học — Chưa tìm thấy thông tin chính thức [S01, S02]\n"
                   "Trình độ đầu vào. Tư liệu lịch sử https://qnu.edu.vn/",
        "sources": [{"id": "S01", "url": "https://qnu.edu.vn/"}],
    }
    original = deepcopy(chunk)
    text = make_search_text(chunk)
    assert text.count(chunk["section_title"]) == 1
    assert all(term in text for term in ("Học phí", "Lịch học", "Trình độ đầu vào", "Tư liệu lịch sử"))
    assert not any(term in text for term in ("Chưa tìm thấy", "S01", "https://"))
    assert chunk == original


def test_search_text_removes_overlap_fragment_and_bibliography_marker():
    chunk = {"section_title": "IELTS", "content": "tìm thấy thông tin chính thức\n"
             "S04 · Bài năm 2019. Chưa xác minh lớp còn mở."}
    assert make_search_text(chunk) == "IELTS Bài năm 2019. Chưa xác minh lớp còn mở."


def test_vectorize_project_order_and_terms():
    chunks = json.loads(CHUNKS.read_text(encoding="utf-8"))
    model, matrix, rows, options = vectorize(chunks)
    assert sparse.isspmatrix_csr(matrix) and matrix.dtype == np.float32
    assert matrix.shape == (31, len(model.vocabulary_))
    assert np.all(np.diff(matrix.indptr) > 0)
    assert options["ngram_range"] == (1, 2) and options["strip_accents"] is None
    assert {"vstep", "tiếng anh", "chứng nhận", "học phí", "lịch học"} <= model.vocabulary_.keys()
    assert [row["row_index"] for row in rows] == list(range(31))
    for chunk, row in zip(chunks, rows, strict=True):
        assert {k: v for k, v in row.items() if k not in {"search_text", "row_index"}} == chunk


def test_configuration_and_duplicate_ids():
    chunks = [{"chunk_id": "a", "content": "Tiếng Anh VSTEP"}]
    model, matrix, _, _ = vectorize(chunks, {"ngram_range": [1, 1], "dtype": "float64"})
    assert "tiếng anh" not in model.vocabulary_
    assert matrix.dtype == np.float64
    with pytest.raises(ValueError, match="Trùng chunk_id"):
        vectorize(chunks * 2)
