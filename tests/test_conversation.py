"""Kiểm tra tích hợp nhiều lượt trên tập phát triển."""

import json
from pathlib import Path

import pytest

from conversation_demo import check_turn
from src.context_manager import ConversationManager
from src.memory import ConversationMemory
from src.recommendation import CourseAdvisor
from src.retriever import Retriever

QUESTIONS = Path(__file__).with_name("conversation_questions.json")
CASES = json.loads(QUESTIONS.read_text(encoding="utf-8"))
DEVELOPMENT = [case for case in CASES if case["split"] == "development"]


@pytest.fixture(scope="module")
def manager():
    return ConversationManager(CourseAdvisor(Retriever(trusted=True)))


@pytest.mark.parametrize("scenario", DEVELOPMENT, ids=[case["id"] for case in DEVELOPMENT])
def test_development_scenario(manager, scenario):
    memory = ConversationMemory(scenario["max_turns"])
    for turn in scenario["turns"]:
        answer = manager.respond(turn["query"], memory)
        checks = check_turn(answer, memory, turn["expected"])
        assert checks and all(checks.values()), (turn["query"], checks, answer)


def test_followup_keeps_original_source_and_isolates_sessions(manager):
    first, other = ConversationMemory(), ConversationMemory()
    manager.respond("Tôi cần chứng chỉ VSTEP", first)
    manager.respond("TOEFL", other)
    result = manager.respond("Học phí bao nhiêu?", first)
    assert result["active_course"] == "vstep" and other.active_course == "toefl"
    assert "S02" in result["recommendation"]["source_ids"]
    assert "tuition" in result["recommendation"]["missing_information"]
    assert all(course["tuition"] is None for course in result["recommendation"]["recommended_courses"])


def test_unknown_does_not_recommend_old_program(manager):
    memory = ConversationMemory()
    manager.respond("Tôi cần chứng chỉ VSTEP", memory)
    answer = manager.respond("Cho mình hỏi chút được không?", memory)
    assert answer["status"] == "clarification_required" and answer["recommendation"] is None
    assert memory.active_course == "vstep"
