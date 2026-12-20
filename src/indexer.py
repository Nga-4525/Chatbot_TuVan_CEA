"""Lưu và đọc lại chỉ mục TF-IDF ở dạng ma trận thưa."""

from hashlib import file_digest, sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer

from .preprocessing import write_json
from .vectorizer import vectorize

ROOT = Path(__file__).resolve().parents[1]
CHUNKS = ROOT / "data/processed/chunks.json"
INDEX = ROOT / "data/index"
VECTORIZER = "vectorizer.joblib"
VECTORS = "vectors.npz"
METADATA = "index_metadata.json"


def rows_digest(rows):
    """Tính dấu vân tay của metadata hàng, bao gồm cả thứ tự."""
    payload = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()


def build_index(chunks_path=CHUNKS, index_dir=INDEX, config=None):
    """Đọc một ảnh chụp chunks.json, vector hóa và ghi ba tệp chỉ mục."""
    data = chunks_path.read_bytes()
    chunks = json.loads(data)
    if not isinstance(chunks, list):
        raise ValueError("chunks.json phải là danh sách các chunk.")
    model, matrix, rows, options = vectorize(chunks, config)
    model.qnu_rows_sha256_ = rows_digest(rows)
    metadata = {
        "schema_version": 1,
        "tfidf_config": {**options, "ngram_range": list(options["ngram_range"])},
        "chunk_count": len(rows),
        "vocabulary_size": len(model.vocabulary_),
        "matrix_shape": list(matrix.shape),
        "chunks_sha256": sha256(data).hexdigest(),
        "empty_vector_chunk_ids": [
            row["chunk_id"] for row, count in zip(rows, np.diff(matrix.indptr)) if not count
        ],
        "rows": rows,
    }
    index_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=index_dir) as directory:
        stage = Path(directory)
        joblib.dump(model, stage / VECTORIZER, compress=3)
        sparse.save_npz(stage / VECTORS, matrix)
        metadata["artifact_sha256"] = {}
        for name in (VECTORIZER, VECTORS):
            with (stage / name).open("rb") as stream:
                metadata["artifact_sha256"][name] = file_digest(stream, "sha256").hexdigest()
        write_json(stage / METADATA, metadata)

        # Metadata được công bố sau cùng. Khi thiếu tệp hoặc lệch phiên bản, bộ đọc báo lỗi.
        for name in (VECTORIZER, VECTORS, METADATA):
            (stage / name).replace(index_dir / name)
    return model, matrix, metadata


def check_artifact(stream, metadata, name):
    """Kiểm tra tệp đang mở rồi đưa con trỏ về đầu để đọc đúng tệp đã kiểm tra."""
    if file_digest(stream, "sha256").hexdigest() != metadata["artifact_sha256"][name]:
        raise ValueError(f"SHA-256 không khớp: {name}. Hãy xây lại chỉ mục.")
    stream.seek(0)


def load_index(index_dir=INDEX, *, trusted=False, chunks_path=None):
    """Tải chỉ mục đã tạo sẵn. Chỉ gọi trusted=True với thư mục do dự án quản lý."""
    if not trusted:
        raise ValueError("Chỉ tải joblib từ chỉ mục tin cậy do dự án tạo.")
    metadata = json.loads((index_dir / METADATA).read_text(encoding="utf-8"))
    if metadata.get("schema_version") != 1:
        raise ValueError("Phiên bản metadata không được hỗ trợ.")
    if chunks_path is not None:
        with chunks_path.open("rb") as stream:
            current_hash = file_digest(stream, "sha256").hexdigest()
        if current_hash != metadata["chunks_sha256"]:
            raise ValueError("chunks.json đã thay đổi. Hãy xây lại chỉ mục.")

    with (index_dir / VECTORIZER).open("rb") as model_file, (index_dir / VECTORS).open("rb") as vectors_file:
        check_artifact(model_file, metadata, VECTORIZER)
        check_artifact(vectors_file, metadata, VECTORS)
        model = joblib.load(model_file)
        matrix = sparse.load_npz(vectors_file)

    rows = metadata["rows"]
    options = metadata["tfidf_config"]
    if (
        not isinstance(model, TfidfVectorizer)
        or not sparse.isspmatrix_csr(matrix)
        or list(matrix.shape) != metadata["matrix_shape"]
        or matrix.shape != (len(rows), len(model.vocabulary_))
        or matrix.shape != (metadata["chunk_count"], metadata["vocabulary_size"])
        or matrix.dtype != np.dtype(options["dtype"])
        or any(row["row_index"] != i for i, row in enumerate(rows))
        or len({row["chunk_id"] for row in rows}) != len(rows)
        or getattr(model, "qnu_rows_sha256_", None) != rows_digest(rows)
    ):
        raise ValueError("Vectorizer, ma trận và metadata không khớp.")
    return model, matrix, metadata
