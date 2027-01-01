"""Én tidslinje for én besked: fra serverens modtagelse til første synlige svar (TTFT-måling, jarvis-ttft-20261230).

Hvorfor et nyt modul: ``turn_spans`` måler ét modelforsøg udefra, men kender hverken klientens Send, det fysiske HTTP-forsøg, første
tanke/værktøjsfragment/svartekst eller hvornår rammen forlod serveren. Det her binder dem til ÉT spor-id (``trace_id``), som klienten danner ved
Send. Serveren bruger det KUN som nøgle til måledata: det styrer ingen rettigheder, indgår ikke i deduplikering (``submission_key``) og sendes aldrig
til udbyderen. Mangler eller er det ugyldigt, danner serveren selv ``srv_...`` og sætter ``client_linked=false``.

Kontrakt (aftalt med Codex i tråden jarvis-ttft-20261230):
  - ``trace_id`` i POST-body (``tt_`` + 16-64 tegn base64url), ``jarvis_tt`` som top-level felt på ``message_start`` og på den FØRSTE ikke-tomme
    svartekst-delta pr. forsøg: ``{trace_id, attempt, block, seq}``.
  - Alle server-stempler er ms relativt til S0 på serverens eget monotone ur. Intet absolut tidsstempel sammenlignes med klientens.
  - Kun tids- og størrelsesmetadata. Aldrig tekst, prompts, værktøjsargumenter, tanker, headers eller personlige indstillinger.

Tændt af flaget ``ttft_timeline_enabled`` (default FRA). Er det slukket, sker der INGEN I/O, og alle kroge er no-ops: ``begin_request`` giver None.
Et måleværktøj må aldrig forstyrre svaret: hver offentlig funktion svælger sine egne fejl.
"""
from __future__ import annotations

import contextvars
import json
import logging
import re
import secrets
import sqlite3
import threading
import time
from collections import OrderedDict
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator

logger = logging.getLogger(__name__)

FLAG = "ttft_timeline_enabled"
DB_NAME = "turn_timeline.db"
TRACE_RE = re.compile(r"^tt_[A-Za-z0-9_-]{16,64}$")
TTL_S = 24 * 3600          # en post lever 24 timer
MAX_PER_OWNER = 200        # og højst så mange pr. ejer; resten tælles som tabt
MAX_LIVE = 256             # samtidige tidslinjer i hukommelsen
MAX_MARK_MS = 600_000.0    # klientens måling over ti minutter er ikke en måling
ATTEMPT_MARKS = ("s1", "build_start", "build_end", "s2", "s3_first", "s3", "s4h", "s4t", "s4f", "s4x", "s5", "s5_end", "stream_end")

_clock = time.monotonic  # prøve-krog
_LOCK = threading.Lock()
_LIVE: "OrderedDict[str, Timeline]" = OrderedDict()   # wrapper-run_id -> tidslinje (kun runs denne proces ejer)
_INNER: dict[str, "Timeline"] = {}                    # indre run_id -> tidslinje, kun efter et VERIFICERET alias (se _for_run)
_REQ: contextvars.ContextVar["Timeline | None"] = contextvars.ContextVar("jarvis_ttft_request", default=None)
_ATT: contextvars.ContextVar["Attempt | None"] = contextvars.ContextVar("jarvis_ttft_attempt", default=None)
_flag_cache: dict[str, Any] = {"at": 0.0, "value": False}
_lost = 0  # målinger der ikke kunne gemmes (i denne proces); vises som `lost`


def enabled() -> bool:
    """Flaget, læst højst hvert tredje sekund. Kan det ikke læses, er målingen SLUKKET."""
    now = time.monotonic()
    if now - _flag_cache["at"] < 3.0:
        return bool(_flag_cache["value"])
    value = False
    try:
        from core.runtime.db_core import get_runtime_state_value
        value = bool(get_runtime_state_value(FLAG, False))
    except Exception:
        value = False
    _flag_cache.update(at=now, value=value)
    return value


def _ms(t0: float, t: float) -> float:
    return round((t - t0) * 1000.0, 1)


class Attempt:
    """Ét FYSISK HTTP-forsøg mod udbyderen. Retries og følgerunder får hvert sit nummer."""

    def __init__(self, index: int, kind: str, round_key: str) -> None:
        self.index = index
        self.kind = kind
        self.round_key = round_key
        self.marks: dict[str, float] = {}
        self.history_count: int | None = None
        self.tool_count: int | None = None
        self.body_bytes: int | None = None
        self.connect_ms: float | None = None
        self.tls_ms: float | None = None
        self.post_tool_ms: float | None = None
        self.post_tool_stages_ms: dict[str, float] = {}
        self.block: int | None = None
        self.seq: int | None = None

    def first(self, name: str, t: float) -> None:
        self.marks.setdefault(name, t)

    def last(self, name: str, t: float) -> None:
        self.marks[name] = t


