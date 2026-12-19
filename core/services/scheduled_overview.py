"""Udvendigt overblik på faste tider — morgen, eftermiddag, aften.

Heartbeat og outreach-dæmonen producerer proaktive kandidater indefra, efter
deres egen logik. Det, der mangler, er det planlagte pas, der læser udvendig
tilstand — åbne side-opgaver, ventende planlagte handlinger, frister — og
afvejer: er noget nyt siden sidst, og kræver det Bjørn?

Design, bevidst smalt:
* Tre vinduer i lokal tid (morgen 06:30–09:00, eftermiddag 12:00–15:00,
  aften 18:00–21:30). Uden for vinduerne er tick() en no-op. Vinduer og
  vinduesdato regnes i Europe/Copenhagen (zoneinfo, DST-bevidst), aldrig
  maskinens lokale tid; et tz-bevidst tidspunkt konverteres, et naivt læses
  som Copenhagen-vægtid.
* Ét overblik pr. vindue pr. dag — kontrakten er "ét pr. vindue", ikke
  "nyt ved ændring": ændret indhold venter til næste vindue, så et travlt
  vindue ikke bliver en strøm. Uændret indhold er tavst også på tværs af
  vinduer og dage — men kun så længe den accepterede kandidat ikke er
  udløbet uleveret (se leveringstilstande nedenfor).
* Levering gennem den eksisterende `proactive_candidates`-kø, så
  presence-gate, quiet hours, caps, cooldown, leak-guard og kill-switch i
  `proactivity_bridge` gælder uændret. Intet åbent, ingen kandidat.
  Tavshed er standardudfaldet.
* Flag: `scheduled_overview_enabled`, default False. Slået fra læser
  tick() ingenting.

Stabilisering efter review af PR #38 (2026-12-18). De bærende valg:

* **Atomisk claim+enqueue+snapshot (F01).** Vindues-claim, kandidat-række
  og snapshot-persistens skrives i ÉN transaktion på ÉN forbindelse
  (`BEGIN IMMEDIATE` … `COMMIT`). Et processtop før commit efterlader
  intet — vinduet kan prøves igen; efter commit findes kandidaten. Der er
  ingen permanent claim før enqueue, som kan tabe vinduet.
  `db_core.connect()` er pooled pr. tråd og ruller defensivt en åben
  transaktion tilbage ved næste `connect()`-kald, så ALT inde i
  transaktionen går gennem den samme forbindelse: ingen
  `set_runtime_state_value`, ingen `add_candidate` uden `conn=`.
* **Én verificeret owner (F05).** Owner opløses ÉN gang pr. tick fra de to
  autoritative registre (discord_config og users.json-rollen). Er begge
  sat og uenige, fejles der lukket (`owner_conflict`) frem for at gætte —
  indlæsning, claim, enqueue og bridge skal se den samme person, og der
  er ingen fallback til alle brugere. Kandidaten enqueues med eksplicit
  `user_id=owner`, så køen ikke opløser owner igen ad en anden vej.
* **Fuldt snapshot adskilt fra visning (F02).** Indlæsningen har ingen
  visningsgrænse: alle ownerens åbne side-opgaver
  (`side_task_lifecycle.OPEN_STATUSES`) og alle ventende planlagte
  handlinger indgår i snapshot, hash og optælling. Maks. fem VISES;
  resten tælles ærligt ("og N mere" mod det autoritative total).
* **Delvise fejl er ikke snapshots (F10).** Fejler en datakilde, er
  snapshot'et ufuldstændigt: der claimes, enqueues og persisteres
  ingenting, og næste tick prøver igen. En tom tilstand registreres
  derimod eksplicit (`observed_empty`), så overgangen til/fra tom er
  synlig og ikke forveksles med "aldrig læst".
* **Identitet adskilt fra tekst (F06).** `window_key`, `snapshot_hash`
  og `candidate_id` er tre forskellige ting. Kandidaten enqueues med
  deterministisk `candidate_id` og eksakt identitet, så køens generiske
  tekst-/Jaccard-deduplikering ikke kan undertrykke et materielt ændret
  snapshot; kun samme candidate_id (samme vindue + samme snapshot) er
  bevis for dublet. Hashen er kanonisk JSON over fulde, uafkortede
  felter med stabil item-identitet og normaliserede tidsstempler.
* **Accepteret er ikke leveret (F13).** Tilstande skelnes hele vejen:
  `observed` (snapshot læst) → `accepted` (kandidat i køen, `pending`)
  → `surfaced`/`mentioned` (bridge/Jarvis har vist den) eller
  `expired`/`dismissed`/`suppressed`. tick() rapporterer aldrig
  "sendt"; en kandidat, der udløber uleveret, undertrykker ikke næste
  vindues overblik over uændret indhold. Men `expired` alene beviser
  ikke "aldrig vist": køens `expire_stale()` lukker også vist
  `surfaced`/`mentioned` efter 14 dage, så leveringshistorikken
  (`surfaced_at`/`mentioned_at`/`mentioned_run_id`) afgør, om et
  udløbet overblik var leveret (`expired_delivered`, undertrykker
  uændret indhold) eller uleveret (næste vindue må prøve igen).

Prioriteringspolitik (deterministisk, dokumenteret): tidskritiske
forpligtelser først — (0) planlagte handlinger, hvis tid er passeret,
(1) planlagte inden for 24 timer, (2) blokerede/fejlede side-opgaver,
(3) planlagte længere ude, (4) øvrige åbne side-opgaver, (5) udsatte
side-opgaver (`not_before` i fremtiden). Inden for et trin: tidligste
frist/tidspunkt, så ældste oprettelse, så item-id. Fem almindelige
side-opgaver kan derfor aldrig skjule en forfalden planlagt handling.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from typing import Any, Callable, Iterable

logger = logging.getLogger(__name__)

# (navn, start, slut) i lokal tid. Slut er eksklusiv.
WINDOWS: tuple[tuple[str, time, time], ...] = (
    ("morgen", time(6, 30), time(9, 0)),
    ("eftermiddag", time(12, 0), time(15, 0)),
    ("aften", time(18, 0), time(21, 30)),
)
MAX_ITEMS_IN_OVERVIEW = 5
# Sikkerhedsloft for autoritativ indlæsning. Overskrides det, er
# snapshot'et pr. definition ufuldstændigt (F10) — ikke stille afkortet.
MAX_SNAPSHOT_ITEMS = 1000
# Vinduesmarkører ældre end dette ryddes op i samme transaktion, så
# markørlageret ikke vokser ubegrænset (én række pr. vindue pr. dag).
MARKER_RETENTION_DAYS = 14
TIMEZONE_NAME = "Europe/Copenhagen"
_MARKER_PREFIX = "scheduled_overview."


@dataclass(frozen=True)
class OverviewItem:
    kind: str  # side_task | scheduled | deadline
    title: str
    detail: str = ""
    item_id: str = ""       # stabil identitet fra kilden (side_task_id/task_id)
    status: str = ""        # kildens status (OPEN_STATUSES / pending)
    due_at: str = ""        # normaliseret UTC ISO, "" hvis ingen frist/tid
    created_at: str = ""    # normaliseret UTC ISO


@dataclass(frozen=True)
class Snapshot:
    items: tuple[OverviewItem, ...] = ()
    complete: bool = True
    errors: tuple[str, ...] = field(default_factory=tuple)


def _tz():
    from zoneinfo import ZoneInfo

    return ZoneInfo(TIMEZONE_NAME)


def to_local(now: datetime) -> datetime:
    """Et tidspunkt som Copenhagen-vægtid. Tz-bevidst konverteres; naivt
    læses som allerede lokal vægtid (aldrig maskinens tidszone)."""
    if now.tzinfo is None:
        return now.replace(tzinfo=_tz())
    return now.astimezone(_tz())


def current_window(now_local: datetime) -> str | None:
    current = to_local(now_local).time()
    for name, start, end in WINDOWS:
        if start <= current < end:
            return name
    return None


def _norm_ts(value: object) -> str:
    """Normalisér et tidsstempel til UTC ISO med Z. Naive læses som UTC —
    samme konvention som scheduled_task_runner bruger for run_at.
    Ulæseligt → "" (feltet indgår da ikke som tid, men råværdien bevares
    af kalderen i detail, hvis den er materiel)."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:  # ulæseligt tidsstempel er en forventet værdi: kalderen bevarer råværdien
        return ""
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_ts(value: str) -> datetime | None:
    norm = _norm_ts(value)
    if not norm:
        return None
    return datetime.fromisoformat(norm.replace("Z", "+00:00"))


