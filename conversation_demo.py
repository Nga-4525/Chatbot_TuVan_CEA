"""Demo Terminal và đánh giá các kịch bản hội thoại nhiều lượt."""

import argparse
import json
from pathlib import Path
from statistics import mean, median
import sys
from time import perf_counter

from src.context_manager import ConversationManager
from src.indexer import ROOT
from src.memory import ConversationMemory
from src.preprocessing import read_test_summary, write_json
from src.recommendation import UNVERIFIED, CourseAdvisor
from src.retriever import Retriever

QUESTIONS = ROOT / "tests/conversation_questions.json"
REPORT = ROOT / "evaluation/results/conversation_report.json"


def show(answer):
    """In các trường cần quan sát trong một lượt hội thoại."""
    print(f"Câu gốc: {answer['original_query']}")
    print(f"Sau bổ sung ngữ cảnh: {answer['contextualized_query']}")
    print(f"Intent: {answer['intent']} | Trạng thái: {answer['status']}")
    print("Hồ sơ:", json.dumps(answer["learner_profile"], ensure_ascii=False))
    print("Chương trình đang bàn:", answer["active_course"] or answer["comparison_courses"] or "Chưa rõ")
    if answer["message"]:
        print(answer["message"])
    result = answer["recommendation"]
    if result:
        for course in result["recommended_courses"]:
            print(f"{course['role']} — {course['course_name']}")
        for line in result["reasons"] + result["clarification_questions"]:
            print(line)
        if answer["intent"] == "registration":
            # In nguyên dòng chỉ dẫn đã có trong bằng chứng của chương trình.
            lines = dict.fromkeys(
                line for chunk in result["evidence_chunks"] for line in chunk["content"].splitlines()
                if line.startswith("Cách thức và hạn đăng ký") and "Văn phòng" in line
            )
            for line in lines:
                print(line)
        print("Thông tin còn thiếu:", ", ".join(result["missing_information"]) or "—")
        for source in result["sources"]:
            print(f"[{source['id']}] {source['title']} — {source['url']}")


def check_turn(answer, memory, expected):
    """Chấm mỗi tiêu chí có nhãn, kể cả trường hồ sơ được yêu cầu để trống."""
    checks = {}
    if "profile" in expected:
        checks["profile"] = all(answer["learner_profile"][key] == value
                                for key, value in expected["profile"].items())
    context = []
    if "context_contains" in expected:
        context.append(expected["context_contains"] in answer["contextualized_query"])
    if "same" in expected:
        context.append(answer["original_query"] == answer["contextualized_query"])
    if "active_course" in expected:
        context.append(answer["active_course"] == expected["active_course"])
    if "pair" in expected:
        context.append(answer["comparison_courses"] == expected["pair"])
    if context:
        checks["context"] = all(context)
    followup = []
    if "intent" in expected:
        followup.append(answer["intent"] == expected["intent"])
    if "pending_kind" in expected:
        followup.append((answer["pending_question"] or {}).get("kind") == expected["pending_kind"])
    if "missing" in expected:
        followup.append(expected["missing"] in (answer["recommendation"] or {}).get("missing_information", []))
    if followup:
        checks["followup"] = all(followup)
    if "status" in expected:
        checks["status"] = answer["status"] == expected["status"]
        if expected["status"] in {"recommended", "insufficient_data"}:
            courses = {course["course_id"] for course in
                       (answer["recommendation"] or {}).get("recommended_courses", [])}
            expected_courses = set(expected.get("pair", []))
            if expected.get("active_course"):
                expected_courses.add(expected["active_course"])
            checks["advice"] = checks["status"] and expected_courses <= courses and all(followup)
    if "history_length" in expected:
        checks["history"] = len(memory.history()) == expected["history_length"]
    return checks


