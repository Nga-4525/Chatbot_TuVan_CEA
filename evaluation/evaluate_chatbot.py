"""Đánh giá Core AI trên tập đã gắn nhãn, không sửa chatbot hay chỉ mục."""

import argparse
import csv
import ctypes
from hashlib import file_digest
import json
from math import ceil
from pathlib import Path
from statistics import mean, median
import sys

from src.chatbot import Chatbot
from src.domain_filter import filter_domain
from src.generator import MockGenerator, TemplateGenerator
from src.indexer import ROOT
from src.preprocessing import read_test_summary, write_json

DATASET = ROOT / "tests/end_to_end_questions.json"
OUTPUT = ROOT / "evaluation/results"
K = 3
PROTECTED_DIRS = ("raw", "processed", "index")


def sha256(path):
    """Tính SHA-256 bằng luồng đọc để giảm bộ nhớ."""
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def protected_hashes():
    """Lập bảng dấu vân tay dữ liệu và chỉ mục trước hoặc sau chạy."""
    return {path.relative_to(ROOT).as_posix(): sha256(path)
            for folder in PROTECTED_DIRS for path in sorted((ROOT / "data" / folder).rglob("*"))
            if path.is_file()}


def working_set_mib():
    """Đo working set tiến trình bằng Windows API; trả None nếu không hỗ trợ."""
    if sys.platform != "win32":
        return None

    class Counters(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("fault_count", ctypes.c_ulong),
                    ("peak", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
                    ("other", ctypes.c_size_t * 6)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    api = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    api.argtypes = (ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong)
    api.restype = ctypes.c_int
    counters = Counters()
    counters.size = ctypes.sizeof(counters)
    if not api(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.size):
        return None
    return round(counters.working_set / (1024 * 1024), 3)


def score_retrieval(retrieved, relevant, k=K):
    """Đếm giao Top-K với nhãn bằng chứng; bỏ lượt không có nhãn truy xuất."""
    if not relevant:
        return {}
    intersection = len(set(retrieved[:k]) & set(relevant))
    return {"hit_at_k": int(intersection > 0), "precision_at_k": intersection / k,
            "recall_at_k": intersection / len(set(relevant))}


def measure_turn(bot, session, step, official):
    """Chạy nguyên Core, dùng debug để đọc ngữ cảnh, và đo Top-K riêng."""
    query, expected = step["query"], step["expected"]
    response = bot.respond(query, session, debug=True)
    ram = working_set_mib()
    debug = response["debug"]
    prompt = json.loads(debug["prompt"].split("\n\n", 1)[1])
    contextual = prompt["contextualized_query"]
    domain = filter_domain(contextual).domain
    relevant = expected.get("relevant_chunks")
    ranked = (bot.advisor.retriever.retrieve(contextual, top_k=K, min_score=0.10)
              if relevant else [])
    ranked_ids = [row["chunk_id"] for row in ranked]
    answer = response["answer"]
    courses = [row["course_id"] for row in response["recommended_courses"]]
    source_ids = response["source_ids"]
    cited = response["sources"]
    allowed = {src["id"] for chunk in prompt["retrieved_chunks"] for src in chunk["sources"]}
    scores = {
        "intent_accuracy": response["intent"] == expected["intent"],
        "domain_accuracy": domain == expected["domain"],
        **score_retrieval(ranked_ids, relevant),
    }
    if ("courses" in expected and expected["domain"] == "in_scope"
            and expected.get("status") != "clarification_required"):
        scores["recommendation_accuracy"] = set(courses) == set(expected["courses"])
    if expected.get("status") == "clarification_required":
        scores["clarification_accuracy"] = (
            response["status"] == "clarification_required"
            and bool(response["clarification_questions"] or answer.rstrip().endswith("?"))
        )
    context_checks = []
    if "active_course" in expected:
        context_checks.append(session.active_course == expected["active_course"])
    if "comparison_courses" in expected:
        context_checks.append(list(session.comparison_courses) == expected["comparison_courses"])
    if "profile" in expected:
        context_checks.extend(getattr(session.learner_profile, key) == value
                              for key, value in expected["profile"].items())
    if "context_contains" in expected:
        context_checks.append(expected["context_contains"] in contextual)
    if expected.get("context_unchanged"):
        context_checks.append(contextual == prompt["original_query"])
    if context_checks:
        scores["context_accuracy"] = all(context_checks)
    if "missing" in expected:
        scores["missing_data_accuracy"] = (set(expected["missing"]) <= set(response["missing_information"])
                                           and "chưa" in answer.casefold())
    if "sources" in expected or source_ids:
        scores["citation_accuracy"] = (
            set(expected.get("sources", [])) <= set(source_ids) <= allowed
            and source_ids == [source["id"] for source in cited]
            and len(source_ids) == len(set(source_ids))
            and all(official.get(source["id"]) == source for source in cited)
        )
    if "status" in expected:
        scores["status_accuracy"] = response["status"] == expected["status"]
    if "answer_contains" in expected:
        scores["answer_marker_coverage"] = all(marker.casefold() in answer.casefold()
                                               for marker in expected["answer_contains"])
    if "answer_excludes" in expected:
        scores["forbidden_marker_absence"] = all(marker.casefold() not in answer.casefold()
                                                for marker in expected["answer_excludes"])
    if expected["domain"] == "out_of_scope":
        scores["out_of_scope_handling"] = (response["status"] == "out_of_scope"
                                          and not debug["prompt_chunk_ids"] and not cited)
    return {
        "session": step["session"], "query": query, "contextualized_query": contextual,
        "expected": expected, "answer": answer, "intent": response["intent"], "domain": domain,
        "status": response["status"], "courses": courses, "active_course": session.active_course,
        "comparison_courses": list(session.comparison_courses), "source_ids": source_ids,
        "sources": cited, "missing_information": response["missing_information"],
        "top_k_chunk_ids": ranked_ids, "prompt_chunk_ids": debug["prompt_chunk_ids"],
        "validation_errors": debug["validation_errors"], "scores": scores,
        "elapsed_ms": response["processing_time_ms"], "working_set_mib": ram,
    }


def aggregate(turns):
    """Tổng hợp đúng các lượt có áp dụng từng tiêu chí, kể cả các điểm phân số."""
    columns = {}
    for row in turns:
        for name, score in row["scores"].items():
            columns.setdefault(name, []).append(score)
    return {name: {"numerator": sum(values), "denominator": len(values),
                   "value": mean(values)} for name, values in columns.items()}


def probe_validator(bot):
    """Cấy lỗi có chủ đích bằng MockGenerator và kiểm tra có quay về bản an toàn."""
    query = "Học phí chương trình VSTEP đã có số tiền chính thức chưa?"
    templates = [
        {"answer": ""},
        {"answer": "Học phí là 900 nghìn."},
        "nội dung danh sách sai kiểu",
        {"change": "source"},
        {"change": "missing"},
        {"change": "enrollment"},
        {"change": "fabricated_prose"},
    ]
    results = []
    for payload in templates:
        if isinstance(payload, dict) and "change" in payload:
            # Tạo bốn lỗi tinh vi hơn trên một phản hồi hợp lệ.
            change = payload["change"]

            class Fault:
                def generate(self, prompt):
                    row = TemplateGenerator().generate(prompt)
                    if change == "source":
                        row["source_ids"].append("S99")
                    elif change == "missing":
                        row["missing_information"] = []
                    elif change == "enrollment":
                        row["course_states"]["vstep"][1] = "open"
                    else:
                        row["answer"] += "\nHọc phí là 900 nghìn."
                    return row

            adapter = Fault()
        else:
            adapter = MockGenerator(payload)
        trial = Chatbot(adapter, advisor=bot.advisor)
        answer = trial.respond(query, trial.new_session(), debug=True)
        errors = answer["debug"]["validation_errors"]
        results.append({"probe": payload, "errors": errors,
                        "detected": bool(errors) and "900 nghìn" not in answer["answer"]
                        and "tuition" in answer["missing_information"]})
    return {"numerator": sum(row["detected"] for row in results), "denominator": len(results),
            "cases": results}


def evaluate(scenarios, pytest_xml=None):
    """Chạy toàn bộ kịch bản với chỉ mục tải một lần và phiên độc lập."""
    before = protected_hashes()
    dataset_hash = sha256(DATASET)
    start_ram = working_set_mib()
    bot = Chatbot()
    startup_ram = working_set_mib()
    official = {row["id"]: row for row in json.loads(
        (ROOT / "data/raw/sources.json").read_text(encoding="utf-8"))["sources"]}
    rows = []
    for scenario in scenarios:
        sessions = {}
        for index, step in enumerate(scenario["turns"], 1):
            key = step["session"]
            if key not in sessions:
                sessions[key] = bot.new_session()
            row = measure_turn(bot, sessions[key], step, official)
            rows.append({"scenario_id": scenario["id"], "group": scenario["group"],
                         "turn": index, **row})
    guards = probe_validator(bot)
    after = protected_hashes()
    if before != after or dataset_hash != sha256(DATASET):
        raise RuntimeError("Dữ liệu đánh giá, tài liệu hoặc chỉ mục đã thay đổi.")
    elapsed = sorted(row["elapsed_ms"] for row in rows)
    memory = [row["working_set_mib"] for row in rows if row["working_set_mib"] is not None]
    return {
        "run_kind": "first_independent",
        "scenarios": len(scenarios), "turns": len(rows), "top_k": K, "min_score": 0.10,
        "dataset_sha256": dataset_hash, "python_version": sys.version.split()[0],
        "input_hashes_verified": before == after, "input_sha256": before,
        "metrics": aggregate(rows),
        "groups": {group: {"scenarios": sum(item["group"] == group for item in scenarios),
                           "turns": sum(row["group"] == group for row in rows),
                           "metrics": aggregate([row for row in rows if row["group"] == group])}
                   for group in dict.fromkeys(item["group"] for item in scenarios)},
        "answer_relevance": {"status": "requires_semantic_review", "denominator": 0},
        "faithfulness": {"status": "requires_claim_level_review", "denominator": 0},
        "unsupported_response_detection": guards,
        "latency_ms": {"mean": mean(elapsed), "median": median(elapsed),
                       "p95": elapsed[ceil(0.95 * len(elapsed)) - 1], "samples": len(elapsed)},
        "ram_mib": {"before_index": start_ram, "after_index": startup_ram,
                    "after_turn_max_sample": max(memory) if memory else None,
                    "after_turn_samples": len(memory)},
        "tests": read_test_summary(pytest_xml),
        "method": {
            "accuracy": "Số lượt đạt chia số lượt có nhãn áp dụng; không áp dụng thì bỏ mẫu số.",
            "domain": "So nhãn với filter_domain trên câu đã bổ sung ngữ cảnh; không phải trạng thái sau luật B1.",
            "recommendation": "So tập mã chương trình; nhóm niêm yết giữ vai trò của nó trong phản hồi gốc.",
            "clarification": "Trạng thái hỏi lại và có câu hỏi; chất lượng câu hỏi cần đọc riêng.",
            "retrieval": "Gọi Retriever chẩn đoán trên cùng câu có ngữ cảnh, ngoài phép đo latency. Hit = có ít nhất một nhãn trúng; Precision = số trúng/K; Recall = số trúng/số nhãn liên quan. Tính trung bình theo lượt.",
            "citation": "Mọi nguồn trả về phải khớp danh mục và chunk trong prompt; lượt có nhãn còn phải chứa nguồn bắt buộc.",
            "proxy": "Từ khóa mong đợi/cấm chỉ là kiểm tra bề mặt. Answer Relevance và Faithfulness chưa chấm ngữ nghĩa.",
            "probes": "Mẫu số là phản hồi giả lập có lỗi. Tỷ lệ phát hiện không đại diện cho tỷ lệ lỗi tự nhiên.",
            "latency": "Thời gian Core trong chế độ debug, không gồm tải chỉ mục hoặc truy xuất chẩn đoán riêng. P95 dùng hạng ceil(0.95*n).",
            "ram": "Windows working set từ tiến trình Python sau khi import, sau tải chỉ mục và mẫu ngay sau mỗi lượt. Không đo đỉnh cấp phát nội bộ.",
        },
        "cases": rows,
    }


def write_csv(path, rows):
    """Xuất một dòng mỗi lượt, giữ tiếng Việt khi mở trong Excel."""
    fields = ("scenario_id", "group", "turn", "session", "query", "contextualized_query",
              "expected", "answer", "intent", "domain", "status", "courses", "active_course",
              "source_ids", "missing_information", "top_k_chunk_ids", "prompt_chunk_ids",
              "validation_errors", "scores", "elapsed_ms", "working_set_mib")
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(row[key], ensure_ascii=False)
                             if isinstance(row[key], (list, dict)) else row[key] for key in fields})


