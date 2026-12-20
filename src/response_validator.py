"""Kiểm tra phản hồi trước khi trình bày cho người dùng."""

import re

CITATION = re.compile(r"\[((?:S\d{2,})(?:\s*,\s*S\d{2,})*)\]")


def validate_response(response, prompt, reference):
    """Trả các lỗi cấu trúc, trích dẫn và sai khác với nội dung mẫu có căn cứ."""
    if not isinstance(response, dict):
        return ["invalid_structure"]
    answer = response.get("answer")
    ids = response.get("source_ids")
    if (not isinstance(answer, str) or not answer.strip()
            or not isinstance(ids, list) or not all(isinstance(key, str) for key in ids)
            or not isinstance(response.get("missing_information"), list)
            or not isinstance(response.get("course_states"), dict)):
        return ["invalid_structure"]
    permitted = {source["id"] for chunk in prompt.data["retrieved_chunks"] for source in chunk["sources"]}
    inline = {code for match in CITATION.findall(answer) for code in re.findall(r"S\d{2,}", match)}
    errors = []
    if not set(ids) <= permitted or not inline <= set(ids) or ids != reference["source_ids"]:
        errors.append("invalid_source")
    if response["missing_information"] != reference["missing_information"]:
        errors.append("missing_information_changed")
    if response["course_states"] != reference["course_states"]:
        errors.append("course_verification_changed")
    # Phiên bản offline chỉ chấp nhận nội dung kết xuất có căn cứ đã biết.
    # So khớp này không phải công cụ kiểm chứng ngữ nghĩa cho văn bản tự do.
    if answer.strip() != reference["answer"].strip():
        errors.append("unverified_answer_text")
    return errors
