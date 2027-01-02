"""Core infrastructure for core.runtime.db modulet.

Indeholder:
- DB_PATH konstant
- ClosingConnection (context-manager wrapper)
- connect() — primær DB-forbindelse
- Konstant-ranks (_CONFIDENCE_RANKS, _EVIDENCE_CLASS_RANKS, _SOURCE_KIND_RANKS)
- Helper-funktioner (_rank_for, _stronger_ranked_value, _merge_text_fragments)
- Runtime-state KV (set/get_runtime_state_value)
- _now_iso() helper
- _SIGNAL_TABLES_WITH_STATUS — liste af signal-tabeller med status-felt
- _ensure-once cache infrastructure (_ENSURED_TABLES, _install_ensure_once_cache,
  _install_ensure_once_cache_for, _conn_db_id, invalidate_ensure_once_cache)

Andre db_*.py submoduler må KUN importere fra dette modul (forhindrer
cirkulære imports). Alle public symboler re-eksporteres fra
core.runtime.db facaden for bagudkompat.

Split-spec: docs/superpowers/specs/2026-05-15-db-split-design.md
"""
from __future__ import annotations

import json as _json
import logging as _logging
import sqlite3
import sys as _sys
import time as _time_rs
from datetime import UTC, datetime
from pathlib import Path

from core.runtime.sqlite_writer_watch import ObservedConnection as _ObservedConnection
from core.runtime.config import (
    STATE_DIR,
    WorktreeLiveDbError,
    _env_path,
    ensure_safe_db_path,
    is_agent_worktree,
    live_db_path,
    points_to_live_db,
    resolve_db_path,
)


# === Constants, ClosingConnection, connect, helpers, runtime-state KV (verbatim from db.py L11-103) ===
# Note: init_db() forbliver i db.py fordi den kalder ~117 _ensure_*_table-funcs
# der lever der. Flytning vil ske i senere fase når _ensure_* også flyttes.
DB_PATH = _env_path("JARVIS_DB_PATH") or (Path(STATE_DIR) / "jarvis.db")
_DB_CONNECT_LOGGED: bool = False
# WAL-init + mkdir er PERSISTENTE/idempotente → kun nødvendige ÉN gang pr. proces.
# Sat pr. connect var 78%-CPU-hotspot (py-spy 6. jul): `PRAGMA journal_mode=WAL` alene = 178/3415
# samples. WAL er persistent i DB-headeren, så re-sætning hver query er ren spild. Race på flaget
# er harmløs (værste tilfælde: WAL sættes få ekstra gange — idempotent).
_DB_WAL_INITIALIZED: bool = False
_core_logger = _logging.getLogger("uvicorn.error")
_CONFIDENCE_RANKS = {"low": 1, "medium": 2, "high": 3}

#: Status'er hvor en kandidat er AFGJORT og ikke må genopstå med samme nøgle.
#: Målt 2/10-2026: `upsert_runtime_contract_candidate` slog kun op på
#: `proposed`/`approved`, så en `applied` nøgle var usynlig for opslaget —
#: samme kendsgerning blev indsat igen og dræbt igen som `superseded`.
#: 21.258 af 21.460 stable-context-rækker var præcis den sløjfe.
#: `rejected` tælles med: afvises den SAMME linje (samme nøgle) igen, er den
#: ikke ny viden, og et system der spørger igen om et afvist svar er støj.
TERMINAL_CANDIDATE_STATUSES = frozenset({"applied", "superseded", "rejected"})
_EVIDENCE_CLASS_RANKS = {
    "weak_signal": 1,
    "runtime_support_only": 2,
    "single_session_pattern": 3,
    "explicit_user_statement": 4,
    "repeated_cross_session": 5,
}
_SOURCE_KIND_RANKS = {
    "runtime-derived-support": 1,
    "single-session-pattern": 2,
    "session-evidence": 3,
    "repeated-user-correction": 3,
    "user-explicit": 4,
}


class ClosingConnection(_ObservedConnection):
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


class PooledConnection(_ObservedConnection):
    """Som ClosingConnection men LUKKER IKKE ved __exit__/close() — poolen ejer
    livscyklussen (thread-local genbrug). __exit__ committer/rollbacker som normalt."""
    def set_authorizer(self, callback):
        if getattr(self, '_jarvis_generation_scope', None) is not None:
            raise RuntimeError('session capability owns authorizer')
        super().set_authorizer(callback)
        self._jarvis_existing_authorizer = callback

    def __exit__(self, exc_type, exc_value, traceback):
        # commit på succes / rollback på fejl (super), MEN behold forbindelsen åben.
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            from core.runtime.session_generation_live_fence import reset
            reset(self)

    def close(self):  # no-op — brug _hard_close_pooled() for rigtig lukning
        pass


import os as _os_pool
import threading as _threading_pool
import gc as _gc  # fallback when the exiting thread could not confirm close
_conn_pool = _threading_pool.local()
# Kill-switch: JARVIS_DB_NOPOOL=1 → gammel adfærd (frisk forbindelse pr. connect()).
_POOL_DISABLED = bool(_os_pool.environ.get("JARVIS_DB_NOPOOL"))


def _journal_size_limit() -> int:
    """WAL-filens loft i bytes efter et reset. Kan tunes uden commit.

    SQLite's default er -1 = ingen grænse. I WAL-mode betyder det, at filen
    beholder sin high-water-mark for evigt: hver gang WAL'en resettes (efter en
    fuldført checkpoint), sammenligner SQLite filens størrelse med denne grænse
    og klipper den ned — men kun hvis grænsen er sat. Målt 12/10-2026: filen stod
    på 79,9 MB med 0 levende frames (mxFrame=678); den var allokeret, ikke i brug.
    32 MB ligger over den målte arbejdsstørrelse (~12 MB, nået på ~4 min under
    normal last) og under den patologiske — så et reset klipper kun sjældent, men
    kan aldrig efterlade 80 MB. 0 eller negativ = ingen grænse.
    """
    raw = _os_pool.environ.get("JARVIS_DB_JOURNAL_SIZE_LIMIT")
    if raw is None:
        return 32 * 1024 * 1024
    try:
        return int(raw)
    except ValueError:
        _core_logger.warning(
            "JARVIS_DB_JOURNAL_SIZE_LIMIT=%r er ikke et tal — bruger 32 MB", raw
        )
        return 32 * 1024 * 1024


