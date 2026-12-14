"""Kvote for Antigravity CLI (``agy``) — læst fra CLI'ens egen ``agy usage``.

Claude måles over HTTP og Codex fra en rollout-fil, fordi ingen af dem har en
kvote-kommando. ``agy`` har en: ``agy usage`` udskriver ét vindue pr. linje,
tabulatorsepareret. Målt 2/12-2026 på CT105 mod ``agy`` 1.5.22:

    Gemini Models           Weekly Limit Remaining     99%   2026-12-09T18:39:51Z
    Gemini Models           Five Hour Limit Remaining  99%   2026-12-02T23:39:51Z
    Claude and GPT models   Weekly Limit Remaining     100%  1970-01-01T00:00:00Z
    Claude and GPT models   Five Hour Limit Remaining  100%  1970-01-01T00:00:00Z

Kolonnerne er modelfamilie, vindue, **tilbage** (ikke brugt) og nulstilling.
``1970-01-01…`` betyder at vinduet aldrig er startet; det er ikke en dato og
vises som «ukendt». Preflighten måler Gemini-familien, fordi det er den
``agy`` bruger uden et eksplicit ``--model``; den anden families tal ligger i
målingen til visning.

Samme kontrakt som resten af ``dispatch_quota``: en læsning er enten ``ok``
med tal eller ``ok=False`` med en grund. Et output der ikke kan parses er
«jeg ved det ikke», aldrig «nul brugt» — og aldrig en blokering, for en
målefejl er ikke et bevis for at kvoten er opbrugt.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from core.services.dispatch_quota import QuotaReading

logger = logging.getLogger(__name__)

USAGE_TIMEOUT_SECONDS = 30.0

_FAMILIES = {"gemini models": "gemini", "claude and gpt models": "claude_gpt"}
_WINDOWS = {"five hour": "five_hour", "weekly": "weekly"}


def _executable() -> str | None:
    found = shutil.which("agy")
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / "agy"
    return str(candidate) if candidate.is_file() and os.access(candidate, os.X_OK) else None


def _reset(value: str) -> str:
    """Tom streng for «aldrig startet» (epoch-nul) — ellers værdien uændret."""
    return "" if value.startswith("1970-01-01") else value


def parse_usage(text: str) -> dict[str, float | str]:
    """``agy usage`` -> ``{<familie>_<vindue>_pct, <familie>_<vindue>_resets_at}``.

    ``_pct`` er det BRUGTE (100 minus det der er tilbage), så tallene har samme
    betydning som Claudes og Codex' og kan indgå i samme tærskler.
    """
    values: dict[str, float | str] = {}
    for line in text.splitlines():
        cols = [c.strip() for c in line.split("\t")]
        if len(cols) < 3:
            continue
        family = _FAMILIES.get(cols[0].lower())
        label = cols[1].lower()
        window = next((w for k, w in _WINDOWS.items() if label.startswith(k)), None)
        if family is None or window is None:
            continue
        remaining = cols[2].rstrip("%").strip()
        if remaining.lower() == "disabled":
            # (12/12-2026) agy 1.5.29 skriver «disabled» i stedet for en
            # procent når vinduet er slået fra — målt på Gemini-familiens
            # 5-timers-vindue. Det er hverken «0 % brugt» (en grøn vi ikke
            # har målt) eller et format-knæk (det ER svaret): vinduet findes
            # ikke. Det markeres som sådan, så `_windows` kan springe det
            # over i stedet for at vise et falsk nul.
            values[f"{family}_{window}_disabled"] = 1.0
            continue
        try:
            used = 100.0 - float(remaining)
        except ValueError:  # «n/a» eller lignende: vinduet er ikke målt, så det står ikke i målingen
            continue
        values[f"{family}_{window}_pct"] = max(0.0, min(100.0, used))
        values[f"{family}_{window}_resets_at"] = _reset(cols[3] if len(cols) > 3 else "")
    return values


def load_agy_quota() -> QuotaReading:
    executable = _executable()
    if not executable:
        return QuotaReading(ok=False, backend="agy", error="agy er ikke installeret")
    try:
        done = subprocess.run(
            [executable, "usage"], capture_output=True, text=True, stdin=subprocess.DEVNULL,
            timeout=USAGE_TIMEOUT_SECONDS, check=False,
        )
    except subprocess.TimeoutExpired:
        logger.warning("agy usage svarede ikke inden for %.0f s", USAGE_TIMEOUT_SECONDS)
        return QuotaReading(ok=False, backend="agy",
                            error=f"agy usage svarede ikke inden for {USAGE_TIMEOUT_SECONDS:.0f} s")
    except OSError as exc:
        logger.warning("agy usage kunne ikke startes: %s", exc)
        return QuotaReading(ok=False, backend="agy", error=f"agy usage kunne ikke startes: {exc}")
    if done.returncode != 0:
        detail = (done.stderr or done.stdout or "").strip()[-200:]
        return QuotaReading(ok=False, backend="agy",
                            error=f"agy usage sluttede med {done.returncode}: {detail}")
    values = parse_usage(done.stdout)
    # Det ugentlige Gemini-vindue er det der afgør sagen, og det skal være
    # målt. 5-timers-vinduet må mangle hvis CLI'en selv siger «disabled» —
    # ellers stod hele ruten som «uventet format», og preflighten faldt
    # fail-open på en kvote der i virkeligheden var opbrugt. Målt 12/12-2026:
    # 0 % tilbage, nulstilling 13/12, men læsningen svarede ok=False.
    five_hour_known = (
        "gemini_five_hour_pct" in values or "gemini_five_hour_disabled" in values
    )
    if "gemini_weekly_pct" not in values or not five_hour_known:
        return QuotaReading(ok=False, backend="agy",
                            error="agy usage gav ikke Gemini-vinduerne (uventet format)")
    return QuotaReading(ok=True, backend="agy", values=values,
                        observed_at=datetime.now(tz=UTC).isoformat())
