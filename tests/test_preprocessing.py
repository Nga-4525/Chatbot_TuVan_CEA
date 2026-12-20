"""Kiểm thử sự chuẩn hóa và bảo toàn dữ liệu đã tải."""

import hashlib
import json
from pathlib import Path
import re
import unicodedata

import pytest

from src.preprocessing import INPUT, ROOT, clean_text, preprocess_documents, run_preprocessing


def test_nfc_preserves_vietnamese():
    text = unicodedata.normalize("NFD", "Tiếng Anh theo yêu cầu")
    assert text != "Tiếng Anh theo yêu cầu"
    assert clean_text(text) == "Tiếng Anh theo yêu cầu"
    assert clean_text("a\x00\u0301") == "á"


def test_whitespace_control_characters_and_line_boundaries():
    text = "\ufeff\r\n  Tiêu đề \t 1 \r\n \r\n\r\n Dòng\u00a0 hai\x00\u200b \u2028Dòng ba \r"
    assert clean_text(text) == "Tiêu đề 1\n\nDòng hai\nDòng ba"


def test_preserves_literal_information():
    url = "https://qnu.edu.vn/" + unicodedata.normalize("NFD", "tiếng-anh") + "?a=%20&b=6"
    text = (
        f"{url}\r\nNgày 01/12/2026, 0256 6533 888, 1–2 tháng. [S01, S02]\n"
        "Chưa tìm thấy thông tin chính thức\n"
        "Tư liệu lịch sử. Chưa xác minh lớp nào còn nhận đăng ký."
    )
    assert clean_text(text) == text.replace("\r\n", "\n")


def metadata(record, text_fields):
    """Lấy các trường cần khớp với bản đầu vào sau khi tiền xử lý."""
    return {key: value for key, value in record.items() if key not in text_fields}


def test_real_documents_preserve_structure_and_sources():
    original = json.loads(INPUT.read_text(encoding="utf-8"))
    cleaned, _ = preprocess_documents(original)
    assert len(cleaned) == len(original) == 3
    assert sum(len(doc["sections"]) for doc in cleaned) == 26

    for before, after in zip(original, cleaned, strict=True):
        assert metadata(before, {"content", "sections"}) == metadata(after, {"content", "sections"})
        for old_section, new_section in zip(before["sections"], after["sections"], strict=True):
            assert old_section["title"] == new_section["title"]
            assert metadata(old_section, {"title", "content"}) == metadata(new_section, {"title", "content"})
        for old_text, new_text in [(before["content"], after["content"])] + [
            (a["content"], b["content"])
            for a, b in zip(before["sections"], after["sections"], strict=True)
        ]:
            for pattern in (r"https?://\S+", r"\[S\d{2}(?:,\s*S\d{2})*\]",
                            r"\d{2}/\d{2}/\d{4}", r"0256 6533 888",
                            r"Chưa tìm thấy thông tin chính thức", r"Tư liệu lịch sử",
                            r"Chưa xác minh"):
                assert re.findall(pattern, old_text) == re.findall(pattern, new_text)

    courses = next(doc for doc in cleaned if doc["category"] == "courses")
    titles = [section["title"] for section in courses["sections"]]
    for expected in ("VSTEP", "chứng nhận năng lực ngoại ngữ của QNU", "IELTS", "APTIS",
                     "TOEIC", "TOEFL", "Tiếng Anh theo yêu cầu"):
        assert any(expected in (title or "") for title in titles)


def test_json_repeatability_and_original_files(tmp_path):
    paths = [INPUT, *(path for path in (ROOT / "data/raw").rglob("*") if path.is_file())]
    original_hashes = {path: hashlib.sha256(path.read_bytes()).digest() for path in paths}
    output = tmp_path / "cleaned_documents.json"
    report = tmp_path / "preprocessing_report.json"
    run_preprocessing(INPUT, output, report)
    first_output, first_report = output.read_bytes(), report.read_bytes()
    run_preprocessing(INPUT, output, report)
    assert (output.read_bytes(), report.read_bytes()) == (first_output, first_report)
    records = json.loads(first_output.decode("utf-8"))
    assert "Tiếng Anh theo yêu cầu" in first_output.decode("utf-8")
    assert preprocess_documents(records)[0] == records
    assert json.loads(first_report)["preserved_source_count"] == 7
    assert {path: hashlib.sha256(path.read_bytes()).digest() for path in paths} == original_hashes


def test_refuses_input_overwrite(tmp_path):
    with pytest.raises(ValueError, match="ba tệp riêng"):
        run_preprocessing(INPUT, INPUT, tmp_path / "report.json")