class Timeline:
    def __init__(self, trace_id: str, owner: str, workspace: str, session_id: str, client_linked: bool) -> None:
        self.trace_id = trace_id
        self.owner = owner
        self.workspace = workspace
        self.session_id = session_id
        self.client_linked = client_linked
        self.run_id = ""
        self.t0 = _clock()
        self.wall0 = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.marks: dict[str, float] = {}
        self.attempts: list[Attempt] = []
        self.pending_tools: dict[tuple[str, int], _PostTool] = {}
        self.pending_build: list[float] = []   # [første start, sidste slut] siden sidste fysiske forsøg
        self.s1: float | None = None
        self.lock = threading.Lock()
        self.text_seq: dict[int, int] = {}      # block-indeks -> antal tekst-rammer skrevet på denne forbindelse
        self.message_start_sent = False
        self.ambiguous = False  # en tekstramme kunne ikke knyttes entydigt til ét forsøg: parringen er umålt
        self._rev = 0  # stiger for hvert øjebliksbillede (to_doc): et forsinket tidligt billede må aldrig overskrive et nyere

    # ── stempler ──────────────────────────────────────────────────────────────
    def mark(self, name: str) -> None:
        with self.lock:
            self.marks.setdefault(name, _clock())

    def new_attempt(self, kind: str, round_key: str) -> Attempt:
        with self.lock:
            att = Attempt(len(self.attempts), kind, round_key)
            if self.s1 is not None:
                att.marks["s1"] = self.s1
            if self.pending_build:
                att.marks["build_start"] = self.pending_build[0]
                att.marks["build_end"] = self.pending_build[-1]
                self.pending_build = []
            self.attempts.append(att)
            return att

    # ── udlæsning (alle S relativt til S0) ────────────────────────────────────
    def to_doc(self) -> dict[str, Any]:
        with self.lock:
            attempts = []
            for att in self.attempts:
                row: dict[str, Any] = {"attempt": att.index, "round": att.round_key or None, "kind": att.kind}
                for name in ATTEMPT_MARKS:
                    row[name] = _ms(self.t0, att.marks[name]) if name in att.marks else None
                row.update(block=att.block, seq=att.seq, history_count=att.history_count, tool_count=att.tool_count,
                           body_bytes=att.body_bytes, connect_ms=att.connect_ms, tls_ms=att.tls_ms,
                           post_tool_ms=att.post_tool_ms)
                if att.post_tool_ms is not None:
                    row["post_tool_stages_ms"] = dict(att.post_tool_stages_ms)
                attempts.append(row)
            missing = ["match_ambiguous"] if self.ambiguous else []
            if not any(row["post_tool_ms"] is not None for row in attempts):
                missing.append("post_tool_ms")
            if not attempts:
                missing.append("attempts")
            for att in attempts:
                if att["s3"] is None:
                    missing.append(f"attempt{att['attempt']}.s3")
            self._rev += 1
            return {
                "version": 1, "rev": self._rev, "trace_id": self.trace_id, "run_id": self.run_id, "session_id": self.session_id,
                "client_linked": self.client_linked, "started_at": self.wall0,
                "server": {name: _ms(self.t0, t) for name, t in self.marks.items()},
                "attempts": attempts, "coverage": {"missing": missing},
                "client": None, "marks_ms": None, "matched": None, "flags": None,
            }


# ── lager ─────────────────────────────────────────────────────────────────────

def _db_path() -> Path:
    from core.runtime import state_store
    return Path(state_store._STATE_DIR) / DB_NAME


def _connect(*, create: bool = True) -> sqlite3.Connection:
    """Åbn lageret. ``create=False`` for LÆSNINGER: en visning må aldrig oprette det den læser (kaster ``FileNotFoundError``)."""
    path = _db_path()
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
    elif not path.exists():
        raise FileNotFoundError(path)
    conn = sqlite3.connect(path, timeout=5.0, isolation_level=None)  # autocommit: transaktioner er EKSPLICITTE (se _immediate)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE IF NOT EXISTS reports (owner TEXT NOT NULL, workspace TEXT NOT NULL, trace_id TEXT NOT NULL, run_id TEXT NOT NULL, "
                 "created_at REAL NOT NULL, updated_at REAL NOT NULL, doc TEXT NOT NULL, PRIMARY KEY (owner, workspace, trace_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v INTEGER NOT NULL)")
    return conn


_after_read_hook: Any = None  # prøve-krog: kaldes INDE i skrive-transaktionen lige efter at den eksisterende post er læst


