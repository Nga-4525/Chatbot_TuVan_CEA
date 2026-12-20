"""Kiểm tra lỗi cấu trúc, nguồn và khẳng định chưa xác minh."""

from src.generator import TemplateGenerator
from src.prompt_builder import build_prompt
from src.response_validator import validate_response
from test_prompt_builder import sample_chunk, sample_turn


def test_validate_detects_sources_and_unsupported_content():
    prompt = build_prompt(sample_turn(), [sample_chunk()], fact_chunk_id="example")
    reference = TemplateGenerator().generate(prompt)
    assert not validate_response(reference, prompt, reference)
    altered = {**reference, "answer": "Lịch học tối thứ hai [S99].", "source_ids": ["S99"]}
    assert set(validate_response(altered, prompt, reference)) >= {
        "invalid_source", "unverified_answer_text"
    }
    assert validate_response({"answer": ""}, prompt, reference) == ["invalid_structure"]


def test_validate_detects_removed_limits_and_changed_verification():
    prompt = build_prompt(sample_turn(), [sample_chunk()], fact_chunk_id="example")
    reference = TemplateGenerator().generate(prompt)
    altered = {**reference, "missing_information": [],
               "course_states": {"vstep": ["verified", "open"]}}
    assert set(validate_response(altered, prompt, reference)) >= {
        "missing_information_changed", "course_verification_changed"
    }
