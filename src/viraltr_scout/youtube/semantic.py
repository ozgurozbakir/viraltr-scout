from __future__ import annotations

import re
import unicodedata
from collections import Counter

from ..models import VideoCandidate


_WORD_RE = re.compile(r"[0-9A-Za-zÇĞİÖŞÜçğıöşüÀ-ÿ]{2,}")

_STOPWORDS = {
    # English
    "the", "and", "for", "with", "from", "that", "this", "your", "you", "how",
    "what", "why", "are", "was", "were", "will", "into", "about", "video",
    # Turkish
    "ve", "bir", "bu", "için", "ile", "nasıl", "nedir", "neden", "olan",
    "olarak", "çok", "daha", "video",
    # French / German common noise
    "les", "des", "une", "pour", "avec", "dans", "sur", "est", "der", "die",
    "das", "und", "mit", "von", "für", "ist", "ein", "eine",
}

_DOMAIN_TRANSLATIONS = {
    "artificial intelligence": "yapay zeka",
    "machine learning": "makine öğrenmesi",
    "electric vehicle": "elektrikli araç",
    "electric vehicles": "elektrikli araçlar",
    "battery": "batarya",
    "batteries": "bataryalar",
    "robot": "robot",
    "robots": "robotlar",
    "space": "uzay",
    "science": "bilim",
    "technology": "teknoloji",
    "engineering": "mühendislik",
    "fire": "yangın",
    "wildfire": "orman yangını",
    "factory": "fabrika",
    "computer": "bilgisayar",
    "privacy": "gizlilik",
    "surveillance": "gözetim",
    "security": "güvenlik",
    "office suite": "ofis programı",
}


def build_semantic_queries(candidate: VideoCandidate, max_queries: int = 2) -> tuple[str, ...]:
    title = normalize_space(candidate.title)
    description = normalize_space(candidate.description or "")
    combined = f"{title} {description}".strip()

    queries: list[str] = []
    translated = translate_known_phrases(title)
    if translated != title:
        queries.append(f"{translated} türkçe")

    keywords = extract_keywords(combined, limit=5)
    if keywords:
        topic = " ".join(keywords)
        queries.append(f"{topic} türkçe")
        queries.append(f"{topic} nedir")

    queries.append(f"{title} türkçe")

    unique: list[str] = []
    seen: set[str] = set()
    for query in queries:
        normalized = normalize_space(query)
        key = normalized.casefold()
        if normalized and key not in seen:
            seen.add(key)
            unique.append(normalized)
        if len(unique) >= max_queries:
            break

    return tuple(unique)


def extract_keywords(text: str, limit: int = 5) -> list[str]:
    words = _WORD_RE.findall(text)
    scored: Counter[str] = Counter()

    for word in words:
        folded = fold(word)
        if folded in _STOPWORDS or len(folded) < 3:
            continue
        score = 2 if word[:1].isupper() else 1
        scored[word] += score

    return [word for word, _ in scored.most_common(limit)]


def translate_known_phrases(text: str) -> str:
    result = text
    lower = text.casefold()
    for source, target in _DOMAIN_TRANSLATIONS.items():
        if source in lower:
            result = re.sub(re.escape(source), target, result, flags=re.I)
    return normalize_space(result)


def fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(char for char in normalized if not unicodedata.combining(char)).casefold()


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
