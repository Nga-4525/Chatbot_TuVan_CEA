"""Chạy thử định hướng khóa học hoặc đánh giá trên tập holdout."""

import argparse
import json
from pathlib import Path
from statistics import mean, median
import sys
from time import perf_counter

from src.indexer import CHUNKS, ROOT
from src.preprocessing import read_test_summary, write_json
from src.recommendation import RULES, UNVERIFIED, CourseAdvisor
from src.retriever import Retriever

QUESTIONS = ROOT / "tests/recommendation_questions.json"
REPORT = ROOT / "evaluation/results/recommendation_report.json"


def show_advice(advisor, query):
    """In hồ sơ, định hướng, giới hạn và URL nguồn của một lượt hỏi."""
    result = advisor.recommend(query)
    print(f"\nIntent: {result['intent']} | Trạng thái: {result['status']}")
    profile = {key: value for key, value in result["learner_profile"].items() if value is not None}
    print("Nhu cầu đã nêu:", json.dumps(profile, ensure_ascii=False))
    for rule in result["matched_rules"]:
        print(f"{rule['id']} — {rule['reason']}")
    for course in result["recommended_courses"]:
        label = "Định hướng theo mục tiêu" if course["role"] == "orientation" else "Nhóm có trong danh mục"
        print(f"{label} — {course['course_name']}")
    if result["missing_information"]:
        print("Thông tin còn thiếu:", ", ".join(result["missing_information"]))
    for question in result["clarification_questions"]:
        print(question)
    for source in result["sources"]:
        print(f"[{source['id']}] {source['title']} — {source['url']}")
    return result


def evaluate(advisor, questions, pytest_xml=None):
    """Đo chất lượng định hướng và kiểm tra kết quả với tài liệu gốc đã xử lý."""
    original = {row["chunk_id"]: row for row in json.loads(CHUNKS.read_text(encoding="utf-8"))}
    sources = json.loads((ROOT / "data/raw/sources.json").read_text(encoding="utf-8"))["sources"]
    official = {source["id"]: source for source in sources}
    cases = []
    for item in questions:
        if item["split"] != "holdout":
            continue
        started = perf_counter()
        result = advisor.recommend(item["query"])
        elapsed = (perf_counter() - started) * 1000
        choices = result["recommended_courses"]
        evidence = result["evidence_chunks"]
        course_ids = [course["course_id"] for course in choices]
        rules = [rule["id"] for rule in result["matched_rules"]]
        expected_source_ids = {source["id"] for chunk in evidence
                               for source in original[chunk["chunk_id"]]["sources"]}
        source_ok = (expected_source_ids == set(result["source_ids"]) ==
                     {source["id"] for source in result["sources"]}
                     and all(official.get(source["id"]) == source for source in result["sources"])
                     and all(
                         {key: chunk[key] for key in original[chunk["chunk_id"]]} ==
                         original[chunk["chunk_id"]] for chunk in evidence
                     ))
        evidence_ids = {chunk["chunk_id"] for chunk in evidence}
        unsupported = any(
            not set(course["evidence_chunk_ids"]) <= evidence_ids
            or not set(course["source_ids"]) <= expected_source_ids
            or any(course[field] is not None for field in UNVERIFIED)
            or course["enrollment_status"] != "unknown"
            or (course["course_type"] == "listed_group" and course["role"] != "listed_group")
            for course in choices
        ) or not source_ok
        cases.append({
            **item, "status": result["status"], "intent": result["intent"],
            "matched_rules": rules, "course_ids": course_ids,
            "roles": [course["role"] for course in choices],
            "missing_information": result["missing_information"],
            "clarification_questions": result["clarification_questions"],
            "source_ids": result["source_ids"], "evidence_chunk_ids": sorted(evidence_ids),
            "sources_preserved": source_ok, "unsupported_claim_detected": unsupported,
            "status_correct": result["status"] == item["expected_status"],
            "courses_correct": set(course_ids) == set(item["expected_courses"]),
            "rules_cover_expected": set(item["expected_rules"]) <= set(rules),
            "missing_covers_expected": set(item["expected_missing"]) <= set(result["missing_information"]),
            "elapsed_ms": round(elapsed, 6),
        })

    def rate(subset, predicate):
        """Trả số lượt đạt, tổng số và tỷ lệ trên một nhóm."""
        passed = sum(predicate(case) for case in subset)
        return {"passed": passed, "total": len(subset),
                "rate": passed / len(subset) if subset else None}

    selected = [c for c in cases if c["expected_status"] == "recommended"]
    clarify = [c for c in cases if c["expected_status"] == "clarification_required"]
    insufficient = [c for c in cases if c["expected_status"] == "insufficient_data"]
    with_evidence = [c for c in cases if c["evidence_chunk_ids"]]
    times = [c["elapsed_ms"] for c in cases]
    return {
        "catalog_count": len(advisor.catalog),
        "development_count": sum(q["split"] == "development" for q in questions),
        "holdout_count": len(cases),
        "status_accuracy": rate(cases, lambda c: c["status_correct"]),
        "orientation_accuracy": rate(selected, lambda c: c["status_correct"] and c["courses_correct"]),
        "clarification_accuracy": rate(clarify, lambda c: c["status_correct"] and bool(c["clarification_questions"])),
        "insufficient_data_accuracy": rate(insufficient, lambda c: c["status_correct"] and c["missing_covers_expected"]),
        "source_preservation": rate(with_evidence, lambda c: c["sources_preserved"]),
        "unsupported_claim_cases": sum(c["unsupported_claim_detected"] for c in cases),
        "elapsed_ms": {"mean": mean(times), "median": median(times), "min": min(times), "max": max(times)},
        "limitations": [
            "Chỉ đo nguồn và các trường của kết quả có cấu trúc; không xác minh tình trạng mở lớp qua mạng.",
            "Luật nhận diện mẫu câu và tên đã biết. Câu nhiều chủ đề hoặc diễn đạt mới có thể cần làm rõ.",
            "Nhóm được ghi tên trong danh mục không được tính là định hướng đã xác nhận.",
        ],
        "rules": {key: {"condition": value[0], "reason": value[1], "source_ids": list(value[2])}
                  for key, value in RULES.items()},
        "tests": read_test_summary(pytest_xml),
        "cases": cases,
    }


def main():
    """Tải chỉ mục một lần và xử lý từng câu độc lập trong Terminal."""
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--query")
    modes.add_argument("--evaluate", action="store_true")
    parser.add_argument("--pytest-xml", type=Path)
    args = parser.parse_args()
    try:
        advisor = CourseAdvisor(Retriever(trusted=True))
        if args.evaluate:
            questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
            report = evaluate(advisor, questions, args.pytest_xml)
            write_json(REPORT, report)
            print(f"Đã đánh giá {report['holdout_count']} tình huống. {REPORT.relative_to(ROOT)}")
        elif args.query is not None:
            show_advice(advisor, args.query)
        else:
            print("Nhập nhu cầu học hoặc exit để thoát.")
            while (query := input("\nNhu cầu> ")).strip().casefold() != "exit":
                show_advice(advisor, query)
    except (EOFError, KeyboardInterrupt):
        return 0
    except (OSError, ValueError, KeyError) as error:
        print(f"Lỗi tư vấn: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