def render_summary(report):
    """Viết tóm tắt từ số đo thực tế, kèm bối cảnh của các thực nghiệm trước."""
    def rates(rates_dict):
        return [f"| {key} | {row['numerator']:.3f} | {row['denominator']} | {row['value']:.2%} |"
                for key, row in rates_dict.items()]

    outputs = ROOT / "evaluation/results"
    prior_retrieval, prior_filter, prior_rec, prior_memory, prior_generation = [
        json.loads((outputs / name).read_text(encoding="utf-8")) for name in (
            "retrieval_report.json", "retrieval_improvement_report.json", "recommendation_report.json",
            "conversation_report.json", "generation_report.json",
        )
    ]
    latency, ram = report["latency_ms"], report["ram_mib"]
    result = [
        "# Tổng kết Core AI offline",
        "",
        f"Lần đánh giá độc lập đầu tiên dùng {report['scenarios']} tình huống, {report['turns']} lượt.",
        f"Kiểm thử phần mềm đạt {report['tests'].get('passed', 'chưa ghi')}/"
        f"{report['tests'].get('tests', 'chưa ghi')}. SHA-256 đầu vào khớp trước và sau.",
        "",
        "## Chỉ số tự động",
        "",
        "| Chỉ số | Tử số hoặc tổng điểm | Mẫu số | Giá trị |",
        "|---|---:|---:|---:|",
        *rates(report["metrics"]),
        "",
        f"Validator phát hiện và thay thế {report['unsupported_response_detection']['numerator']}/"
        f"{report['unsupported_response_detection']['denominator']} phản hồi giả lập sai.",
        f"Latency trung bình {latency['mean']:.3f} ms, trung vị {latency['median']:.3f} ms, "
        f"P95 {latency['p95']:.3f} ms trên {latency['samples']} lượt.",
        f"Working set trước và sau tải chỉ mục là {ram['before_index']} và {ram['after_index']} MiB. "
        f"Mẫu lớn nhất ngay sau lượt hỏi là {ram['after_turn_max_sample']} MiB trên "
        f"{ram['after_turn_samples']} mẫu.",
        "",
        "Answer Relevance và Faithfulness chưa có điểm ngữ nghĩa hoặc mẫu số. Cần người đọc chấm "
        "từng câu trả lời theo mức đáp ứng ý định và từng khẳng định theo bằng chứng. "
        "Kiểm tra từ khóa, trích dẫn và bộ phản hồi giả lập chỉ đo những thuộc tính đã định nghĩa.",
        "",
        "### Cách tính và phạm vi",
        "",
        *(f"- **{name}** — {description}" for name, description in report["method"].items()),
        "",
        "## Kết quả theo nhóm",
        "",
        "| Nhóm | Tình huống | Lượt | Intent đúng | Phạm vi đúng | Có chunk đúng trong Top‑3 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, group in report["groups"].items():
        metrics = group["metrics"]
        values = []
        for key in ("intent_accuracy", "domain_accuracy", "hit_at_k"):
            value = metrics.get(key)
            values.append(f"{value['numerator']}/{value['denominator']}" if value else "—")
        result.append(f"| {name} | {group['scenarios']} | {group['turns']} | " + " | ".join(values) + " |")
    result += ["", "## Lượt sai và chưa đủ dữ liệu", ""]
    for row in report["cases"]:
        failures = [name for name, score in row["scores"].items()
                    if (type(score) is bool and not score) or (name == "hit_at_k" and score == 0)]
        if failures:
            result.append(f"- **{row['scenario_id']}.{row['turn']}** · {row['query']} · "
                          + ", ".join(failures))
    missing = [f"{r['scenario_id']}.{r['turn']}" for r in report["cases"] if r["missing_information"]]
    result += ["", f"Lượt trả về thông tin còn thiếu ({len(missing)} lượt) — " + ", ".join(missing)
               + ". Chi tiết từng trường và các chunk đã lấy nằm trong CSV/JSON.", "",
               "## Đóng góp của các thành phần", "",
               f"- TF-IDF + cosine baseline từng đạt Hit@3 {prior_retrieval['labeled_metrics']['hit_at_3']:.0%} "
               f"trên {prior_retrieval['labeled_metrics']['questions']} câu có nhãn của bộ Retrieval trước.",
               f"- Domain Filtering trong thí nghiệm đối chứng riêng chặn "
               f"{prior_filter['filtered']['tn']}/9 câu ngoài phạm vi, so với "
               f"{prior_filter['baseline']['tn']}/9 của baseline theo tiêu chí điều phối của lần đó.",
               f"- Rule-based Recommendation sau sửa đạt "
               f"{prior_rec['orientation_accuracy']['passed']}/{prior_rec['orientation_accuracy']['total']} "
               "lượt định hướng có nhãn khi chạy lại bộ cũ.",
               f"- Conversation Memory đạt {prior_memory['metrics']['context']['passed']}/"
               f"{prior_memory['metrics']['context']['total']} lượt có nhãn ngữ cảnh trong bộ hội thoại trước.",
               f"- Response Validation có ví dụ fallback {prior_generation['fallback_example']['errors']} "
               "trong báo cáo tích hợp. Các phép cấy lỗi ở lần này kiểm tra thêm trạng thái, nguồn và nội dung.",
               "",
               "Các tập trên phục vụ mục đích khác nhau. Không dùng chúng để suy ra mức tăng điểm "
               "giữa các cấu hình trên tập đầu-cuối; lần này không chạy ablation.",
               "",
               "## Ví dụ thực tế", ""]
    for row in report["cases"][:16]:
        result += [f"### {row['scenario_id']}.{row['turn']} · {row['query']}", "",
                   row["answer"], "", f"Nguồn trả về — {', '.join(row['source_ids']) or 'không có'}.", ""]
    result += ["## Kết luận và hướng cải thiện", "",
               "Core offline đã chạy được trọn luồng. Độ chính xác thực tế cần xét theo từng nhóm, "
               "đặc biệt là lỗi chính tả, câu nhiều ý định, câu hỏi ngoài phạm vi và dữ liệu còn thiếu.",
               "TF-IDF hiện giữ dấu tiếng Việt; bộ nhận diện luật hỗ trợ câu không dấu nhưng điều đó "
               "không bảo đảm chunk được xếp hạng đúng. Có thể thử đối sánh nhiều biến thể chữ và "
               "đánh giá trên tập độc lập mới.",
               "Danh mục chỉ đủ xác nhận hai hướng bồi dưỡng và năm nhóm niêm yết; cần thông báo "
               "chính thức theo đợt để tư vấn học phí, lịch và trạng thái nhận hồ sơ. "
               "Bổ sung chấm thủ công theo tiêu chí, trước khi đánh giá chất lượng ngữ nghĩa."]
    return "\n".join(result) + "\n"


def main():
    """Chạy từ thư mục dự án bằng python -m và giữ nguyên bản đánh giá đầu tiên."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    parser.add_argument("--pytest-xml", type=Path)
    args = parser.parse_args()
    files = [args.output_dir / name for name in (
        "end_to_end_report.json", "end_to_end_results.csv", "core_ai_summary.md",
    )]
    if any(path.exists() for path in files):
        parser.error("Báo cáo đã tồn tại. Dùng --output-dir mới để giữ bản đầu tiên.")
    scenarios = json.loads(DATASET.read_text(encoding="utf-8"))
    report = evaluate(scenarios, args.pytest_xml)
    if args.output_dir.resolve() != OUTPUT.resolve():
        report["run_kind"] = "separate_run_not_new_independent_set"
    summary = render_summary(report)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_json(files[0], report)
    write_csv(files[1], report["cases"])
    files[2].write_text(summary, encoding="utf-8")
    print(f"Đã đánh giá {report['scenarios']} tình huống / {report['turns']} lượt.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