def evaluate(manager, scenarios, pytest_xml=None):
    """Chạy tập holdout trong RAM, đối chiếu nguồn và lưu kết quả từng lượt mẫu."""
    official = json.loads((ROOT / "data/raw/sources.json").read_text(encoding="utf-8"))["sources"]
    official = {source["id"]: source for source in official}
    chunks = manager.advisor.chunks
    cases, counts, times = [], {}, []
    unsupported = 0
    for item in scenarios:
        if item["split"] != "holdout":
            continue
        sessions, turns = {}, []
        for step in item["turns"]:
            key = step["session"]
            if key not in sessions:
                sessions[key] = ConversationMemory(item["max_turns"])
            memory = sessions[key]
            previous = memory.learner_profile
            started = perf_counter()
            answer = manager.respond(step["query"], memory)
            elapsed = (perf_counter() - started) * 1000
            times.append(elapsed)
            expected = step["expected"]
            checks = check_turn(answer, memory, expected)
            if "profile" in checks:
                # Phân nhóm theo kỳ vọng, kể cả khi bản cập nhật bị bỏ sót.
                if any(getattr(previous, field) != value for field, value in expected["profile"].items()):
                    label = "profile_update"
                else:
                    label = "profile_retention"
                checks[label] = checks["profile"]
            result = answer["recommendation"] or {}
            evidence = result.get("evidence_chunks", [])
            if evidence:
                checks["sources"] = (
                    set(result["source_ids"]) == {source["id"] for chunk in evidence
                                                 for source in chunks[chunk["chunk_id"]]["sources"]}
                    == {source["id"] for source in result["sources"]}
                    and all(official.get(source["id"]) == source for source in result["sources"])
                    and all(all(chunk[field] == value for field, value in chunks[chunk["chunk_id"]].items())
                            for chunk in evidence)
                )
            unsupported += int(
                any(expected.get("profile", {}).get(field, value) is None and value is not None
                    for field, value in answer["learner_profile"].items())
                or checks.get("sources") is False
                or any(course["enrollment_status"] != "unknown"
                       or any(course[field] is not None for field in UNVERIFIED)
                       for course in result.get("recommended_courses", []))
            )
            for label, passed in checks.items():
                counter = counts.setdefault(label, {"passed": 0, "total": 0})
                counter["passed"] += passed
                counter["total"] += 1
            turns.append({
                **step, **{field: answer[field] for field in (
                    "original_query", "contextualized_query", "status", "intent", "active_course",
                    "comparison_courses", "learner_profile", "pending_question")},
                "recommended_courses": [course["course_id"] for course in result.get("recommended_courses", [])],
                "source_ids": result.get("source_ids", []), "checks": checks,
                "elapsed_ms": round(elapsed, 6),
            })
        cases.append({"id": item["id"], "title": item["title"], "turns": turns})

    for counter in counts.values():
        counter["rate"] = counter["passed"] / counter["total"]
    return {
        "development_scenarios": sum(item["split"] == "development" for item in scenarios),
        "holdout_scenarios": len(cases), "evaluated_turns": len(times), "metrics": counts,
        "unsupported_inference_cases": unsupported,
        "elapsed_ms": {"mean": mean(times), "median": median(times), "min": min(times), "max": max(times)},
        "method": {
            "metrics": "Mẫu số chỉ gồm lượt có nhãn cho tiêu chí; status đo trạng thái tư vấn hoặc lệnh.",
            "unsupported_inference": "Đếm lượt có trường đáng lẽ null, lệch nguồn, hoặc khẳng định dữ kiện khóa học chưa xác minh.",
            "privacy": "Báo cáo chỉ ghi câu hỏi mẫu. Demo thường không ghi lịch sử ra tệp.",
        },
        "limitations": [
            "Giải tham chiếu dựa trên mẫu câu và chương trình đã nêu rõ trong phiên.",
            "Các tiêu chí được chấm trên lượt có nhãn; tập mẫu chưa bao phủ mọi cách diễn đạt.",
            "Thuộc tính khóa học còn thiếu được giữ nguyên. Bộ nhớ chỉ lưu dữ kiện người học.",
        ],
        "tests": read_test_summary(pytest_xml), "cases": cases,
    }


def main():
    """Chạy demo phiên đơn, hoặc đánh giá các phiên độc lập."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-turns", type=int, default=10)
    parser.add_argument("--evaluate", action="store_true")
    parser.add_argument("--pytest-xml", type=Path)
    args = parser.parse_args()
    try:
        manager = ConversationManager(CourseAdvisor(Retriever(trusted=True)))
        memory = ConversationMemory(args.max_turns)
        if args.evaluate:
            scenarios = json.loads(QUESTIONS.read_text(encoding="utf-8"))
            report = evaluate(manager, scenarios, args.pytest_xml)
            write_json(REPORT, report)
            print(f"Đã đánh giá {report['holdout_scenarios']} kịch bản, {report['evaluated_turns']} lượt.")
            return 0
        print("Nhập nhu cầu học, /profile, /history, /reset hoặc exit.")
        while (query := input("\nBạn> ")).strip().casefold() != "exit":
            command = query.strip().casefold()
            if command == "/profile":
                print(json.dumps(memory.learner_profile.__dict__, ensure_ascii=False, indent=2))
            elif command == "/history":
                print(json.dumps(memory.history(), ensure_ascii=False, indent=2))
            else:
                show(manager.respond(query, memory))
    except (KeyboardInterrupt, EOFError):
        return 0
    except (OSError, ValueError, KeyError) as error:
        print(f"Lỗi hội thoại: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
