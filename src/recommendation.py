"""Định hướng chương trình theo mục tiêu và kiểm tra căn cứ từ chỉ mục."""

from dataclasses import asdict
import json
from pathlib import Path
import re

from .domain_filter import filter_domain
from .intent_classifier import normalize_for_rules
from .learner_profile import B1, NEGATED, course_mentions, extract_profile

CATALOG = Path(__file__).resolve().parents[1] / "data/processed/course_catalog.json"
FAQ = "center_info/Cau_hoi_thuong_gap.docx"
COURSE_RULES = dict(zip(("vstep", "qnu_certificate", "ielts", "aptis", "toeic", "toefl",
                         "tailored_english"), ("R01", "R02", "R04", "R05", "R06", "R07", "R08")))
RULES = {
    "R01": ("Mục tiêu hoặc chương trình quan tâm là VSTEP.",
            "Định hướng chương trình chuẩn bị thi chứng chỉ VSTEP.", ("S02",)),
    "R02": ("Cần chứng nhận của QNU hoặc quan tâm chương trình tương ứng.",
            "Định hướng chương trình chuẩn bị thi chứng nhận do QNU cấp.", ("S02",)),
    "R03": ("Nêu B1 mà chưa rõ loại giấy tờ.",
            "Cần xác định loại giấy tờ mà nơi tiếp nhận yêu cầu.", ("S02",)),
    "R04": ("Quan tâm IELTS.", "IELTS có tên trong danh mục của Trung tâm.", ("S01",)),
    "R05": ("Quan tâm APTIS.", "APTIS có tên trong danh mục của Trung tâm.", ("S01",)),
    "R06": ("Quan tâm TOEIC.", "TOEIC có tên trong danh mục của Trung tâm.", ("S01",)),
    "R07": ("Quan tâm TOEFL.", "TOEFL có tên trong danh mục của Trung tâm.", ("S01",)),
    "R08": ("Muốn học theo nhu cầu riêng.",
            "Tiếng Anh theo yêu cầu có tên trong danh mục và cần tìm hiểu thêm.", ("S01",)),
    "R09": ("Mục tiêu hoặc lựa chọn còn mơ hồ.", "Cần người học xác nhận mục tiêu.", ()),
    "R10": ("Yêu cầu chọn theo chi phí hoặc hỏi học phí.",
            "Chưa có học phí theo lớp để đối chiếu ngân sách hay so sánh.", ()),
    "R11": ("Cần đối chiếu lịch, đầu vào, đầu ra, thời lượng hoặc hạn cá nhân.",
            "Chưa có dữ liệu theo lớp để xác nhận các ràng buộc đã nêu.", ()),
    "R12": ("Quan tâm chương trình cụ thể hoặc hỏi lớp đang nhận hồ sơ.",
            "Tình trạng mở lớp hoặc nhận hồ sơ chưa được xác minh.", ()),
}
RULE_FAQ = {"R03": ("003",), "R10": ("008",), "R11": ("007", "009"), "R12": ("004",)}
UNVERIFIED = ("entry_level", "expected_outcome", "tuition", "duration", "schedule")
ENROLLMENT = re.compile(r"\b(?:dang tuyen|con (?:tuyen|nhan)|dang (?:mo|nhan)|"
                        r"co lop .+ khong|nhan (?:dang ky|hoc vien|ghi danh)|tuyen sinh)\b")
BUDGET = re.compile(r"\b(?:hoc phi|tien hoc|ngan sach|chi phi|re nhat|gia re|re hon|it tien)\b")
TIMING = re.compile(r"\b(?:lich hoc|lich khai giang|khai giang|buoi toi|cuoi tuan|"
                    r"thoi luong|bao lau|kip han|hoc thu may|hoc (?:vao |toi )?thu may)\b")
LEVEL = re.compile(r"\b(?:dau vao|dau ra|mat goc|tieng anh yeu|trinh do|trinh do hien tai)\b")


def load_catalog(path=CATALOG):
    """Đọc bảy mục đã được tổng hợp từ bộ tài liệu hiện có."""
    rows = json.loads(path.read_text(encoding="utf-8"))
    catalog = {row["course_id"]: row for row in rows}
    if len(rows) != len(catalog) or set(catalog) != set(COURSE_RULES):
        raise ValueError("Danh mục thiếu hoặc trùng mã chương trình.")
    return catalog


