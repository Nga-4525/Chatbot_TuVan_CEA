"""Nhận diện mục đích câu hỏi bằng luật tiếng Việt."""

import re
import unicodedata

GREETING = re.compile(r"(?:xin chao|chao(?: buoi (?:sang|trua|chieu|toi))?|hello|hi)"
                      r"(?: (?:ban|anh|chi|ad|bot|oi|a|em|ca nha))*")
COURSE = re.compile(r"\b(?:vstep|ielts|aptis|toeic|toefl|tieng anh theo yeu cau|"
                    r"chung nhan (?:nang luc )?ngoai ngu|boi duong ngoai ngu)\b")
DOMAIN = re.compile(r"\b(?:khoa hoc|lop hoc|lop tieng anh|lop ngoai ngu|"
                    r"lop boi duong|trung tam ngoai ngu|chuong trinh tieng anh)\b")
OUTSIDE = re.compile(r"\b(?:mat khau|wi fi|router|lap trinh|python|javascript|"
                     r"bong da|lich thi dau|doi bong|thoi tiet|du bao mua|nhiet do|"
                     r"cong thuc nau|nau an|lam banh|mon an|chuyen bay|ve may bay|"
                     r"cai dat (?:phan mem|bo go)|dich (?:ho |giup |sang )|"
                     r"nganh dai hoc|tuyen sinh dai hoc)\b")
RULES = (
    ("comparison", r"so sanh|khac (?:nhau|biet)|phan biet|nen chon .+ hay"),
    ("tuition", r"hoc phi|tien hoc|le phi(?: thi)?|chi phi (?:hoc|khoa hoc|lop hoc)|muc thu lop"),
    ("registration", r"dang ky|ghi danh|nop ho so|cach nop don|thu tuc nhap hoc"),
    ("schedule", r"lich (?:hoc|thi|khai giang)|khai giang|bao gio mo lop|khi nao (?:mo|bat dau)|"
                 r"keo dai bao lau|hoc (?:toi |vao )?thu may|thoi luong"),
    ("contact", r"lien he|so dien thoai|hotline|email|dia chi|van phong (?:o|nam)|"
                 r"so de goi|goi (?:toi|dien)"),
    ("recommendation", r"khoa nao phu hop|lop nao phu hop|nen (?:hoc|chon) (?:khoa|lop)|"
                       r"goi y (?:cho .+ )?(?:khoa|lop)|tu van (?:chon|lua chon)"),
    ("course_list", r"danh (?:sach|muc) (?:cac )?(?:lop|khoa|chuong trinh)|"
                    r"(?:chuong trinh|lop|khoa)(?: tieng anh| ngoai ngu)? nao|"
                    r"nhung (?:lop|khoa|chuong trinh)"),
    ("course_info", r"muc tieu|dau vao|dau ra|doi tuong|noi dung hoc|ky nang|"
                    r"trinh do|truc tuyen|truc tiep|cap do|doi tuong nao"),
)
PATTERNS = tuple((intent, re.compile(r"\b(?:" + rule + r")\b")) for intent, rule in RULES)
FOLLOWUP = re.compile(r"^(?:con |the |vay )?(?:bao nhieu|bao gio|khi nao)(?: vay| nhi| a)?$")


def normalize_for_rules(text):
    """Tạo bản chữ thường không dấu cho luật. Câu gốc vẫn được dùng để truy xuất."""
    decomposed = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", plain))


def classify_intent(query, context=None):
    """Trả intent theo luật ưu tiên. Context tùy chọn có active_course đã xác định."""
    text = normalize_for_rules(query)
    if not text:
        return "unknown"
    if GREETING.fullmatch(text):
        return "greeting"
    if OUTSIDE.search(text):
        return "out_of_scope"

    named_course = bool(COURSE.search(text))
    in_domain = named_course or bool(DOMAIN.search(text))
    active_course = (context or {}).get("active_course")
    contextual = isinstance(active_course, str) and bool(COURSE.search(normalize_for_rules(active_course)))
    for intent, pattern in PATTERNS:
        if not pattern.search(text):
            continue
        if intent == "comparison" and not (in_domain or contextual):
            continue
        if intent == "course_list" and named_course:
            continue
        if intent == "course_info" and not (in_domain or contextual):
            continue
        return intent

    if contextual and FOLLOWUP.fullmatch(text):
        return "course_info"
    return "course_info" if in_domain else "unknown"
