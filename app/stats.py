"""Contadores em memoria, para conferir o que a app emitiu."""

import logging
import threading
from collections import Counter

_lock = threading.Lock()
_counts: Counter = Counter()


class CountingHandler(logging.Handler):
    """Handler que apenas conta eventos por nivel e por logger."""

    def emit(self, record: logging.LogRecord) -> None:
        with _lock:
            _counts[record.levelname] += 1
            _counts["TOTAL"] += 1


def install() -> None:
    handler = CountingHandler(level=logging.DEBUG)
    logging.getLogger().addHandler(handler)


def snapshot() -> dict:
    with _lock:
        return dict(_counts)


def reset() -> None:
    with _lock:
        _counts.clear()