_JOURNAL_SIZE_LIMIT: int = _journal_size_limit()


# ── Test-værn: fail-closed mod den ægte produktionsdatabase ──────────────────
# Aktivt KUN når tests/conftest.py sætter JARVIS_TEST_GUARD=1. Flaget arves af
# børn og børnebørn, så vægten gælder hele procestræet — også en underproces
# der aldrig har loadet conftest. I drift er flaget usat og vægten er inert.
_TEST_GUARD_ENV = "JARVIS_TEST_GUARD"
_TEST_PROD_DB_ENV = "JARVIS_TEST_PROD_DB"
#: real_db-undtagelsen sættes som modul-attribut i DENNE proces (conftest:
#: monkeypatch.setattr) — ikke i miljøet, så et barneproces ikke arver den.
#: Målt 17/12-2026: env-varianten gav ALLOW=1 til enhver subprocess startet
#: under en real_db-test.
_TEST_ALLOW_ATTR = "_TEST_ALLOW_PROD_DB"
#: Skemakopien (_prod_db_shield_path) er den ENESTE legitime læsning af prod.
_TEST_SCHEMA_READ_ATTR = "_TEST_ALLOW_PROD_SCHEMA_READ"


def _test_guard_active() -> bool:
    """Vægten er aktiv i testprocesser: flaget ELLER pytest's egen markør.

    PYTEST_CURRENT_TEST arves af børn og børnebørn (målt), så et barn hvis
    JARVIS_TEST_GUARD blev filtreret væk, men som arvede pytest-markøren,
    stadig vogtes. Et helt strippet miljø (env -i) kan flaget ikke se — den
    grænse er OS-niveau (bwrap i scripts/run_tests_isolated.sh), ikke dette værn.
    """
    return (
        _os_pool.environ.get(_TEST_GUARD_ENV) == "1"
        or bool(_os_pool.environ.get("PYTEST_CURRENT_TEST"))
    )


def _test_guard_targets() -> set[str]:
    """Produktionsbasens sti + WAL/SHM-søskende, eller tomt sæt når vægten er inaktiv."""
    if not _test_guard_active():
        return set()
    if globals().get(_TEST_ALLOW_ATTR):
        return set()
    raa = _os_pool.environ.get(_TEST_PROD_DB_ENV)
    if not raa:
        return set()
    try:
        prod = Path(raa).resolve()
    except OSError:  # uopløselig sti kan ikke være produktionsbasen
        return set()
    return {str(prod), f"{prod}-wal", f"{prod}-shm"}


def _test_guard_check(database) -> None:
    """Rejs AssertionError hvis `database` er produktionsbasen og vægten er aktiv."""
    targets = _test_guard_targets()
    if not targets:
        return
    tekst = str(database)
    sti_tekst = tekst[len("file:"):].split("?", 1)[0] if tekst.startswith("file:") else tekst
    try:
        loest = str(Path(sti_tekst).expanduser().resolve())
    except OSError:  # uopløselig sti kan ikke være produktionsbasen
        return
    if loest not in targets:
        return
    if "mode=ro" in tekst:
        if globals().get(_TEST_SCHEMA_READ_ATTR):
            return
        raise AssertionError(
            "test-vagt: kun skemakopien må læse den ÆGTE produktionsdatabase "
            f"({tekst}) read-only — en almindelig test skal bruge sin egen tmp-DB."
        )
    raise AssertionError(
        "test-vagt: en testproces forsøgte at åbne den ÆGTE produktionsdatabase "
        f"({loest}). Sæt JARVIS_HOME til en isoleret mappe, eller markér testen "
        "@pytest.mark.real_db hvis den bevidst må røre den ægte base."
    )


def _has_sqlite_guard(attr: str) -> bool:
    fn = sqlite3.connect
    seen: set[int] = set()
    while fn is not None and id(fn) not in seen:
        if getattr(fn, attr, False):
            return True
        seen.add(id(fn))
        fn = getattr(fn, "__wrapped__", None)
    return False


def _install_sqlite_worktree_guard() -> None:
    """Gør sqlite3.connect fail-closed mod den delte live-DB i en agent-worktree."""
    if not is_agent_worktree():
        return
    if _has_sqlite_guard("_jarvis_worktree_guard"):
        return
    _orig = sqlite3.connect

    def _guarded(database, *args, **kwargs):
        tekst = str(database)
        if not ("mode=ro" in tekst and globals().get(_TEST_SCHEMA_READ_ATTR)):
            ensure_safe_db_path(database)
        return _orig(database, *args, **kwargs)

    _guarded._jarvis_worktree_guard = True  # type: ignore[attr-defined]
    _guarded.__wrapped__ = _orig  # type: ignore[attr-defined]
    sqlite3.connect = _guarded


def _install_sqlite_test_guard() -> None:
    """Gør sqlite3.connect selv fail-closed i testprocesser (arves af børn)."""
    if not _test_guard_active():
        return
    if _has_sqlite_guard("_jarvis_test_guard"):
        return
    _orig = sqlite3.connect

    def _guarded(database, *args, **kwargs):
        _test_guard_check(database)
        return _orig(database, *args, **kwargs)

    _guarded._jarvis_test_guard = True  # type: ignore[attr-defined]
    _guarded.__wrapped__ = _orig  # type: ignore[attr-defined]
    sqlite3.connect = _guarded


_install_sqlite_worktree_guard()
_install_sqlite_test_guard()


