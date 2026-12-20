"""Kiểm thử lưu, tải và từ chối chỉ mục không đồng bộ."""

from hashlib import sha256
import json

import numpy as np
import pytest
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer

from src.indexer import CHUNKS, METADATA, VECTORS, build_index, load_index
from src.preprocessing import write_json


def test_build_reload_without_fitting_and_input_hash(tmp_path, monkeypatch):
    original = sha256(CHUNKS.read_bytes()).hexdigest()
    model, matrix, metadata = build_index(CHUNKS, tmp_path)

    def unexpected_fit(*args, **kwargs):
        pytest.fail("Tải lại đã gọi fit_transform.")

    monkeypatch.setattr(TfidfVectorizer, "fit_transform", unexpected_fit)
    restored, saved, record = load_index(tmp_path, trusted=True, chunks_path=CHUNKS)
    assert sparse.isspmatrix_csr(saved) and saved.shape == matrix.shape
    assert (saved != matrix).nnz == 0
    assert restored.vocabulary_ == model.vocabulary_
    np.testing.assert_array_equal(restored.idf_, model.idf_)
    assert record == metadata
    assert metadata["chunk_count"] == 31 and not metadata["empty_vector_chunk_ids"]
    assert metadata["chunks_sha256"] == original == sha256(CHUNKS.read_bytes()).hexdigest()


def test_rebuild_is_equivalent(tmp_path):
    model, matrix, metadata = build_index(CHUNKS, tmp_path)
    again, values, record = build_index(CHUNKS, tmp_path)
    assert again.vocabulary_ == model.vocabulary_
    assert (values != matrix).nnz == 0
    assert record["rows"] == metadata["rows"]
    assert record["chunks_sha256"] == metadata["chunks_sha256"]


def test_reports_empty_vector_without_dropping_row(tmp_path):
    source = tmp_path / "chunks.json"
    write_json(source, [{"chunk_id": "a", "content": "Khóa tiếng Anh"},
                        {"chunk_id": "b", "content": "Chưa tìm thấy thông tin chính thức"}])
    index = tmp_path / "index"
    build_index(source, index)
    _, matrix, metadata = load_index(index, trusted=True, chunks_path=source)
    assert matrix.shape[0] == 2 and matrix.getrow(1).nnz == 0
    assert metadata["empty_vector_chunk_ids"] == ["b"]


def test_rejects_untrusted_stale_and_modified_matrix(tmp_path):
    build_index(CHUNKS, tmp_path)
    with pytest.raises(ValueError, match="tin cậy"):
        load_index(tmp_path)
    stale = tmp_path / "changed.json"
    stale.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="chunks.json đã thay đổi"):
        load_index(tmp_path, trusted=True, chunks_path=stale)
    (tmp_path / VECTORS).write_bytes(b"not a matrix")
    with pytest.raises(ValueError, match="SHA-256"):
        load_index(tmp_path, trusted=True)


def test_rejects_reordered_metadata_even_with_renumbered_rows(tmp_path):
    build_index(CHUNKS, tmp_path)
    path = tmp_path / METADATA
    metadata = json.loads(path.read_text(encoding="utf-8"))
    metadata["rows"][0], metadata["rows"][1] = metadata["rows"][1], metadata["rows"][0]
    for index, row in enumerate(metadata["rows"]):
        row["row_index"] = index
    write_json(path, metadata)
    with pytest.raises(ValueError, match="không khớp"):
        load_index(tmp_path, trusted=True)


def test_chatbot_recovers_local_index(tmp_path):
    from src.chatbot import load_default_retriever

    chunks = tmp_path / "chunks.json"
    chunks.write_bytes(CHUNKS.read_bytes())
    index = tmp_path / "index"
    first = load_default_retriever(index, chunks)
    chunks.write_bytes(chunks.read_bytes() + b"\n")
    updated = load_default_retriever(index, chunks)
    assert updated.metadata["chunks_sha256"] == sha256(chunks.read_bytes()).hexdigest()
    assert updated.metadata["chunks_sha256"] != first.metadata["chunks_sha256"]

    (index / VECTORS).write_bytes(b"broken")
    restored = load_default_retriever(index, chunks)
    assert (updated.matrix != restored.matrix).nnz == 0
