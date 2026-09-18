from __future__ import annotations

from typing import Protocol

from ..models import VideoCandidate


class Collector(Protocol):
    async def collect(self, limit: int) -> list[VideoCandidate]:
        ...