def _make_connection(_factory) -> sqlite3.Connection:
    """Åbn ÉN ny sqlite-forbindelse + sæt PRAGMAs (busy_timeout, WAL-once, synchronous)."""
    global _DB_WAL_INITIALIZED, _DB_CONNECT_LOGGED
    _test_guard_check(DB_PATH)
    ensure_safe_db_path(DB_PATH)
    if not _DB_WAL_INITIALIZED:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, factory=_factory)
    if isinstance(conn, _ObservedConnection):
        conn._watch_db = str(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        # 20 s (målt 21/12-2026): skrivetransaktioner i runtime kan holde låsen
        # længere end 5 s i bursts (fx ved opstart og under cadence-producenter).
        # 5 s gav «database is locked» i record_activation/reconcile_expired_runs.
        conn.execute("PRAGMA busy_timeout = 20000")
        if not _DB_WAL_INITIALIZED:
            conn.execute("PRAGMA journal_mode = WAL")  # læsere + 1 writer samtidigt (§4. jul)
            _DB_WAL_INITIALIZED = True
        conn.execute("PRAGMA synchronous = NORMAL")
        # WAL-filen klippes ned ved hvert reset (§12. okt). Uden en grænse
        # beholder den sin high-water-mark for evigt — målt 79,9 MB med 0
        # levende frames. Billig per-forbindelse, som synchronous: ingen
        # fillås, ingen header-skrivning (modsat journal_mode=WAL ovenfor).
        conn.execute(f"PRAGMA journal_size_limit = {_JOURNAL_SIZE_LIMIT}")
    except Exception:  # PRAGMA-fejl må ikke vælte en ellers gyldig forbindelse
        pass
    if not _DB_CONNECT_LOGGED:
        try:
            rows = conn.execute("PRAGMA database_list").fetchall()
            _core_logger.info("DB_CONNECT_FIRST: path=%s | db_list=%s", DB_PATH, rows)
        except Exception:  # loglinjen er diagnostik, ikke kritisk
            pass
        _DB_CONNECT_LOGGED = True
    return conn


# === Pool-attribution (15/10-2026) ==========================================
# Sporet fra side-fbe495ba3c: de ~92 åbne forbindelser til jarvis.db kunne ikke
# henføres til en tråd. /proc/PID/task/TID/fd er ÉN delt fd-tabel (målt 15/10:
# alle TIDs viste samme 105 fds), og `lsof -K` kan ikke læse tråd-niveau på
# denne host. Tællingen sker derfor ved FØDSEL og DØD — aldrig ved genbrug, så
# den varme genbrugsvej i connect() er urørt (ingen ekstra fillås, intet PRAGMA).
#
# Det afgørende spørgsmål den besvarer: findes der pool-forbindelser hvis EJER-
# TRÅD er død? Det er den eneste klasse der kan vokse monotont over dage og
# ende i fd-udmattelse. `pool_connection_stats()` melder dem som `orphaned`.
#
# KENDT BEGRÆNSNING: thread-ident kan genbruges af en ny tråd efter en død, og
# så overskrives posten — en forældreløs forbindelse kan altså skjules af en ny
# tråd med samme ident. Tællingen er derfor et nedre grænse-estimat, ikke et
# eksakt tal. Det er nok til at skelne "vokser" fra "flad".
_pool_births: dict[int, dict] = {}
_pool_events_lock = _threading_pool.Lock()
_POOL_BIRTH_SEQ: int = 0
_POOL_DEATH_SEQ: int = 0


class _CloseOnThreadExit:
    """Keep cleanup in thread-local storage, outside SQLite's cycles.

    The registry holds only metadata and reports an implicit exit until the
    next sweep. The connection stays with its owning thread.
    """
    __slots__ = ("conn", "record")

    def __init__(self, conn, record):
        self.conn = conn
        self.record = record

    def __del__(self):
        if self.conn is None:
            return
        try:
            # Native close enforces check_same_thread and rolls back unfinished
            # work. PooledConnection.close itself deliberately does nothing.
            sqlite3.Connection.close(self.conn)
            self.record["closed_on_exit"] = True
        except Exception:
            # Unconfirmed cleanup keeps the old full sweep. No logging or
            # locks here: teardown can also run at interpreter exit.
            return


def _note_pool_birth() -> None:
    """Registrér at DENNE tråd netop fik en NY pool-forbindelse. Self-safe."""
    global _POOL_BIRTH_SEQ
    try:
        th = _threading_pool.current_thread()
        with _pool_events_lock:
            _POOL_BIRTH_SEQ += 1
            seq = _POOL_BIRTH_SEQ
            record = {
                "seq": seq,
                "thread_name": th.name,
                "daemon": bool(th.daemon),
                "live_threads_at_birth": _threading_pool.active_count(),
                "closed_on_exit": False,
                # INGEN conn-reference her — og det er med vilje.
                # Målt 17/10-2026: en pinnet reference holdt filen åben efter
                # trådens død (2 fd), mens den samme proces gik til 0 fd så
                # snart referencen blev sluppet. Thread-local storage frigives
                # når tråden dør, så refcounting lukker forbindelsen af sig
                # selv — hvis altså ikke dette dict holder den fast.
            }
            _pool_births[th.ident] = record
            pooled = len(_pool_births)
        _conn_pool.exit_guard = _CloseOnThreadExit(_conn_pool.conn, record)
        _core_logger.info(
            "DB_POOL_BIRTH #%d: thread=%s ident=%s daemon=%s live_threads=%d pooled=%d",
            seq, th.name, th.ident, bool(th.daemon),
            _threading_pool.active_count(), pooled,
        )
    except Exception:  # self-safe: en tæller må aldrig kunne vælte et DB-kald
        pass


def _note_pool_death() -> None:
    """Registrér at DENNE tråds pool-forbindelse blev lukket rigtigt. Self-safe."""
    global _POOL_DEATH_SEQ
    try:
        guard = getattr(_conn_pool, "exit_guard", None)
        if guard is not None:
            guard.conn = None
            _conn_pool.exit_guard = None
        th = _threading_pool.current_thread()
        with _pool_events_lock:
            _POOL_DEATH_SEQ += 1
            _pool_births.pop(th.ident, None)
            pooled = len(_pool_births)
        _core_logger.info(
            "DB_POOL_DEATH: thread=%s ident=%s pooled=%d", th.name, th.ident, pooled
        )
    except Exception:  # self-safe: en tæller må aldrig kunne vælte et DB-kald
        pass


def _sweep_orphaned_pool_connections() -> dict:
    """Ryd bogholderiet for døde trådes poster. Self-safe.

    HVORFOR DEN IKKE LUKKER FORBINDELSEN — målt 17/10-2026:
    ``sqlite3.Connection.close()`` på en anden tråds forbindelse kaster
    ``ProgrammingError: SQLite objects created in a thread can only be used in
    that same thread``. Pool-forbindelserne oprettes uden
    ``check_same_thread=False``, så en sweeper kan per konstruktion ikke lukke
    dem — den fejlede tavst bag ``except: pass``, og fd-tallet steg mens
    ``deaths_total`` steg.

    Trådens egen vagt lukker forbindelsen ved exit. Vi rydder posterne her
    og beholder fuld opsamling ved manglende bekræftelse fra blot én vagt.

    Thread-ident-genbrug er værn: en post hvis ident findes blandt de LEVENDE
    tråde røres ikke, så en ny tråd der har fået en gammel ident ikke mister
    sin post.
    """
    global _POOL_DEATH_SEQ
    try:
        live = {t.ident for t in _threading_pool.enumerate()}
        with _pool_events_lock:
            dead = [i for i in _pool_births if i not in live]
            if not dead:
                return {"closed": 0, "remaining": len(_pool_births)}
            confirmed = sum(bool(_pool_births[i].get("closed_on_exit")) for i in dead)
            for ident in dead:
                _pool_births.pop(ident, None)
                _POOL_DEATH_SEQ += 1
            remaining = len(_pool_births)
        # A full collection can pause every request for hundreds of ms.
        # Unconfirmed connections may still be in older cyclic generations.
        gc_ms = 0.0
        if confirmed != len(dead):
            started = _time_rs.monotonic()
            _gc.collect()
            gc_ms = (_time_rs.monotonic() - started) * 1000
        _core_logger.info(
            "DB_POOL_SWEEP: slap %d forældreløse poster, %d tilbage closed_on_exit=%d gc_ms=%.2f",
            len(dead), remaining, confirmed, gc_ms,
        )
        return {"closed": len(dead), "remaining": remaining}
    except Exception:  # self-safe: en sweeper må aldrig kunne vælte et DB-kald
        return {"closed": 0, "remaining": -1}


def pool_connection_stats() -> dict:
    """Øjebliksbillede: hvilke LEVENDE tråde ejer en pool-forbindelse.

    Det afgørende tal er `pooled_live` — forbindelser hvis ejer-tråd findes nu.
    `pooled` er bogholderiets størrelse (unikke identer set siden start, minus
    eksplicit lukkede) og kan kun stige i en proces med daemon-tråde; det blev
    læst som en lækage 3/11-2026. `orphaned_count`/`orphaned` er den klasse der
    faktisk kan vokse monotont: poster hvis tråd er død.
    """
    with _pool_events_lock:
        births = dict(_pool_births)
        seq_b, seq_d = _POOL_BIRTH_SEQ, _POOL_DEATH_SEQ
    levende = {t.ident: t.name for t in _threading_pool.enumerate()}
    foraeldreloese = {
        ident: rec for ident, rec in births.items() if ident not in levende
    }
    # `pooled` er bogholderiets størrelse — unikke tråd-identer set siden start,
    # minus dem der blev lukket eksplicit. Da daemon-tråde sjældent dør, kan det
    # tal kun stige, og det blev læst som en lækage 3/11-2026. Det ægte tal er
    # `pooled_live`: forbindelser hvis ejer-tråd findes NU.
    return {
        "pooled_live": len(births) - len(foraeldreloese),
        "pooled": len(births),
        "orphaned_count": len(foraeldreloese),
        "births_total": seq_b,
        "deaths_total": seq_d,
        "threads_alive": len(levende),
        "orphaned": foraeldreloese,
    }


def discard_busy_connection() -> None:
    """Do not carry an unfinished transaction between separate source reads."""
    conn = getattr(_conn_pool, "conn", None)
    if conn is not None:
        try:
            busy = conn.in_transaction
            if not busy:
                # in_transaction only covers explicit transactions. An unfinished
                # SELECT can also hold the old WAL snapshot. Only the inspection
                # itself may be busy. Retire on SQLite builds without sqlite_stmt.
                cur = conn.cursor()
                try:
                    cur.row_factory = None
                    busy = cur.execute(
                        "SELECT count(*) FROM main.sqlite_stmt WHERE busy"
                    ).fetchone() != (1,)
                finally:
                    cur.close()
        except sqlite3.Error:
            busy = True  # A broken connection must also be retired.
        if busy:
            close_pooled_connection()


def close_pooled_connection() -> None:
    """Luk DENNE tråds pooled forbindelse rigtigt (shutdown/tests). Self-safe."""
    conn = getattr(_conn_pool, "conn", None)
    if conn is not None:
        try:
            sqlite3.Connection.close(conn)
        except Exception:  # lukning skal aldrig kaste
            pass
        _conn_pool.conn = None
        _note_pool_death()


def closing_thread_target(target):
    """Release a dedicated thread's reader before exit, even on failure.

    Wrap only at Thread creation. A direct call, borrowed executor or custom
    scheduler may own an existing connection that must stay open.
    """
    from functools import wraps

    @wraps(target)
    def run(*args, **kwargs):
        try:
            return target(*args, **kwargs)
        finally:
            close_pooled_connection()

    return run


def connect() -> sqlite3.Connection:
    """DEL 1 — connection pooling (2026-07-12): genbrug ÉN thread-local forbindelse i
    stedet for at åbne en frisk (open + PRAGMA×2 + close) ved HVERT opslag. Profilering
    viste 1.091 sqlite-connects pr. prompt-assembly → direkte overhead + WAL-lås-kontention
    (samme familie som survival-branden). Nu: ~1 pr. tråd. busy_timeout/synchronous/WAL er
    persistente for forbindelsens levetid → sikkert at sætte én gang. `with connect() as c:`
    committer stadig (PooledConnection.__exit__), men lukker ikke. Kill-switch:
    JARVIS_DB_NOPOOL=1 → frisk forbindelse pr. kald (gammel adfærd)."""
    if _POOL_DISABLED:
        return _make_connection(ClosingConnection)
    conn = getattr(_conn_pool, "conn", None)
    if conn is not None and getattr(_conn_pool, "conn_path", None) != DB_PATH:
        # Korrekthed (2026-07-24): pool'en ignorerede DB_PATH-skift. Tests repointer
        # DB_PATH pr. test — en efterladt forbindelse til en TIDLIGERE DB blev genbrugt
        # → lækket state / "no such table" på tværs af tests. Produktion skifter aldrig
        # DB_PATH i drift, så dette er en billig same-Path-sammenligning der ALTID
        # matcher der (pool uændret); kun tests trigger reconnect'et.
        try:
            sqlite3.Connection.close(conn)
        except Exception:
            pass
        _conn_pool.conn = None
        _note_pool_death()
        conn = None
    if conn is not None:
        try:
            from core.runtime.session_generation_live_fence import reset
            reset(conn)
            if conn.in_transaction:
                conn.rollback()          # defensivt: ryd evt. efterladt transaktion
            conn.execute("SELECT 1")     # liveness — billigt ift. fuld connect
            return conn
        except Exception:
            try:
                sqlite3.Connection.close(conn)
            except Exception:
                pass
            _conn_pool.conn = None
    conn = _make_connection(PooledConnection)
    _conn_pool.conn = conn
    _conn_pool.conn_path = DB_PATH
    _note_pool_birth()  # NY pool-forbindelse for denne tråd (ikke genbrug)
    _sweep_orphaned_pool_connections()  # luk døde trådes forbindelser (17/10-2026)
    return conn


def _rank_for(ranks: dict[str, int], value: str) -> int:
    return int(ranks.get(str(value or "").strip().lower(), 0))


def _stronger_ranked_value(current: str, proposed: str, ranks: dict[str, int]) -> str:
    if _rank_for(ranks, proposed) >= _rank_for(ranks, current):
        return str(proposed or "")
    return str(current or "")


def _merge_text_fragments(current: str, proposed: str, *, limit: int = 3) -> str:
    parts: list[str] = []
    seen: set[str] = set()
    for raw in (current, proposed):
        for piece in str(raw or "").split(" | "):
            normalized = " ".join(piece.split()).strip()
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            parts.append(normalized)
            if len(parts) >= limit:
                return " | ".join(parts)
    return " | ".join(parts)


def _accumulated_counts(
    existing: sqlite3.Row | dict[str, object],
    *,
    support_count: int,
    session_count: int,
    session_id: str = "",
) -> tuple[int, int]:
    """Akkumulér support- og session-tal ved merge — addition, ikke ``max()``.

    Målt 4/11-2026: alle 15 merge-implementeringer brugte
    ``max(existing, incoming)``, mens kaldestederne sender INKREMENTET (næsten
    altid 1). Tallet kunne derfor aldrig vokse: 967 af 967 reflective critics
    stod på 1 — også de to der var merget 194 og 84 gange. Samme tørke i 22
    tabeller. Otte moduler har porte der derfor var beviseligt døde:
    ``support_count >= 2`` i ``self_model_signal_tracking`` (selvmodellen),
    ``world_model_signal_tracking`` (verdensbilledet), ``>= 3`` i
    ``witness_signal_tracking`` — og derigennem oppositionens
    ``challenge-calibration``, som kræver ``active_self_model``.

    ``session_count`` tæller DISTINKTE sessioner: samme session må ikke tælles
    op igen, ellers bliver antal kald til antal sessioner og «uafhængig
    støtte» til en tæller for hvor længe man blev ved.

    En tabel uden ``session_id``-kolonne tæller ikke sessioner op — den sporer
    dem ikke, og et opkald er så ikke et vidnesbyrd om en ny session.

    Målt 4/11-2026 EFTER genstart: akkumuleringen virker — et selvmodel-signal
    gik fra 1 til 3 (merge_count 47), to fokus-rækker fra 1 til 2. Men
    ``session_count`` stod på 1 i 967/967 critics og 16.976/16.976
    world-model-rækker: sessioner mødes aldrig igen, så en port på
    ``session_count >= 2`` ville gøre alle porte permanent døde — samme fejlform
    som ``max()`` var. ``support_count`` tæller derfor OBSERVATIONER, ikke
    uafhængige kilder. Skal uafhængighed måles, kræver det en dimension der
    faktisk bevæger sig; det er en datamodel-beslutning, ikke en tærskel.
    """
    base_support = int(existing["support_count"] or 0)
    base_session = int(existing["session_count"] or 0)
    merged_support = base_support + max(int(support_count or 0), 1)
    try:
        forrige_session = str(existing["session_id"] or "")
    except (IndexError, KeyError):
        forrige_session = ""
    indkommende = str(session_id or "").strip()
    ny_session = bool(indkommende) and indkommende != forrige_session
    return merged_support, base_session + (1 if ny_session else 0)


def _upsert_signal(
    *,
    conn: sqlite3.Connection,
    table: str,
    id_col: str,
    type_col: str,
    id_val: str,
    type_val: str,
    canonical_key: str,
    lookup_statuses: tuple[str, ...],
    overwrite_cols: list[tuple[str, object]],
    rank_cols: list[tuple[str, object, dict[str, int]]],
    merge_text_cols: list[tuple[str, object, int]],
    accumulate_cols: list[tuple[str, int]],
    created_at: str,
    updated_at: str,
) -> tuple[str, dict[str, object]]:
    """Generic merge-forward upsert for the runtime_*_signal families.

    Behaviour-identical extraction of the near-identical ``upsert_runtime_*``
    bodies. Only the COLUMN SET / table / key columns differ per family; the
    merge semantics are fixed:

    - ``overwrite_cols``  → set verbatim from the incoming payload (status,
      title, summary, rationale, run_id, session_id, ...). Compared verbatim
      in the same-payload short-circuit.
    - ``rank_cols``       → ``_stronger_ranked_value`` against the existing row
      (source_kind, confidence, evidence_class, ...).
    - ``merge_text_cols`` → ``_merge_text_fragments`` against the existing row
      (evidence_summary, support_summary, status_reason, ...).
    - ``accumulate_cols`` → ``support_count`` og ``session_count`` går gennem
      ``_accumulated_counts`` (addition; session_count kun for NYE sessioner).
      Øvrige akkumulator-kolonner beholder ``max(existing, max(incoming, 1))``.
      On INSERT stored as ``max(incoming, 1)``.
    - ``merge_count``     → 0 on insert, ``COALESCE(merge_count,0)+1`` on update.
    - ``created_at``      → immutable on existing (only written on insert).
    - ``updated_at``      → written on both insert and update.

    Caller keeps its own ``with connect() as conn:`` block and calls its
    ``_ensure_*_table(conn)`` before invoking this, exactly as the hand-written
    bodies did. Returns ``(resolved_id, meta)`` where meta is the
    ``was_created``/``was_updated``/``merge_state`` dict; the caller performs
    the final ``get_*(resolved_id)`` read AFTER its own ``with`` block closes,
    exactly as the hand-written bodies did.
    """
    # SELECT columns for the existing-row lookup: id + the merge-relevant
    # payload columns + support/session accumulators + merge_count + timestamps.
    select_cols = (
        [id_col]
        + [c for c, _ in overwrite_cols]
        + [c for c, _, _ in rank_cols]
        + [c for c, _, _ in merge_text_cols]
        + [c for c, _ in accumulate_cols]
        + ["merge_count", "created_at", "updated_at"]
    )
    existing = None
    if canonical_key:
        placeholders = ", ".join("'" + s.replace("'", "''") + "'" for s in lookup_statuses)
        existing = conn.execute(
            f"""
            SELECT {", ".join(select_cols)}
            FROM {table}
            WHERE canonical_key = ?
              AND status IN ({placeholders})
            ORDER BY id DESC
            LIMIT 1
            """,
            (canonical_key,),
        ).fetchone()

    if existing is None:
        insert_cols = (
            [id_col, type_col, "canonical_key"]
            + [c for c, _ in overwrite_cols]
            + [c for c, _, _ in rank_cols]
            + [c for c, _, _ in merge_text_cols]
            + [c for c, _ in accumulate_cols]
            + ["merge_count", "created_at", "updated_at"]
        )
        insert_vals: list[object] = (
            [id_val, type_val, canonical_key]
            + [v for _, v in overwrite_cols]
            + [v for _, v, _ in rank_cols]
            + [v for _, v, _ in merge_text_cols]
            + [max(int(v or 0), 1) for _, v in accumulate_cols]
            + [0, created_at, updated_at]
        )
        conn.execute(
            f"""
            INSERT INTO {table} ({", ".join(insert_cols)})
            VALUES ({", ".join("?" for _ in insert_cols)})
            """,
            tuple(insert_vals),
        )
        conn.commit()
        resolved_id = id_val
        meta = {"was_created": True, "was_updated": True, "merge_state": "created"}
    else:
        resolved_id = str(existing[id_col])
        merged_rank = {
            col: _stronger_ranked_value(str(existing[col] or ""), val, ranks)
            for col, val, ranks in rank_cols
        }
        merged_text = {
            col: _merge_text_fragments(str(existing[col] or ""), val, limit=limit)
            for col, val, limit in merge_text_cols
        }
        _accum_vals = dict(accumulate_cols)
        _merged_support, _merged_session = _accumulated_counts(
            existing,
            support_count=int(_accum_vals.get("support_count") or 0),
            session_count=int(_accum_vals.get("session_count") or 0),
            session_id=str(dict(overwrite_cols).get("session_id") or ""),
        )
        merged_accum = {
            col: (
                _merged_support
                if col == "support_count"
                else _merged_session
                if col == "session_count"
                else max(int(existing[col] or 0), max(int(val or 0), 1))
            )
            for col, val in accumulate_cols
        }

        # Tællingerne indgår IKKE i samme-payload-tjekket: de vokser ved hver
        # ny observation, så de ville gøre grenen «unchanged» strukturelt
        # uopnåelig — og dermed skjule at et identisk kald ikke er ny støtte.
        same_payload = (
            all(val == str(existing[col] or "") for col, val in overwrite_cols)
            and all(merged_rank[col] == str(existing[col] or "") for col, _, _ in rank_cols)
            and all(merged_text[col] == str(existing[col] or "") for col, _, _ in merge_text_cols)
        )
        if same_payload:
            meta = {
                "was_created": False,
                "was_updated": False,
                "merge_state": "unchanged",
            }
        else:
            set_cols = (
                [c for c, _ in overwrite_cols]
                + [c for c, _, _ in rank_cols]
                + [c for c, _, _ in merge_text_cols]
                + [c for c, _ in accumulate_cols]
            )
            set_vals: list[object] = (
                [v for _, v in overwrite_cols]
                + [merged_rank[c] for c, _, _ in rank_cols]
                + [merged_text[c] for c, _, _ in merge_text_cols]
                + [merged_accum[c] for c, _ in accumulate_cols]
            )
            set_clause = ", ".join(f"{c} = ?" for c in set_cols)
            conn.execute(
                f"""
                UPDATE {table}
                SET
                    {set_clause},
                    merge_count = COALESCE(merge_count, 0) + 1,
                    updated_at = ?
                WHERE {id_col} = ?
                """,
                (*set_vals, updated_at, resolved_id),
            )
            conn.commit()
            meta = {
                "was_created": False,
                "was_updated": True,
                "merge_state": "merged",
            }

    return resolved_id, meta


# ── runtime_state read-cache (2026-07-12, connection-churn-fix, del 2) ──
# Profilering: ÉN prompt-assembly åbnede 1.091 sqlite-forbindelser — de fleste fra
# gentagne get_runtime_state_value/_kv_get-opslag af SAMME flag/vægt (composer læste
# vægte 85×). Kort TTL-cache kollapser dem: samme nøgle læses fra DB max hver _RS_TTL sek.
# Write-through på set → egen-proces ser ændringer straks; kryds-proces ≤ TTL lag (fint for
# flags/config/state). Del 1 (thread-local connection pooling) er den systemiske fortsættelse.
import time as _time_rs
import threading as _threading_rs
_RS_CACHE: dict[str, tuple[object, float]] = {}
_RS_TTL = 2.0
_RS_LOCK = _threading_rs.Lock()
_RS_MISS = object()


def _rs_cache_put(key: str, value: object) -> None:
    with _RS_LOCK:
        _RS_CACHE[key] = (value, _time_rs.monotonic() + _RS_TTL)


def clear_runtime_state_cache() -> None:
    """Ryd hele read-cachen (til tests / tvungen frisk læsning). Self-safe."""
    with _RS_LOCK:
        _RS_CACHE.clear()


def set_runtime_state_value(key: str, value: object, *, updated_at: str = "") -> None:
    normalized_key = str(key or "").strip()
    if not normalized_key:
        raise ValueError("key must not be empty")
    timestamp = updated_at or datetime.now(UTC).isoformat()
    payload = _json.dumps(value, ensure_ascii=False)
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO runtime_state_kv (key, value_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value_json = excluded.value_json,
                updated_at = excluded.updated_at
            """,
            (normalized_key, payload, timestamp),
        )
    _rs_cache_put(normalized_key, value)  # write-through: egen-proces ser det straks


def get_runtime_state_value(key: str, default: object = None) -> object:
    normalized_key = str(key or "").strip()
    if not normalized_key:
        return default
    # Read-cache (se set_runtime_state_value): frisk hit → ingen sqlite-forbindelse.
    _now = _time_rs.monotonic()
    with _RS_LOCK:
        _hit = _RS_CACHE.get(normalized_key)
        if _hit is not None and _hit[1] > _now:
            return default if _hit[0] is _RS_MISS else _hit[0]
    with connect() as conn:
        row = conn.execute(
            "SELECT value_json FROM runtime_state_kv WHERE key = ?",
            (normalized_key,),
        ).fetchone()
    if row is None:
        _rs_cache_put(normalized_key, _RS_MISS)
        return default
    try:
        _val = _json.loads(str(row["value_json"]))
    except Exception:
        _rs_cache_put(normalized_key, _RS_MISS)
        return default
    _rs_cache_put(normalized_key, _val)
    return _val


class RuntimeStateUnreadable(RuntimeError):
    """Nøglen findes i ``runtime_state_kv``, men dens værdi kan ikke læses sikkert."""


def get_runtime_state_value_strict(key: str, default: object = None) -> object:
    """Som :func:`get_runtime_state_value`, men en korrupt værdi KASTER.

    ``get_runtime_state_value`` returnerer ``default`` i to forskellige tilstande:
    nøglen findes ikke, OG nøglen findes men dens JSON er ødelagt. For en blokliste
    er de ikke ens — «ingen nøgle» betyder «intet er tilbagekaldt», mens «ødelagt
    værdi» betyder «vi ved det ikke», og det må ikke læses som en tom liste.

    Cache-hit på ``_RS_MISS`` springes over med vilje: den kan stamme fra den
    ikke-strenge læsning, som netop gemte «kunne ikke parses» som et miss.
    """
    normalized_key = str(key or "").strip()
    if not normalized_key:
        return default
    _now = _time_rs.monotonic()
    with _RS_LOCK:
        _hit = _RS_CACHE.get(normalized_key)
        if _hit is not None and _hit[1] > _now and _hit[0] is not _RS_MISS:
            return _hit[0]
    with connect() as conn:
        row = conn.execute(
            "SELECT value_json FROM runtime_state_kv WHERE key = ?",
            (normalized_key,),
        ).fetchone()
    if row is None:
        _rs_cache_put(normalized_key, _RS_MISS)
        return default
    try:
        _val = _json.loads(str(row["value_json"]))
    except Exception as exc:
        raise RuntimeStateUnreadable(
            f"runtime state key {normalized_key!r} exists but is unreadable"
        ) from exc
    _rs_cache_put(normalized_key, _val)
    return _val


# Strings that a human/CLI/migration might store for a boolean flag but that
# bool() would misread. bool("off") is True (non-empty str) — that trap left
# agent_tools_enabled reading ON while stored as the string "off" (2026-07-14).
_FALSEY_FLAG_STRINGS = frozenset({"", "0", "off", "false", "no", "none", "null", "disabled"})


def get_runtime_state_bool(key: str, default: bool = False) -> bool:
    """Read a runtime-state flag and coerce it to bool ROBUSTLY.

    Unlike ``bool(get_runtime_state_value(...))``, this treats string
    representations correctly: "off"/"false"/"no"/"0"/"" → False,
    "on"/"true"/"1"/"yes" → True (case-insensitive). Real bools and numbers
    pass through Python truthiness. Absent key or read error → ``default``.

    Use this for EVERY boolean flag read — never ``bool(value)`` directly, or a
    flag stored as the string "off" reads as True."""
    _sentinel = object()
    val = get_runtime_state_value(key, _sentinel)
    if val is _sentinel:
        return default
    if isinstance(val, str):
        return val.strip().lower() not in _FALSEY_FLAG_STRINGS
    return bool(val)


# === Genforsøg ved kortvarig skrivelås (20/9-2026) ===
#
# busy_timeout er 5 s, og det rækker i ro: målt 20/9 var ventetiden på
# skrivelåsen 0,000 s i median og max over 12 forsøg. Men når to autonome
# ture kører samtidig (05:40:38 samme morgen fyrede to daglige opgaver i
# SAMME sekund), holdt låsen over 5 s, og tre skrivninger døde med
# «database is locked»: cheap-lane's rute-spor, inner_voice_shadow og en
# inner_note-berigelse. Otte tabte skrivninger på tre døgn.
#
# De tre er alle spor- og berigelses-skrivninger: ingen af dem må vælte en
# tur, men de skal heller ikke bare forsvinde. Eventbussens skriver løste
# det samme problem med ét genforsøg (bus.py); dette er den delte udgave,
# med voksende pause så et langt checkpoint også nås.
def skriv_med_genforsoeg(skriv, *, forsoeg: int = 4, pause: float = 0.15):
    """Kør `skriv()`; ved «database is locked/busy» prøv igen med voksende pause.

    Kun låse-fejl genforsøges — enhver anden fejl kastes videre med det samme,
    så en ægte fejl ikke gemmer sig bag fire stille forsøg.
    """
    for forsoeg_nr in range(forsoeg):
        try:
            return skriv()
        except sqlite3.OperationalError as exc:
            besked = str(exc).lower()
            if "locked" not in besked and "busy" not in besked:
                raise
            if forsoeg_nr == forsoeg - 1:
                raise
            _time_rs.sleep(pause * (2 ** forsoeg_nr))


# === _now_iso helper (verbatim from db.py L29797-29799) ===
def _now_iso() -> str:
    from datetime import UTC, datetime
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def fence_effect_guard(
    conn: sqlite3.Connection, run_id: str, stage: str, fencing_token: int,
) -> bool:
    """Tag skrivelåsen og verificér fencing-tokenet — FØR effekten skrives.

    Fencen ved *stemplingen* (:func:`claim_post_run_stage` /
    :func:`mark_post_run_stage_fenced`) beviser kun hvem der må stemple stagen
    færdig. Den siger intet om hvem der må **skrive effekten**: en ejer hvis
    lease er udløbet og overtaget kan stadig kalde sin producent, og rækken
    bliver skrevet. Rettet 7/12-2026 efter GPT-review.

    Her tages ``BEGIN IMMEDIATE`` først, så RESERVED-låsen holdes mens tokenet
    læses. Det er forskellen mellem en fence og en check-then-act: ingen anden
    proces kan overtage stagen mellem kontrollen og skrivningen, fordi
    overtagelsen selv kræver en skrivning.

    Kaldes på den SAMME forbindelse som skrivningen bruger, inde i den
    transaktion der committer effekten. Returnerer ``False`` — og kalderen må
    ikke skrive — hvis tokenet er forældet, stagen er færdig, eller tabellen
    ikke kan læses. Ukendt udfald vælger «skriv ikke»: en effekt uden gyldigt
    token er netop det dobbeltarbejde fencen findes for at forhindre.
    """
    rid = str(run_id or "").strip()
    st = str(stage or "").strip()
    try:
        tok = int(fencing_token or 0)
    except (TypeError, ValueError):
        tok = 0
    if not rid or not st or tok <= 0:
        return False
    try:
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT 1 FROM visible_post_run_stages "
            " WHERE run_id = ? AND stage = ? AND fencing_token = ?"
            "   AND COALESCE(done_at, '') = ''",
            (rid, st, tok),
        ).fetchone()
        return row is not None
    except sqlite3.Error:
        _logging.getLogger(__name__).warning(
            "fence_effect_guard: kunne ikke verificere %s paa %s — skriver ikke",
            st, rid[:24], exc_info=True)
        return False


# === _SIGNAL_TABLES_WITH_STATUS (verbatim from db.py L33554-33590) ===
_SIGNAL_TABLES_WITH_STATUS: list[str] = [
    "runtime_attachment_topology_signals",
    "runtime_autonomy_pressure_signals",
    "runtime_awareness_signals",
    "runtime_chronicle_consolidation_signals",
    "runtime_consolidation_target_signals",
    "runtime_diary_synthesis_signals",
    "runtime_dream_hypothesis_signals",
    "runtime_executive_contradiction_signals",
    "runtime_goal_signals",
    "runtime_inner_visible_support_signals",
    "runtime_internal_opposition_signals",
    "runtime_loyalty_gradient_signals",
    "runtime_meaning_significance_signals",
    "runtime_metabolism_state_signals",
    "runtime_open_loop_signals",
    "runtime_private_initiative_tension_signals",
    "runtime_private_inner_interplay_signals",
    "runtime_private_inner_note_signals",
    "runtime_private_temporal_promotion_signals",
    "runtime_proactive_loop_lifecycle_signals",
    "runtime_reflection_signals",
    "runtime_regulation_homeostasis_signals",
    "runtime_relation_continuity_signals",
    "runtime_relation_state_signals",
    "runtime_release_marker_signals",
    "runtime_remembered_fact_signals",
    "runtime_self_model_signals",
    "runtime_self_narrative_continuity_signals",
    "runtime_self_review_cadence_signals",
    "runtime_self_review_signals",
    "runtime_temperament_tendency_signals",
    "runtime_temporal_recurrence_signals",
    "runtime_user_understanding_signals",
    "runtime_witness_signals",
    "runtime_world_model_signals",
]


# === Ensure-once cache infrastructure (modified from db.py L33998-34070) ===
_ENSURED_TABLES: set[tuple[str, str]] = set()


def _conn_db_id(conn: sqlite3.Connection) -> str:
    """Stable identifier for a sqlite connection's underlying database.

    For file-backed DBs this is the file path — same across all
    connect() calls in production. For :memory: DBs each connection
    has its own private database, so we use id(conn) as the discriminator
    to force per-connection re-ensure (which is what tests need).
    """
    try:
        rows = conn.execute("PRAGMA database_list").fetchall()
        for row in rows:
            # PRAGMA database_list yields (seq, name, file). Look for 'main'.
            name = row[1] if len(row) > 1 else ""
            path = row[2] if len(row) > 2 else ""
            if str(name) == "main":
                if path:
                    return str(path)
                # In-memory: per-connection identity so tests get fresh ensure
                return f"memory:{id(conn)}"
    except Exception:  # database_list er diagnostik — fald tilbage til ukendt id
        pass
    return f"unknown:{id(conn)}"


def _install_ensure_once_cache() -> None:
    """Bagudkompat-shim: wrapper _ensure_*_table funcs på core.runtime.db
    (facaden). Kaldes fra db.py i bunden EFTER alle re-eksporter, så
    også flyttede _ensure_*-funcs fra submoduler dækkes på facade-niveau.

    Implementation delegerer til _install_ensure_once_cache_for("core.runtime.db").
    """
    _install_ensure_once_cache_for("core.runtime.db")


def invalidate_ensure_once_cache(table_name: str | None = None) -> None:
    """Force re-run of `_ensure_*_table` on next call.

    Pass None to clear all (e.g. after switching DB files in tests).
    Pass a specific table name to re-ensure that one table (matches by
    function-name prefix across all DB paths).
    """
    if table_name is None:
        _ENSURED_TABLES.clear()
    else:
        # Remove all cache entries whose function name matches.
        to_remove = {key for key in _ENSURED_TABLES if key[0] == table_name}
        for key in to_remove:
            _ENSURED_TABLES.discard(key)




def _install_ensure_once_cache_for(module_name: str) -> None:
    """Wrap _ensure_*_table funcs i target-modul med once-cache.

    Tidligere version (_install_ensure_once_cache) scannede kun sit eget
    namespace (sys.modules[__name__]). Denne nye signatur tager target-
    modulnavn så hvert domæne-submodul kan kalde det på sig selv efter
    at have defineret sine _ensure_*_table-funktioner.

    Bagudkompat: _install_ensure_once_cache() shimmer dette ved at kalde
    _install_ensure_once_cache_for("core.runtime.db").
    """
    _mod = _sys.modules[module_name]
    _names = [
        _n for _n in vars(_mod).keys()
        if _n.startswith("_ensure_") and _n.endswith("_table") and callable(getattr(_mod, _n, None))
    ]
    for _name in _names:
        _orig = getattr(_mod, _name)
        if getattr(_orig, "_ensure_once_wrapped", False):
            continue

        def _make_wrapped(_fn, _fname):
            def _wrapped(*args, **kwargs):
                conn = args[0] if args else kwargs.get("conn")
                db_id = _conn_db_id(conn) if conn is not None else "no-conn"
                cache_key = (_fname, db_id)
                if cache_key in _ENSURED_TABLES:
                    return None
                _result = _fn(*args, **kwargs)
                _ENSURED_TABLES.add(cache_key)
                return _result
            _wrapped.__name__ = _fn.__name__
            _wrapped.__qualname__ = _fn.__qualname__
            _wrapped.__doc__ = _fn.__doc__
            _wrapped._ensure_once_wrapped = True  # type: ignore[attr-defined]
            _wrapped._ensure_once_orig = _fn  # type: ignore[attr-defined]
            return _wrapped
        setattr(_mod, _name, _make_wrapped(_orig, _name))
