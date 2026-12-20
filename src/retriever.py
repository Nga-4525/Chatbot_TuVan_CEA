"""Truy xuất các chunk đã lập chỉ mục bằng độ tương đồng cosine."""

from copy import deepcopy
import unicodedata

from sklearn.metrics.pairwise import cosine_similarity

from .indexer import CHUNKS, INDEX, load_index

DEFAULT_TOP_K = 3
DEFAULT_MIN_SCORE = 0.10


def normalize_query(query):
    """Gộp khoảng trắng và chuẩn hóa NFC, giữ nguyên dấu tiếng Việt."""
    return " ".join(unicodedata.normalize("NFC", query).split())


class Retriever:
    """Giữ một bản chỉ mục trong bộ nhớ để dùng cho nhiều câu hỏi."""

    def __init__(self, index_dir=INDEX, *, chunks_path=CHUNKS, trusted=False):
        """Tải và kiểm tra chỉ mục một lần khi tạo đối tượng."""
        self.vectorizer, self.matrix, self.metadata = load_index(
            index_dir, trusted=trusted, chunks_path=chunks_path
        )

    def vectorize_query(self, query):
        """Dùng từ vựng và trọng số đã học để biến câu hỏi thành vector thưa."""
        return self.vectorizer.transform([normalize_query(query)])

    def retrieve(self, query, *, top_k=DEFAULT_TOP_K, min_score=DEFAULT_MIN_SCORE):
        """Trả tối đa top_k đoạn gốc đạt ngưỡng, ưu tiên hàng trước khi bằng điểm."""
        if type(top_k) is not int or top_k < 1:
            raise ValueError("top_k phải là số nguyên dương.")
        if not 0 <= min_score <= 1:
            raise ValueError("min_score phải nằm trong [0, 1].")
        if not query.strip():
            return []
        query_vector = self.vectorize_query(query)
        if query_vector.nnz == 0:
            return []

        # Kết quả là một hàng thưa. Chỉ duyệt các cột có giá trị.
        scores = cosine_similarity(query_vector, self.matrix, dense_output=False).tocsr()
        candidates = [(min(float(score), 1.0), int(row))
                      for row, score in zip(scores.indices, scores.data)
                      if score > 0 and score >= min_score]
        candidates.sort(key=lambda pair: (-pair[0], pair[1]))
        results = []
        for rank, (score, row) in enumerate(candidates[:top_k], 1):
            record = {key: value for key, value in self.metadata["rows"][row].items()
                      if key != "search_text"}
            results.append({**deepcopy(record), "rank": rank, "similarity_score": score})
        return results