@contextmanager
def _immediate(conn: sqlite3.Connection) -> Iterator[None]:
    """Læs-og-skriv af en post som ÉN atomisk enhed. ``BEGIN IMMEDIATE`` tager skrivelåsen FØR læsningen, så en samtidig klientrapport og en
    server-gemning ikke begge kan læse den gamle post og så overskrive hinandens del (Codex' P1: finish slettede en netop godkendt klientdel)."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def _bump_lost(conn: sqlite3.Connection | None, n: int = 1) -> None:
    global _lost
    _lost += n
    if conn is not None:
        try:
            conn.execute("INSERT INTO meta (k, v) VALUES ('lost', ?) ON CONFLICT(k) DO UPDATE SET v = v + ?", (n, n))
            conn.commit()
        except sqlite3.Error:
            logger.debug("turn_timeline: tabt-taelleren kunne ikke gemmes", exc_info=True)


def _save(tl: Timeline, *, merge_client: dict[str, Any] | None = None) -> None:
    """Gem tidslinjen. En eksisterende klientdel bevares (en sen server-skrivning må aldrig slette den)."""
    conn = None
    try:
        conn = _connect()
        now = time.time()
        doc = tl.to_doc()  # bygges FØR transaktionen; ``rev`` stiger for hvert øjebliksbillede
        over: list[Any] = []
        with _immediate(conn):
            row = conn.execute("SELECT doc, created_at, run_id FROM reports WHERE owner=? AND workspace=? AND trace_id=?",
                               (tl.owner, tl.workspace, tl.trace_id)).fetchone()
            if _after_read_hook is not None:
                _after_read_hook()
            created = now
            # Klientens del bevares KUN for SAMME run. Genbruger en klient et spor-id i et nyt run (samme ejer, samme trace_id), er det en ny måling og
            # den gamle klientdel må aldrig hænge ved den (Codex: det næste run arvede det forrige runs marks_ms).
            if row is not None and row["run_id"] == tl.run_id:
                created = row["created_at"]
                old = json.loads(row["doc"])
                if int(old.get("rev") or 0) > int(doc.get("rev") or 0):
                    return  # et NYERE øjebliksbillede er allerede gemt: et forsinket tidligt billede (_save_soon) må aldrig overskrive slutdelen
                for key in ("client", "marks_ms", "matched", "flags", "derived"):
                    if old.get(key) is not None:
                        doc[key] = old[key]
            if merge_client:
                doc.update(merge_client)
            conn.execute("INSERT INTO reports (owner, workspace, trace_id, run_id, created_at, updated_at, doc) VALUES (?,?,?,?,?,?,?) "
                         "ON CONFLICT(owner, workspace, trace_id) DO UPDATE SET run_id=excluded.run_id, updated_at=excluded.updated_at, doc=excluded.doc",
                         (tl.owner, tl.workspace, tl.trace_id, tl.run_id, created, now, json.dumps(doc, separators=(",", ":"))))
            conn.execute("DELETE FROM reports WHERE updated_at < ?", (now - TTL_S,))
            over = conn.execute("SELECT trace_id FROM reports WHERE owner=? AND workspace=? ORDER BY updated_at DESC LIMIT -1 OFFSET ?",
                                (tl.owner, tl.workspace, MAX_PER_OWNER)).fetchall()
            if over:
                conn.executemany("DELETE FROM reports WHERE owner=? AND workspace=? AND trace_id=?",
                                 [(tl.owner, tl.workspace, r["trace_id"]) for r in over])
        if over:
            _bump_lost(conn, len(over))
    except Exception:
        logger.debug("turn_timeline: gem fejlede", exc_info=True)
        _bump_lost(conn)
    finally:
        if conn is not None:
            conn.close()


def turn_reports(owner: str, workspace: str, limit: int = 50) -> list[dict[str, Any]]:
    """Posterne som ``turn_reports`` til overblikkets tidsvisning (``continuity_overview.summarize_spans``). Kun det MÅLTE; rest regnes, aldrig gættes.

    Pr. tur bruges det forsøg der gav første svartekst (ellers det første). Spanene er disjunkte og følger rækkefølgen S0 → s0a → s1 → build →
    s2 → s4h → s4x → s5; mangler en grænse, udelades spanet og navnet står i ``missing``. ``residual_ms`` er det intervallerne ikke dækker."""
    out: list[dict[str, Any]] = []
    for doc in read_ttft(owner, workspace, limit).get("reports", []):
        if "match_ambiguous" in ((doc.get("coverage") or {}).get("missing") or []):
            continue  # rammens kilde kunne ikke bevises: tallet ville komme fra et muligvis tilbageholdt forsøg
        attempts = doc.get("attempts") or []
        # Det forsøg hvis tekst serveren faktisk SKREV (s5) er det bekræftede; først derefter det første med tekst, så en tilbageholdt tekst ikke tæller.
        att = next((a for a in attempts if a.get("s5") is not None),
                   next((a for a in attempts if a.get("s4x") is not None), attempts[0] if attempts else None))
        if att is None:
            continue
        server = doc.get("server") or {}
        chain = [("receive_to_run", 0.0, server.get("s0a")), ("run_to_start", server.get("s0a"), att.get("s1")),
                 ("start_to_build", att.get("s1"), att.get("build_start")), ("build", att.get("build_start"), att.get("build_end")),
                 ("build_to_serialized", att.get("build_end"), att.get("s2")), ("serialized_to_headers", att.get("s2"), att.get("s4h")),
                 ("headers_to_text", att.get("s4h"), att.get("s4x")), ("text_to_written", att.get("s4x"), att.get("s5"))]
        spans = {name: max(0, int(round(b - a))) for name, a, b in chain if a is not None and b is not None}
        end = att.get("s5") if att.get("s5") is not None else att.get("s4x")
        if end is None:
            continue
        total = int(round(end))
        out.append({"total_ms": total, "spans_ms": spans, "residual_ms": max(0, total - sum(spans.values())),
                    "missing": [name for name, a, b in chain if a is None or b is None]
                               + (["post_tool_ms"] if att.get("post_tool_ms") is None else []),
                    "outcome": "text" if att.get("s4x") is not None else "no_text", "trace_id": doc.get("trace_id")})
    return out


def _save_soon(tl: Timeline) -> None:
    """Gem i en tråd uden at vente på den: en skrivning til disken i svarstrømmens egen løkke ville være målingens eget bidrag til forsinkelsen."""
    try:
        import asyncio
        asyncio.get_running_loop().run_in_executor(None, _save, tl)
    except Exception:
        _save(tl)


def read_ttft(owner: str, workspace: str, limit: int = 50) -> dict[str, Any]:
    """Det Mission Control læser: ``{version, enabled, lost, reports}`` nyeste først. Kun ejerens egne poster. Kaster aldrig."""
    out: dict[str, Any] = {"version": 1, "enabled": enabled(), "lost": _lost, "reports": []}
    if not owner:
        return out
    try:
        try:
            conn = _connect(create=False)
        except FileNotFoundError:  # intet er nogensinde målt: tomt, ikke «utilgængeligt», og filen oprettes ikke
            return out
        try:
            rows = conn.execute("SELECT doc FROM reports WHERE owner=? AND workspace=? AND updated_at >= ? ORDER BY updated_at DESC LIMIT ?",
                                (owner, workspace, time.time() - TTL_S, int(limit))).fetchall()
            meta = conn.execute("SELECT v FROM meta WHERE k='lost'").fetchone()
        finally:
            conn.close()
        out["reports"] = [json.loads(r["doc"]) for r in rows]
        if meta is not None:
            out["lost"] = max(out["lost"], int(meta["v"]))
    except Exception:
        logger.debug("turn_timeline: laes fejlede", exc_info=True)
        out["status"] = "unavailable"
    return out


# ── kroge (alle no-ops uden en aktiv tidslinje) ──────────────────────────────

def begin_request(raw_trace_id: str | None, *, owner: str, workspace: str, session_id: str) -> Timeline | None:
    """S0: kaldes først i rute-handleren. None når målingen er slukket eller ikke kan startes."""
    try:
        _REQ.set(None)  # en start der ikke lykkes må aldrig efterlade en tidligere forespørgsels tidslinje i konteksten
        if not enabled() or not owner:
            return None
        trace_id = str(raw_trace_id or "").strip()
        linked = bool(TRACE_RE.match(trace_id))
        if not linked:
            trace_id = "srv_" + secrets.token_urlsafe(16)
        tl = Timeline(trace_id, owner, workspace, session_id, linked)
        _REQ.set(tl)
        return tl
    except Exception:
        logger.debug("turn_timeline: begin_request fejlede", exc_info=True)
        return None


def current_request() -> Timeline | None:
    return _REQ.get()


def mark(name: str) -> None:
    """Et navngivet server-stempel på den aktuelle forespørgsel (første gang vinder)."""
    try:
        tl = _REQ.get() or _for_run()
        if tl is not None:
            tl.mark(name)
    except Exception:
        logger.debug("turn_timeline: fejl svaelget", exc_info=True)


def bind_run(run_id: str, *, attached: bool) -> None:
    """Knyt tidslinjen til det run forespørgslen startede. Et ``attached`` run ejer denne POST ikke: ingen binding."""
    try:
        tl = _REQ.get()
        if tl is None or attached or not run_id:
            return
        tl.run_id = run_id
        with _LOCK:
            _LIVE[run_id] = tl
            while len(_LIVE) > MAX_LIVE:
                _, evicted = _LIVE.popitem(last=False)
                for inner in [k for k, v in _INNER.items() if v is evicted]:
                    del _INNER[inner]
    except Exception:
        logger.debug("turn_timeline: fejl svaelget", exc_info=True)


def _for_run() -> Timeline | None:
    """Tidslinjen for det run arbejdstråden kører under.

    TO ID'ER: ruten binder WRAPPER-id'et (det ``start_or_attach_user_run`` returnerer), men arbejdstråden kører under det INDRE id som
    ``start_visible_run`` selv opretter (``visible_first_pass_pump`` sætter det). Slår man kun op på det aktuelle id, finder man aldrig noget, og hele
    målingen er tom (Codex' P0 på 59f519165, reproduceret med to forskellige id'er). Derfor løses det indre id gennem eventlogens EGEN, ejerskabs-
    verificerede alias (``rel.log_run_id``: session skal matche, tvetydige alias og stale alias afvises) og huskes, så senere opslag er O(1)."""
    try:
        from core.services.run_autonomy_context import current_run_id
        run_id = current_run_id()
    except Exception:
        logger.debug("turn_timeline: aktuelt run-id kunne ikke laeses", exc_info=True)
        return None
    if not run_id:
        return None
    with _LOCK:
        tl = _LIVE.get(run_id)
        cached = _INNER.get(run_id) if tl is None else None
        candidates = list(_LIVE.values()) if tl is None and cached is None else []
    if tl is not None:
        return tl
    try:
        import core.services.run_event_log as rel
        if cached is not None:
            # Aliaset BEVISES igen ved hvert opslag (det kan være blevet tvetydigt eller stale siden), og tidslinjen skal stadig leve.
            if rel.log_run_id(run_id, session_id=cached.session_id) == cached.run_id and _is_live(cached):
                return cached
            with _LOCK:
                _INNER.pop(run_id, None)
            return None
        for cand in candidates:
            if cand.run_id and rel.log_run_id(run_id, session_id=cand.session_id) == cand.run_id:
                with _LOCK:
                    if _LIVE.get(cand.run_id) is not cand:  # en samtidig finish() har lukket den: der må ikke efterlades en binding til en død tidslinje
                        continue
                    _INNER[run_id] = cand
                return cand
    except Exception:
        logger.debug("turn_timeline: alias-opslag fejlede", exc_info=True)
    return None


def _is_live(tl: Timeline) -> bool:
    with _LOCK:
        return _LIVE.get(tl.run_id) is tl


def on_model_attempt_begin() -> None:
    """Det logiske modelforsøg starter i arbejdstråden (S1): første gang pr. tidslinje."""
    try:
        _ATT.set(None)  # et nyt logisk forsøg begynder: et urllib-forsøg fra det forrige (eller en genbrugt tråd) må aldrig hænge ved
        tl = _for_run()
        if tl is not None:
            with tl.lock:
                if tl.s1 is None:
                    tl.s1 = _clock()
    except Exception:
        logger.debug("turn_timeline: fejl svaelget", exc_info=True)


def on_build(t_start: float, t_end: float) -> None:
    """En assembly-build er slut. Den første start og den sidste slut siden sidste fysiske forsøg bæres over på det næste."""
    try:
        tl = _for_run()
        if tl is not None:
            with tl.lock:
                if not tl.pending_build:
                    tl.pending_build = [t_start, t_end]
                else:
                    tl.pending_build[1] = t_end
    except Exception:
        logger.debug("turn_timeline: fejl svaelget", exc_info=True)


def current_attempt() -> Attempt | None:
    return _ATT.get()


def note_first(kind: str) -> None:
    """Første ikke-tomme tanke (``s4t``), værktøjsfragment (``s4f``) eller svartekst (``s4x``) i det aktuelle forsøg."""
    try:
        att = _ATT.get()
        if att is not None:
            att.first(kind, _clock())
    except Exception:
        logger.debug("turn_timeline: fejl svaelget", exc_info=True)


def _trace_hook(att: Attempt):
    state: dict[str, float] = {}

    def hook(name: str, info: dict) -> None:  # httpcore-sporet; må aldrig kaste
        try:
            now = _clock()
            if name in ("http11.send_request_headers.started", "http11.send_request_body.started"):
                att.first("s3_first", now)
            elif name == "http11.send_request_body.complete":
                att.last("s3", now)
            elif name == "connection.connect_tcp.started":
                state["tcp"] = now
            elif name == "connection.connect_tcp.complete" and "tcp" in state:
                att.connect_ms = round((now - state["tcp"]) * 1000.0, 1)
            elif name == "connection.start_tls.started":
                state["tls"] = now
            elif name == "connection.start_tls.complete" and "tls" in state:
                att.tls_ms = round((now - state["tls"]) * 1000.0, 1)
        except Exception:
            logger.debug("turn_timeline: fejl svaelget", exc_info=True)

    return hook


def _followup_timeline(run_id: str, session_id: str) -> Timeline | None:
    """Resolve the worker's explicit ids without installing them as ambient authority."""
    from core.services.run_autonomy_context import current_run_id

    if not run_id and not session_id:
        return _for_run()
    if not session_id or not run_id or current_run_id() not in ("", run_id):
        return None
    with _LOCK:
        if not _LIVE:
            return None
    from core.services import run_event_log

    wrapper = run_event_log.log_run_id(run_id, session_id=session_id)
    with _LOCK:
        tl = _LIVE.get(wrapper) if wrapper else None
        return tl if tl and tl.session_id == session_id else None


