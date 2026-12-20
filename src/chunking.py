"""Chia tài liệu theo từng mục và dùng cửa sổ trượt cho mục dài."""

import argparse
from bisect import bisect_left
from collections import Counter
import json
from pathlib import Path
import re
import sys

if __package__:
    from .document_loader import BIBLIOGRAPHY_ENTRY, CITATIONS, source_links
    from .preprocessing import WORD, read_test_summary, write_json
else:
    from document_loader import BIBLIOGRAPHY_ENTRY, CITATIONS, source_links
    from preprocessing import WORD, read_test_summary, write_json

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "data/processed/cleaned_documents.json"
OUTPUT = ROOT / "data/processed/chunks.json"
REPORT = ROOT / "evaluation/results/chunking_report.json"
MAX_WORDS = 250
OVERLAP = 40
PROTECTED = re.compile(r"https?://\S+|" + CITATIONS.pattern + "|" +
                       BIBLIOGRAPHY_ENTRY.pattern, re.MULTILINE)
SENTENCE_END = re.compile(r"""[.!?…](?:["”’)])*\s+$""")


def split_section(text, size, overlap):
    """Trả về (đầu, cuối, số từ) cho từng khoảng ký tự trong một mục."""
    words = list(WORD.finditer(text))
    if not text.strip():
        return
    if len(words) <= size:
        yield 0, len(text), len(words)
        return

    # Mỗi khóa là vị trí từ có thể bắt đầu một chunk. Đầu và cuối tính bằng ký tự.
    offsets = {index: word.start() for index, word in enumerate(words)}
    offsets.update({0: 0, len(words): len(text)})
    word_starts = [word.start() for word in words]
    for match in PROTECTED.finditer(text):
        first = bisect_left(word_starts, match.start())
        after = bisect_left(word_starts, match.end())
        if first == after:
            continue
        if first:
            offsets[first] = match.start()
        for index in range(first + 1, after):
            offsets.pop(index, None)

    safe = sorted(offsets)
    start = previous_end = 0
    while start < len(words):
        limit = min(start + size, len(words))
        # Chọn điểm xa nhất vẫn nằm trong giới hạn từ và không cắt URL hoặc mã nguồn.
        stop = bisect_left(safe, limit + 1)
        end = safe[stop - 1]
        if end <= previous_end:
            raise ValueError("Chunk size quá nhỏ để giữ nguyên URL hoặc mã trích dẫn.")
        if limit < len(words):
            # Tìm ranh giới tự nhiên trong phần cuối cửa sổ. Ưu tiên dòng rồi câu.
            minimum = max(previous_end + 1, limit - max(1, size // 4))
            candidates = safe[bisect_left(safe, minimum):stop]
            for is_boundary in (lambda gap: "\n" in gap, SENTENCE_END.search):
                preferred = next((i for i in reversed(candidates)
                                  if is_boundary(text[words[i - 1].end():offsets[i]])), None)
                if preferred is not None:
                    end = preferred
                    break
        yield offsets[start], offsets[end], end - start
        if end == len(words):
            break
        previous_end = end
        # Dời điểm bắt đầu sang ranh giới hợp lệ nếu overlap rơi vào URL hoặc mã nguồn.
        start = safe[bisect_left(safe, max(start + 1, end - overlap))]
        # Nếu overlap ngăn cửa sổ tiến tới nhóm từ tiếp theo, dùng overlap nhỏ hơn.
        next_end = safe[bisect_left(safe, end + 1)]
        if next_end - end > size:
            raise ValueError("Chunk size quá nhỏ để giữ nguyên URL hoặc mã trích dẫn.")
        if start + size < next_end:
            start = safe[bisect_left(safe, next_end - size)]


def make_chunks(documents, size=MAX_WORDS, overlap=OVERLAP):
    """Chia từng mục độc lập, giữ metadata và xác định phạm vi nguồn."""
    if size < 1 or not 0 <= overlap < size:
        raise ValueError("Cần chunk size > 0 và 0 <= overlap < chunk size.")
    chunks, seen = [], set()
    for doc in documents:
        sections = doc["sections"]
        # Document Loading cũng giữ mục không tiêu đề khi đọc văn bản PDF.
        if not sections and doc["content"].strip():
            sections = [{"title": None, "level": None, "content": doc["content"]}]
        section_keys = {key for section in sections for key in section.get("source_ids", [])}
        document_ids = [key for key in doc.get("source_ids", []) if key not in section_keys]
        document_sources = {source["id"]: source for source in doc.get("sources", [])}
        for position, section in enumerate(sections, 1):
            section_id = section.get("section_id") or f"s{position:03}"
            section_ids = section.get("source_ids", [])
            section_meta = {key: value for key, value in section.items() if key != "content"}
            lookup = {**document_sources,
                      **{source["id"]: source for source in section.get("sources", [])}}
            text = section["content"]
            for index, (start, end, words) in enumerate(split_section(text, size, overlap)):
                identifier = f"{doc['document_id']}#{section_id}:c{index:03}"
                if identifier in seen:
                    raise ValueError(f"Mã chunk bị trùng: {identifier}")
                seen.add(identifier)
                content = text[start:end]
                links = source_links(
                    content, lookup, bibliography=section.get("title") == "Nguồn kiểm chứng"
                )
                scope = ("chunk" if links["source_ids"] else "section" if section_ids else
                         "document" if document_ids else None)
                chunks.append({
                    **{key: doc[key] for key in
                       ("document_id", "filename", "file_path", "category", "collected_date")},
                    "chunk_id": identifier, "section_title": section.get("title"),
                    "section_id": section_id, "chunk_index": index,
                    "content": content, "word_count": words,
                    "start_char": start, "end_char": end, **links, "citation_scope": scope,
                    "section_metadata": section_meta,
                    "document_scope_source_ids": document_ids,
                    "document_scope_sources": [lookup[key] for key in document_ids if key in lookup],
                    # Ghi số lần xuất hiện để phục vụ bước lập chỉ mục sau, giữ nguyên mọi câu.
                    "missing_information_mentions": content.count("Chưa tìm thấy thông tin chính thức"),
                })
    return chunks


def summarize(documents, chunks, size, overlap, pytest_xml):
    """Tính số liệu chunk, số mục đã tách và số nguồn được giữ."""
    counts = Counter(chunk["document_id"] for chunk in chunks)
    lengths = [chunk["word_count"] for chunk in chunks]
    sources = {source["id"] for chunk in chunks for source in (
        chunk["sources"] + chunk["section_metadata"].get("sources", [])
        + chunk["document_scope_sources"]
    )}
    return {
        "chunk_size": size, "chunk_overlap": overlap,
        "total_documents": len(documents),
        "total_sections": sum(len(doc["sections"]) for doc in documents),
        "total_chunks": len(chunks),
        "chunks_by_document": {doc["document_id"]: counts[doc["document_id"]] for doc in documents},
        "words_per_chunk": {
            "min": min(lengths, default=0), "max": max(lengths, default=0),
            "mean": round(sum(lengths) / len(lengths), 2) if lengths else 0,
        },
        "sliding_window_sections": sum(chunk["chunk_index"] == 1 for chunk in chunks),
        "preserved_source_count": len(sources), "preserved_source_ids": sorted(sources),
        "tests": read_test_summary(pytest_xml),
        "limitations": [
            "Đếm từ theo biểu thức Unicode của Preprocessing. Offset ký tự bắt đầu từ 0, cuối loại trừ.",
            "Overlap có thể nhỏ hơn cấu hình khi cần giữ URL, mã nguồn hoặc bảo đảm cửa sổ tiến.",
            "Nếu một URL hoặc nhóm mã trích dẫn dài hơn chunk size, lần chạy báo lỗi.",
            "Nguồn ở cấp mục hoặc tài liệu chỉ là ngữ cảnh; trường sources cấp chunk dựa trên mã xuất hiện trực tiếp.",
            "Số lần xuất hiện thông báo thiếu dữ liệu là metadata. Văn bản giữ nguyên.",
        ],
    }


def run_chunking(input_path, output_path, report_path, size=MAX_WORDS, overlap=OVERLAP,
                 pytest_xml=None):
    """Đọc bản đã làm sạch và lưu hai JSON riêng."""
    if len({path.resolve() for path in (input_path, output_path, report_path)}) != 3:
        raise ValueError("Đầu vào, đầu ra và báo cáo phải là ba tệp riêng.")
    with input_path.open(encoding="utf-8") as stream:
        documents = json.load(stream)
    chunks = make_chunks(documents, size, overlap)
    report = summarize(documents, chunks, size, overlap, pytest_xml)
    write_json(output_path, chunks)
    write_json(report_path, report)
    return report


def main():
    """Đọc tùy chọn dòng lệnh, chạy Chunking và báo kết quả."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunk-size", type=int, default=MAX_WORDS)
    parser.add_argument("--overlap", type=int, default=OVERLAP)
    parser.add_argument("--pytest-xml", type=Path)
    args = parser.parse_args()
    try:
        report = run_chunking(INPUT, OUTPUT, REPORT, args.chunk_size, args.overlap, args.pytest_xml)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Lỗi Chunking: {error}", file=sys.stderr)
        return 1
    print(f"{report['total_chunks']} chunk | {report['sliding_window_sections']} mục dùng Sliding Window")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
