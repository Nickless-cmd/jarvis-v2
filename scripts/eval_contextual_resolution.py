#!/usr/bin/env python3
"""Isoleret evaluering af Contextual Resolution mod det frosne corpus (P5, L4).

Den almindelige evaluering måler genfinding fra tidligere ejerbeskeder.
Kun beskeder før den aktuelle i både indlæsningsrækkefølge og tid kan
vælges. Trådkatalog, facit og åbne løkker udledes aldrig af fremtidige
beskeder. Facit bruges kun til optælling efter opslaget.

Medtag alle spørgsmål i den historiske nævner. Angiv desuden ejerens
opslag med mindst én tidligere kilde i en ønsket tråd. En førstegangs-
henvendelse og et Jarvis-svar er ikke i sig selv en genoptagelse.
Dette er en offline-måling af resolveren. Den måler ikke svar fra en
model og afgør ikke alene om en pilot kan udrulles.

Isolationen
-----------
- Kører mod en throwaway-DB (samme mønster som ``run_isolated_api.py``):
  ``db_core.DB_PATH`` patches FØR nogen modul læser den, og stien nægtes hvis
  den peger på produktionens database.
- ``HOME`` peges på en midlertidig mappe, så ``users.json`` og workspace-filer
  ikke rører produktionens config.
- Den syntetiske bruger og session anvender den almindelige scope-kontrol.
- Ingen modelkald, ingen netværk, ingen produktionsgenstart.

Brug:
    python scripts/eval_contextual_resolution.py
    python scripts/eval_contextual_resolution.py --json /tmp/p5.json
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
import os
import sys
import tempfile
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

CORPUS = (
    _REPO_ROOT
    / "tests"
    / "fixtures"
    / "contextual_resolution"
    / "2026-12-24-contextual-resolution-longitudinal-corpus.json"
)

EVAL_SESSION = "p5-eval-session"
EVAL_OWNER = "p5-eval-owner"


def _account_home() -> Path:
    try:
        import pwd
    except ImportError:  # pwd findes ikke uden for POSIX — Path.home() er reserve
        return Path.home()
    try:
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, OSError):  # uid uden passwd-post → Path.home() er reserve
        return Path.home()


def production_db_path() -> Path:
    return (_account_home() / ".jarvis-v2" / "state" / "jarvis.db").resolve()


def resolve_db_path(explicit: str | None = None) -> Path:
    if explicit:
        candidate = Path(explicit).expanduser()
        if not candidate.is_absolute():
            raise RuntimeError(f"isolated DB path must be absolute: {explicit}")
    else:
        candidate = Path(tempfile.mkdtemp(prefix="jarvis-p5-")) / "jarvis.db"
    resolved = candidate.resolve()
    prod = production_db_path()
    if resolved == prod or resolved.parent == prod.parent:
        raise RuntimeError(
            f"refusing to run the eval against the production database ({prod})"
        )
    return resolved


def isoler_home(tmp_home: Path) -> None:
    """Sæt HOME og re-bind de config-stier der blev udledt ved IMPORTTID.

    ``core.runtime.config`` udleder JARVIS_HOME/CONFIG_DIR ved importtid fra
    ``Path.home()``. Bliver modulet importeret FØR HOME skiftes, peger
    CONFIG_DIR fortsat på produktions-config'en: ``add_user`` læser
    produktions users.json, afviser «workspace 'bjorn' already used», og
    tråd-kilden kan ikke slå eval-principalen op. Målingen blev derfor
    afhængig af importrækkefølgen (780 mod 1365 kandidater, målt 25/12-2026).
    Denne helper gør harnessen rækkefølge-uafhængig.
    """
    os.environ["HOME"] = str(tmp_home)
    from core.runtime import config as cfg

    home = Path(tmp_home) / ".jarvis-v2"
    cfg.JARVIS_HOME = home
    cfg.CONFIG_DIR = home / "config"
    cfg.SETTINGS_FILE = cfg.CONFIG_DIR / "runtime.json"
    cfg.PROVIDER_ROUTER_FILE = cfg.CONFIG_DIR / "provider_router.json"
    cfg.STATE_DIR = home / "state"
    cfg.DB_PATH = cfg.STATE_DIR / "jarvis.db"
    cfg.LOG_DIR = home / "logs"
    cfg.CACHE_DIR = home / "cache"
    cfg.SESSIONS_DIR = home / "sessions"
    cfg.TOOL_RESULTS_DIR = home / "tool_results"
    cfg.PASTE_STORE_DIR = home / "paste_store"
    cfg.AUTH_DIR = home / "auth"
    cfg.AUTH_PROFILES_DIR = cfg.AUTH_DIR / "profiles"
    cfg.WORKSPACES_DIR = home / "workspaces"


def _load_corpus(path: str | Path | None = None) -> dict:
    p = Path(path) if path else CORPUS
    return json.loads(p.read_text(encoding="utf-8"))


def _thread_titles(corpus: dict) -> dict[str, str]:
    titles: dict[str, str] = {}
    for t in corpus.get("threads", []):
        if isinstance(t, dict):
            titles[str(t.get("thread_id"))] = str(t.get("navn") or "")
    return titles


def _expected_threads(msg: dict) -> list[str]:
    return list((msg.get("expected") or {}).get("relevant_threads") or [])


def _selected_refs(res) -> list[str]:
    return [str(c.ref) for c in (res.candidates or [])]


def _insert_turn(conn, msg: dict) -> None:
    conn.execute(
        "INSERT INTO chat_messages "
        "(message_id, session_id, role, content, user_id, workspace_name, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (str(msg["id"]), EVAL_SESSION, "user", str(msg.get("content") or ""),
         EVAL_OWNER, "bjorn", str(msg.get("ts") or "")),
    )


def _seed_sources(corpus: dict) -> dict[str, str]:
    """Indlæs corpus som kildernes input i throwaway-DB'en.

    Returnerer ``{ref: thread_id}`` — koblingen fra en kandidats ref (besked-id
    eller signal-id) til den tråd den hører til. Det er den faktiske kobling:
    corpus' ``thread_refs`` siger hvilken tråd beskeden er i.
    """
    from core.runtime.db_core import connect

    ref_to_thread: dict[str, str] = {}
    messages = corpus.get("messages", [])

    with connect() as conn:
        # Idempotent: evaluate() kan kaldes flere gange i samme throwaway-DB
        # (testen goer det). Ryd eval-sessionens raekker foer indlaesning.
        conn.execute("DELETE FROM chat_messages WHERE session_id = ?", (EVAL_SESSION,))
        conn.execute("DELETE FROM chat_sessions WHERE session_id = ?", (EVAL_SESSION,))
        conn.execute(
            "INSERT INTO chat_sessions "
            "(session_id, title, created_at, updated_at, owner_user_id) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                EVAL_SESSION,
                "p5-eval",
                str(corpus.get("created_at") or ""),
                str(corpus.get("created_at") or ""),
                EVAL_OWNER,
            ),
        )
        for m in messages:
            if m.get("sender") != "bjorn":
                continue
            _insert_turn(conn, m)
            for tid in m.get("thread_refs") or []:
                ref_to_thread[str(m.get("id"))] = str(tid)

    # Erklærede tråde: corpus' 9 tråde som cross_session_threads.
    # Idempotent: hvert kald oprettede tidligere 9 NYE tråde oveni de gamle
    # (målt 25/12-2026: 18 tråde efter to kald → 1365 mod 780 kandidater).
    from core.services import cross_session_threads as cst

    try:
        cst.delete_threads_by_session(EVAL_SESSION)
    except Exception as exc:  # uden brugerkontekst (unit-test) er tråd-kilden valgfri
        print(f"advarsel: eval-tråde kunne ikke ryddes: {exc}")
    for t in corpus.get("threads", []):
        if not isinstance(t, dict):
            continue
        try:
            th = cst.create_thread(
                topic=str(t.get("navn") or ""),
                synopsis=str(t.get("beskrivelse") or ""),
                status="active",
                opened_in_session=EVAL_SESSION,
            )
            ref_to_thread[str(th.get("thread_id"))] = str(t.get("thread_id"))
        except Exception as exc:  # tråd-kilden er valgfri evidens i målingen
            print(f"advarsel: tråd {t.get('thread_id')} kunne ikke indlæses: {exc}")

    # Åbne løkker: IKKE indlæst fra corpus. Maalt 24/12-2026: en løkke hvis
    # titel er beskedens egen tekst matcher beskeden selv (sem=1.00, obl=1.00)
    # — recall blev 1.0 cirkulært og maalte intet. Forpligtelses-aksen maales
    # derfor ikke her; den kraever rigtige runtime-signaler.
    from core.runtime.db_runtime_executive_signals import (
        upsert_runtime_open_loop_signal,
    )

    for m in ():
        refs = m.get("thread_refs") or []
        if not refs:
            continue
        # En aaben loekke er en FORPLIGTELSE, ikke enhver besked. Maalt 24/12:
        # blev alle 65 beskeder indlaest som loekker, fik hver besked 6 falske
        # kandidater med obligation=1.0 — ogsa «har du set vejret», der skal
        # abstenere. Kun beskeder der baerer et uindfriet paalaeg er loekker.
        if not _is_obligation(m):
            continue
        tid = str(refs[0])
        signal_id = f"p5-{m.get('id')}"
        try:
            upsert_runtime_open_loop_signal(
                signal_id=signal_id,
                signal_type="contextual_resolution_eval",
                canonical_key=signal_id,
                status="open",
                title=str(m.get("content") or "")[:120],
                summary=str(m.get("notes") or ""),
                rationale="corpus-besked",
                source_kind="eval",
                confidence="medium",
                evidence_summary="",
                support_summary="",
                support_count=1,
                session_count=1,
                created_at=str(m.get("ts") or ""),
                updated_at=str(m.get("ts") or ""),
                session_id=EVAL_SESSION,
            )
            ref_to_thread[signal_id] = tid
        except Exception as exc:  # løkke-kilden er valgfri evidens i målingen
            print(f"advarsel: løkke {signal_id} kunne ikke indlæses: {exc}")

    return ref_to_thread


def _seed_runtime_structure(
    corpus: dict, *, runs: bool = True, threads: bool = True, loops: bool = True
) -> dict[str, str]:
    """Seed de fire runtime-tabeller fra korpus' faktiske hændelser.

    Kilder er KUN beskeder (id, ts) og tråde (navn, beskrivelse, start):
    hver besked er en tur med et run i EVAL_SESSION, hver tråd er en eksplicit
    deklaration der åbner en runtime-tråd i runnet for sin start-besked, og en
    åben løkke bindes til den. ``expected`` og ``thread_refs`` læses ALDRIG
    her — verificeret mekanisk i
    ``test_strukturel_seeding_er_uafhaengig_af_facit``.

    Flaggene findes KUN for at kunne måle marginaleffekten af hvert signal
    separat. Returnerer ``{runtime-ref: corpus thread_id}`` — KUN til målingen.
    """
    from core.runtime.db_core import connect
    from core.runtime.db_runtime_executive_signals import (
        _ensure_runtime_open_loop_signal_table,
        upsert_runtime_open_loop_signal,
    )
    from core.runtime.db_runtime_open_loop_threads import (
        _ensure_runtime_thread_registry_table,
        declare_runtime_thread,
    )

    with connect() as conn:
        _ensure_runtime_thread_registry_table(conn)
        _ensure_runtime_open_loop_signal_table(conn)

    ref_to_thread: dict[str, str] = {}
    messages = corpus.get("messages", [])
    ts_by_id = {str(m.get("id")): str(m.get("ts") or "") for m in messages}
    run_for = {str(m.get("id")): f"eval-run-{m.get('id')}" for m in messages}

    with connect() as conn:
        conn.execute("DELETE FROM visible_runs WHERE run_id LIKE 'eval-run-%'")
        conn.execute(
            "DELETE FROM runtime_open_loop_signals WHERE session_id = ?",
            (EVAL_SESSION,),
        )
        conn.execute(
            "DELETE FROM runtime_thread_registry "
            "WHERE opened_in_run_id LIKE 'eval-run-%'"
        )
        if runs:
            for m in messages:
                mid = str(m.get("id"))
                ts = str(m.get("ts") or "")
                conn.execute(
                    "INSERT INTO visible_runs "
                    "(run_id, lane, provider, model, status, started_at, finished_at, "
                    " user_id, session_id) "
                    "VALUES (?, 'visible', 'eval', 'eval', 'completed', ?, ?, ?, ?)",
                    (run_for[mid], ts, ts, EVAL_OWNER, EVAL_SESSION),
                )
            conn.execute(
                "UPDATE chat_messages SET run_id = 'eval-run-' || message_id "
                "WHERE session_id = ? AND role = 'user'",
                (EVAL_SESSION,),
            )

    if not threads:
        return ref_to_thread

    for t in corpus.get("threads", []):
        if not isinstance(t, dict):
            continue
        tid = str(t.get("thread_id") or "")
        start = str(t.get("start") or "")
        ts = ts_by_id.get(start, "")
        run_id = run_for.get(start, "")
        th = declare_runtime_thread(
            name=str(t.get("navn") or ""),
            declared_by="bjorn",
            opened_at=ts,
            opened_in_run_id=run_id if runs else "",
        )
        rtid = str(th.get("thread_id") or "")
        ref_to_thread[rtid] = tid
        if not loops:
            continue
        sig = upsert_runtime_open_loop_signal(
            signal_id=f"eval-loop-{tid}",
            signal_type="contextual_resolution_eval",
            canonical_key=f"eval-loop-{tid}",
            status="open",
            title=str(t.get("navn") or ""),
            summary=str(t.get("beskrivelse") or ""),
            rationale="erklæret tråd",
            source_kind="eval",
            confidence="medium",
            evidence_summary="",
            support_summary="",
            support_count=1,
            session_count=1,
            created_at=ts,
            updated_at=ts,
            run_id=run_id if runs else "",
            session_id=EVAL_SESSION,
            thread_id=rtid,
        )
        ref_to_thread[str(sig.get("signal_id") or f"eval-loop-{tid}")] = tid

    return ref_to_thread


def _is_obligation(msg: dict) -> bool:
    """Er beskeden et uindfriet paalaeg (en aaben loekke) — eller blot samtale?

    Corpus' ``notes`` baerer facit for de enkelte beskeder. En forpligtelse er
    en besked der paalaegger noget der ikke er indfriet endnu; en ren
    spoergsmaal-eller-kommentar-besked er det ikke. Uden denne skelnen bliver
    hver besked en loekke og enhver ny henvendelse «relevant» blot ved
    aktualitet — maalt 24/12-2026 (m03 fik 0.558).
    """
    notes = str(msg.get("notes") or "").lower()
    if "abstention" in notes:
        return False
    if "mandat" in notes or "forpligt" in notes or "paalaeg" in notes or "på læg" in notes:
        return True
    return False


def _earlier_turns(messages: list[dict]):
    """Afgræns historik på begge led, også hvis tidsstempler er ude af orden."""
    from core.runtime.db_core import connect

    earlier: list[tuple[datetime, dict]] = []
    for msg in messages:
        now = datetime.fromisoformat(msg["ts"])
        turns = [m for ts, m in earlier if ts < now]
        with connect() as conn:
            conn.execute("DELETE FROM chat_messages WHERE session_id = ?", (EVAL_SESSION,))
            for m in turns:
                _insert_turn(conn, m)
        yield msg, now, turns
        if msg.get("sender") == "bjorn":
            earlier.append((now, msg))


def evaluate(corpus: dict, *, session_id: str = EVAL_SESSION) -> dict:
    """Kør resolveren over corpus og sammenlign med expected.

    Returnerer aggregerede tællinger — ikke 65 rå rækker.
    """
    from core.services import contextual_resolution as cr
    from core.services.scoped_recall_policy import recall_enabled

    if recall_enabled():
        raise RuntimeError("P5 kræver en isoleret database uden aktiv hukommelsessøgning")
    if session_id != EVAL_SESSION:
        raise ValueError("P5 kræver sin egen isolerede eval-session")
    # Kalibreringsscripts bruger fortsat _seed_sources med et eksplicit
    # katalog. Her etablerer vi kun den tomme eval-session og dens ejer.
    _seed_sources({"created_at": corpus.get("created_at")})
    messages = corpus.get("messages", [])

    total = 0
    abstain_expected = 0
    abstain_correct = 0
    ask_expected = 0
    retrieval_total = 0
    retrieval_hits = 0
    per_message: list[dict] = []

    owner_with_prior_target = owner_prior_hits = 0
    # Kontinuitet: hver tur kan arve resolverens EGNE tidligere VALGTE
    # runtime-traade — aldrig corpus' thread_refs eller expected (de er facit).
    # Runtime sender prior (contextual_resolution_chat.py); uden den er
    # kontinuitetsaksen doed i maalingen og de fire anafor-ture kan ikke maales.
    prior_ids: tuple[str, ...] = ()
    for msg, now, turns in _earlier_turns(messages):
        total += 1
        content = str(msg.get("content") or "")
        expected = msg.get("expected") or {}
        prior = (
            cr.PriorResolution(injected_thread_ids=prior_ids, message_id="")
            if prior_ids
            else None
        )
        res = cr.resolve_context(
            content, session_id=session_id, current_message_id=str(msg["id"]), now=now,
            prior=prior,
        )
        # Samme kæde som runtime (contextual_resolution_chat.py): den aktuelle
        # besked filtreres bort EFTER resolveren. Uden dette tæller et selvhit
        # som træf — målt 29/12-2026: m13 vandt på sin egen tekst (sem 1.0).
        res = cr.filtrer_dubletter(
            res,
            user_message=content,
            session_id=session_id,
            current_message_id=str(msg.get("id") or ""),
        )
        refs = _selected_refs(res)
        prior_ids = tuple(
            str(c.ref)
            for c in (res.candidates or [])
            if c.kind == "runtime-tråd" and str(c.ref).startswith("thr-")
        )
        # En kilde kan være forbundet med flere spor samtidigt.
        labels = {str(m["id"]): set(m.get("thread_refs") or []) for m in turns}
        retrieved = set().union(*(labels.get(r, set()) for r in refs))
        available = set().union(*labels.values())

        if expected.get("must_abstain"):
            abstain_expected += 1
            if res.abstain:
                abstain_correct += 1

        if expected.get("ask_question"):
            ask_expected += 1

        wanted = _expected_threads(msg)
        if wanted:
            retrieval_total += 1
            hit = bool(retrieved.intersection(wanted))
            if msg.get("sender") == "bjorn" and available.intersection(wanted):
                owner_with_prior_target += 1
                owner_prior_hits += int(hit)
            if hit:
                retrieval_hits += 1

        per_message.append(
            {
                "id": msg.get("id"),
                "abstain": bool(res.abstain),
                "uncertain": bool(res.uncertain),
                "refs": refs,
                "sender": msg.get("sender"),
                "retrieved_threads": sorted(retrieved),
                "wanted": wanted,
            }
        )

    return {
        "total": total,
        "abstain_expected": abstain_expected,
        "abstain_correct": abstain_correct,
        "ask_expected": ask_expected,
        "source_mode": "earlier_owner_turns",
        "owner_with_prior_target": owner_with_prior_target,
        "owner_prior_hits": owner_prior_hits,
        "retrieval_total": retrieval_total,
        "retrieval_hits": retrieval_hits,
        "retrieval_recall": (
            round(retrieval_hits / retrieval_total, 4) if retrieval_total else None
        ),
        "abstain_rate": (
            round(abstain_correct / abstain_expected, 4) if abstain_expected else None
        ),
        "per_message": per_message,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=os.environ.get("JARVIS_ISOLATED_DB"))
    parser.add_argument("--json", dest="json_out", default="")
    parser.add_argument("--corpus", default="")
    args = parser.parse_args(argv)

    db_path = resolve_db_path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    # Isolér HOME så users.json og workspace-filer ikke rører produktionens config.
    tmp_home = Path(tempfile.mkdtemp(prefix="jarvis-p5-home-"))
    isoler_home(tmp_home)
    (tmp_home / ".jarvis-v2" / "config").mkdir(parents=True, exist_ok=True)

    from core.runtime import db_core

    db_core.DB_PATH = db_path
    from core.runtime.db import init_db

    init_db()

    # Registrér den syntetiske principal, så tråd-kilden (workspace_dir) kan
    # slå brugeren op uden at defaulte til owner-workspace.
    from core.identity import users as users_mod

    users_mod.add_user(
        discord_id=EVAL_OWNER,
        name="p5-eval",
        role="owner",
        workspace="bjorn",
    )

    from core.identity import workspace_context as wc

    wc.set_context(
        workspace_name="bjorn",
        user_id=EVAL_OWNER,
        role="owner",
        session_id=EVAL_SESSION,
    )

    corpus = _load_corpus(args.corpus or None)
    result = evaluate(corpus)

    summary = {k: v for k, v in result.items() if k != "per_message"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
