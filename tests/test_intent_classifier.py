"""Kiểm thử luật bằng tập phát triển và các ví dụ ngữ cảnh nhỏ."""

import json
from pathlib import Path

import pytest

from src.intent_classifier import classify_intent, normalize_for_rules

QUESTIONS = Path(__file__).with_name("domain_questions.json")
DEVELOPMENT = [item for item in json.loads(QUESTIONS.read_text(encoding="utf-8"))
               if item["split"] == "development"]


@pytest.mark.parametrize("item", DEVELOPMENT, ids=[item["id"] for item in DEVELOPMENT])
def test_design_examples(item):
    assert classify_intent(item["question"]) == item["intent"]


def test_normalization_and_optional_context():
    assert normalize_for_rules("  ĐĂNG\tKÝ,   học!") == "dang ky hoc"
    assert classify_intent("Đầu vào thế nào?") == "unknown"
    context = {"active_course": "VSTEP"}
    assert classify_intent("Đầu vào thế nào?", context) == "course_info"
    assert classify_intent("Bao giờ?", context) == "course_info"
    assert classify_intent("Mat khau Wi-Fi?", context) == "out_of_scope"
    assert classify_intent("Đầu vào thế nào?", {"active_course": "không rõ"}) == "unknown"
