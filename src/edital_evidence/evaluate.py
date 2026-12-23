import json
from collections import Counter
from pathlib import Path

from .corpus import Passage
from .search import SearchIndex, fold


def supports(passage: Passage, expected: dict) -> bool:
    return (
        passage.document.id == expected["document"]
        and passage.page in expected["pages"]
        and all(fold(fact) in fold(passage.text) for fact in expected["facts"])
    )


def evaluate(index: SearchIndex, dataset: Path) -> dict:
    stats = Counter()
    results = []
    for row in json.loads(dataset.read_text(encoding="utf-8")):
        hits = index.search(row["question"], row.get("document"))
        expected = row.get("evidence")
        rank = None
        if expected is None:
            stats["unanswerable"] += 1
            stats["correct_abstentions"] += not hits
        else:
            stats["answerable"] += 1
            for position, hit in enumerate(hits, start=1):
                if supports(hit.passage, expected):
                    rank = position
                    break
            stats["hit_at_1"] += rank == 1
            stats["hit_at_3"] += rank is not None
            stats["false_abstentions"] += not hits
        results.append(
            {
                "id": row["id"],
                "question": row["question"],
                "rank": rank,
                "abstained": not hits,
                "returned_pages": [
                    {"document": hit.passage.document.id, "page": hit.passage.page} for hit in hits
                ],
            }
        )
    return {"summary": dict(stats), "results": results}
