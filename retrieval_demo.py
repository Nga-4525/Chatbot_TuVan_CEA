"""Chạy thử Retrieval trong Terminal hoặc đánh giá trên bộ câu hỏi đã gắn nhãn."""

import argparse
import json
from pathlib import Path
from statistics import mean, median
import sys
from time import perf_counter
from xml.etree.ElementTree import ParseError

from src.domain_filter import retrieve_filtered
from src.indexer import ROOT
from src.intent_classifier import COURSE, DOMAIN, FOLLOWUP, GREETING, OUTSIDE, RULES
from src.preprocessing import read_test_summary, write_json
from src.retriever import DEFAULT_MIN_SCORE, DEFAULT_TOP_K, Retriever

QUESTIONS = ROOT / "tests/retrieval_questions.json"
REPORT = ROOT / "evaluation/results/retrieval_report.json"
DOMAIN_QUESTIONS = ROOT / "tests/domain_questions.json"
IMPROVEMENT_REPORT = ROOT / "evaluation/results/retrieval_improvement_report.json"


def timed_retrieval(retriever, question, **options):
    """Đo thời gian một lượt truy xuất sau khi chỉ mục đã ở trong bộ nhớ."""
    start = perf_counter()
    results = retriever.retrieve(question, **options)
    return results, (perf_counter() - start) * 1000


def show_query(retriever, question, *, filtered=False, **options):
    """In câu hỏi, nội dung gốc và URL theo phạm vi trích dẫn đã lưu."""
    if filtered:
        started = perf_counter()
        decision, results = retrieve_filtered(retriever, question, **options)
        elapsed = (perf_counter() - started) * 1000
        print(f"\nIntent: {decision.intent} | Phạm vi: {decision.domain}")
        if decision.message:
            print(decision.message)
    else:
        results, elapsed = timed_retrieval(retriever, question, **options)
    print(f"\nCâu hỏi: {question}\nTìm được {len(results)} kết quả trong {elapsed:.3f} ms.")
    if not results and (not filtered or decision.allow_retrieval):
        print("Không có chunk đạt ngưỡng tương đồng.")
    for row in results:
        print(f"\n#{row['rank']} | {row['filename']} | {row['section_title'] or 'Không tiêu đề'}")
        print(f"Cosine Similarity: {row['similarity_score']:.4f}\n{row['content']}")
        scope = row["citation_scope"]
        sources = row["sources"]
        if scope == "section":
            sources = row["section_metadata"].get("sources", [])
        elif scope == "document":
            sources = row["document_scope_sources"]
        for source in sources:
            print(f"Nguồn [{source['id']}] ({scope}): {source['title']} — {source['url']}")
        if not sources:
            print("Nguồn: chunk không có URL được gắn theo phạm vi trích dẫn.")
    return results


def score_labeled_cases(cases):
    """Tính trung bình Hit@3, Precision@3, Recall@3 và MRR cho các câu có nhãn."""
    return {"questions": len(cases),
            **{metric: round(mean(case["metrics"][metric] for case in cases), 6)
               for metric in ("hit_at_3", "precision_at_3", "recall_at_3", "mrr")}}


def evaluate(retriever, questions, min_score=DEFAULT_MIN_SCORE, pytest_xml=None):
    """So sánh kết quả với nhãn cố định và tách riêng nhóm thiếu dữ liệu, ngoài phạm vi."""
    known_ids = {row["chunk_id"] for row in retriever.metadata["rows"]}
    cases = []
    for question in questions:
        relevant = set(question["relevant_chunk_ids"])
        if relevant - known_ids:
            raise ValueError(f"Nhãn có chunk không tồn tại: {question['id']}")
        hits, elapsed = timed_retrieval(retriever, question["question"], min_score=min_score)
        case = {
            **question,
            "retrieval_ms": round(elapsed, 6),
            "results": [{key: row[key] for key in
                         ("rank", "chunk_id", "section_title", "similarity_score", "source_ids")}
                        for row in hits],
        }
        if relevant:
            retrieved = {row["chunk_id"] for row in hits}
            matches = len(relevant & retrieved)
            ranked = retriever.retrieve(question["question"], top_k=len(known_ids), min_score=min_score)
            reciprocal = next((1 / row["rank"] for row in ranked if row["chunk_id"] in relevant), 0)
            case["metrics"] = {"hit_at_3": int(matches > 0), "precision_at_3": matches / 3,
                               "recall_at_3": matches / len(relevant), "mrr": reciprocal}
        cases.append(case)

    answerable = [case for case in cases if case["status"] == "answerable"]
    missing = [case for case in cases if case["status"] == "missing_data"]
    outside = [case for case in cases if case["status"] == "out_of_scope"]
    timings = [case["retrieval_ms"] for case in cases]
    return {
        "top_k": 3, "min_score": min_score, "chunk_count": len(known_ids),
        "chunks_sha256": retriever.metadata["chunks_sha256"],
        "question_count": len(cases),
        "metric_notes": {
            "precision_at_3": "Số chunk đúng chia 3, kể cả khi trả ít hơn 3.",
            "mrr": "Nghịch đảo hạng kết quả liên quan đầu tiên trong toàn bộ danh sách vượt ngưỡng.",
            "missing_data": "Nhãn mô tả bằng chứng rằng dữ liệu còn thiếu, không phải câu trả lời cho thông tin đó.",
            "out_of_scope": "Mọi chunk trả về đều tính là dương tính giả.",
            "timing": "Đo Top-3 sau khi đã tải chỉ mục. Không gồm lần truy xuất bổ sung để tính MRR.",
        },
        "labeled_metrics": score_labeled_cases(answerable + missing),
        "answerable_metrics": score_labeled_cases(answerable),
        "missing_data": {**score_labeled_cases(missing),
                         "no_results": sum(not case["results"] for case in missing)},
        "out_of_scope": {"questions": len(outside),
                         "no_results": sum(not case["results"] for case in outside),
                         "false_positive_queries": sum(bool(case["results"]) for case in outside)},
        "timing_ms": {"mean": round(mean(timings), 6), "median": round(median(timings), 6),
                      "min": min(timings), "max": max(timings)},
        "tests": read_test_summary(pytest_xml),
        "cases": cases,
    }


