"""Kiểm tra nội dung, quyền riêng tư và giới hạn prompt."""

from src.prompt_builder import build_prompt


def sample_turn():
    return {
        "original_query": "Học phí bao nhiêu? Email của tôi a@example.com",
        "contextualized_query": "Học phí VSTEP bao nhiêu?",
        "intent": "tuition", "status": "insufficient_data", "active_course": "vstep",
        "learner_profile": {"name": "Tên riêng", "preferred_course": "vstep", "budget": "2 triệu"},
        "recommendation": {"missing_information": ["tuition"], "recommended_courses": []},
    }


def sample_chunk(text="Mục học phí\nChưa tìm thấy thông tin chính thức. [S02]"):
    return {"chunk_id": "example", "section_title": "Mục học phí", "content": text,
            "source_ids": ["S02"], "sources": [{"id": "S02", "title": "QNU",
                                                "url": "https://qnu.edu.vn/"}]}


def test_prompt_keeps_context_sources_and_missing_without_contact_details():
    prompt = build_prompt(sample_turn(), [sample_chunk()], fact_chunk_id="example")
    text = prompt.render()
    assert "Học phí bao nhiêu?" in text and "Học phí VSTEP bao nhiêu?" in text
    assert "S02" in text and "https://qnu.edu.vn/" in text and "tuition" in text
    assert "a@example.com" not in text and "Tên riêng" not in text
    assert prompt.data["conversation_context"]["active_course"] == "vstep"
    assert "không có quyền thay đổi" in prompt.system


def test_prompt_budget_drops_whole_chunks():
    prompt = build_prompt(sample_turn(), [sample_chunk(), {**sample_chunk("a" * 6000),
                                                           "chunk_id": "large"}],
                          max_chars=4000)
    assert len(prompt.render()) <= 4000
    assert [chunk["chunk_id"] for chunk in prompt.data["retrieved_chunks"]] == ["example"]
    assert prompt.data["missing_information"] == ["tuition"]
