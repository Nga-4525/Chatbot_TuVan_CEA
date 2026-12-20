"""Kiểm thử công cụ chấm và hợp đồng đầu-cuối, không ép tập đánh giá đạt điểm tuyệt đối."""

import json

import pytest

from evaluation.evaluate_chatbot import DATASET, ROOT, aggregate, score_retrieval
from src.chatbot import Chatbot
from src.indexer import CHUNKS


def test_dataset_is_new_and_labels_reference_existing_evidence():
    scenarios = json.loads(DATASET.read_text(encoding="utf-8"))
    chunks = {row["chunk_id"] for row in json.loads(CHUNKS.read_text(encoding="utf-8"))}
    sources = {row["id"] for row in json.loads(
        (ROOT / "data/raw/sources.json").read_text(encoding="utf-8"))["sources"]}
    prior_queries = set()
    for path in DATASET.parent.glob("*_questions.json"):
        if path == DATASET:
            continue
        for item in json.loads(path.read_text(encoding="utf-8")):
            for row in item.get("turns", [item]):
                query = row.get("query", row.get("question"))
                if query:
                    prior_queries.add(query.strip().casefold())
    assert len(scenarios) == 60
    assert len({row["id"] for row in scenarios}) == len(scenarios)
    assert any(len(row["turns"]) > 1 for row in scenarios)
    assert any(len({step["session"] for step in row["turns"]}) > 1 for row in scenarios)
    for scenario in scenarios:
        for turn in scenario["turns"]:
            assert turn["query"].strip().casefold() not in prior_queries
            assert set(turn["expected"].get("relevant_chunks", [])) <= chunks
            assert set(turn["expected"].get("sources", [])) <= sources


def test_metric_denominators_and_fixed_k_precision():
    score = score_retrieval(["a", "z"], ["a", "b"])
    assert score == {"hit_at_k": 1, "precision_at_k": 1 / 3, "recall_at_k": 1 / 2}
    assert score_retrieval(["a"], None) == {}
    result = aggregate([{"scores": {"intent": True}}, {"scores": {}},
                        {"scores": {"intent": False, "sources": True}}])
    assert result["intent"] == {"numerator": 1, "denominator": 2, "value": 0.5}
    assert result["sources"]["denominator"] == 1


@pytest.fixture(scope="module")
def bot():
    return Chatbot()


def test_independent_sessions_keep_references_and_missing_data(bot):
    first, second = bot.new_session(), bot.new_session()
    bot.respond("VSTEP", first)
    bot.respond("TOEFL", second)
    response = bot.respond("Học phí thế nào?", first, debug=True)
    assert first.active_course == "vstep" and second.active_course == "toefl"
    assert response["missing_information"] and "tuition" in response["missing_information"]
    assert not response["debug"]["validation_errors"]
    assert len(first.history()) == 2 and len(second.history()) == 1


def test_public_answer_uses_checked_source_without_debug(bot):
    answer = bot.respond("Liên hệ Trung tâm bằng cách nào?", bot.new_session())
    assert "0256 6533 888" in answer["answer"]
    assert "S01" in answer["source_ids"]
    assert "debug" not in answer