def summarize_domain(cases, method):
    """Tính chỉ số nhị phân trên câu rõ phạm vi và chỉ số truy xuất trên câu có nhãn."""
    positive = [case for case in cases if case["domain"] == "in_scope"]
    negative = [case for case in cases if case["domain"] == "out_of_scope"]
    tp = sum(case[method]["allow"] for case in positive)
    fp = sum(case[method]["allow"] for case in negative)
    tn, fn = len(negative) - fp, len(positive) - tp
    labeled = [case for case in cases if case["relevant_chunk_ids"]]
    hits = [len(set(case["relevant_chunk_ids"]) & set(case[method]["chunk_ids"]))
            for case in labeled]
    times = [case[method]["elapsed_ms"] for case in cases]
    return {
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "accuracy": (tp + tn) / (len(positive) + len(negative)),
        "precision": tp / (tp + fp) if tp + fp else 0,
        "recall": tp / len(positive),
        "f1": 2 * tp / (2 * tp + fp + fn),
        "correct_rejection_rate": tn / len(negative),
        "false_rejection_rate": fn / len(positive),
        "hit_at_3": mean(count > 0 for count in hits),
        "recall_at_3": mean(count / len(case["relevant_chunk_ids"])
                            for count, case in zip(hits, labeled)),
        "elapsed_ms": {"mean": mean(times), "median": median(times),
                       "min": min(times), "max": max(times)},
    }


