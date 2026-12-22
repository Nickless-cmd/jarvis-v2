"""Lås på tværs af PROCESSER (api og runtime er to uvicorn-processer paa samme maskine).

MAALT 22/12-2026: da memory_search skiftede embedder, genopbyggede api og runtime det samme indeks samtidig —
dobbelte OpenAI-kald, 429-fejl og ca. 0,4 dollar ekstra. ``flock`` er knyttet til den aabne fil, saa den holder
mellem processer (og mellem traade der aabner filen hver for sig) og slippes af OS'et hvis processen doer.
"""
from __future__ import annotations

import fcntl
import logging
import time
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)


@contextmanager
def exclusive_file_lock(path: Path | str):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def run_exclusive_rebuild(lock_path: Path | str, artifact: Path | str, build: Callable[[], object]) -> bool:
    """Kør ``build`` hvis ingen anden proces har bygget ``artifact`` mens vi ventede paa laasen.

    Returnerer True hvis der blev bygget. Er artefaktet skrevet EFTER vi begyndte at vente, har den anden
    proces allerede gjort arbejdet, og vi bruger dets resultat i stedet for at betale for det igen."""
    waited_from = time.time()
    with exclusive_file_lock(lock_path):
        try:
            if Path(artifact).stat().st_mtime >= waited_from:
                logger.info("process_lock: %s blev bygget af en anden proces mens vi ventede — springer over", artifact)
                return False
        except OSError:  # artefaktet findes ikke endnu: vi skal bygge
            logger.debug("process_lock: %s findes ikke — bygger", artifact)
        build()
        return True
