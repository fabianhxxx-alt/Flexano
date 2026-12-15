"""Abgefangene Fehler sichtbar machen.

Viele Stellen in Flexano fangen Fehler bewusst ab (z. B. „optional, geht auch ohne“). Damit solche Fehler nicht
spurlos verschwinden, merkt sich `swallowed()` sie im Speicher (die letzten 500) und schreibt sie ins Python-Log.
Der Doktor zeigt die Zahl der letzten 24 Stunden und die häufigsten Stellen.

Absichtlich ohne Abhängigkeiten zu anderen Flexano-Modulen (darf überall importiert werden, auch in store/config).
"""
from __future__ import annotations

import logging
import sys
import threading
import time
from collections import Counter, deque
from pathlib import Path

_LOG = logging.getLogger("flexano.abgefangen")
_SEEN: deque = deque(maxlen=500)  # (Zeit, Ort, Fehler)
_LOCK = threading.Lock()


def swallowed() -> None:
    """In einem `except`-Block aufrufen: merkt sich den gerade abgefangenen Fehler (ohne ihn weiterzuwerfen)."""
    try:
        exc = sys.exc_info()[1]
        f = sys._getframe(1)
        where = f"{Path(f.f_code.co_filename).stem}.py:{f.f_lineno}"
        what = f"{type(exc).__name__}: {exc}"[:300] if exc else "?"
        with _LOCK:
            _SEEN.append((time.time(), where, what))
        _LOG.debug("abgefangen in %s – %s", where, what)
    except Exception:  # Fehler beim Merken dürfen nie etwas kaputt machen
        pass


def recent(hours: float = 24) -> list[tuple[float, str, str]]:
    cut = time.time() - hours * 3600
    with _LOCK:
        return [x for x in _SEEN if x[0] >= cut]


def summary(hours: float = 24, top: int = 3) -> tuple[int, list[tuple[str, int, str]]]:
    """(Anzahl, [(Ort, wie oft, letzter Fehler), …]) der letzten Stunden."""
    rows = recent(hours)
    count = Counter(w for _t, w, _x in rows)
    last = {w: x for _t, w, x in rows}
    return len(rows), [(w, n, last[w]) for w, n in count.most_common(top)]
