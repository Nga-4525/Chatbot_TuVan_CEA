"""Kiểm thử truy xuất bằng chỉ mục dự án và chỉ mục nhỏ trong thư mục tạm."""

from hashlib import sha256
import json
import unicodedata

import pytest
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer

from src import retriever as retrieval
from src.indexer import CHUNKS, INDEX, METADATA, ROOT, VECTORIZER, VECTORS, build_index
from src.preprocessing import write_json
from src.retriever import Retriever, normalize_query


@pytest.fixture(scope="module")
def retriever():
    return Retriever(trusted=True)


def test_load_project_index_and_vectorize(retriever):
    vector = retriever.vectorize_query("Chứng chỉ VSTEP")
    assert vector.shape == (1, retriever.metadata["vocabulary_size"])
    assert retriever.matrix.shape == (31, vector.shape[1])
    assert sparse.issparse(vector) and sparse.issparse(retriever.matrix) and vector.nnz


def test_vstep_qnu_and_vietnamese_nfc(retriever):
    question = "Chương trình bồi dưỡng VSTEP có mục tiêu gì?"
    matches = retriever.retrieve(question)
    assert any("chứng chỉ VSTEP" in row["section_title"] for row in matches)
    assert retriever.retrieve(" \t" + unicodedata.normalize("NFD", question)) == matches
    assert normalize_query("  tiếng\tViệt \n") == "tiếng Việt"

    results = retriever.retrieve("Lớp ôn thi chứng nhận năng lực ngoại ngữ của QNU dành cho ai?")
    assert any("chứng nhận năng lực ngoại ngữ của QNU" in row["section_title"] for row in results)


@pytest.mark.parametrize("question", ["", " \t\n", "zxqv999 zzxxvv", "Python JavaScript Git"])
def test_empty_unknown_and_outside_query(retriever, question):
    assert retriever.retrieve(question) == []


def test_top_k_threshold_and_stable_ties(tmp_path):
    # Hai hàng đầu giống nhau nên điểm bằng nhau. Hàng cuối không có từ chung.
    chunks = tmp_path / "chunks.json"
    write_json(chunks, [{"chunk_id": key, "content": text}
                        for key, text in [("a", "VSTEP tiếng Anh"), ("b", "VSTEP tiếng Anh"),
                                          ("c", "TOEFL chứng chỉ")]])
    build_index(chunks, tmp_path)
    loaded = Retriever(tmp_path, chunks_path=chunks, trusted=True)
    matches = loaded.retrieve("VSTEP", top_k=3, min_score=0)
    assert [row["chunk_id"] for row in matches] == ["a", "b"]
    assert matches[0]["similarity_score"] == matches[1]["similarity_score"]
    assert loaded.retrieve("VSTEP", top_k=1, min_score=0) == matches[:1]
    assert loaded.retrieve("VSTEP", min_score=matches[0]["similarity_score"]) == matches
    assert loaded.retrieve("VSTEP", min_score=1) == []
    with pytest.raises(ValueError, match="top_k"):
        loaded.retrieve("VSTEP", top_k=0)
    with pytest.raises(ValueError, match="min_score"):
        loaded.retrieve("VSTEP", min_score=float("nan"))


def test_results_preserve_original_content_metadata_and_urls(retriever):
    originals = {chunk["chunk_id"]: chunk for chunk in json.loads(CHUNKS.read_text(encoding="utf-8"))}
    results = retriever.retrieve("Liên hệ Trung tâm bằng cách nào?")
    assert results and any(result["sources"] for result in results)
    scores = [result["similarity_score"] for result in results]
    assert scores == sorted(scores, reverse=True) and min(scores) >= 0.10
    for rank, result in enumerate(results, 1):
        assert result["rank"] == rank and "search_text" not in result
        original = originals[result["chunk_id"]]
        assert {key: result[key] for key in original} == original
    results[0]["section_metadata"]["title"] = "Thử sửa bản trả về"
    assert retriever.retrieve("Liên hệ Trung tâm bằng cách nào?")[0]["section_metadata"]["title"] != results[0]["section_metadata"]["title"]


def test_one_load_no_fitting_or_input_changes(monkeypatch):
    paths = [CHUNKS, *(INDEX / name for name in (VECTORIZER, VECTORS, METADATA)),
             *(path for path in (ROOT / "data/raw").rglob("*") if path.is_file())]
    hashes = {path: sha256(path.read_bytes()).digest() for path in paths}
    loader = retrieval.load_index
    calls = []

    def tracked(*args, **kwargs):
        calls.append(1)
        return loader(*args, **kwargs)

    def reject_fit(*args, **kwargs):
        pytest.fail("Retrieval đã gọi fit hoặc fit_transform.")

    monkeypatch.setattr(retrieval, "load_index", tracked)
    monkeypatch.setattr(TfidfVectorizer, "fit", reject_fit)
    monkeypatch.setattr(TfidfVectorizer, "fit_transform", reject_fit)
    loaded = Retriever(trusted=True)
    assert loaded.retrieve("VSTEP") and loaded.retrieve("chứng nhận QNU")
    assert len(calls) == 1
    assert {path: sha256(path.read_bytes()).digest() for path in paths} == hashes


def test_rejects_missing_stale_untrusted_and_mismatched_index(tmp_path):
    with pytest.raises(ValueError, match="tin cậy"):
        Retriever()
    with pytest.raises(FileNotFoundError):
        Retriever(tmp_path, trusted=True)
    source = tmp_path / "chunks.json"
    source.write_bytes(CHUNKS.read_bytes())
    build_index(source, tmp_path)
    source.write_bytes(b"[]")
    with pytest.raises(ValueError, match="chunks.json đã thay đổi"):
        Retriever(tmp_path, trusted=True, chunks_path=source)
    (tmp_path / VECTORS).write_bytes(b"invalid")
    with pytest.raises(ValueError, match="SHA-256"):
        Retriever(tmp_path, trusted=True, chunks_path=CHUNKS)
