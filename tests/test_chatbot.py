"""Kiểm tra Core AI thống nhất và bộ nhớ qua nhiều lượt."""

from hashlib import sha256
from unittest.mock import Mock

import pytest

from src.chatbot import Chatbot
from src.generator import MockGenerator
from src.indexer import ROOT


@pytest.fixture(scope="module")
def bot():
    return Chatbot()


def test_special_routes_avoid_adapter_and_retrieval(bot, monkeypatch):
    adapter = Mock()
    retriever = Mock(return_value=[])
    monkeypatch.setattr(bot.advisor.retriever, "retrieve", retriever)
    guarded = Chatbot(adapter, advisor=bot.advisor)
    session = guarded.new_session()
    for query, expected in (("Xin chào!", "greeting"), ("Đổi mật khẩu Wi-Fi", "out_of_scope"),
                            ("Cái đó bao nhiêu?", "clarification_required"), ("Tôi cần B1", "clarification_required")):
        assert guarded.respond(query, session)["status"] == expected
    adapter.generate.assert_not_called()
    # B1 có đoạn làm rõ đã kiểm chứng; Advisor có thể lấy đúng bằng chứng trong lượt đó.
    assert retriever.call_count <= 1


def test_multi_turn_and_separate_memories(bot):
    a, b = bot.new_session(), bot.new_session()
    first = bot.respond("Tôi cần chứng chỉ VSTEP.", a)
    other = bot.respond("Tôi cần chứng nhận năng lực ngoại ngữ của QNU.", b)
    assert [row["course_id"] for row in first["recommended_courses"]] == ["vstep"]
    assert [row["course_id"] for row in other["recommended_courses"]] == ["qnu_certificate"]
    result = bot.respond("Học phí bao nhiêu?", a, debug=True)
    assert "VSTEP" in result["answer"] and "tuition" in result["missing_information"]
    assert len(a.history()) == 2 and len(b.history()) == 1
    assert b.active_course == "qnu_certificate" and result["debug"]["validation_errors"] == []
    assert all(source["url"].startswith("https://") for source in result["sources"])


@pytest.mark.parametrize("adapter", [MockGenerator({"answer": "1 triệu"}),
                                     MockGenerator(error=RuntimeError("lỗi ví dụ"))])
def test_bad_adapter_fallback_commits_once(bot, adapter):
    guarded = Chatbot(adapter, advisor=bot.advisor)
    session = guarded.new_session()
    result = guarded.respond("Học phí VSTEP bao nhiêu?", session, debug=True)
    assert "1 triệu" not in result["answer"] and "tuition" in result["missing_information"]
    assert result["debug"]["validation_errors"] and len(session.history()) == 1


def test_facts_and_unchanged_assets(bot):
    paths = [path for directory in ("raw", "processed", "index")
             for path in (ROOT / "data" / directory).rglob("*") if path.is_file()]
    before = {path: sha256(path.read_bytes()).digest() for path in paths}
    session = bot.new_session()
    contact = bot.respond("Liên hệ Trung tâm bằng cách nào?", session)
    assert contact["status"] == session.history()[0]["status"] == "answered"
    assert "0256 6533 888" in contact["answer"] and "debug" not in contact
    bot.respond("VSTEP", session)
    registration = bot.respond("Đăng ký ở đâu?", session)
    assert "Phòng 109" in registration["answer"]
    assert before == {path: sha256(path.read_bytes()).digest() for path in paths}
