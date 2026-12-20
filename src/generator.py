"""Hợp đồng bộ sinh và cách kết xuất câu trả lời bằng Python thuần."""

from typing import Protocol

from .prompt_builder import Prompt

MISSING_LABELS = {
    "entry_level": "trình độ đầu vào", "expected_outcome": "chuẩn đầu ra",
    "tuition": "học phí", "duration": "thời lượng theo đợt", "schedule": "lịch học hoặc lịch khai giảng",
    "enrollment_status": "tình trạng mở lớp hoặc nhận hồ sơ",
    "deadline_feasibility": "khả năng đáp ứng thời hạn bạn nêu",
}


class Generator(Protocol):
    """Adapter tương lai nhận Prompt và trả một dict theo hợp đồng hiện tại."""

    def generate(self, prompt: Prompt) -> dict:
        """Sinh câu trả lời cùng mã nguồn, trạng thái và danh sách dữ liệu thiếu."""
        ...


class TemplateGenerator:
    """Dùng dữ kiện đã chọn và kết quả tư vấn để ghép câu trả lời offline."""

    def generate(self, prompt):
        data = prompt.data
        rec = data["recommendation"]
        chunks = data["retrieved_chunks"]
        fact = next((chunk for chunk in chunks if chunk["chunk_id"] == data["fact_chunk_id"]), None)
        paragraphs = []
        used = {}
        supported_courses = []
        if data["message"]:
            paragraphs.append(data["message"])
        if fact:
            paragraphs.append(fact["content"].partition("\n")[2].strip())
            used.update((source["id"], source) for source in fact["sources"])
        if data["status"] != "answered":
            for course in rec["courses"]:
                matches = [chunk for chunk in chunks
                           if (chunk["section_title"] or "").endswith(course["course_name"])]
                if not matches:
                    continue
                supported_courses.append(course)
                if course["role"] == "orientation":
                    paragraphs.append(f"Bạn có thể tìm hiểu chương trình {course['course_name']}. "
                                      + (course["goal"] or ""))
                else:
                    paragraphs.append(f"{course['course_name']} có tên trong danh mục của Trung tâm. "
                                      "Thông tin hiện có chỉ đủ để giới thiệu nhóm này.")
                for chunk in matches:
                    used.update((source["id"], source) for source in chunk["sources"])
        if not fact and not supported_courses and data["status"] not in {"answered", "greeting", "out_of_scope",
                                                                           "reset", "forgotten"}:
            for chunk in chunks:
                used.update((source["id"], source) for source in chunk["sources"])
        if data["missing_information"]:
            labels = [MISSING_LABELS.get(key, key) for key in data["missing_information"]]
            paragraphs.append("Chưa có thông tin chính thức để xác nhận " + ", ".join(labels) + ".")
        paragraphs.extend(data["clarification_questions"])
        if not paragraphs:
            paragraphs.append("Tôi chưa tìm thấy đoạn tài liệu đủ căn cứ để trả lời câu hỏi này.")
        return {
            "answer": "\n\n".join(dict.fromkeys(paragraphs)),
            "source_ids": list(used),
            "missing_information": list(data["missing_information"]),
            "course_states": {course["course_id"]: [course["verification_status"], course["enrollment_status"]]
                              for course in rec["courses"]},
        }


class MockGenerator:
    """Trả dữ liệu mẫu hoặc ném lỗi để kiểm thử cách Core xử lý adapter."""

    def __init__(self, response=None, *, error=None):
        self.response = response
        self.error = error

    def generate(self, prompt):
        if self.error is not None:
            raise self.error
        return self.response