class _PostTool:
    """Intervals from the completed top-level batch to the next request body.

    These are durations, not S3 timestamps. Never infer a provider write from
    urllib, carry a duration into a retry, or include an approval as CPU work.
    """
    def __init__(self) -> None:
        self.marks = {}
        self.valid = False

    def mark(self, stage: str) -> None:
        if stage == "approval":
            self.valid = False
        elif self.valid and stage in {
            "publish", "build", "serialize", "persist", "budget", "toolbox",
            "checkpoint", "round_start", "round_prompt",
        }:
            try:
                self.marks.setdefault(stage, _clock())
            except Exception:
                self.valid = False


def after_tools(run_id, session_id, round_index, results) -> _PostTool:
    """Start only after run_code. Approval batches have a different boundary."""
    gap = _PostTool()
    try:
        started = _clock()
        if (not run_id or not session_id or not results
                or results[-1].get("tool_name") != "run_code"
                or any(r.get("approval_id") for r in results)):
            return gap
        tl = _followup_timeline(run_id, session_id)
        if tl is not None:
            gap.marks["batch"] = started
            gap.valid = True
            with tl.lock:
                tl.pending_tools[(run_id, round_index)] = gap
    except Exception:
        logger.debug("post-tool timing unavailable", exc_info=True)
    return gap


