"""Short, blocking OS file lock for Goal Scout storage reservations.

Moved from the local coordination module (Lyra/Atlas tooling) so Goal Scout has no
dependency on agent-coordination code. Unlike ``studio.run_lock.RunLock`` (a
long-running worker lock with stale takeover), this waits briefly and relies on the
operating system to release the lock if the process dies.
"""
from __future__ import annotations

import errno
import os
import time
from contextlib import contextmanager
from pathlib import Path

from .model import GoalError


class StorageBusy(GoalError):
    """Another Goal Scout writer holds the storage lock."""


@contextmanager
def file_lock(path: Path, timeout: float = 2.0):
    """One byte, persistent file; the OS releases its lock even after process death."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        if path.stat().st_size == 0:
            handle.write(b"\0")
            handle.flush()
        deadline = time.monotonic() + timeout
        while True:
            try:
                handle.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if time.monotonic() >= deadline:
                    raise StorageBusy("Goal Scout storage is busy; retry later") from exc
                time.sleep(0.02)
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
