"""Định tuyến câu hỏi trước khi gọi Retriever."""

from dataclasses import dataclass

from .intent_classifier import classify_intent

MESSAGES = {
    "greeting": "Chào bạn! Bạn muốn tìm hiểu khóa học tiếng Anh nào tại Trung tâm Ngoại ngữ QNU?",
    "out_of_scope": "Câu hỏi này nằm ngoài phạm vi tư vấn khóa học tiếng Anh của Trung tâm Ngoại ngữ QNU.",
    "unknown": "Bạn muốn hỏi về khóa học nào, hay cần thông tin về học phí, lịch học hoặc đăng ký?",
}


@dataclass(frozen=True)
class DomainDecision:
    intent: str
    domain: str
    allow_retrieval: bool
    message: str | None = None


def filter_domain(query, context=None):
    """Chuyển intent thành quyết định truy xuất, chào, từ chối hoặc hỏi làm rõ."""
    intent = classify_intent(query, context)
    if intent in MESSAGES:
        return DomainDecision(intent, intent, False, MESSAGES[intent])
    return DomainDecision(intent, "in_scope", True)


def retrieve_filtered(retriever, query, *, context=None, **options):
    """Chỉ gọi Retriever khi phạm vi phù hợp. Giữ nguyên câu hỏi và kết quả."""
    decision = filter_domain(query, context)
    return decision, retriever.retrieve(query, **options) if decision.allow_retrieval else []
