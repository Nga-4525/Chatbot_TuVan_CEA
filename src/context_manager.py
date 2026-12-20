"""Giải tham chiếu và nối hồ sơ phiên với bộ tư vấn hiện tại."""

from dataclasses import asdict, dataclass, replace
import re

from .domain_filter import filter_domain
from .intent_classifier import normalize_for_rules
from .learner_profile import B1, LearnerProfile, NEGATED, course_mentions, extract_profile
from .memory import PendingQuestion, Turn

CERTIFICATES = {"vstep", "qnu_certificate"}
SWITCH = re.compile(r"\b(?:chuyen sang|doi sang|thay bang|sang hoc)\b")
PAIR = re.compile(r"\b(?:hai|ca hai|2) (?:chuong trinh|khoa|lop)\b")
REFERENCE = re.compile(r"\b(?:cai do|cai nay|lop do|khoa do|chuong trinh do)\b")
AMBIGUOUS = re.compile(r"^(?:(?:the|con) )?(?:cai (?:do|nay)|no)(?: thi sao| bao nhieu)?$|^bao nhieu(?: vay| a)?$")
FOLLOWUP_INTENTS = {"tuition", "registration", "schedule", "recommendation"}
FIELDS = {
    "ngan sach": "budget", "trinh do": "current_level", "muc tieu": "goal",
    "chung chi": "target_certificate", "loai giay to": "target_certificate",
    "chuong trinh": "preferred_course", "thoi gian ranh": "available_time", "thoi han": "deadline",
}
FORGET = re.compile(r"^(?:hay |vui long )?(?:xoa|quen|bo) (?:thong tin )?(.+)$")
RESET = {"xoa bo nho", "xoa toan bo bo nho", "bat dau lai", "xoa lich su va ho so"}


@dataclass(frozen=True)
class ContextQuery:
    original_query: str
    contextualized_query: str
    course_ids: tuple = ()
    needs_clarification: bool = False


def contextualize(query, memory, catalog):
    """Thêm tên chương trình đã biết khi lượt mới tham chiếu đến nó."""
    decision = filter_domain(query)
    if decision.domain in {"greeting", "out_of_scope"}:
        return ContextQuery(query, query)
    text = normalize_for_rules(query)
    switch = SWITCH.search(text)
    # Sau cụm chuyển hướng, chỉ phần mục tiêu mới được dùng để chọn chương trình.
    names = tuple(course_mentions(text[switch.end():] if switch else query))
    if names:
        return ContextQuery(query, query, names, bool(NEGATED.search(text) and not switch))
    if memory.pending_question and memory.pending_question.kind == "certificate" and text in {
        "qnu", "chung nhan qnu", "chung nhan cua truong"
    }:
        return ContextQuery(query, f"{query} ({catalog['qnu_certificate']['course_name']})",
                            ("qnu_certificate",))

    if PAIR.search(text):
        if memory.comparison_courses:
            return ContextQuery(query, query + " (" + " và ".join(
                catalog[key]["course_name"] for key in memory.comparison_courses) + ")",
                memory.comparison_courses)
        return ContextQuery(query, query, needs_clarification=True)
    changes = extract_profile(query)
    if changes.goal and changes.goal != memory.learner_profile.goal:
        return ContextQuery(query, query)
    follows = (decision.intent in FOLLOWUP_INTENTS
               or filter_domain(query, {"active_course": memory.active_course}).intent == "course_info"
               or any(value is not None for value in asdict(changes).values())
               or bool(REFERENCE.search(text)))
    if AMBIGUOUS.fullmatch(text):
        if memory.active_course and memory.last_intent == "tuition" and "bao nhieu" in text:
            return ContextQuery(query, f"Học phí chương trình {catalog[memory.active_course]['course_name']}? ({query})",
                                (memory.active_course,))
        return ContextQuery(query, query, needs_clarification=True)
    if memory.active_course and follows:
        return ContextQuery(query, f"{query} ({catalog[memory.active_course]['course_name']})",
                            (memory.active_course,))
    if memory.comparison_courses and follows:
        return ContextQuery(query, query, needs_clarification=True)
    return ContextQuery(query, query)


