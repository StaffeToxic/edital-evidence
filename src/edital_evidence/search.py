import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

import snowballstemmer

from .corpus import Passage

STOP = frozenset(
    "a ao aos as com como da das de do dos e em essa esse esta este ha isso na nas no nos o os "
    "ou para partir pela pelas pelo pelos por qual quais quando quanto quantos quantas que quem "
    "sao se sem ser sobre tem ter um uma voce pode podem existe".split()
)
WORD = re.compile(r"[^\W_]+", re.UNICODE)
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")


def fold(text: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", text.lower())
        if not unicodedata.combining(char)
    )


@lru_cache(maxsize=8192)
def stem(word: str) -> str:
    return fold(snowballstemmer.stemmer("portuguese").stemWord(word))


def tokens(text: str) -> list[str]:
    return [stem(word) for word in WORD.findall(text.lower()) if fold(word) not in STOP]


@dataclass(frozen=True)
class Hit:
    passage: Passage
    score: float
    coverage: float


class SearchIndex:
    def __init__(self, passages: list[Passage]):
        self.passages = passages
        self.frequencies = [Counter(tokens(passage.text)) for passage in passages]
        self.lengths = [freq.total() for freq in self.frequencies]
        self.years = [set(YEAR.findall(passage.text)) for passage in passages]
        self.average_length = sum(self.lengths) / max(len(passages), 1) or 1
        self.document_frequencies = Counter(
            term for frequency in self.frequencies for term in frequency
        )

    def search(
        self,
        question: str,
        document_id: str | None = None,
        limit: int | None = 3,
        abstain: bool = True,
    ) -> list[Hit]:
        """Rank passages; without `abstain`, keep every passage that shares a term."""
        query = set(tokens(question))
        if not query:
            return []
        years = set(YEAR.findall(question))

        weights = {
            term: math.log1p(
                (len(self.passages) - self.document_frequencies[term] + 0.5)
                / (self.document_frequencies[term] + 0.5)
            )
            for term in sorted(query)
        }
        total_weight = sum(weights.values())
        hits = []
        for passage, frequency, length, passage_years in zip(
            self.passages, self.frequencies, self.lengths, self.years
        ):
            if document_id is not None and passage.document.id != document_id:
                continue
            if not years <= passage_years:
                continue
            matches = sorted(query & frequency.keys())
            coverage = sum(weights[term] for term in matches) / total_weight
            if not matches or (abstain and (len(matches) < min(2, len(query)) or coverage < 0.48)):
                continue
            normalization = 1.5 * (0.25 + 0.75 * length / self.average_length)
            score = sum(
                weights[term] * frequency[term] * 2.5 / (frequency[term] + normalization)
                for term in matches
            )
            hits.append(Hit(passage, score, coverage))
        return sorted(hits, key=lambda hit: (-hit.score, -hit.coverage))[:limit]
