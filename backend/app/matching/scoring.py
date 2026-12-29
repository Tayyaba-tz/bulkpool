"""Matching rules for product requests. Pure functions only, no database access.

Each rule gives a value from 0.0 (no match) to 1.0 (exact match). The final score
is a weighted average from 0 to 100. A rule that cannot be checked (for example, a
request with no deadline) is left out and the other weights are scaled up, so a
missing field never lowers the score unfairly.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher

WEIGHTS: dict[str, float] = {"text": 0.40, "category": 0.20, "location": 0.25, "deadline": 0.15}
MAX_DISTANCE_KM = 50.0
MAX_DEADLINE_GAP_DAYS = 30
CITY_ONLY_SCORE = 0.7

_WORD = re.compile(r"[a-z0-9]+")
_STOP_WORDS = frozenset({"a", "an", "and", "for", "in", "of", "on", "or", "the", "to", "with"})


@dataclass(frozen=True)
class MatchInput:
    text: str = ""
    category: str | None = None
    city: str | None = None
    lat: float | None = None
    lng: float | None = None
    deadline: date | None = None

    @property
    def has_location(self) -> bool:
        return (self.lat is not None and self.lng is not None) or bool(self.city)


def _normalise(text: str) -> str:
    return " ".join(_WORD.findall(text.lower()))


def _tokens(text: str) -> set[str]:
    words: set[str] = set()
    for word in _WORD.findall(text.lower()):
        if len(word) > 3 and word.endswith("s"):
            word = word[:-1]  # "keyboards" and "keyboard" count as the same word
        if word not in _STOP_WORDS and len(word) > 1:
            words.add(word)
    return words


def text_score(a: str, b: str) -> float:
    """Blend of word overlap (Jaccard) and character similarity. Typos still score well."""
    words_a, words_b = _tokens(a), _tokens(b)
    if not words_a or not words_b:
        return 0.0
    overlap = len(words_a & words_b) / len(words_a | words_b)
    similarity = SequenceMatcher(None, _normalise(a), _normalise(b)).ratio()
    return 0.6 * overlap + 0.4 * similarity


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in kilometres (haversine formula)."""
    earth_radius_km = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lng2 - lng1)
    h = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * earth_radius_km * math.asin(math.sqrt(h))


def location_score(a: MatchInput, b: MatchInput) -> float:
    if None not in (a.lat, a.lng, b.lat, b.lng):
        distance = distance_km(a.lat, a.lng, b.lat, b.lng)
        return max(0.0, 1.0 - distance / MAX_DISTANCE_KM)
    if a.city and b.city and a.city.strip().lower() == b.city.strip().lower():
        return CITY_ONLY_SCORE
    return 0.0


def deadline_score(a: date, b: date) -> float:
    gap_days = abs((a - b).days)
    return max(0.0, 1.0 - gap_days / MAX_DEADLINE_GAP_DAYS)


def score_pair(query: MatchInput, candidate: MatchInput) -> tuple[int, dict[str, int]]:
    """Return (score from 0 to 100, score for each rule). Only rules both sides can be checked on are used."""
    parts: dict[str, float] = {}
    if query.text.strip() and candidate.text.strip():
        parts["text"] = text_score(query.text, candidate.text)
    if query.category and candidate.category:
        parts["category"] = 1.0 if query.category == candidate.category else 0.0
    if query.has_location and candidate.has_location:
        parts["location"] = location_score(query, candidate)
    if query.deadline and candidate.deadline:
        parts["deadline"] = deadline_score(query.deadline, candidate.deadline)
    if not parts:
        return 0, {}
    total_weight = sum(WEIGHTS[name] for name in parts)
    weighted = sum(WEIGHTS[name] * value for name, value in parts.items())
    score = round(100 * weighted / total_weight)
    return score, {name: round(100 * value) for name, value in parts.items()}