def apply_profile(query, context, memory):
    """Gộp dữ kiện mới và dọn mục tiêu cũ khi người dùng chuyển chương trình."""
    text = normalize_for_rules(query)
    switch = SWITCH.search(text)
    changes = extract_profile(text[switch.end():] if switch else query)
    if switch:
        # Dùng câu gốc để giữ cách viết số tiền, ngày tháng và các ràng buộc mới.
        full = extract_profile(query)
        changes = replace(changes, budget=full.budget, available_time=full.available_time,
                          current_level=full.current_level, deadline=full.deadline)
    named = bool(course_mentions(query)) or bool(
        memory.pending_question and memory.pending_question.kind == "certificate"
        and context.course_ids == ("qnu_certificate",)
    )
    if named and len(context.course_ids) == 1:
        course = context.course_ids[0]
        previous = memory.active_course or memory.learner_profile.preferred_course
        resolve_certificate = (memory.pending_question is not None
                               and memory.pending_question.kind == "certificate"
                               and course in CERTIFICATES)
        if (previous and previous != course) or switch:
            memory.learner_profile = replace(memory.learner_profile, goal=None,
                                             target_certificate=None, preferred_course=None)
        if changes.target_certificate != course:
            changes = replace(changes, target_certificate=None)
        if resolve_certificate:
            changes = replace(changes, target_certificate=course)
        if course in CERTIFICATES and changes.goal is None and re.search(r"\b(?:muon|can) thi\b", text):
            changes = replace(changes, goal="Thi VSTEP" if course == "vstep" else "Thi lấy chứng nhận của QNU")
        memory.set_active_course(course)
        changes = replace(changes, preferred_course=course)
    elif named and len(context.course_ids) > 1:
        memory.set_active_course(None)
        memory.comparison_courses = context.course_ids
    elif changes.goal and changes.goal != memory.learner_profile.goal:
        memory.set_active_course(None)
        memory.learner_profile = replace(memory.learner_profile, target_certificate=None, preferred_course=None)
    memory.update_profile(changes)
    return changes


class ConversationManager:
    """Điều phối một lượt, giữ bằng chứng tách biệt với hồ sơ học viên."""

    def __init__(self, advisor):
        """Dùng chung một bộ tư vấn đã tải chỉ mục giữa các phiên."""
        self.advisor = advisor

    def respond(self, query, memory):
        """Xử lý lệnh, làm rõ hoặc tư vấn rồi cập nhật trạng thái phiên."""
        text = normalize_for_rules(query)
        delete = FORGET.fullmatch(text)
        field = FIELDS.get(delete[1]) if delete else None
        command = query.strip().casefold()
        if command.startswith("/forget "):
            candidate = command.partition(" ")[2].strip()
            field = candidate if candidate in asdict(LearnerProfile()) else None
        if command == "/reset" or text in RESET:
            memory.reset()
            return self.response(memory, ContextQuery(query, query), "reset",
                                 message="Đã xóa bộ nhớ của phiên.")
        if field:
            memory.forget(field)
            return self.response(memory, ContextQuery(query, query), "forgotten",
                                 message=f"Đã xóa {field} và các lượt có thể lưu lại giá trị cũ.")

        context = contextualize(query, memory, self.advisor.catalog)
        decision = filter_domain(context.contextualized_query)
        if decision.domain in {"out_of_scope", "greeting"}:
            answer = self.response(memory, context, decision.domain, intent=decision.intent,
                                   message=decision.message)
        elif (context.needs_clarification
              or (decision.domain == "unknown" and not context.course_ids and not B1.search(text)
                  and extract_profile(query) == LearnerProfile())):
            memory.update_profile(extract_profile(query))
            question = "Bạn muốn hỏi thông tin gì và về chương trình nào?"
            if memory.pending_question is None or context.needs_clarification:
                memory.pending_question = PendingQuestion("reference", question)
            answer = self.response(memory, context, "clarification_required", message=question)
        else:
            changes = apply_profile(query, context, memory)
            # Dùng hồ sơ phiên cho định hướng tổng quát; câu hỏi một trường dùng dữ kiện lượt đó.
            focused = decision.intent in {"tuition", "registration", "schedule", "contact"}
            profile = changes if focused else memory.learner_profile
            result = self.advisor.recommend(context.contextualized_query, profile=profile,
                                            course_ids=context.course_ids or None)
            rules = {rule["id"] for rule in result["matched_rules"]}
            questions = result["clarification_questions"]
            if questions:
                kind = "certificate" if "R03" in rules else "goal"
                memory.pending_question = PendingQuestion(kind, questions[0])
            else:
                memory.pending_question = None
            memory.remember_recommendation(result)
            answer = self.response(memory, context, result["status"], intent=result["intent"],
                                   recommendation=result)
        memory.last_intent = answer["intent"]
        memory.add_turn(Turn(query, context.contextualized_query, answer["intent"], answer["status"]))
        return answer

    @staticmethod
    def response(memory, context, status, *, intent="unknown", message=None, recommendation=None):
        """Đóng gói câu gốc, câu đã bổ sung ngữ cảnh và ảnh chụp hồ sơ."""
        return {
            **asdict(context), "session_id": memory.session_id, "status": status, "intent": intent,
            "message": message, "learner_profile": asdict(memory.learner_profile),
            "active_course": memory.active_course, "comparison_courses": list(memory.comparison_courses),
            "pending_question": asdict(memory.pending_question) if memory.pending_question else None,
            "recommendation": recommendation,
        }