def _finish_tools(tl, att, run_id, round_index):
    if not run_id or type(round_index) is not int:
        return
    with tl.lock:
        gap = tl.pending_tools.pop((run_id, round_index), None)
        if gap is None or not gap.valid:
            return
        start = previous = gap.marks["batch"]
        stages = {}
        stamps = dict(gap.marks, to_s2=att.marks["s2"])
        del stamps["batch"]
        for label, stamp in stamps.items():
            if stamp < previous:
                return
            stages[label] = _ms(previous, stamp)
            previous = stamp
        att.post_tool_ms = _ms(start, previous)
        att.post_tool_stages_ms = stages


def urllib_begin(*, history_count: int, tool_count: int, body_bytes: int,
                 run_id: str = "", session_id: str = "", round_index: int | None = None) -> None:
    """Et fysisk urllib-forsøg (følgerunder) begynder; kaldes lige efter at request-bodyen er bygget (S2).

    ``urlopen`` skriver og læser i ét blokerende kald uden hook, så S3 (sidste skrivning) kan IKKE måles her og står som umålt. ``s3_first``
    er tiden lige før kaldet. Forsøget hænges på konteksten indtil det næste begynder; kun adaptere stempler på det."""
    try:
        _ATT.set(None)  # A rejected request must never stamp the previous attempt.
        tl = _followup_timeline(run_id, session_id)
        if tl is None:
            return
        from core.services.run_autonomy_context import current_round_key
        round_key = current_round_key() or ""
        if not round_key and type(round_index) is int and round_index >= 0:
            round_key = f"followup-{round_index + 1}"
        att = tl.new_attempt("urllib", round_key)
        att.history_count, att.tool_count, att.body_bytes = int(history_count), int(tool_count), int(body_bytes) or None
        att.last("s2", _clock())
        _ATT.set(att)
        _finish_tools(tl, att, run_id, round_index)
    except Exception:
        logger.debug("turn_timeline: fejl svaelget", exc_info=True)


