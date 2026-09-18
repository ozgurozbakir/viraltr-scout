from __future__ import annotations

import re
import unicodedata

from .models import VideoCandidate


_TOKEN_RE = re.compile(r"[0-9a-zA-ZçğıöşüÇĞİÖŞÜ]+")


def topic_fingerprint(candidate: VideoCandidate) -> str:
    tokens = [_fold(token) for token in _TOKEN_RE.findall(candidate.title)]
    tokens = [token for token in tokens if len(token) >= 3]
    return " ".join(sorted(dict.fromkeys(tokens)))


def dedupe_candidates(candidates: list[VideoCandidate]) -> list[VideoCandidate]:
    by_source_key: dict[str, VideoCandidate] = {}
    by_topic: dict[tuple[str, str], VideoCandidate] = {}

    for candidate in candidates:
        if candidate.key in by_source_key:
            by_source_key[candidate.key] = _prefer(by_source_key[candidate.key], candidate)
            continue

        by_source_key[candidate.key] = candidate
        fingerprint = topic_fingerprint(candidate)
        if not fingerprint:
            continue

        bucket = (candidate.track.value, fingerprint)
        existing = by_topic.get(bucket)
        if existing is None:
            by_topic[bucket] = candidate
            continue

        preferred = _prefer(existing, candidate)
        by_topic[bucket] = preferred
        loser = candidate if preferred is existing else existing
        by_source_key.pop(loser.key, None)

    return list(by_source_key.values())


def _prefer(left: VideoCandidate, right: VideoCandidate) -> VideoCandidate:
    left_views = left.views_all_time or 0
    right_views = right.views_all_time or 0
    if right_views != left_views:
        return right if right_views > left_views else left

    left_richness = sum(bool(value) for value in (left.author, left.description, left.license_url))
    right_richness = sum(bool(value) for value in (right.author, right.description, right.license_url))
    return right if right_richness > left_richness else left


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(char for char in normalized if not unicodedata.combining(char)).casefold()