def _tier(item: OverviewItem, now_utc: datetime) -> int:
    due = _parse_ts(item.due_at)
    if item.kind in ("scheduled", "deadline"):
        if due is not None and due <= now_utc:
            return 0  # forfalden / forfalder nu
        if due is not None and due <= now_utc + timedelta(hours=24):
            return 1  # tidskritisk inden for et døgn
        return 3
    if item.status in ("blocked", "failed"):
        return 2
    if due is not None and due > now_utc:
        return 5  # udsat (not_before i fremtiden)
    return 4


def prioritize(items: Iterable[OverviewItem], *, now: datetime | None = None) -> list[OverviewItem]:
    """Deterministisk prioritering — se politikken i modul-docstringen."""
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)

    def key(item: OverviewItem):
        return (
            _tier(item, now_utc),
            item.due_at or "9999",
            item.created_at or "9999",
            item.kind,
            item.item_id or item.title,
        )

    return sorted(items, key=key)


def build_overview_text(window: str, items: list[OverviewItem],
                        *, now: datetime | None = None) -> str:
    """Visning: maks. fem prioriterede poster; resten tælles mod det
    fulde snapshot, ikke mod en indlæsningsgrænse."""
    if not items:
        return ""
    labels = {"side_task": "åben opgave", "scheduled": "planlagt", "deadline": "frist"}
    shown = prioritize(items, now=now)[:MAX_ITEMS_IN_OVERVIEW]
    parts = []
    for item in shown:
        text = f"{labels.get(item.kind, item.kind)}: {item.title[:160]}"
        if item.detail:
            text += f" ({item.detail[:40]})"
        parts.append(text)
    extra = len(items) - len(shown)
    suffix = f" — og {extra} mere" if extra > 0 else ""
    return f"{window.capitalize()}soverblik: " + "; ".join(parts) + suffix