def note_attempt(name: str) -> None:
    """Første stempel med dette navn på det aktuelle forsøg (``s3_first``, ``s4h``)."""
    try:
        att = _ATT.get()
        if att is not None and name in ATTEMPT_MARKS:
            att.first(name, _clock())
    except Exception:
        logger.debug("turn_timeline: fejl svaelget", exc_info=True)


@contextmanager
def httpx_stream(method: str, url: str, *, json: Any = None, headers: Any = None, timeout: Any = None) -> Iterator[Any]:
    """Erstatning for ``httpx.stream`` der måler det fysiske forsøg. UDEN en aktiv tidslinje er det PRÆCIS ``httpx.stream``.

    Hjælperen ``httpx.stream`` tager ikke et trace-hook, men ``Client.build_request`` + ``send(stream=True)`` er netop det den selv gør
    (ny klient pr. kald, ingen vedvarende forbindelser), så anmodningen er byte for byte den samme. S2 (serialiseret) er tiden efter
    ``build_request``; S4h er da svarets headers er modtaget."""
    import httpx

    tl = _for_run()
    if tl is None:
        with httpx.stream(method, url, json=json, headers=headers, timeout=timeout) as response:
            yield response
        return
    try:
        from core.services.run_autonomy_context import current_round_key
        round_key = current_round_key() or ""
    except Exception:
        round_key = ""
    att = tl.new_attempt("httpx", round_key)
    token = _ATT.set(att)
    try:
        with httpx.Client(timeout=timeout) as client:
            request = client.build_request(method, url, json=json, headers=headers, extensions={"trace": _trace_hook(att)})
            att.last("s2", _clock())
            try:
                att.body_bytes = int(request.headers.get("content-length") or 0) or None
                if isinstance(json, dict):
                    att.history_count = len(json.get("messages") or [])
                    att.tool_count = len(json.get("tools") or [])
            except Exception:
                logger.debug("turn_timeline: fejl svaelget", exc_info=True)
            response = client.send(request, stream=True)
            att.last("s4h", _clock())
            try:
                yield response
            finally:
                response.close()
    finally:
        _ATT.reset(token)


# ── skrivepunktet (S5) og jarvis_tt ───────────────────────────────────────────

def _inject(frame: str, tt: dict[str, Any]) -> str:
    """Læg ``jarvis_tt`` top-level i JSON-delen af en SSE-ramme. Kan det ikke, returneres rammen uændret."""
    lines = frame.split("\n")
    for i, line in enumerate(lines):
        if line.startswith("data:"):
            try:
                body = json.loads(line[5:].strip())
            except ValueError:  # ikke en JSON-ramme (fx en kommentar eller et ping): rammen sendes uændret, uden markør
                return frame
            if not isinstance(body, dict):
                return frame
            body["jarvis_tt"] = tt
            lines[i] = "data: " + json.dumps(body, ensure_ascii=False, separators=(",", ":"))
            return "\n".join(lines)
    return frame


def _text_delta_block(frame: str) -> int | None:
    """Blok-indekset hvis rammen er en ikke-tom svartekst-delta, ellers None."""
    for line in frame.split("\n"):
        if line.startswith("data:"):
            try:
                body = json.loads(line[5:].strip())
            except ValueError:  # ikke en JSON-ramme: den er aldrig en svartekst-delta
                return None
            delta = (body or {}).get("delta") if isinstance(body, dict) else None
            # Blank tekst (« », linjeskift) er ikke første SYNLIGE tekst: en markør dér ville blive brugt op på en ramme klienten ikke kan måle (Codex).
            if isinstance(delta, dict) and delta.get("type") == "text_delta" and str(delta.get("text") or "").strip():
                idx = body.get("index")
                return int(idx) if isinstance(idx, int) else 0
    return None


