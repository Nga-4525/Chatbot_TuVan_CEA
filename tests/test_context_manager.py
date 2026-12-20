"""Kiểm thử bổ sung ngữ cảnh bằng mã và tên chương trình."""

from src.context_manager import contextualize
from src.memory import ConversationMemory
from src.recommendation import load_catalog


def test_context_only_for_relevant_followups():
    memory = ConversationMemory()
    memory.set_active_course("vstep")
    catalog = load_catalog()
    follow = contextualize("Học phí bao nhiêu?", memory, catalog)
    assert follow.original_query == "Học phí bao nhiêu?" and "VSTEP" in follow.contextualized_query
    outside = contextualize("Đăng ký đổi mật khẩu Wi-Fi", memory, catalog)
    assert outside.original_query == outside.contextualized_query and not outside.course_ids
    changed = contextualize("Còn IELTS thì sao?", memory, catalog)
    assert changed.course_ids == ("ielts",) and "VSTEP" not in changed.contextualized_query


def test_pair_and_ambiguous_reference():
    memory = ConversationMemory()
    catalog = load_catalog()
    assert contextualize("Cái đó bao nhiêu?", memory, catalog).needs_clarification
    memory.comparison_courses = ("vstep", "qnu_certificate")
    result = contextualize("Hai chương trình này khác nhau thế nào?", memory, catalog)
    assert result.course_ids == memory.comparison_courses and "QNU" in result.contextualized_query
    assert contextualize("Học phí bao nhiêu?", memory, catalog).needs_clarification
