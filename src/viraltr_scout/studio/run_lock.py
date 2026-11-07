from __future__ import annotations

import json
import os
import time
from pathlib import Path


DEFAULT_STALE_SECONDS = 6 * 60 * 60


class RunLockBusy(RuntimeError):
    """Another local ViralTR worker currently holds the run lock."""


class RunLock:
    """Single-machine lock so two local workers never process or pay twice.

    The Windows Scheduled Task stops the worker after 4 hours, so a lock older
    than ``stale_seconds`` (default 6 hours) is treated as left behind by a
    killed/crashed process and is taken over.
    """

    def __init__(self, path: Path, *, stale_seconds: float = DEFAULT_STALE_SECONDS):
        self.path = Path(path)
        self.stale_seconds = float(stale_seconds)
        self._held = False

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove()
                    continue
                raise RunLockBusy(f"Another ViralTR worker holds {self.path}.")
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "acquired_at": time.time()}, handle)
            self._held = True
            return
        raise RunLockBusy(f"Could not acquire {self.path}.")

    def release(self) -> None:
        if self._held:
            self._remove()
            self._held = False

    def __enter__(self) -> "RunLock":
        self.acquire()
        return self

    def __exit__(self, *exc_info) -> None:
        self.release()

    def _is_stale(self) -> bool:
        try:
            age = time.time() - self.path.stat().st_mtime
        except FileNotFoundError:
            return True
        return age > self.stale_seconds

    def _remove(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
