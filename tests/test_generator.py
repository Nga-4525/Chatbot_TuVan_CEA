"""Kiểm tra kết xuất offline và các chế độ Mock."""

import pytest

from src.generator import MockGenerator, TemplateGenerator
from src.prompt_builder import build_prompt
from test_prompt_builder import sample_chunk, sample_turn


def test_template_uses_fact_and_missing_information():
    prompt = build_prompt(sample_turn(), [sample_chunk()], fact_chunk_id="example")
    result = TemplateGenerator().generate(prompt)
    assert "Chưa tìm thấy thông tin chính thức" in result["answer"]
    assert "Chưa có thông tin chính thức để xác nhận học phí" in result["answer"]
    assert result["source_ids"] == ["S02"]
    assert "2 triệu" not in result["answer"]


def test_mock_can_return_invalid_payload_or_raise():
    assert MockGenerator("sai cấu trúc").generate(None) == "sai cấu trúc"
    with pytest.raises(RuntimeError):
        MockGenerator(error=RuntimeError()).generate(None)
