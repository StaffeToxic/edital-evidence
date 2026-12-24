import hashlib
import io
import json
from pathlib import Path

import pytest

from edital_evidence import embeddings
from edital_evidence.benchmark import (
    choose_threshold,
    compare_context,
    embedding_text,
    fuse,
    run_benchmark,
    sign_test,
)
from edital_evidence.corpus import (
    DOCUMENTS,
    TEST_DOCUMENTS,
    VALIDATION_DOCUMENTS,
    Passage,
    merge_short,
)
from edital_evidence.evaluate import evaluate
from edital_evidence.search import SearchIndex

FIRST, SECOND = DOCUMENTS[:2]
PASSAGES = [
    Passage(FIRST, 1, "O pagamento da bolsa será feito em conta corrente do estudante."),
    Passage(FIRST, 2, "As inscrições terminam em 19/06/2027."),
    Passage(SECOND, 1, "As inscrições terminam em 22/06/2027."),
]
QUESTIONS = [
    {
        "id": "a",
        "kind": "paraphrase",
        "document": FIRST.id,
        "question": "Onde cai o dinheiro?",
        "evidence": {"document": FIRST.id, "pages": [1], "facts": ["conta corrente"]},
    },
    {
        "id": "b",
        "kind": "lexical",
        "document": FIRST.id,
        "question": "Quando terminam as inscrições?",
        "evidence": {"document": FIRST.id, "pages": [2], "facts": ["19/06/2027"]},
    },
    {
        "id": "c",
        "kind": "unanswerable",
        "document": FIRST.id,
        "question": "Quanto custa o estacionamento?",
        "evidence": None,
    },
]


def fake_embed(texts):
    """Two topics, money and deadlines, plus a neutral direction."""
    vectors = []
    for text in texts:
        if "dinheiro" in text or "pagamento" in text:
            vectors.append([1.0, 0.0, 0.0])
        elif "termina" in text:
            vectors.append([0.0, 1.0, 0.0])
        else:
            vectors.append([0.0, 0.0, 1.0])
    return vectors


def test_benchmark_separates_ranking_from_abstention(tmp_path):
    dataset = tmp_path / "questions.json"
    dataset.write_text(json.dumps(QUESTIONS), encoding="utf-8")
    report = run_benchmark((PASSAGES, QUESTIONS), (PASSAGES, QUESTIONS), fake_embed)
    assert 0 < report["threshold"] <= 1
    summary = report["test"]["summary"]["document"]
    assert summary["bm25"]["hit_at_3"] == 1
    demo = evaluate(SearchIndex(PASSAGES), dataset)["summary"]
    assert summary["bm25"]["with_abstention"] == {
        key: value for key, value in demo.items() if key != "answerable"
    }
    assert summary["dense"]["hit_at_1"] == 2
    assert summary["dense"]["mrr_at_10"] == 1.0
    assert summary["dense"]["paraphrase_hit_at_3"] == 1
    assert summary["dense"]["with_abstention"] == {
        "hit_at_1": 2,
        "hit_at_3": 2,
        "false_abstentions": 0,
        "unanswerable": 1,
        "correct_abstentions": 1,
    }
    assert summary["dense"]["versus_bm25"] == {"wins": 1, "losses": 0, "p_value": 1.0}
    assert {row["scope"] for row in report["test"]["results"]} == {"document", "corpus"}


def test_benchmark_rejects_evidence_missing_from_the_passages():
    broken = [{**QUESTIONS[0], "evidence": {**QUESTIONS[0]["evidence"], "pages": [9]}}]
    with pytest.raises(ValueError, match="evidência de a"):
        run_benchmark((PASSAGES, QUESTIONS), (PASSAGES, broken), fake_embed)


def test_fusion_rewards_agreement_between_rankings():
    assert fuse([3, 1], [1, 2])[0] == 1
    assert fuse([], [2, 0]) == [2, 0]


def test_threshold_uses_the_gap_between_groups():
    rows = [(0.9, True), (0.8, True), (0.6, False), (0.5, False)]
    results = [{"similarity": value, "answerable": flag} for value, flag in rows]
    assert choose_threshold(results) == 0.7


def test_sign_test_is_exact_and_two_sided():
    row = {"answerable": True, "ranks": {"dense": 1, "bm25": None}}
    assert sign_test([row] * 6, "dense") == {"wins": 6, "losses": 0, "p_value": 0.0312}


def test_ranking_without_abstention_keeps_weak_matches():
    index = SearchIndex(PASSAGES)
    question = "Qual estudante paga estacionamento, creche e notebook?"
    assert index.search(question) == []
    assert [hit.passage.page for hit in index.search(question, abstain=False)] == [1]


def test_model_file_is_pinned_and_reused(tmp_path, monkeypatch):
    data = b"weights"
    monkeypatch.setattr(embeddings, "urlopen", lambda url, timeout: io.BytesIO(data))
    digest = hashlib.sha256(data).hexdigest()
    path = embeddings.cached_model_file("onnx/model.onnx", digest, tmp_path)
    assert path.read_bytes() == data
    with pytest.raises(ValueError, match="conteúdo publicado mudou"):
        embeddings.cached_model_file("onnx/other.onnx", "0" * 64, tmp_path)
    assert [item.name for item in tmp_path.iterdir()] == ["model.onnx"]
    monkeypatch.setattr(embeddings, "urlopen", lambda *a, **k: pytest.fail("network reused"))
    assert embeddings.cached_model_file("onnx/model.onnx", digest, tmp_path) == path


def test_short_sections_are_joined_without_losing_words():
    blocks = [["1.", "Objeto"], ["1.1", "a", "b", "c"], ["2.", "Fim"]]
    assert merge_short(blocks, 0) == blocks
    assert merge_short(blocks, 3) == [["1.", "Objeto", "1.1", "a", "b", "c"], ["2.", "Fim"]]


def test_context_adds_the_title_only_to_the_embedded_text():
    assert embedding_text(PASSAGES[0], titles=False) == f"passage: {PASSAGES[0].text}"
    assert embedding_text(PASSAGES[0], titles=True) == (
        f"passage: {FIRST.title}. {PASSAGES[0].text}"
    )


def test_context_is_compared_with_bm25_over_the_original_passages():
    report = run_benchmark((PASSAGES, QUESTIONS), (PASSAGES, QUESTIONS), fake_embed)
    assert compare_context(report, report)["document"] == {"wins": 1, "losses": 0, "p_value": 1.0}


@pytest.mark.parametrize(
    ("name", "documents", "total"),
    [
        ("questions-test.json", TEST_DOCUMENTS, 44),
        ("questions-validation.json", VALIDATION_DOCUMENTS, 39),
    ],
)
def test_held_out_questions_are_well_formed(name, documents, total):
    path = Path(__file__).parents[1] / "evaluation" / name
    rows = json.loads(path.read_text(encoding="utf-8"))
    assert len({row["id"] for row in rows}) == len(rows) == total
    assert {row["document"] for row in rows} == {document.id for document in documents}
    for row in rows:
        assert (row["evidence"] is None) == (row["kind"] == "unanswerable")
        if row["evidence"]:
            assert row["evidence"]["document"] == row["document"]
            assert row["evidence"]["pages"] and row["evidence"]["facts"]
