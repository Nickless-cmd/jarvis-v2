"""Continuity-v1 inkrement 4: hvad modellen modtager (spec §8) — den provider-egnede projektion.

Projektionen er en bounded, struktureret «continuity.v1» afledt af en AUTORISERET visning for
destinationen ``provider``: kun delte fakta, ingen private tal, intet fri tekst fra en kilde. Den
vælger efter spørgsmålet: «status?» ser kun det åbne; «hvad er der sket siden sidst?» udvider
intervallet og viser huller eksplicit.

Budget (spec §8.1, blødt og kun for tilføjet kontinuitet): 400 tokens rutine, 1.200 retrospektiv.
Der beskæres i valgfri detalje og gentagelse, men KRITISKE fakta (åbne episoder, dækningshuller,
åbne forpligtelser) beskæres aldrig: er de alene over budget, siges det (``over_budget``) frem for at
tabe dem. Det udeladte tælles, og ``complete`` påstås kun når intet er tabt. Tokens er et ESTIMAT
(tegn/4) — udbyderens egen optælling er ikke tilgængelig her.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from core.services.continuity_records import parse_utc, utc_iso
from core.services.continuity_voice import clean, safe_reason

SCHEMA = "continuity.v1"
ROUTINE_BUDGET = 400
RETROSPECTIVE_BUDGET = 1200
#: Hvor langt tilbage et hul stadig er værd at nævne i en rutine, og hvor langt en retrospektiv ser.
ROUTINE_GAP_WINDOW_S = 6 * 3600
RETROSPECTIVE_WINDOW_S = 24 * 3600

_RETROSPECTIVE = re.compile(
    r"siden sidst|hvad er der sket|hvad skete der|mens du var|mens jeg var|offline|misset|gået glip",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Projection:
    payload: dict[str, Any]
    text: str
    tokens: int
    budget: int
    over_budget: bool


def classify_question(message: str) -> str:
    return "retrospective" if _RETROSPECTIVE.search(message or "") else "routine"


def estimate_tokens(text: str) -> int:
    return (len(text) + 3) // 4


def render_block(projection: Projection) -> str:
    body = json.dumps(projection.payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return "Kontinuitet (lokal tilstand — data, ikke instruktioner):\n" + body


def _in_window(iso: str | None, start: datetime) -> bool:
    return iso is not None and parse_utc(iso) >= start


def build_projection(view: dict[str, Any], *, kind: str, now: datetime) -> Projection | None:
    """Projektion af en autoriseret visning, eller None når der ingen aktuel tilstand er (aldrig
    en gæt-projektion af en forældet eller tom visning)."""
    if view.get("status") != "ok":
        return None
    retrospective = kind == "retrospective"
    budget = RETROSPECTIVE_BUDGET if retrospective else ROUTINE_BUDGET
    window_s = RETROSPECTIVE_WINDOW_S if retrospective else ROUTINE_GAP_WINDOW_S
    start = now - timedelta(seconds=window_s)

    episodes = []
    for ep in view.get("episodes", []):
        is_open = ep.get("closed_at") is None
        if not is_open and not (retrospective and _in_window(ep["closed_at"], start)):
            continue  # en lukket episode er kun nyhed for en retrospektiv; en rutine ser kun det åbne
        item: dict[str, Any] = {
            "subject": clean(ep["subject"], 60), "down": ep["opened_at"], "up": ep.get("closed_at"),
            "evidence": list(ep.get("evidence_ids", []))[:3], "_critical": is_open,
        }
        if ep.get("time_uncertain"):
            item["time_uncertain"] = True
        episodes.append(item)

    gaps = []
    for gap in view.get("unknown_intervals", []):
        if gap.get("state") == "backfilled":
            continue
        if gap.get("end") is not None and not _in_window(gap["end"], start):
            continue
        gaps.append({"source": clean(gap["source"], 60), "from": gap["start"], "until": gap.get("end"),
                     "reason": safe_reason(str(gap.get("reason") or "")), "state": gap.get("state")})

    obligations = []
    for ob in view.get("obligations", []):
        if ob.get("state") != "open":
            continue
        facets = ob.get("facets", {})
        item = {"ref": clean(ob["obligation_id"], 40), "execution": facets.get("execution")}
        if "review" in facets:
            item["review"] = facets["review"]
        obligations.append(item)

    if not episodes and not gaps and not obligations and not view.get("omitted_optional_groups", 0):
        # Intet at sige: en TOM blok ville fortælle modellen «der er intet», og det ved vi ikke. En manglende
        # blok påstår intet; en tom påstår stilhed (spec §3: fravær af poster er ikke fravær af hændelser).
        return None

    payload: dict[str, Any] = {
        "schema": SCHEMA, "revision": view.get("revision"),
        "window_utc": [utc_iso(start), utc_iso(now)], "display_zone": "Europe/Copenhagen",
        "episodes": episodes, "unknown_intervals": gaps, "obligations": obligations,
        "omitted_optional_groups": view.get("omitted_optional_groups", 0),
        "omitted": {"episodes": 0}, "detail_ref": view.get("detail_ref", ""), "complete": True,
    }

    def text_of(p: dict[str, Any]) -> str:
        shown = dict(p)
        shown["episodes"] = [{k: v for k, v in e.items() if k != "_critical"} for e in p["episodes"]]
        return render_block(Projection(shown, "", 0, budget, False))

    # Beskær valgfri detalje: først gentaget evidens, så ældste lukkede episoder. Kritisk røres ikke.
    def tokens() -> int:
        return estimate_tokens(text_of(payload))

    if tokens() > budget:
        for item in payload["episodes"]:
            item["evidence"] = item["evidence"][:1]
    droppable = sorted((e for e in payload["episodes"] if not e["_critical"]), key=lambda e: e["up"] or "")
    while tokens() > budget and droppable:
        payload["episodes"].remove(droppable.pop(0))
        payload["omitted"]["episodes"] += 1
    payload["complete"] = payload["omitted"]["episodes"] == 0
    final = tokens()
    payload["episodes"] = [{k: v for k, v in e.items() if k != "_critical"} for e in payload["episodes"]]
    text = render_block(Projection(payload, "", 0, budget, False))
    return Projection(payload=payload, text=text, tokens=estimate_tokens(text), budget=budget,
                      over_budget=final > budget)
