"""Udvendigt overblik på faste tider — morgen, eftermiddag, aften.

Heartbeat og outreach-dæmonen producerer proaktive kandidater indefra, efter
deres egen logik. Det, der mangler, er det planlagte pas, der læser udvendig
tilstand — åbne side-opgaver, ventende planlagte handlinger, frister — og
afvejer: er noget nyt siden sidst, og kræver det Bjørn?

Design, bevidst smalt:
* Tre vinduer i lokal tid (morgen 06:30–09:00, eftermiddag 12:00–15:00,
  aften 18:00–21:30). Uden for vinduerne er tick() en no-op.
* Ét overblik pr. vindue pr. dag, og kun når indholdet har ændret sig siden
  sidste overblik (hash over de viste punkter). Samme tilstand to gange i
  træk er ikke en besked.
* Levering gennem den eksisterende `proactive_candidates`-kø, så
  presence-gate, caps og digest i `proactivity_bridge` gælder uændret.
  Intet åbent, ingen kandidat. Tavshed er standardudfaldet.
* Flag: `scheduled_overview_enabled`, default False. Slået fra læser
  tick() ingenting.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, time, timezone
from typing import Any, Callable, Iterable

logger = logging.getLogger(__name__)

# (navn, start, slut) i lokal tid. Slut er eksklusiv.
WINDOWS: tuple[tuple[str, time, time], ...] = (
    ("morgen", time(6, 30), time(9, 0)),
    ("eftermiddag", time(12, 0), time(15, 0)),
    ("aften", time(18, 0), time(21, 30)),
)
MAX_ITEMS_IN_OVERVIEW = 5


@dataclass(frozen=True)
class OverviewItem:
    kind: str  # side_task | scheduled | deadline
    title: str
    detail: str = ""


def current_window(now_local: datetime) -> str | None:
    current = now_local.time()
    for name, start, end in WINDOWS:
        if start <= current < end:
            return name
    return None


def build_overview_text(window: str, items: list[OverviewItem]) -> str:
    if not items:
        return ""
    labels = {"side_task": "åben opgave", "scheduled": "planlagt", "deadline": "frist"}
    parts = []
    for item in items[:MAX_ITEMS_IN_OVERVIEW]:
        text = f"{labels.get(item.kind, item.kind)}: {item.title}"
        if item.detail:
            text += f" ({item.detail})"
        parts.append(text)
    extra = len(items) - MAX_ITEMS_IN_OVERVIEW
    suffix = f" — og {extra} mere" if extra > 0 else ""
    return f"{window.capitalize()}soverblik: " + "; ".join(parts) + suffix


def _items_hash(items: Iterable[OverviewItem]) -> str:
    joined = "\n".join(f"{i.kind}|{i.title}|{i.detail}" for i in items)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


# (dato, vindue) -> hash af sidst sendte overblik. Proces-lokal med vilje:
# efter genstart må et overblik gerne ske én gang igen, og kandidat-køens
# 24-timers dedup fanger den identiske tekst.
_sent: dict[tuple[str, str], str] = {}


def _flag_enabled() -> bool:
    try:
        from core.runtime.settings import load_settings

        return bool(getattr(load_settings(), "scheduled_overview_enabled", False))
    except Exception:
        return False


def _load_items() -> list[OverviewItem]:
    """Åbne side-opgaver og ventende planlagte handlinger. Tom ved fejl."""
    items: list[OverviewItem] = []
    try:
        from core.services.side_tasks import list_pending

        for task in list_pending()[:MAX_ITEMS_IN_OVERVIEW]:
            title = str(task.get("title") or task.get("focus") or task.get("id") or "").strip()
            if title:
                items.append(OverviewItem(kind="side_task", title=title[:160]))
    except Exception:
        logger.debug("scheduled_overview: side-opgaver kunne ikke læses", exc_info=True)
    try:
        from core.runtime.db import connect

        with connect() as conn:
            rows = conn.execute(
                "SELECT focus, run_at FROM scheduled_tasks "
                "WHERE status = 'pending' ORDER BY run_at ASC LIMIT ?",
                (MAX_ITEMS_IN_OVERVIEW,),
            ).fetchall()
        for focus, run_at in rows:
            items.append(OverviewItem(
                kind="scheduled", title=str(focus)[:160], detail=str(run_at)[:40],
            ))
    except Exception:
        logger.debug("scheduled_overview: scheduled_tasks kunne ikke læses", exc_info=True)
    return items


def _enqueue(text: str) -> dict[str, Any]:
    from core.services.proactive_candidates import add_candidate

    return add_candidate(
        source="scheduled_overview", text=text, priority="medium", kind="overview",
    )


def tick(
    _seconds: float = 0.0,
    *,
    now_local: datetime | None = None,
    loader: Callable[[], list[OverviewItem]] | None = None,
    enqueue: Callable[[str], dict[str, Any]] | None = None,
    enabled: bool | None = None,
) -> dict[str, Any]:
    """Ét overblik-pas. Selv-sikker: kaster aldrig ind i heartbeat."""
    try:
        if enabled is None:
            enabled = _flag_enabled()
        if not enabled:
            return {"status": "disabled"}
        now_local = now_local or datetime.now().astimezone()
        window = current_window(now_local)
        if window is None:
            return {"status": "outside_window"}
        items = (loader or _load_items)()
        if not items:
            return {"status": "nothing_open"}
        key = (now_local.date().isoformat(), window)
        digest = _items_hash(items)
        if _sent.get(key) == digest:
            return {"status": "unchanged"}
        text = build_overview_text(window, items)
        result = (enqueue or _enqueue)(text)
        _sent[key] = digest
        return {"status": "candidate", "window": window, "items": len(items), "result": result}
    except Exception:
        logger.debug("scheduled_overview tick fejlede", exc_info=True)
        return {"status": "error"}
