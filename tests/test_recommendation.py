"""Kiểm tra luật trên tập phát triển và xác nhận đường dẫn nguồn."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from src.recommendation import CourseAdvisor, UNVERIFIED
from src.retriever import Retriever

QUESTIONS = Path(__file__).with_name("recommendation_questions.json")
CASES = json.loads(QUESTIONS.read_text(encoding="utf-8"))
DEVELOPMENT = [case for case in CASES if case["split"] == "development"]


@pytest.fixture(scope="module")
def advisor():
    return CourseAdvisor(Retriever(trusted=True))


@pytest.mark.parametrize("case", DEVELOPMENT, ids=[case["id"] for case in DEVELOPMENT])
def test_development_rules(advisor, case):
    result = advisor.recommend(case["query"])
    assert result["status"] == case["expected_status"]
    assert [course["course_id"] for course in result["recommended_courses"]] == case["expected_courses"]
    assert set(case["expected_rules"]) <= {rule["id"] for rule in result["matched_rules"]}
    assert set(case["expected_missing"]) <= set(result["missing_information"])


def test_catalog_distinguishes_programs_and_groups(advisor):
    catalog = advisor.catalog
    assert len(catalog) == 7
    assert sum(course["course_type"] == "preparation_program" for course in catalog.values()) == 2
    for course in catalog.values():
        assert all(course[field] is None for field in UNVERIFIED)
        assert course["enrollment_status"] == "unknown"
    assert catalog["vstep"]["duration_reference"]["source_ids"] == ["S05"]
    assert advisor.recommend("Em muốn học APTIS")["recommended_courses"][0]["role"] == "listed_group"


def test_evidence_fallback_and_domain_guard():
    index = Retriever(trusted=True)
    mock = Mock(metadata=index.metadata)
    mock.retrieve.return_value = []
    advisor = CourseAdvisor(mock)
    assert advisor.recommend("Đổi mật khẩu Wi-Fi")["status"] == "out_of_scope"
    mock.retrieve.assert_not_called()
    result = advisor.recommend("Tôi cần chứng chỉ VSTEP")
    mock.retrieve.assert_called_once()
    assert result["status"] == "recommended" and "S02" in result["source_ids"]
    assert all(chunk["evidence_method"] == "verified_chunk_id" and chunk["similarity_score"] is None
               for chunk in result["evidence_chunks"])
    assert result["recommended_courses"][0]["enrollment_status"] == "unknown"


def test_multiple_options_and_no_unsupported_matching(advisor):
    result = advisor.recommend("So sánh VSTEP và chứng nhận QNU, tôi rảnh buổi tối.")
    assert result["status"] == "insufficient_data"
    assert {course["course_id"] for course in result["recommended_courses"]} == {"vstep", "qnu_certificate"}
    assert "schedule" in result["missing_information"]
    assert all(course["schedule"] is None for course in result["recommended_courses"])


def test_holdout_is_separate():
    assert 30 <= len(CASES) <= 40
    assert len({case["query"] for case in CASES}) == len(CASES)
    assert {case["split"] for case in CASES} == {"development", "holdout"}