def evaluate_domain(retriever, questions, min_score, pytest_xml=None):
    """Đo hai chế độ trên tập holdout, luân phiên thứ tự chạy để giảm hiệu ứng làm nóng."""
    known = {row["chunk_id"] for row in retriever.metadata["rows"]}
    held = [case for case in questions if case["split"] == "holdout"]
    cases = []
    for index, labels in enumerate(held):
        if set(labels["relevant_chunk_ids"]) - known:
            raise ValueError(f"Mã chunk gắn nhãn không tồn tại: {labels['id']}")
        question = labels["question"]
        outcomes = {}
        methods = ("baseline", "filtered") if index % 2 == 0 else ("filtered", "baseline")
        for method in methods:
            started = perf_counter()
            if method == "baseline":
                rows = retriever.retrieve(question, min_score=min_score)
                details = {"allow": bool(rows)}
            else:
                decision, rows = retrieve_filtered(retriever, question, min_score=min_score)
                details = {"allow": decision.allow_retrieval, "intent": decision.intent,
                           "domain": decision.domain}
            elapsed = (perf_counter() - started) * 1000
            outcomes[method] = {**details, "elapsed_ms": round(elapsed, 6),
                                "chunk_ids": [row["chunk_id"] for row in rows]}
        cases.append({**labels, **outcomes})

    return {
        "top_k": 3, "min_score": min_score,
        "chunks_sha256": retriever.metadata["chunks_sha256"],
        "development_count": sum(case["split"] == "development" for case in questions),
        "holdout_count": len(cases),
        "counts": {domain: sum(case["domain"] == domain for case in cases)
                   for domain in ("in_scope", "out_of_scope", "unknown", "greeting")},
        "missing_data_count": sum(case["availability"] == "missing_data" for case in cases),
        "baseline": summarize_domain(cases, "baseline"),
        "filtered": summarize_domain(cases, "filtered"),
        "intent_accuracy": mean(case["filtered"]["intent"] == case["intent"] for case in cases),
        "routing_accuracy": mean(case["filtered"]["domain"] == case["domain"] for case in cases),
        "explicit_out_of_scope_rejection_count": sum(
            case["domain"] == case["filtered"]["domain"] == "out_of_scope" for case in cases
        ),
        "classification_errors": [
            {"id": case["id"], "question": case["question"], "expected_intent": case["intent"],
             "predicted_intent": case["filtered"]["intent"], "expected_domain": case["domain"],
             "predicted_domain": case["filtered"]["domain"]}
            for case in cases if case["intent"] != case["filtered"]["intent"]
        ],
        "method": {
            "binary": "Chỉ tính in_scope và out_of_scope. Chào hỏi và mơ hồ tách riêng.",
            "baseline": "Baseline luôn truy xuất. Dùng có chunk vượt ngưỡng làm dự đoán in_scope.",
            "filtered": "Dùng quyết định cho qua lớp lọc, kể cả khi Retriever không tìm thấy chunk.",
            "rejection": "Không cho qua được tính là chặn; trạng thái từ chối rõ được đếm riêng.",
            "ranking": "Hit@3 và Recall@3 tính trên câu holdout có nhãn chunk, kể cả câu thiếu dữ liệu.",
            "time": "Đo từ lúc nhận câu đến lúc nhận kết quả, không gồm thời gian tải chỉ mục.",
        },
        "rules": {"greeting": GREETING.pattern, "outside": OUTSIDE.pattern,
                  "course": COURSE.pattern, "course_context": DOMAIN.pattern,
                  "followup": FOLLOWUP.pattern, "intent_priority": dict(RULES)},
        "limitations": [
            "Luật từ khóa có thể bỏ sót cách diễn đạt mới hoặc bắt nhầm câu nhiều chủ đề.",
            "Bản không dấu chỉ dùng cho lớp luật. Retriever dùng nguyên câu hỏi và từ vựng TF-IDF hiện có.",
            "Định tuyến recommendation chỉ nhận diện mục đích; không đưa ra đề xuất khóa học.",
        ],
        "tests": read_test_summary(pytest_xml),
        "cases": cases,
    }


def main():
    """Tải chỉ mục một lần rồi chạy truy vấn, phiên tương tác hoặc đánh giá."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--query", help="Chạy một câu hỏi")
    mode.add_argument("--evaluate", action="store_true", help="Chạy bộ câu hỏi và ghi báo cáo")
    mode.add_argument("--evaluate-domain", action="store_true", help="So sánh hai chế độ trên holdout")
    parser.add_argument("--mode", choices=("baseline", "filtered"), default="baseline")
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--min-score", type=float, default=DEFAULT_MIN_SCORE)
    parser.add_argument("--pytest-xml", type=Path)
    args = parser.parse_args()
    try:
        # Chương trình chỉ mở chỉ mục ở đường dẫn cố định của dự án.
        retriever = Retriever(trusted=True)
        if args.evaluate_domain:
            if args.top_k != DEFAULT_TOP_K:
                parser.error("Đánh giá @3 yêu cầu --top-k 3.")
            questions = json.loads(DOMAIN_QUESTIONS.read_text(encoding="utf-8"))
            report = evaluate_domain(retriever, questions, args.min_score, args.pytest_xml)
            write_json(IMPROVEMENT_REPORT, report)
            print(f"Đã đánh giá {report['holdout_count']} câu holdout. Báo cáo: "
                  f"{IMPROVEMENT_REPORT.relative_to(ROOT)}")
        elif args.evaluate:
            if args.top_k != DEFAULT_TOP_K:
                parser.error("Đánh giá @3 yêu cầu --top-k 3.")
            questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
            report = evaluate(retriever, questions, args.min_score, args.pytest_xml)
            write_json(REPORT, report)
            print(f"Đã đánh giá {report['question_count']} câu hỏi. Báo cáo: {REPORT.relative_to(ROOT)}")
        elif args.query is not None:
            show_query(retriever, args.query, filtered=args.mode == "filtered",
                       top_k=args.top_k, min_score=args.min_score)
        else:
            print("Nhập câu hỏi hoặc exit để thoát.")
            while True:
                question = input("\nCâu hỏi> ")
                if question.strip().casefold() == "exit":
                    break
                show_query(retriever, question, filtered=args.mode == "filtered",
                           top_k=args.top_k, min_score=args.min_score)
    except (EOFError, KeyboardInterrupt):
        return 0
    except (OSError, ValueError, KeyError, TypeError, ParseError) as error:
        print(f"Lỗi Retrieval: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
