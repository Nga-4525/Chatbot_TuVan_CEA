"""Đọc các thông tin người học tự nêu trong một lượt hỏi."""

from dataclasses import dataclass
import re

from .intent_classifier import normalize_for_rules

COURSE_PATTERNS = {
    "vstep": r"vstep",
    "qnu_certificate": r"chung nhan (?:nang luc )?(?:ngoai ngu )?(?:(?:do|cua) )?(?:qnu|(?:truong )?dai hoc quy nhon)",
    "ielts": r"ielts",
    "aptis": r"aptis",
    "toeic": r"toeic",
    "toefl": r"toefl",
    "tailored_english": r"tieng anh theo yeu cau|(?:dao tao|hoc|lop) rieng",
}
B1 = re.compile(r"\bb\s*1\b")
NEGATED = re.compile(r"\bkhong (?:can|muon|chon|quan tam)\b")


@dataclass(frozen=True)
class LearnerProfile:
    goal: str | None = None
    target_certificate: str | None = None
    current_level: str | None = None
    preferred_course: str | None = None
    budget: str | None = None
    available_time: str | None = None
    deadline: str | None = None


def course_mentions(text):
    """Tìm tên chương trình đã có trong danh mục, kể cả cách viết không dấu."""
    normalized = normalize_for_rules(text)
    return [key for key, pattern in COURSE_PATTERNS.items()
            if re.search(r"\b(?:" + pattern + r")\b", normalized)]


def first_value(pattern, text):
    """Lấy nhóm giá trị đầu tiên của một mẫu, nếu có."""
    match = re.search(pattern, text, re.IGNORECASE)
    return match[1] if match else None


def extract_profile(query):
    """Chỉ ghi dữ kiện được nói rõ. B1 đứng riêng không phải trình độ hiện tại."""
    text = normalize_for_rules(query)
    mentions = [] if NEGATED.search(text) else course_mentions(query)
    target = None
    for key, paper in (("vstep", r"chung chi vstep"),
                       ("qnu_certificate", COURSE_PATTERNS["qnu_certificate"])):
        if re.search(r"\b(?:can|muon(?: co| lay| dat)?|yeu cau|phai co)\b(?: \w+){0,4} (?:" + paper + r")\b", text):
            if target is not None:
                target = None
                break
            target = key
    level = first_value(r"\b(?:trinh do(?: hien tai)?|hien tai|dang o|toi|em|minh)"
                        r"(?: la| o| dang)? (?:tieng anh )?(yeu(?! cau\b)|mat goc|co ban|[abc][12])\b", text)
    if level is None:
        level = first_value(r"\b(?:tieng anh (?:cua )?(?:toi|em|minh)) (yeu(?! cau\b)|mat goc|co ban)\b", text)
    budget = first_value(r"(?:ngân sách|ngan sach|tối đa|toi da|chỉ có|chi co)"
                         r"\s*(?:là\s+|la\s+|khoảng\s+|khoang\s+)?"
                         r"(\d[\d., ]*(?:triệu|trieu|nghìn|nghin|ngàn|ngan|k|đồng|dong|vnd|₫)?)", query)
    available = first_value(r"\b(?:ranh|co the hoc|hoc duoc)(?: vao)? "
                            r"(buoi toi|buoi sang|buoi chieu|cuoi tuan|toi|sang|chieu)\b", text)
    deadline = first_value(r"(?:trước|truoc|hạn(?: chót)?|han(?: chot)?)\s*"
                           r"(?:ngày\s+|ngay\s+)?(\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?)", query)
    goal = first_value(r"\b(?:can|muon(?: dat| lay)?|muc tieu(?: la)?) "
                       r"(b\s*1|tot nghiep|xin viec|giao tiep)\b", text)
    if NEGATED.search(text):
        target, goal = None, None
    if target:
        goal = goal or ("Thi chứng chỉ VSTEP" if target == "vstep" else "Thi lấy chứng nhận của QNU")
    return LearnerProfile(goal, target, level.upper() if level and re.fullmatch(r"[abc][12]", level) else level,
                          mentions[0] if len(mentions) == 1 else None,
                          budget.strip() if budget else None, available, deadline)
