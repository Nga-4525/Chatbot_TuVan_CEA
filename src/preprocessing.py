"""Tiền xử lý văn bản đã tải và ghi bản JSON riêng."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
import unicodedata
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "data/processed/documents.json"
OUTPUT = ROOT / "data/processed/cleaned_documents.json"
REPORT = ROOT / "evaluation/results/preprocessing_report.json"

WORD = re.compile(r"[^\W_]+(?:[’'-][^\W_]+)*")
URL = re.compile(r"(https?://[^\s\x00-\x1f\x7f-\x9f]+)")
LINE_END = re.compile(r"\r\n?|\v|\f|\x85|\u2028|\u2029")
CONTROL = re.compile(r"[\x00-\x08\x0e-\x1f\x7f-\x9f\u200b\ufeff]")
SPACE = re.compile(r"[^\S\n]+")
BLANK_LINES = re.compile(r"\n{3,}")


def clean_text(text, changes=None):
    """Chuẩn hóa đúng phần văn bản, giữ nguyên URL và tối đa một dòng trống giữa các đoạn."""
    # Dấu ngoặc bắt nhóm trong URL.split giữ lại URL ở các vị trí lẻ.
    parts = URL.split(text)
    for index in range(0, len(parts), 2):
        part = parts[index]
        for pattern, replacement, label in (
            (LINE_END, "\n", "line_endings_normalized"),
            (CONTROL, "", "control_characters_removed"),
        ):
            part, count = pattern.subn(replacement, part)
            if changes is not None:
                changes[label] += count
        normalized = unicodedata.normalize("NFC", part)
        if changes is not None:
            changes["unicode_spans_normalized"] += int(normalized != part)
        parts[index] = normalized

    text = "".join(parts)
    spacing = "\n".join(SPACE.sub(" ", line).strip(" ") for line in text.split("\n"))
    if changes is not None:
        changes["fields_with_horizontal_spacing_changes"] += int(spacing != text)
    cleaned = BLANK_LINES.sub("\n\n", spacing).strip("\n")
    if changes is not None:
        changes["fields_with_blank_line_changes"] += int(cleaned != spacing)
    return cleaned


def preprocess_documents(documents):
    """Tạo bản sao đã làm sạch content và title; giữ thứ tự, level và metadata."""
    if not isinstance(documents, list):
        raise ValueError("documents.json phải chứa một danh sách tài liệu.")
    cleaned = []
    changes = Counter()
    for index, document in enumerate(documents, 1):
        if (not isinstance(document, dict) or not isinstance(document.get("content"), str)
                or not isinstance(document.get("sections"), list)):
            raise ValueError(f"Tài liệu {index} phải có content và danh sách sections.")

        sections = []
        for position, section in enumerate(document["sections"], 1):
            if (not isinstance(section, dict) or not isinstance(section.get("content"), str)
                    or "title" not in section
                    or not isinstance(section["title"], (str, type(None)))):
                raise ValueError(f"Mục {position} của tài liệu {index} có content hoặc title không hợp lệ.")
            title = section["title"]
            sections.append({
                **section,
                "title": clean_text(title, changes) if title is not None else None,
                "content": clean_text(section["content"], changes),
            })
        cleaned.append({**document, "content": clean_text(document["content"], changes),
                        "sections": sections})
    return cleaned, changes


def document_stats(documents):
    """Đếm từ và ký tự trong content cấp tài liệu một lần, cùng số mục và nguồn."""
    return {
        "documents": len(documents),
        "sections": sum(len(doc["sections"]) for doc in documents),
        "titled_sections": sum(section["title"] is not None
                               for doc in documents for section in doc["sections"]),
        "words": sum(len(WORD.findall(doc["content"])) for doc in documents),
        "characters": sum(len(doc["content"]) for doc in documents),
        "linked_sources": len({source["id"] for doc in documents for source in doc["sources"]}),
    }


def read_test_summary(path):
    """Đọc kết quả pytest từ JUnit XML và bỏ thời lượng để báo cáo có thể lặp lại."""
    if path is None:
        return {"status": "not_recorded"}
    root = ElementTree.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    if not suites:
        raise ValueError("Báo cáo pytest thiếu testsuite.")
    totals = {key: sum(int(suite.get(key, 0)) for suite in suites)
              for key in ("tests", "failures", "errors", "skipped")}
    passed = totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"]
    return {"status": "passed" if passed and passed == totals["tests"] else "not_all_passed",
            **totals, "passed": passed}


def write_json(path, value):
    """Ghi JSON UTF-8 vào tệp tạm cùng thư mục rồi thay thế tệp đích."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def run_preprocessing(input_path, output_path, report_path, pytest_xml=None):
    """Đọc đầu vào, tạo bản đã làm sạch và lưu báo cáo trước/sau."""
    if len({path.resolve() for path in (input_path, output_path, report_path)}) != 3:
        raise ValueError("Đầu vào, đầu ra và báo cáo phải là ba tệp riêng.")
    with input_path.open(encoding="utf-8") as stream:
        original = json.load(stream)
    cleaned, changes = preprocess_documents(original)
    before = document_stats(original)
    after = document_stats(cleaned)
    report = {
        "before": before,
        "after": after,
        "cleaning_changes": dict(changes),
        "preserved_source_count": after["linked_sources"],
        "counting_method": "Từ đếm bằng biểu thức Unicode như Document Loading. "
                           "Ký tự đếm theo mã Unicode, gồm khoảng trắng và xuống dòng. "
                           "Chỉ đếm content cấp tài liệu để tránh đếm lại các mục. "
                           "Thao tác làm sạch được đếm ở cả content cấp tài liệu và cấp mục, cùng title.",
        "tests": read_test_summary(pytest_xml),
        "limitations": [
            "URL và metadata giữ nguyên nên chuỗi Unicode bên trong các trường đó không được chuẩn hóa.",
            "Ranh giới mục dựa trên cấu trúc do Document Loading cung cấp.",
        ],
    }
    write_json(output_path, cleaned)
    write_json(report_path, report)
    return report


def main():
    """Chạy tiền xử lý từ dòng lệnh và in thống kê ngắn."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pytest-xml", type=Path, help="Tệp JUnit XML do pytest tạo")
    args = parser.parse_args()
    try:
        report = run_preprocessing(INPUT, OUTPUT, REPORT, args.pytest_xml)
    except (OSError, ValueError, KeyError, TypeError, ElementTree.ParseError) as error:
        print(f"Lỗi tiền xử lý: {error}", file=sys.stderr)
        return 1
    before, after = report["before"], report["after"]
    print(f"{before['documents']} -> {after['documents']} tài liệu | "
          f"{before['sections']} -> {after['sections']} mục | "
          f"{before['words']} -> {after['words']} từ | "
          f"{before['characters']} -> {after['characters']} ký tự")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