class _Writer:
    def __init__(self, tl: Timeline) -> None:
        self.tl = tl
        self.open_attempt: Attempt | None = None

    def out(self, frame: Any) -> Any:
        """Kaldes lige FØR en ramme afleveres til transporten. Returnerer rammen (evt. med jarvis_tt)."""
        tl = self.tl
        try:
            text = frame.decode("utf-8", "replace") if isinstance(frame, (bytes, bytearray)) else frame
            if not isinstance(text, str):
                return frame
            now = _clock()
            if not tl.message_start_sent and "message_start" in text:
                tl.message_start_sent = True
                tl.mark("s_message_start")
                return _inject(text, {"trace_id": tl.trace_id, "run_id": tl.run_id, "client_linked": tl.client_linked})
            if "text_delta" in text:
                block = _text_delta_block(text)
                if block is not None:
                    with tl.lock:
                        tl.text_seq[block] = tl.text_seq.get(block, 0) + 1
                        seq = tl.text_seq[block]
                        candidates = [a for a in tl.attempts if "s4x" in a.marks and "s5" not in a.marks]
                        # Er der FLERE forsøg med synlig tekst der endnu ikke er skrevet, kan rammens kilde ikke bevises (det første kan være tilbageholdt,
                        # og kun det andet leverer). Så får ingen af dem markøren, og parringen står umålt (Codex).
                        if len(candidates) > 1:
                            tl.ambiguous = True
                        att = candidates[0] if len(candidates) == 1 else None
                        if att is not None:
                            att.marks["s5"] = now
                            att.block, att.seq = block, seq
                            self.open_attempt = att
                    if att is not None:
                        return _inject(text, {"trace_id": tl.trace_id, "attempt": att.index, "block": block, "seq": seq})
        except Exception:
            logger.debug("turn_timeline: out fejlede", exc_info=True)
        return frame

    def sent(self) -> bool:
        """Kaldes da generatoren genoptages, altså da den forrige skrivning er færdig. Sand når en måleramme netop er afsluttet."""
        att, self.open_attempt = self.open_attempt, None
        if att is None:
            return False
        with self.tl.lock:
            att.marks.setdefault("s5_end", _clock())
        return True


def wrap_stream(source: Any, run_id: str) -> Any:
    """Yderste led om svarstrømmen: injicerer ``jarvis_tt`` og stempler S5.

    Uden en tidslinje for runnet returneres ``source`` SELV, uændret. Det er med vilje: et ekstra generator-led ville ændre hvordan en afbrudt
    forbindelse rydder op i de indre generatorer (``finally``-blokke som ``rel.subscriber_closed``), og målingen må ikke kunne ændre det."""
    with _LOCK:
        tl = _LIVE.get(run_id)
    if tl is None:
        return source
    return _wrapped(source, tl, run_id)


async def _wrapped(source: Any, tl: Timeline, run_id: str) -> Any:
    writer = _Writer(tl)
    try:
        async for frame in source:
            yield writer.out(frame)
            if writer.sent():
                _save_soon(tl)  # klienten kan melde SIN del mens strømmen stadig er åben: posten skal findes, men skrivningen må ikke holde strømmen
    finally:
        finish(run_id)
        close = getattr(source, "aclose", None)  # kilden lukkes af os, så dens oprydning kører også ved en afbrudt forbindelse
        if close is not None:
            try:
                await close()
            except Exception:
                logger.debug("turn_timeline: aclose fejlede", exc_info=True)


def finish(run_id: str) -> None:
    """Runnet/strømmen er slut: gem tidslinjen og frigiv hukommelsen. Kaster aldrig."""
    try:
        with _LOCK:
            tl = _LIVE.pop(run_id, None)
            for inner in [k for k, v in _INNER.items() if v is tl]:
                del _INNER[inner]
        if tl is not None:
            _save(tl)
    except Exception:
        logger.debug("turn_timeline: fejl svaelget", exc_info=True)


# ── klientens egen del ────────────────────────────────────────────────────────

CLIENT_TYPES = ("desk", "pwa")
CLIENT_MODES = ("chat", "code")
MARK_KEYS = ("c1", "c2", "c3", "processed", "commit")
FLAG_KEYS = ("hidden", "reconnect", "replay", "out_of_view", "late")


