"""Chạy chatbot tư vấn ngoại ngữ QNU bằng Terminal."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
from statistics import mean, median
import sys

from src.chatbot import Chatbot
from src.generator import MockGenerator
from src.indexer import ROOT
from src.preprocessing import read_test_summary, write_json

REPORT = ROOT / "evaluation/results/generation_report.json"
EXAMPLES = (
    "Xin chào!",
    "Trung tâm có những chương trình tiếng Anh nào?",
    "Tôi cần chứng chỉ VSTEP.",
    "Học phí bao nhiêu?",
    "Đăng ký ở đâu?",
    "Tôi cần chứng nhận năng lực ngoại ngữ của QNU.",
    "So sánh VSTEP và chứng nhận QNU.",
    "Còn IELTS thì sao?",
    "Văn phòng Trung tâm Ngoại ngữ ở đâu, liên hệ thế nào?",
    "Đổi mật khẩu Wi-Fi bằng cách nào?",
    "/reset",
    "Tôi cần B1.",
    "VSTEP.",
    "Lịch học VSTEP thế nào?",
)


def show(response, debug=False):
    """Chỉ in câu trả lời và nguồn trong chế độ thường."""
    print(f"\nChatbot: {response['answer']}")
    if response["sources"]:
        print("\nNguồn tham khảo")
        for source in response["sources"]:
            print(f"- [{source['id']}] {source['title']} · {source['url']}")
    if debug:
        print("\nDebug")
        print(json.dumps(response["debug"], ensure_ascii=False, indent=2))


def run_examples(bot, pytest_xml=None):
    """Chạy các câu mẫu để kiểm tra tích hợp và ghi câu trả lời thực tế."""
    session = bot.new_session()
    examples = []
    for query in EXAMPLES:
        response = bot.respond(query, session, debug=True)
        examples.append({"query": query, **{key: response[key] for key in (
            "answer", "intent", "status", "missing_information", "source_ids", "sources",
            "processing_time_ms")}, "validation_errors": response["debug"]["validation_errors"]})
    # Dùng cùng Advisor đã khởi tạo để thử fallback mà không tải lại chỉ mục.
    faulty = Chatbot(MockGenerator({"answer": "Học phí là 1 triệu."}), advisor=bot.advisor)
    fallback = faulty.respond("Học phí VSTEP bao nhiêu?", faulty.new_session(), debug=True)
    times = [case["processing_time_ms"] for case in examples]
    return {
        "method": "Chạy mẫu tích hợp offline sau khi tải chỉ mục. Không phải đánh giá End-to-End cuối cùng.",
        "example_count": len(examples), "tests": read_test_summary(pytest_xml),
        "elapsed_ms": {"mean": mean(times), "median": median(times), "min": min(times), "max": max(times)},
        "fallback_example": {"answer": fallback["answer"], "errors": fallback["debug"]["validation_errors"]},
        "limitations": [
            "Bộ sinh hiện tại dựa trên luật và mẫu. Chưa có adapter LLM thực tế.",
            "Validator đối chiếu văn bản với bản kết xuất có căn cứ, không kiểm chứng ngữ nghĩa tự do.",
            "Che dữ liệu cá nhân dựa trên mẫu thường gặp; toàn bộ lịch sử không được đưa vào prompt.",
        ],
        "examples": examples,
    }


def main():
    """Tải chỉ mục một lần, chạy demo Terminal hoặc xuất báo cáo mẫu."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--max-turns", type=int, default=10)
    parser.add_argument("--examples", action="store_true", help="Chạy các ví dụ và ghi báo cáo")
    parser.add_argument("--pytest-xml", type=Path)
    args = parser.parse_args()
    try:
        bot = Chatbot()
        if args.examples:
            report = run_examples(bot, args.pytest_xml)
            write_json(REPORT, report)
            print(f"Đã ghi {report['example_count']} lượt mẫu vào {REPORT.relative_to(ROOT)}.")
            return 0
        session = bot.new_session(args.max_turns)
        print("Chatbot tư vấn khóa học tiếng Anh QNU. Nhập exit để thoát.")
        while True:
            query = input("\nBạn> ")
            command = query.strip().casefold()
            if command == "exit":
                return 0
            if command == "/profile":
                print(json.dumps(asdict(session.learner_profile), ensure_ascii=False, indent=2))
            elif command == "/history":
                print(json.dumps(session.history(), ensure_ascii=False, indent=2))
            elif command == "/forget":
                print("Dùng /forget budget, /forget current_level hoặc tên trường trong /profile.")
            else:
                show(bot.respond(query, session, debug=args.debug), args.debug)
    except (EOFError, KeyboardInterrupt):
        return 0
    except (OSError, ValueError, KeyError) as error:
        print(f"Lỗi Core AI: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
