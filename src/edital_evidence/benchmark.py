import math
from operator import mul

from .corpus import Passage
from .embeddings import Embedder
from .evaluate import supports
from .search import YEAR, SearchIndex

METHODS = ("bm25", "dense", "hybrid")
SCOPES = ("document", "corpus")
RRF_K = 60
CONTEXT_MIN_WORDS = 30


def fuse(*rankings: list[int]) -> list[int]:
    """Reciprocal rank fusion over passage positions."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, position in enumerate(ranking, start=1):
            scores[position] = scores.get(position, 0) + 1 / (RRF_K + rank)
    return sorted(scores, key=lambda position: (-scores[position], position))


def rank_of(passages: list[Passage], expected: dict | None) -> int | None:
    if expected is None:
        return None
    return next((n for n, item in enumerate(passages, start=1) if supports(item, expected)), None)


def embedding_text(passage: Passage, titles: bool) -> str:
    title = f"{passage.document.title}. " if titles else ""
    return f"passage: {title}{passage.text}"


def rank_questions(
    passages: list[Passage], questions: list[dict], embed: Embedder, titles: bool = False
) -> list[dict]:
    """Rank every question with every method, in both scopes, without abstaining."""
    for row in questions:
        if row["evidence"] and rank_of(passages, row["evidence"]) is None:
            raise ValueError(f"Nenhuma passagem contém a evidência de {row['id']}")

    index = SearchIndex(passages)
    positions = {id(passage): position for position, passage in enumerate(passages)}
    passage_vectors = embed([embedding_text(passage, titles) for passage in passages])
    question_vectors = embed([f"query: {row['question']}" for row in questions])

    results = []
    for row, vector in zip(questions, question_vectors):
        similarity = [sum(map(mul, vector, other)) for other in passage_vectors]
        years = set(YEAR.findall(row["question"]))
        for scope in SCOPES:
            document = row["document"] if scope == "document" else None
            pool = [
                position
                for position, passage in enumerate(passages)
                if document in (None, passage.document.id) and years <= index.years[position]
            ]
            dense = sorted(pool, key=lambda position: (-similarity[position], position))
            lexical = [
                positions[id(hit.passage)]
                for hit in index.search(row["question"], document, limit=None, abstain=False)
            ]
            demo = index.search(row["question"], document)
            rankings = {"bm25": lexical, "dense": dense, "hybrid": fuse(lexical, dense)}
            results.append(
                {
                    "id": row["id"],
                    "kind": row.get("kind"),
                    "scope": scope,
                    "answerable": row["evidence"] is not None,
                    "bm25_abstains": not demo,
                    "bm25_demo_rank": rank_of([hit.passage for hit in demo], row["evidence"]),
                    "similarity": round(similarity[dense[0]], 4) if dense else None,
                    "ranks": {
                        method: rank_of([passages[n] for n in ranking], row["evidence"])
                        for method, ranking in rankings.items()
                    },
                }
            )
    return results


def abstains(result: dict, method: str, threshold: float) -> bool:
    """BM25 keeps the rule used by the demo; the others need a similar enough passage."""
    if method == "bm25":
        return result["bm25_abstains"]
    return result["similarity"] is None or result["similarity"] < threshold


def choose_threshold(results: list[dict]) -> float:
    """Pick the cut that best separates answerable from unanswerable questions."""
    values = sorted({r["similarity"] for r in results if r["similarity"] is not None})
    cuts = [values[0], *((low + high) / 2 for low, high in zip(values, values[1:]))]
    groups = [[r for r in results if r["answerable"] is flag] for flag in (True, False)]

    def balanced_accuracy(cut: float) -> float:
        answered, abstained = (
            sum(abstains(r, "dense", cut) is not flag for r in group) / len(group)
            for flag, group in zip((True, False), groups)
        )
        return answered + abstained

    return round(max(cuts, key=balanced_accuracy), 4)


def summarize(results: list[dict], method: str, threshold: float) -> dict:
    answerable = [r for r in results if r["answerable"]]
    unanswerable = [r for r in results if not r["answerable"]]
    ranks = [r["ranks"][method] for r in answerable]
    if method == "bm25":
        kept = [r["bm25_demo_rank"] for r in answerable]
    else:
        kept = [None if abstains(r, method, threshold) else r["ranks"][method] for r in answerable]
    return {
        "answerable": len(answerable),
        "hit_at_1": sum(rank == 1 for rank in ranks),
        "hit_at_3": sum(rank is not None and rank <= 3 for rank in ranks),
        "mrr_at_10": round(
            sum(1 / rank for rank in ranks if rank is not None and rank <= 10) / len(ranks), 3
        ),
        "with_abstention": {
            "hit_at_1": sum(rank == 1 for rank in kept),
            "hit_at_3": sum(rank is not None and rank <= 3 for rank in kept),
            "false_abstentions": sum(abstains(r, method, threshold) for r in answerable),
            "unanswerable": len(unanswerable),
            "correct_abstentions": sum(abstains(r, method, threshold) for r in unanswerable),
        },
    }


def sign_test(results: list[dict], method: str) -> dict:
    """Paired comparison with BM25 on hit@3, with an exact two-sided p-value."""

    def hit(result: dict, name: str) -> bool:
        rank = result["ranks"][name]
        return rank is not None and rank <= 3

    pairs = [(hit(r, method), hit(r, "bm25")) for r in results if r["answerable"]]
    wins, losses = pairs.count((True, False)), pairs.count((False, True))
    total = wins + losses
    tail = sum(math.comb(total, k) for k in range(min(wins, losses) + 1)) / 2**total
    return {"wins": wins, "losses": losses, "p_value": round(min(1.0, 2 * tail), 4)}


def summarize_split(results: list[dict], threshold: float) -> dict:
    summary = {}
    for scope in SCOPES:
        scoped = [r for r in results if r["scope"] == scope]
        summary[scope] = {}
        for method in METHODS:
            entry = summarize(scoped, method, threshold)
            for kind in ("lexical", "paraphrase"):
                ranks = [r["ranks"][method] for r in scoped if r["kind"] == kind]
                if ranks:
                    entry[f"{kind}_hit_at_3"] = sum(n is not None and n <= 3 for n in ranks)
            if method != "bm25":
                entry["versus_bm25"] = sign_test(scoped, method)
            summary[scope][method] = entry
    return summary


def run_benchmark(
    calibration: tuple[list[Passage], list[dict]],
    test: tuple[list[Passage], list[dict]],
    embed: Embedder,
    titles: bool = False,
) -> dict:
    """Choose the abstention threshold on `calibration`, then measure on `test`."""
    calibration_results = rank_questions(*calibration, embed, titles)
    threshold = choose_threshold([r for r in calibration_results if r["scope"] == "document"])
    test_results = rank_questions(*test, embed, titles)
    return {
        "threshold": threshold,
        "calibration": {
            "summary": summarize_split(calibration_results, threshold),
            "results": calibration_results,
        },
        "test": {"summary": summarize_split(test_results, threshold), "results": test_results},
    }


def compare_context(plain: dict, context: dict) -> dict:
    """Pair dense search over contextual passages with BM25 over the demo's passages."""
    comparison = {}
    for scope in SCOPES:
        before, after = (
            [r for r in report["test"]["results"] if r["scope"] == scope]
            for report in (plain, context)
        )
        pairs = [
            {
                "answerable": old["answerable"],
                "ranks": {"bm25": old["ranks"]["bm25"], "dense": new["ranks"]["dense"]},
            }
            for old, new in zip(before, after, strict=True)
        ]
        comparison[scope] = sign_test(pairs, "dense")
    return comparison