def _clean_mark(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return round(float(value), 1) if 0 <= float(value) <= MAX_MARK_MS else None


def merge_client_report(owner: str, workspace: str, body: dict[str, Any]) -> str:
    """Flet klientens måling ind i ejerens egen post. Returnerer ``ok`` eller ``not_found``/``invalid``. Kaster aldrig.

    Klienten sender kun varigheder i SIT eget ur (relativt til C0). Serveren regner kun (C2-C1)-(S5-S0) som samlet rest og aldrig en enkeltvejsforsinkelse:
    to ure der ikke er synkroniseret kan ikke trækkes fra hinanden."""
    try:
        trace_id = str(body.get("trace_id") or "")
        client = body.get("client") or {}
        if not (owner and TRACE_RE.match(trace_id) and client.get("type") in CLIENT_TYPES and client.get("mode") in CLIENT_MODES):
            return "invalid"
        _flush_live(owner, workspace, trace_id, str(body.get("run_id") or ""))  # kvittering FØR den tidlige gemning er nået frem
        try:
            conn = _connect(create=False)
        except FileNotFoundError:  # intet er nogensinde målt: der er ingen post at flette ind i, og filen oprettes ikke
            return "not_found"
        try:
            raw_marks = body.get("marks_ms") or {}
            marks = {k: _clean_mark(raw_marks.get(k)) for k in MARK_KEYS}
            raw_flags = body.get("flags") or {}
            flags = {k: raw_flags.get(k) is True for k in FLAG_KEYS}  # kun ÆGTE booleans: 1, "true" og None er ikke «sandt»
            claimed = body.get("matched")
            with _immediate(conn):  # læs og skriv som ÉN enhed: en samtidig server-gemning kan ikke overskrive den del vi lige har godkendt
                row = conn.execute("SELECT doc, run_id FROM reports WHERE owner=? AND workspace=? AND trace_id=?", (owner, workspace, trace_id)).fetchone()
                if _after_read_hook is not None:
                    _after_read_hook()
                if row is None or (body.get("run_id") and body["run_id"] != row["run_id"]):
                    return "not_found"
                doc = json.loads(row["doc"])
                if body.get("session_id") and body["session_id"] != doc.get("session_id"):
                    return "not_found"  # en rapport for en ANDEN samtale end den målingen hører til
                matched, rejected = _validated_match(claimed, doc)
                if matched is None:
                    marks.update({k: None for k in ("c2", "processed", "commit", "c3")})  # uden en bekræftet, parret ramme er der intet at måle
                doc["client"] = {"type": client["type"], "mode": client["mode"], "build": str(client.get("build") or "")[:40]}
                doc["marks_ms"] = marks
                doc["matched"] = matched
                doc["flags"] = flags
                doc["derived"] = {**_derive(doc), **({"match_rejected": True} if rejected else {})}
                conn.execute("UPDATE reports SET updated_at=?, doc=? WHERE owner=? AND workspace=? AND trace_id=?",
                             (time.time(), json.dumps(doc, separators=(",", ":")), owner, workspace, trace_id))
            return "ok"
        finally:
            conn.close()
    except Exception:
        logger.debug("turn_timeline: klientrapport fejlede", exc_info=True)
        return "invalid"


def _flush_live(owner: str, workspace: str, trace_id: str, run_id: str) -> None:
    """Klienten kan melde FØR ``_save_soon`` er nået at skrive (en optaget executor, en langsom disk): findes der en LEVENDE tidslinje for præcis denne
    (ejer, workspace, spor, run), gemmes den nu, synkront, så kvitteringen ikke får 404 (Codex: 75 ms kø tabte kvitteringen, 350 ms gav POST 404).
    En fremmed ejers eller workspaces tidslinje røres aldrig, og kvitteringen flettes stadig kun ÉN gang ind i den ene post."""
    with _LOCK:
        live = [tl for tl in _LIVE.values() if tl.trace_id == trace_id and tl.owner == owner and tl.workspace == workspace
                and (not run_id or tl.run_id == run_id)]
    for tl in live:
        _save(tl)


def _validated_match(claimed: Any, doc: dict[str, Any]) -> tuple[dict[str, int] | None, bool]:
    """Klientens påstand om hvilken ramme den parrede, afprøvet mod det SERVEREN selv har stemplet: forsøget skal findes, og dets block og seq skal være
    de samme. Ellers er parringen ikke bekræftet (``rejected``), og alle målinger efter C1 bliver umålte i stedet for at blive knyttet til en forkert ramme."""
    if not isinstance(claimed, dict) or not all(isinstance(claimed.get(k), int) and not isinstance(claimed.get(k), bool) for k in ("attempt", "block", "seq")):
        return None, False
    att = next((a for a in doc.get("attempts") or [] if a.get("attempt") == claimed["attempt"]), None)
    if att is None or att.get("block") != claimed["block"] or att.get("seq") != claimed["seq"]:
        return None, True
    return {k: int(claimed[k]) for k in ("attempt", "block", "seq")}, False


def _derive(doc: dict[str, Any]) -> dict[str, Any]:
    """(C2 - C1) - (S5 - S0) for det parrede forsøg: den samlede rest for begge transportretninger, proxyer og umålte overgange. Ellers None."""
    out: dict[str, Any] = {"transport_rest_ms": None}
    try:
        marks, matched = doc.get("marks_ms") or {}, doc.get("matched")
        if matched and marks.get("c1") is not None and marks.get("c2") is not None:
            att = next((a for a in doc.get("attempts", []) if a.get("attempt") == matched["attempt"]), None)
            if att and att.get("s5") is not None:
                out["transport_rest_ms"] = round((marks["c2"] - marks["c1"]) - att["s5"], 1)
    except Exception:
        logger.debug("turn_timeline: fejl svaelget", exc_info=True)
    return out
