"""Slows down password guessing."""

import time
from threading import Lock

MAX_ATTEMPTS = 5
WINDOW_SECONDS = 300

# shortcut: kept in memory, move to PostgreSQL when more than one API process runs.
_attempts: dict[str, list[float]] = {}
_lock = Lock()


def seconds_until_allowed(client: str) -> int:
    """Count an attempt and return 0, or return how long to wait without counting it."""
    now = time.monotonic()
    with _lock:
        for key, times in list(_attempts.items()):
            _attempts[key] = [t for t in times if now - t < WINDOW_SECONDS]
            if not _attempts[key]:
                del _attempts[key]
        recent = _attempts.setdefault(client, [])
        if len(recent) >= MAX_ATTEMPTS:
            return int(recent[0] + WINDOW_SECONDS - now) + 1
        # Counted before the password is checked, so parallel guesses cannot slip through.
        recent.append(now)
        return 0


def forget(client: str) -> None:
    with _lock:
        _attempts.pop(client, None)
