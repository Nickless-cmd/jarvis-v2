"""Continuity-v1 inkrement 4: skygge-sammenligning af det gamle og det nye udvalg (spec §11).

«Compare the old and new selection on the same fixtures, then enable one reviewed source at a time.»
«Keep shadow comparisons free of notifications, cursor changes, task writes and model calls.»

Rapporten er til et menneske: den viser forskelle i fakta, udeladelser, tokens og tid, og afgør
intet selv. Den bruger KUN rene læsninger — ``prepare_wakeup`` (som aldrig rykker mærket) og en
autoriseret visning af den nuværende revision. Den kvitterer aldrig, skriver aldrig state og kalder
ingen model; det er testet med tripwires på alle skriveveje.

Hvad rapporten ikke gør: den vurderer ikke ordlyd eller stemme. Det er en menneskelig bedømmelse af
de svar modellen faktisk giver på tilladte eksempler (spec §10).
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Any

from core.services import session_wakeup
from core.services.continuity_handoff import build_projection, classify_question, estimate_tokens
from core.services.continuity_records import Audience
from core.services.continuity_store import ContinuityStore
from core.services.continuity_views import authorized_view_current

_KIND = re.compile(r"\] ([A-Za-z0-9_.]+)")
_OMITTED = re.compile(r"\(\+(\d+) flere")


def _ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 3)


def shadow_compare(
    store: ContinuityStore, partition: str, audience: Audience, *,
    session_id: str, message: str, now: datetime,
) -> dict[str, Any]:
    kind = classify_question(message)

    started = time.perf_counter()
    manifest = session_wakeup.prepare_wakeup(session_id)  # ren forberedelse: rykker aldrig mærket
    old_text = (manifest.text if manifest else "") or ""
    old = {
        "text": old_text, "tokens": estimate_tokens(old_text), "ms": _ms(started),
        "kinds": sorted(set(_KIND.findall(old_text))),
        "omitted": sum(int(n) for n in _OMITTED.findall(old_text)),
    }

    started = time.perf_counter()
    view = authorized_view_current(store, partition, audience)
    projection = build_projection(view, kind=kind, now=now)
    new_ms = _ms(started)
    if projection is None:
        return {"question_kind": kind, "old": old, "new": None, "differences": [],
                "note": "ingen aktuel kontinuitetstilstand"}

    payload = projection.payload
    new = {
        "tokens": projection.tokens, "ms": new_ms, "revision": payload["revision"],
        "episodes": len(payload["episodes"]), "gaps": len(payload["unknown_intervals"]),
        "obligations": len(payload["obligations"]), "omitted_episodes": payload["omitted"]["episodes"],
        "omitted_optional_groups": payload["omitted_optional_groups"],
        "complete": payload["complete"], "over_budget": projection.over_budget,
    }
    differences = [
        {"area": "coverage_gaps", "old": 0, "new": new["gaps"],
         "note": "Det gamle digest har intet begreb om et dækningshul; kun hændelser, ikke fravær af målinger."},
        {"area": "obligations", "old": 0, "new": new["obligations"],
         "note": "Åbne forpligtelser (og udførelse/gennemgang som facetter) findes ikke i det gamle digest."},
        {"area": "omitted", "old": old["omitted"], "new": new["omitted_episodes"],
         "note": "Det gamle digest afkorter ved fem linjer; det nye tæller og rapporterer beskæring."},
        {"area": "tokens", "old": old["tokens"], "new": new["tokens"],
         "note": "Estimat (tegn/4), ikke udbyderens egen optælling."},
    ]
    return {"question_kind": kind, "old": old, "new": new, "differences": differences}
