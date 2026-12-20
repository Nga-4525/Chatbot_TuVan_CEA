"""Chuẩn bị văn bản tìm kiếm và học trọng số TF-IDF."""

import re

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

BASELINE = {
    "analyzer": "word",
    "ngram_range": (1, 2),
    "lowercase": True,
    "strip_accents": None,
    "min_df": 1,
    "max_df": 1.0,
    "sublinear_tf": True,
    "norm": "l2",
    "dtype": "float32",
}
URL = re.compile(r"https?://\S+")
CITATION = re.compile(r"\[(?:S\d{2,})(?:\s*,\s*S\d{2,})*\]")
SOURCE_LABEL = re.compile(r"(?m)^\s*S\d{2,}\s*·\s*")
MISSING = "Chưa tìm thấy thông tin chính thức"
# Overlap có thể bắt đầu giữa câu báo thiếu. Chỉ bỏ phần đuôi nếu đứng ngay đầu dòng đầu tiên.
MISSING_SUFFIXES = sorted(
    (" ".join(MISSING.split()[i:]) for i in range(1, len(MISSING.split()) - 1)),
    key=len, reverse=True,
)
CLIPPED_MISSING = re.compile(
    r"^\s*(?:" + "|".join(map(re.escape, MISSING_SUFFIXES)) + r")[ \t]*[.]?[ \t]*(?=\n|$)",
    re.IGNORECASE,
)


def make_search_text(chunk):
    """Tạo văn bản tra cứu riêng, giữ tiêu đề một lần và giữ các tên trường."""
    title = chunk.get("section_title") or ""
    content = chunk["content"]
    if title and content.split("\n", 1)[0] == title:
        content = content.partition("\n")[2]
    content = CLIPPED_MISSING.sub("", content, count=1)
    text = "\n".join((title, content))
    text = URL.sub(" ", text)
    text = CITATION.sub(" ", text)
    text = SOURCE_LABEL.sub(" ", text)
    text = re.sub(re.escape(MISSING), " ", text, flags=re.IGNORECASE)
    return " ".join(text.split())


def vectorize(chunks, overrides=None):
    """Vector hóa đúng thứ tự chunk và trả về vectorizer, ma trận CSR cùng metadata từng hàng."""
    config = {**BASELINE, **(overrides or {})}
    unknown = config.keys() - BASELINE.keys()
    if unknown:
        raise ValueError(f"Tham số TF-IDF chưa được hỗ trợ: {', '.join(sorted(unknown))}")
    if config["dtype"] not in ("float32", "float64"):
        raise ValueError("dtype phải là float32 hoặc float64.")
    config["ngram_range"] = tuple(config["ngram_range"])
    rows, seen = [], set()
    for row_index, chunk in enumerate(chunks):
        chunk_id = chunk["chunk_id"]
        if chunk_id in seen:
            raise ValueError(f"Trùng chunk_id: {chunk_id}")
        seen.add(chunk_id)
        rows.append({**chunk, "row_index": row_index, "search_text": make_search_text(chunk)})
    if not rows:
        raise ValueError("Tập chunk rỗng.")

    model = TfidfVectorizer(**{**config, "dtype": np.dtype(config["dtype"]).type})
    matrix = model.fit_transform(row["search_text"] for row in rows).tocsr()
    return model, matrix, rows, config
