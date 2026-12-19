"""Udvendigt overblik på faste tider — morgen, eftermiddag, aften.

Heartbeat og outreach-dæmonen producerer proaktive kandidater indefra, efter
deres egen logik. Det, der mangler, er det planlagte pas, der læser udvendig
tilstand — åbne side-opgaver, ventende planlagte handlinger, frister — og
afvejer: er noget nyt siden sidst, og kræver det Bjørn?

Design, bevidst smalt:
* Tre vinduer i lokal tid (morgen 06:30–09:00, eftermiddag 12:00–15:00,
  aften 18:00–21:30). Uden for vinduerne er tick() en no-op.
* Ét overblik pr. vindue pr. dag — kontrakten er "ét pr. vindue", ikke
  "nyt ved ændring": ændret indhold venter til næste vindue, så et travlt
  vindue ikke bliver en strøm. Markøren er holdbar i runtime_state_kv, så
  genstart ikke giver dublet. Vinduerne regnes i Europe/Copenhagen
  (zoneinfo, DST-bevidst), ikke maskinens lokale tid.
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


_MARKER_PREFIX = "scheduled_overview."
TIMEZONE_NAME = "Europe/Copenhagen"


def _read_marker(key: str) -> str:
    try:
        from core.runtime.db import get_runtime_state_value

        value = get_runtime_state_value(key, default=None)
        return str(value.get("hash") or "") if isinstance(value, dict) else ""
    except Exception:
        logger.debug("scheduled_overview: markør kunne ikke læses", exc_info=True)
        return ""


def _claim(key: str, digest: str) -> bool:
    """Atomisk claim via INSERT OR IGNORE — kun én worker vinder vinduet."""
    try:
        import json as _json
        from datetime import datetime as _dt, timezone as _tz

        from core.runtime.db import connect

        with connect() as conn:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO runtime_state_kv (key, value_json, updated_at) "
                "VALUES (?, ?, ?)",
                (key, _json.dumps({"hash": digest}), _dt.now(_tz.utc).isoformat()),
            )
            conn.commit()
            return cursor.rowcount == 1
    except Exception:
        logger.debug("scheduled_overview: claim fejlede", exc_info=True)
        return False


def _release_claim(key: str) -> None:
    try:
        from core.runtime.db import connect

        with connect() as conn:
            conn.execute("DELETE FROM runtime_state_kv WHERE key = ?", (key,))
            conn.commit()
    except Exception:
        logger.debug("scheduled_overview: claim kunne ikke frigives", exc_info=True)


def _write_marker(key: str, digest: str) -> bool:
    try:
        from core.runtime.db import set_runtime_state_value

        set_runtime_state_value(key, {"hash": digest})
        return True
    except Exception:
        logger.debug("scheduled_overview: markør kunne ikke skrives", exc_info=True)
        return False


def _flag_enabled() -> bool:
    try:
        from core.runtime.settings import load_settings

        return bool(getattr(load_settings(), "scheduled_overview_enabled", False))
    except Exception:
        logger.debug("scheduled_overview: flag kunne ikke læses", exc_info=True)
        return False


def _owner_id() -> str:
    try:
        from core.identity.owner_resolver import owner_user_id

        return str(owner_user_id() or "").strip()
    except Exception:
        logger.debug("scheduled_overview: owner kunne ikke findes", exc_info=True)
        return ""


def _load_items() -> list[OverviewItem]:
    """Ownerens åbne side-opgaver og planlagte handlinger. Fail closed:
    uden autoritativ owner læses intet, og andre brugeres poster filtreres
    fra ved kilden — owner-binding ved enqueue er ikke bevis for ejerskab
    af kildedata (GPT-feedback på PR #38)."""
    owner = _owner_id()
    if not owner:
        return []
    items: list[OverviewItem] = []
    try:
        from core.services.side_tasks import list_pending

        own = [t for t in list_pending()
               if str(t.get("owner_user_id") or "").strip() == owner]
        for task in own[:MAX_ITEMS_IN_OVERVIEW]:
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
                "WHERE status = 'pending' "
                "AND scheduled_for_user_id = ? "
                "ORDER BY run_at ASC LIMIT ?",
                (owner, MAX_ITEMS_IN_OVERVIEW),
            ).fetchall()
        for focus, run_at in rows:
            items.append(OverviewItem(
                kind="scheduled", title=str(focus)[:160], detail=str(run_at)[:40],
            ))
    except Exception:
        logger.debug("scheduled_overview: scheduled_tasks kunne ikke læses", exc_info=True)
    return items


def _enqueue(text: str, *, user_id: str) -> dict[str, Any]:
    from core.services.proactive_candidates import add_candidate

    return add_candidate(
        source="scheduled_overview", text=text, priority="medium", kind="overview",
        user_id=user_id,
    )


def tick(
    _seconds: float = 0.0,
    *,
    now_local: datetime | None = None,
    loader: Callable[[], list[OverviewItem]] | None = None,
    enqueue: Callable[[str], dict[str, Any]] | None = None,
    enabled: bool | None = None,
    read_marker: Callable[[str], str] | None = None,
    write_marker: Callable[[str, str], bool] | None = None,
    owner_id: str | None = None,
    claim: Callable[[str, str], bool] | None = None,
    release_claim: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Ét overblik-pas. Selv-sikker: kaster aldrig ind i heartbeat."""
    try:
        if enabled is None:
            enabled = _flag_enabled()
        if not enabled:
            return {"status": "disabled"}
        if now_local is None:
            from zoneinfo import ZoneInfo

            now_local = datetime.now(ZoneInfo(TIMEZONE_NAME))
        window = current_window(now_local)
        if window is None:
            return {"status": "outside_window"}
        items = (loader or _load_items)()
        if not items:
            return {"status": "nothing_open"}
        owner = owner_id if owner_id is not None else _owner_id()
        if not owner:
            return {"status": "no_owner"}
        key = f"{_MARKER_PREFIX}{owner}|{now_local.date().isoformat()}|{window}"
        if (read_marker or _read_marker)(key):
            return {"status": "already_sent_in_window"}
        digest = _items_hash(items)
        # Uændret indhold er tavst også på tværs af vinduer og dage.
        if (read_marker or _read_marker)(f"{_MARKER_PREFIX}{owner}|last_hash") == digest:
            return {"status": "unchanged_across_windows"}
        if not (claim or _claim)(key, digest):
            return {"status": "already_sent_in_window"}
        text = build_overview_text(window, items)
        try:
            result = enqueue(text) if enqueue else _enqueue(text, user_id=owner)
        except Exception:
            (release_claim or _release_claim)(key)
            raise
        if str(result.get("status") or "") in ("added", "duplicate"):
            (write_marker or _write_marker)(f"{_MARKER_PREFIX}{owner}|last_hash", digest)
        else:
            (release_claim or _release_claim)(key)
        return {"status": "candidate", "window": window, "items": len(items), "result": result}
    except Exception:
        logger.debug("scheduled_overview tick fejlede", exc_info=True)
        return {"status": "error"}
