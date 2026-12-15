"""Procesidentitet: hvilken commit blev koden i DENNE proces startet paa.

Læses ÉN gang ved import (processtart) og holdes i hukommelsen. Må ikke være
lazy: en senere læsning ville vise HEAD paa det tidspunkt nogen spoerger, ikke
HEAD da koden blev indlæst — og saa kan en gammel proces se ny ud.
"""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)
REPO_ROOT = Path(__file__).resolve().parents[3]


def read_head_sha(repo: Path = REPO_ROOT) -> str:
    try:
        r = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True, text=True, cwd=str(repo), timeout=5,
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception as exc:
        logger.warning("process_identity: git rev-parse fejlede: %s", exc)
        return ""


BOOT_COMMIT: str = read_head_sha()
