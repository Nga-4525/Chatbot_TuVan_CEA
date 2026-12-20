"""Kiểm tra hồ sơ chỉ ghi dữ kiện mà người học đã nêu."""

from src.learner_profile import LearnerProfile, course_mentions, extract_profile


def test_blank_and_standalone_b1():
    assert extract_profile(" ") == LearnerProfile()
    result = extract_profile("Tôi cần B1")
    assert result.goal == "b1"
    assert result.current_level is None and result.target_certificate is None


def test_explicit_profile_with_accents():
    text = ("Tôi cần chứng chỉ VSTEP trước 15/12/2026. Hiện tại A2, "
            "ngân sách 2 triệu, chỉ rảnh buổi tối.")
    profile = extract_profile(text)
    assert profile.current_level == "A2"
    assert profile.preferred_course == profile.target_certificate == "vstep"
    assert profile.deadline == "15/12/2026" and profile.budget == "2 triệu"
    assert profile.available_time == "buoi toi"


def test_unaccented_question_and_multiple_programs():
    assert extract_profile("Minh can chung nhan ngoai ngu cua QNU").target_certificate == "qnu_certificate"
    assert extract_profile("So sanh IELTS va TOEIC").preferred_course is None
    assert course_mentions("So sanh IELTS va TOEIC") == ["ielts", "toeic"]


def test_negated_target_is_not_preferred():
    profile = extract_profile("Tôi không cần chứng chỉ VSTEP.")
    assert profile.target_certificate is None and profile.preferred_course is None


def test_certificate_requirement_is_not_a_level():
    profile = extract_profile("Nơi tiếp nhận của em yêu cầu chứng chỉ VSTEP.")
    assert profile.target_certificate == "vstep" and profile.current_level is None
