"""Lệnh xây chỉ mục và ghi báo cáo TF-IDF."""

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

from src.indexer import INDEX, METADATA, ROOT, VECTORIZER, VECTORS, build_index
from src.preprocessing import read_test_summary, write_json

REPORT = ROOT / "evaluation/results/indexing_report.json"
EXAMPLE_IDS = ("courses/Thong_tin_khoa_hoc.docx#s002:c000",
               "courses/Thong_tin_khoa_hoc.docx#s003:c000")


def top_terms(model, matrix, metadata, limit=8):
    """Lấy các từ có trọng số cao từ phần tử khác 0 của hai hàng ví dụ."""
    names = model.get_feature_names_out()
    examples = []
    for row in metadata["rows"]:
        if row["chunk_id"] not in EXAMPLE_IDS:
            continue
        vector = matrix.getrow(row["row_index"])
        ranked = sorted(zip(vector.indices, vector.data),
                        key=lambda pair: (-float(pair[1]), names[pair[0]]))
        examples.append({
            "chunk_id": row["chunk_id"],
            "section_title": row["section_title"],
            "terms": [{"term": str(names[index]), "weight": round(float(weight), 6)}
                      for index, weight in ranked[:limit]],
        })
    return examples


def write_report(model, matrix, metadata, elapsed, tests):
    """Ghi thống kê ma trận, dung lượng tệp, thời gian và các từ ví dụ."""
    cells = matrix.shape[0] * matrix.shape[1]
    report = {
        "chunk_count": metadata["chunk_count"],
        "vocabulary_size": metadata["vocabulary_size"],
        "matrix_shape": metadata["matrix_shape"],
        "nonzero_elements": matrix.nnz,
        "sparsity_percent": round(100 * (1 - matrix.nnz / cells), 4),
        "matrix_format": matrix.format,
        "matrix_dtype": str(matrix.dtype),
        "empty_vector_chunk_ids": metadata["empty_vector_chunk_ids"],
        "chunks_sha256": metadata["chunks_sha256"],
        "tfidf_config": metadata["tfidf_config"],
        "index_file_sizes_bytes": {
            name: (INDEX / name).stat().st_size for name in (VECTORIZER, VECTORS, METADATA)
        },
        "build_seconds": round(elapsed, 6),
        "tests": tests,
        "examples": top_terms(model, matrix, metadata),
        "limitations": [
            "Bộ tách từ mặc định tách theo từ tố Unicode, không phân đoạn từ ghép tiếng Việt theo nghĩa.",
            "N-gram không tự xác định nội dung hiện hành. Ngữ cảnh lịch sử và metadata ngày được giữ.",
            "Checksum phát hiện sai lệch tệp; joblib chỉ dùng với chỉ mục tin cậy do dự án tạo.",
        ],
    }
    write_json(REPORT, report)
    return report


def main():
    """Đọc tùy chọn, xây chỉ mục bằng cấu hình baseline hoặc cấu hình JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Tệp JSON ghi các tham số TF-IDF cần thay đổi")
    parser.add_argument("--pytest-xml", type=Path, help="Báo cáo JUnit XML từ pytest")
    args = parser.parse_args()
    try:
        options = json.loads(args.config.read_text(encoding="utf-8")) if args.config else {}
        if not isinstance(options, dict):
            raise ValueError("Cấu hình TF-IDF phải là một đối tượng JSON.")
        tests = read_test_summary(args.pytest_xml)
        started = perf_counter()
        model, matrix, metadata = build_index(config=options)
        report = write_report(model, matrix, metadata, perf_counter() - started, tests)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Lỗi xây chỉ mục: {error}", file=sys.stderr)
        return 1
    print(f"{report['matrix_shape']} | {report['nonzero_elements']} giá trị khác 0 | "
          f"{len(report['empty_vector_chunk_ids'])} vector rỗng")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
