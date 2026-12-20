"""Kết nối điều phối hội thoại với bộ xây prompt và bộ sinh offline."""

from copy import deepcopy
from dataclasses import replace
from time import perf_counter

from .context_manager import ConversationManager
from .generator import Generator, TemplateGenerator
from .indexer import CHUNKS, INDEX, build_index
from .intent_classifier import normalize_for_rules
from .memory import ConversationMemory
from .prompt_builder import Prompt, build_prompt
from .recommendation import FAQ, CourseAdvisor
from .response_validator import validate_response
from .retriever import Retriever


def select_fact(turn, advisor):
    """Chọn đúng mục FAQ đã kiểm chứng cho một số intent có dữ kiện trực tiếp."""
    result = turn.get("recommendation")
    if result is None:
        return None
    intent = turn["intent"]
    courses = result["recommended_courses"]
    ids = {course["course_id"] for course in courses}
    text = normalize_for_rules(turn["original_query"])
    number = {"course_list": "002", "contact": "011", "tuition": "008"}.get(intent)
    if intent == "registration" and not ids - {"vstep", "qnu_certificate"}:
        number = "006" if any(word in text for word in ("ho so", "truc tuyen", "qua mang")) else "005"
    if intent == "comparison" and ids == {"vstep", "qnu_certificate"} and set(result["missing_information"]) <= {"enrollment_status"}:
        number = "003"
    if intent == "schedule" and not ids - {"vstep", "qnu_certificate"}:
        if "bao lau" in text or "thoi luong" in text:
            number = "007"
        elif "ngay thi" in text and "khai giang" in text:
            number = "010"
    return advisor.chunks.get(f"{FAQ}#s{number}:c000") if number else None


def load_default_retriever(index_dir=INDEX, chunks_path=CHUNKS):
    """Khôi phục chỉ mục cục bộ một lần nếu thiếu hoặc không còn đồng bộ."""
    try:
        return Retriever(index_dir, chunks_path=chunks_path, trusted=True)
    except (FileNotFoundError, ValueError, KeyError):
        build_index(chunks_path, index_dir)
        return Retriever(index_dir, chunks_path=chunks_path, trusted=True)


class Chatbot:
    """Chia sẻ chỉ mục giữa các phiên và chỉ chốt trạng thái một lần mỗi lượt."""

    def __init__(self, generator: Generator | None = None, *, advisor=None, max_prompt_chars=12000):
        """Tải Retriever một lần hoặc dùng Advisor đã được cung cấp để kiểm thử."""
        self.advisor = advisor if advisor is not None else CourseAdvisor(load_default_retriever())
        self.manager = ConversationManager(self.advisor)
        self.template = TemplateGenerator()
        self.generator = generator if generator is not None else self.template
        self.max_prompt_chars = max_prompt_chars

    def new_session(self, max_turns=10):
        """Tạo bộ nhớ riêng, không giữ các phiên cũ trong đối tượng Chatbot."""
        return ConversationMemory(max_turns)

    def respond(self, query, memory, *, debug=False):
        """Chuẩn bị lượt, kiểm tra bộ sinh và chốt phản hồi cuối cùng vào phiên."""
        started = perf_counter()
        draft = memory.draft()
        turn = self.manager.respond(query, draft)
        result = turn["recommendation"] or {}
        fact = select_fact(turn, self.advisor)
        if fact and (turn["intent"] in {"course_list", "contact"}
                     or (turn["intent"] == "registration" and turn["status"] == "clarification_required")):
            turn["status"] = "answered"
            turn["recommendation"] = {**result, "clarification_questions": []}
            result = turn["recommendation"]
            # Giữ trạng thái hiển thị và lịch sử đồng nhất mà không thêm lượt mới.
            draft.conversation_history[-1] = replace(draft.conversation_history[-1], status="answered")
            draft.pending_question = None
        evidence = {chunk["chunk_id"]: chunk for chunk in ([fact] if fact else []) + result.get("evidence_chunks", [])}
        prompt = build_prompt(turn, evidence.values(), fact_chunk_id=fact["chunk_id"] if fact else None,
                              max_chars=self.max_prompt_chars)
        reference = self.template.generate(prompt)
        errors = validate_response(reference, prompt, reference)
        generated = reference
        # Nhánh gián tiếp như chào hoặc hỏi làm rõ không gọi adapter.
        if errors:
            safe = Prompt(prompt.system, {**prompt.data, "retrieved_chunks": [], "fact_chunk_id": None})
            generated = self.template.generate(safe)
        elif self.generator is not self.template and turn["status"] in {"answered", "recommended", "insufficient_data"}:
            try:
                generated = self.generator.generate(deepcopy(prompt))
                errors = validate_response(generated, prompt, reference)
            except Exception as error:
                errors = [f"generator_error:{type(error).__name__}"]
            if errors:
                generated = reference

        included = [evidence[row["chunk_id"]] for row in prompt.data["retrieved_chunks"]]
        sources = {source["id"]: source for chunk in included for source in chunk["sources"]}
        courses = [
            course for course in result.get("recommended_courses", [])
            if turn["status"] != "answered" and generated["source_ids"] and
            any((chunk["section_title"] or "").endswith(course["course_name"]) for chunk in included)
        ]
        response = {
            "answer": generated["answer"], "intent": turn["intent"], "status": turn["status"],
            "recommended_courses": courses, "reasons": result.get("reasons", []),
            "missing_information": generated["missing_information"],
            "clarification_questions": result.get("clarification_questions", []),
            "source_ids": generated["source_ids"], "sources": [sources[key] for key in generated["source_ids"]],
            "processing_time_ms": (perf_counter() - started) * 1000,
        }
        if debug:
            response["debug"] = {"prompt": prompt.render(), "chunk_ids": list(evidence),
                                 "prompt_chunk_ids": [row["chunk_id"] for row in included],
                                 "rule_ids": prompt.data["recommendation"]["rule_ids"],
                                 "context": prompt.data["conversation_context"],
                                 "validation_errors": errors}
        memory.commit(draft)
        return deepcopy(response)
