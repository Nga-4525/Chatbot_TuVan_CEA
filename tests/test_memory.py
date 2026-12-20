"""Kiểm tra bộ nhớ giới hạn, xóa dữ liệu và cách ly phiên."""

import pytest

from src.learner_profile import LearnerProfile
from src.memory import ConversationMemory, PendingQuestion, Turn


def test_profile_merge_forget_and_reset():
    memory = ConversationMemory()
    memory.update_profile(LearnerProfile(goal="Thi VSTEP", budget="2 triệu"))
    memory.update_profile(LearnerProfile(available_time="buoi toi"))
    assert memory.learner_profile.budget == "2 triệu"
    memory.add_turn(Turn("2 triệu", "2 triệu", "tuition", "insufficient_data"))
    memory.remember_recommendation({"budget": "2 triệu"})
    memory.forget("budget")
    assert memory.learner_profile.budget is None and memory.learner_profile.goal == "Thi VSTEP"
    assert not memory.history() and memory.last_recommendation is None
    memory.pending_question = PendingQuestion("certificate", "Cần giấy tờ nào?")
    memory.set_active_course("vstep")
    memory.reset()
    assert memory.learner_profile == LearnerProfile()
    assert memory.active_course is None and memory.pending_question is None


def test_history_bound_and_separate_sessions():
    first, second = ConversationMemory(2), ConversationMemory()
    assert first.session_id != second.session_id
    for i in range(5):
        first.add_turn(Turn(str(i), str(i), "unknown", "clarification_required"))
    assert [turn["original_query"] for turn in first.history()] == ["3", "4"]
    first.history()[0]["original_query"] = "Sửa bản sao"
    assert first.history()[0]["original_query"] == "3" and not second.history()
    with pytest.raises(ValueError):
        ConversationMemory(0)