def snapshot_hash(items: Iterable[OverviewItem]) -> str:
    """Kanonisk hash af det fulde snapshot: JSON med sorterede nøgler over
    uafkortede felter, poster sorteret på stabil identitet. Ingen
    pipe-sammenkædning (tvetydig), ingen afkortning før hashing."""
    records = [
        {
            "kind": i.kind,
            "item_id": i.item_id,
            "title": i.title,
            "detail": i.detail,
            "status": i.status,
            "due_at": _norm_ts(i.due_at),
            "created_at": _norm_ts(i.created_at),
        }
        for i in items
    ]
    records.sort(key=lambda r: (r["kind"], r["item_id"], r["title"], r["due_at"]))
    canonical = json.dumps(records, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _candidate_id(window_key: str, digest: str, attempt: int) -> str:
    raw = f"{window_key}\n{digest}\n{attempt}".encode("utf-8")
    return "so-" + hashlib.sha256(raw).hexdigest()[:24]


def _flag_enabled() -> bool:
    try:
        from core.runtime.settings import load_settings

        return bool(getattr(load_settings(), "scheduled_overview_enabled", False))
    except Exception:
        logger.debug("scheduled_overview: flag kunne ikke læses", exc_info=True)
        return False


def _resolve_owner() -> tuple[str, str]:
    """Én verificeret owner, eller ("", grund). De to autoritative
    registre læses hver for sig: discord_config (bridgens kilde) og
    users.json-rollen (owner_user_id's kilde). Begge sat og uenige →
    fail closed; kun én sat → den; ingen → ingen owner. Ingen fallback
    til alle brugere, og ingen gen-opløsning senere i kæden."""
    from_config = ""
    try:
        from core.services.discord_config import load_discord_config

        cfg = load_discord_config()
        if cfg:
            from_config = str(cfg.get("owner_discord_id") or "").strip()
    except Exception:
        logger.debug("scheduled_overview: discord_config ulæselig", exc_info=True)
    from_users = ""
    try:
        from core.identity.users import load_users

        for user in load_users():
            if getattr(user, "role", "") == "owner":
                from_users = str(getattr(user, "discord_id", "") or "").strip()
                break
    except Exception:
        logger.debug("scheduled_overview: users.json ulæselig", exc_info=True)
    if from_config and from_users and from_config != from_users:
        return "", "owner_conflict"
    owner = from_config or from_users
    return (owner, "") if owner else ("", "no_owner")


def _load_snapshot(owner: str, *, connect_factory: Callable[[], Any] | None = None) -> Snapshot:
    """Ownerens fulde åbne tilstand. Hver kilde fejler for sig og gør
    snapshot'et ufuldstændigt frem for stille at mangle (F10). Ingen
    visningsgrænse i indlæsningen (F02); andre brugeres poster filtreres
    fra ved kilden."""
    items: list[OverviewItem] = []
    errors: list[str] = []
    try:
        from core.services.side_task_lifecycle import OPEN_STATUSES
        from core.services.side_tasks import list_open

        own = [t for t in list_open()
               if str(t.get("owner_user_id") or "").strip() == owner
               and str(t.get("status") or "") in OPEN_STATUSES]
        if len(own) > MAX_SNAPSHOT_ITEMS:
            errors.append("side_tasks_over_snapshot_cap")
            own = own[:MAX_SNAPSHOT_ITEMS]
        for task in own:
            title = str(task.get("title") or task.get("focus") or "").strip()
            if not title:
                continue
            items.append(OverviewItem(
                kind="side_task",
                title=title,
                item_id=str(task.get("side_task_id") or task.get("id") or ""),
                status=str(task.get("status") or ""),
                due_at=_norm_ts(task.get("not_before")),
                created_at=_norm_ts(task.get("created_at")),
            ))
    except Exception:
        logger.debug("scheduled_overview: side-opgaver kunne ikke læses", exc_info=True)
        errors.append("side_tasks_unreadable")
    try:
        if connect_factory is not None:
            conn = connect_factory()
            close = True
        else:
            from core.runtime.db import connect

            conn = connect()
            close = False  # pooled: poolen ejer livscyklussen
        try:
            from core.runtime.db import _ensure_scheduled_tasks_table

            _ensure_scheduled_tasks_table(conn)
            rows = conn.execute(
                "SELECT task_id, focus, run_at, created_at FROM scheduled_tasks "
                "WHERE status = 'pending' AND scheduled_for_user_id = ? "
                "ORDER BY run_at ASC, task_id ASC LIMIT ?",
                (owner, MAX_SNAPSHOT_ITEMS + 1),
            ).fetchall()
            conn.commit()  # afslut ensure-transaktionen før tick-transaktionen
        finally:
            if close:
                conn.close()
        if len(rows) > MAX_SNAPSHOT_ITEMS:
            errors.append("scheduled_over_snapshot_cap")
            rows = rows[:MAX_SNAPSHOT_ITEMS]
        for row in rows:
            task_id, focus, run_at, created_at = row[0], row[1], row[2], row[3]
            due = _parse_ts(str(run_at or ""))
            detail = (due.astimezone(_tz()).strftime("%d/%m kl. %H:%M")
                      if due is not None else str(run_at))
            items.append(OverviewItem(
                kind="scheduled",
                title=str(focus),
                detail=detail,
                item_id=str(task_id or ""),
                status="pending",
                due_at=_norm_ts(run_at),
                created_at=_norm_ts(created_at),
            ))
    except Exception:
        logger.debug("scheduled_overview: scheduled_tasks kunne ikke læses", exc_info=True)
        errors.append("scheduled_unreadable")
    return Snapshot(items=tuple(items), complete=not errors, errors=tuple(errors))


# ── transaktionel persistens (runtime_state_kv + proactive_candidates) ──


def _ensure_state_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS runtime_state_kv ("
        "key TEXT PRIMARY KEY, value_json TEXT NOT NULL DEFAULT '{}', "
        "updated_at TEXT NOT NULL)"
    )


def _read_state(conn: sqlite3.Connection, keys: list[str]) -> dict[str, dict[str, Any]]:
    """Én læsning af alle relevante markører (ingen gentagne opslag).
    Korrupt JSON læses som fraværende, men markeres — strict-state:
    ukendt tilstand må ikke læses som 'aldrig sendt' uden spor."""
    if not keys:
        return {}
    placeholders = ",".join("?" for _ in keys)
    out: dict[str, dict[str, Any]] = {}
    for key, value_json in conn.execute(
        f"SELECT key, value_json FROM runtime_state_kv WHERE key IN ({placeholders})",
        keys,
    ).fetchall():
        try:
            value = json.loads(str(value_json))
            out[str(key)] = value if isinstance(value, dict) else {"_corrupt": True}
        except Exception:
            out[str(key)] = {"_corrupt": True}
    return out


def _write_state(conn: sqlite3.Connection, key: str, value: dict[str, Any], now_iso: str) -> None:
    conn.execute(
        "INSERT INTO runtime_state_kv (key, value_json, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, "
        "updated_at = excluded.updated_at",
        (key, json.dumps(value, ensure_ascii=False), now_iso),
    )


def _candidate_delivery_state(conn: sqlite3.Connection, candidate_id: str) -> str:
    """Kandidatens effektive leveringstilstand. Rå status, undtagen
    `expired` med leveringshistorik → `expired_delivered`: køens
    `expire_stale()` udløber både uleveret `pending` (7 dage) og vist
    `surfaced`/`mentioned` (14 dage) til samme `expired`, så status
    alene ikke beviser "aldrig vist" (Codex-fund på PR #40).
    Manglende kandidat → ""."""
    if not candidate_id:
        return ""
    row = conn.execute(
        "SELECT status, surfaced_at, mentioned_at, mentioned_run_id "
        "FROM proactive_candidates WHERE candidate_id = ?",
        (candidate_id,),
    ).fetchone()
    if not row:
        return ""
    status = str(row[0])
    if status == "expired" and any(str(v or "").strip() for v in row[1:]):
        return "expired_delivered"
    return status


def _prune_markers(conn: sqlite3.Connection, owner: str, today_iso: str) -> None:
    """Slet denne owners vinduesmarkører ældre end retention. Datoen står
    i nøglen (…|<dato>|<vindue>), så sammenligningen er leksikalsk sikker."""
    cutoff = (datetime.fromisoformat(today_iso).date()
              - timedelta(days=MARKER_RETENTION_DAYS)).isoformat()
    prefix = f"{_MARKER_PREFIX}{owner}|"
    stale = []
    for (key,) in conn.execute(
        "SELECT key FROM runtime_state_kv WHERE key LIKE ?", (prefix + "%",)
    ).fetchall():
        parts = str(key)[len(prefix):].split("|")
        if len(parts) == 2 and len(parts[0]) == 10 and parts[0] < cutoff:
            stale.append(str(key))
    for key in stale:
        conn.execute("DELETE FROM runtime_state_kv WHERE key = ?", (key,))


def _default_connect() -> Any:
    from core.runtime.db import connect

    return connect()


def _default_add_candidate(conn: Any, **kwargs: Any) -> dict[str, Any]:
    from core.services.proactive_candidates import add_candidate

    return add_candidate(conn=conn, **kwargs)


# Leveringstilstande, hvor en accepteret kandidat stadig undertrykker et
# nyt overblik over samme indhold. Uleveret expired/manglende gør ikke
# (F13): den blev aldrig vist, så næste vindue må prøve igen. Leveret-
# udløbet (`expired_delivered`) gør: indholdet ER vist, også selv om
# kandidaten siden er ældet ud af køen.
_SUPPRESSING_CANDIDATE_STATUSES = frozenset(
    {"pending", "surfaced", "mentioned", "dismissed", "expired_delivered"})


def tick(
    _seconds: float = 0.0,
    *,
    now_local: datetime | None = None,
    loader: Callable[[str], Snapshot | list[OverviewItem]] | None = None,
    enabled: bool | None = None,
    owner_id: str | None = None,
    connect_factory: Callable[[], Any] | None = None,
    add_candidate_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Ét overblik-pas. Selv-sikker: kaster aldrig ind i heartbeat.

    Returnerer en ærlig tilstand — aldrig "sendt": accepteret i køen er
    `candidate_accepted` med `delivery_state='pending'`, indtil bridgen
    faktisk viser kandidaten (`surfaced`)."""
    conn = None
    try:
        if enabled is None:
            enabled = _flag_enabled()
        if not enabled:
            return {"status": "disabled"}
        local = to_local(now_local) if now_local is not None else datetime.now(_tz())
        window = current_window(local)
        if window is None:
            return {"status": "outside_window"}
        if owner_id is not None:
            owner, owner_error = str(owner_id).strip(), ""
            if not owner:
                owner_error = "no_owner"
        else:
            owner, owner_error = _resolve_owner()
        if not owner:
            return {"status": owner_error or "no_owner"}
        if loader is not None:
            loaded = loader(owner)
            snapshot = loaded if isinstance(loaded, Snapshot) else Snapshot(items=tuple(loaded))
        else:
            snapshot = _load_snapshot(owner, connect_factory=connect_factory)
        if not snapshot.complete:
            # F10: et delvist snapshot registreres aldrig som komplet.
            return {"status": "partial_snapshot", "errors": list(snapshot.errors)}
        items = list(snapshot.items)
        digest = snapshot_hash(items)
        window_key = f"{_MARKER_PREFIX}{owner}|{local.date().isoformat()}|{window}"
        last_key = f"{_MARKER_PREFIX}{owner}|last_snapshot"
        now_utc = local.astimezone(timezone.utc)
        now_iso = now_utc.isoformat().replace("+00:00", "Z")

        conn = (connect_factory or _default_connect)()
        # Én forbindelse, én transaktion (F01). Intet herinde må kalde
        # connect() igen: den pooled forbindelse ruller en åben
        # transaktion tilbage ved næste connect()-kald.
        conn.execute("BEGIN IMMEDIATE")
        _ensure_state_table(conn)
        from core.services.proactive_candidates import ensure_table as _ensure_candidates

        _ensure_candidates(conn)
        state = _read_state(conn, [window_key, last_key])
        _prune_markers(conn, owner, local.date().isoformat())
        window_state = state.get(window_key, {})
        last_state = state.get(last_key, {})

        def finish(result: dict[str, Any]) -> dict[str, Any]:
            conn.commit()
            return result

        # Vinduet er allerede afgjort?
        if window_state.get("state") == "accepted":
            cand_status = _candidate_delivery_state(conn, str(window_state.get("candidate_id") or ""))
            if cand_status in _SUPPRESSING_CANDIDATE_STATUSES:
                return finish({
                    "status": "already_accepted_in_window", "window": window,
                    "candidate_id": window_state.get("candidate_id", ""),
                    "delivery_state": cand_status,
                })
            # Uleveret expired/manglende: accepteret, men aldrig vist —
            # vinduet må prøve igen med et nyt forsøg (nyt candidate_id).
            # expired_delivered lander ikke her: det ER vist.
        if (window_state.get("state") == "suppressed"
                and window_state.get("snapshot_hash") == digest):
            return finish({"status": "suppressed_unchanged", "window": window,
                           "reason": window_state.get("reason", "")})

        if not items:
            record = {"state": "observed_empty", "snapshot_hash": digest,
                      "window_key": window_key, "observed_at": now_iso,
                      "item_count": 0}
            _write_state(conn, window_key, record, now_iso)
            _write_state(conn, last_key, record, now_iso)
            return finish({"status": "nothing_open", "window": window, "items": 0})

        # Uændret på tværs af vinduer — kun hvis den forrige kandidat
        # stadig undertrykker (pending/surfaced/mentioned/dismissed/
        # expired_delivered — ikke uleveret expired).
        if last_state.get("snapshot_hash") == digest and last_state.get("state") == "accepted":
            cand_status = _candidate_delivery_state(conn, str(last_state.get("candidate_id") or ""))
            if cand_status in _SUPPRESSING_CANDIDATE_STATUSES:
                return finish({
                    "status": "unchanged_across_windows", "window": window,
                    "candidate_id": last_state.get("candidate_id", ""),
                    "delivery_state": cand_status,
                })

        attempt = int(window_state.get("attempt") or 0)
        if window_state.get("state") == "accepted":
            attempt += 1  # forrige forsøg udløb uleveret
        candidate_id = _candidate_id(window_key, digest, attempt)
        text = build_overview_text(window, items, now=now_utc)
        result = (add_candidate_fn or _default_add_candidate)(
            conn,
            source="scheduled_overview", text=text, priority="medium",
            kind="overview", user_id=owner, candidate_id=candidate_id,
            exact_identity=True,
        )
        if str(result.get("status") or "") in ("added", "duplicate"):
            record = {"state": "accepted", "snapshot_hash": digest,
                      "candidate_id": candidate_id, "window_key": window_key,
                      "attempt": attempt, "item_count": len(items),
                      "observed_at": now_iso, "accepted_at": now_iso}
            _write_state(conn, window_key, record, now_iso)
            _write_state(conn, last_key, record, now_iso)
            # Ved exact-duplicate (fx korrupt/prunet markør) er kandidatens
            # faktiske tilstand sandheden, ikke antaget 'pending'.
            delivery = _candidate_delivery_state(conn, candidate_id) or "pending"
            return finish({
                "status": "candidate_accepted", "window": window,
                "items": len(items),
                "shown": min(len(items), MAX_ITEMS_IN_OVERVIEW),
                "candidate_id": candidate_id, "delivery_state": delivery,
                "result": result,
            })
        # Afvist af køen (fx leak-guard): registrér suppressed for netop
        # dette snapshot. Vinduet er ikke permanent tabt — ændret indhold
        # må prøve igen; uændret gentages ikke hver tick.
        record = {"state": "suppressed", "snapshot_hash": digest,
                  "window_key": window_key, "attempt": attempt,
                  "reason": str(result.get("reason") or result.get("status") or ""),
                  "observed_at": now_iso}
        _write_state(conn, window_key, record, now_iso)
        return finish({"status": "suppressed", "window": window,
                       "reason": record["reason"], "result": result})
    except Exception:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:  # forbindelsen kan være lukket; rollback-fejlen må ikke sløre den oprindelige
                pass
        logger.debug("scheduled_overview tick fejlede", exc_info=True)
        return {"status": "error"}
    finally:
        if conn is not None and connect_factory is not None:
            try:
                conn.close()
            except Exception:  # forbindelsen kan allerede være lukket — close skal ikke sløre udfaldet
                pass


def build_scheduled_overview_surface() -> dict[str, Any]:
    """Read-only Mission Control-projektion: sidste snapshot, dets
    leveringstilstand og flaget. Skriver intet, opfinder intet — uden
    verificeret owner meldes det ærligt."""
    try:
        enabled = _flag_enabled()
        owner, owner_error = _resolve_owner()
        if not owner:
            return {"active": False, "enabled": enabled, "reason": owner_error,
                    "summary": "scheduled_overview: ingen verificeret owner"}
        conn = _default_connect()
        _ensure_state_table(conn)
        from core.services.proactive_candidates import ensure_table as _ensure_candidates

        _ensure_candidates(conn)
        last_key = f"{_MARKER_PREFIX}{owner}|last_snapshot"
        last = _read_state(conn, [last_key]).get(last_key, {})
        delivery = ""
        if last.get("candidate_id"):
            delivery = _candidate_delivery_state(conn, str(last["candidate_id"]))
        conn.rollback()  # read-only: efterlad ingen åben transaktion på poolen
        return {
            "active": bool(last),
            "enabled": enabled,
            "state": last.get("state", "never_observed"),
            "delivery_state": delivery or last.get("state", ""),
            "item_count": int(last.get("item_count") or 0),
            "window_key": last.get("window_key", ""),
            "observed_at": last.get("observed_at", ""),
            "summary": (
                f"scheduled_overview {'ON' if enabled else 'OFF'}; "
                f"sidste snapshot: {last.get('state', 'aldrig observeret')}"
                + (f", kandidat {delivery}" if delivery else "")
            ),
        }
    except Exception as exc:  # read-only projektion: svar ærligt med fejlen i stedet for at kaste
        return {"active": False, "reason": f"{type(exc).__name__}: {exc}"[:200],
                "summary": "scheduled_overview: projektion fejlede"}