class CourseAdvisor:
    """Dùng chung Retriever đã tải và ánh xạ bằng chứng đã kiểm tra."""

    def __init__(self, retriever, catalog_path=CATALOG):
        """Kiểm tra mỗi chương trình có mục nguồn trùng với dữ liệu đã lập chỉ mục."""
        self.retriever = retriever
        self.catalog = load_catalog(catalog_path)
        self.chunks = {row["chunk_id"]: {k: v for k, v in row.items()
                                       if k not in ("search_text", "row_index")}
                       for row in retriever.metadata["rows"]}
        for course in self.catalog.values():
            rows = [self.chunks[key] for key in course["evidence_chunk_ids"]]
            sources = {source["id"]: source for row in rows for source in row["sources"]}
            if (not rows or any(not row["section_title"].endswith(course["course_name"]) for row in rows)
                    or any(course[field] is not None and not any(
                        course[field] in row["content"] for row in rows
                    ) for field in ("goal", "target_audience"))
                    or [source["id"] for source in course["sources"]] != course["source_ids"]
                    or any(sources.get(source["id"]) != source for source in course["sources"])
                    or any(course[field] is not None for field in UNVERIFIED)
                    or course["enrollment_status"] != "unknown"):
                raise ValueError(f"Bằng chứng danh mục không khớp: {course['course_id']}")

    def evidence(self, query, selected, rule_ids):
        """Thử Top-K, giới hạn về các mục đã kiểm chứng, rồi bổ sung theo ID."""
        ids = list(dict.fromkeys(
            [key for course in selected for key in course["evidence_chunk_ids"]]
            + [f"{FAQ}#s{number}:c000" for rule in rule_ids for number in RULE_FAQ.get(rule, ())]
        ))
        if not ids:
            return []
        hits = {row["chunk_id"]: row for row in self.retriever.retrieve(query)
                if row["chunk_id"] in ids}
        return [
            {**self.chunks[key], "evidence_method": "retrieval" if key in hits else "verified_chunk_id",
             "similarity_score": hits[key]["similarity_score"] if key in hits else None}
            for key in ids
        ]

    def recommend(self, query, *, profile=None, course_ids=None):
        """Áp luật với hồ sơ và mã chương trình tùy chọn đã giải từ hội thoại."""
        decision = filter_domain(query)
        profile = profile if profile is not None else extract_profile(query)
        text = normalize_for_rules(query)
        result = {
            "status": "clarification_required", "intent": decision.intent,
            "learner_profile": asdict(profile), "matched_rules": [], "recommended_courses": [],
            "reasons": [], "clarification_questions": [], "missing_information": [],
            "evidence_chunks": [], "source_ids": [], "sources": [], "limitations": [],
        }
        if decision.domain == "out_of_scope":
            result.update(status="out_of_scope", reasons=[decision.message])
            return result
        if decision.domain == "greeting":
            result["clarification_questions"].append(decision.message)
            return result

        rule_ids, missing, questions = [], [], []
        names = course_mentions(query)
        # Câu phủ định hoặc loại trừ chưa đủ rõ để tự động chọn một lựa chọn.
        if course_ids:
            names = list(dict.fromkeys(course_ids))
        elif NEGATED.search(text):
            names = []
            rule_ids.append("R09")
            questions.append("Bạn cần giấy tờ hoặc chương trình nào?")
        elif (B1.search(text) and (profile.current_level != "B1" or profile.goal)
              and not set(names) & {"vstep", "qnu_certificate"}):
            names = []
            rule_ids.append("R03")
            questions.append("Nơi tiếp nhận yêu cầu chứng chỉ VSTEP hay chứng nhận năng lực ngoại ngữ do QNU cấp?")
        elif profile.target_certificate and decision.intent != "comparison":
            names = [profile.target_certificate]
        selected = [self.catalog[key] for key in names]
        rule_ids.extend(COURSE_RULES[key] for key in names)

        if profile.budget or BUDGET.search(text):
            rule_ids.append("R10")
            missing.append("tuition")
        duration_requested = bool(re.search(r"\b(?:thoi luong|bao lau)\b", text))
        if duration_requested:
            missing.append("duration")
        if profile.available_time or TIMING.search(re.sub(r"\b(?:thoi luong|bao lau)\b", "", text)):
            missing.append("schedule")
        if profile.current_level or LEVEL.search(text):
            if profile.current_level or "dau ra" not in text:
                missing.append("entry_level")
            if "dau ra" in text:
                missing.append("expected_outcome")
        if profile.deadline:
            missing.append("deadline_feasibility")
        if any(key in missing for key in ("duration", "schedule", "entry_level",
                                          "expected_outcome", "deadline_feasibility")):
            rule_ids.append("R11")
        enrollment_question = bool(ENROLLMENT.search(text))
        if selected or enrollment_question:
            rule_ids.append("R12")
            missing.append("enrollment_status")

        hard_limits = any(key != "enrollment_status" for key in missing) or enrollment_question
        confirmed = any(course["course_type"] == "preparation_program" for course in selected)
        if questions:
            status = "clarification_required"
        elif hard_limits or (selected and not confirmed):
            status = "insufficient_data"
        elif confirmed:
            status = "recommended"
        else:
            status = "clarification_required"
            rule_ids.append("R09")
            questions.append("Bạn cần loại chứng chỉ hoặc chứng nhận nào, hay đang quan tâm nhóm khóa học nào?")

        evidence = self.evidence(query, selected, rule_ids)
        sources = {source["id"]: source for chunk in evidence for source in chunk["sources"]}
        result.update(
            status=status,
            matched_rules=[{"id": key, "condition": RULES[key][0], "reason": RULES[key][1],
                            "source_ids": list(RULES[key][2]),
                            "evidence_chunk_ids": [
                                chunk["chunk_id"] for chunk in evidence
                                if (set(RULES[key][2]) & set(chunk["source_ids"])
                                    or chunk["chunk_id"] in {
                                        f"{FAQ}#s{number}:c000" for number in RULE_FAQ.get(key, ())
                                    })
                            ]} for key in rule_ids],
            recommended_courses=[
                {**course, "role": ("orientation" if course["course_type"] == "preparation_program"
                                    else "listed_group")} for course in selected
            ],
            reasons=[RULES[key][1] for key in rule_ids],
            clarification_questions=questions, missing_information=missing,
            evidence_chunks=evidence, source_ids=list(sources), sources=list(sources.values()),
            limitations=[
                "Định hướng dựa trên mục tiêu thi và nguồn công bố, chưa xác nhận lớp đang mở.",
                "Nhóm chỉ có trong danh mục cần tìm hiểu thêm. Điểm cosine chỉ dùng để truy xuất đoạn văn.",
            ] if selected or evidence else [],
        )
        return result
