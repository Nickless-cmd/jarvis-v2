#!/usr/bin/env python3
"""Isoleret evaluering af Contextual Resolution mod det frosne corpus (P5, L4).

Standardmålingen afspiller beskeder efter tidspunkt. Kun tidligere ejerbeskeder
leverer milepæle. Hver besked får sin egen identitet, og samtidige beskeder
bliver først synlige efter hele gruppen. Trådstart, resuméer, noter og facit
er ikke tilgængelige som historiske kilder. Trådreferencer og forventede
svar bruges til bedømmelse efter alle valg.

Med ``--catalog`` er det fulde trådkatalog til rådighed fra start som en
særskilt følsomhedsprøve. Den kan måle match mod kendte tråde, men kan
ikke afgøre, hvornår en tråd fandtes. Ingen af målingerne dækker live
samtalekvalitet, åbne forpligtelser eller embedding-baseret recall.

Isolationen
-----------
- Kører mod en throwaway-DB (samme mønster som ``run_isolated_api.py``):
  ``db_core.DB_PATH`` patches FØR nogen modul læser den, og stien nægtes hvis
  den peger på produktionens database.
- ``HOME`` peges på en midlertidig mappe, så ``users.json`` og workspace-filer
  ikke rører produktionens config.
- Scope sættes eksplicit pr. kørsel (``require_private_scope`` monkeypatches
  til en syntetisk principal), så resolveren ikke abstenérer af mangel på
  scope — ellers ville hver besked måle «ingen scope» i stedet for relevans.
- Ingen modelkald, ingen netværk, ingen produktionsgenstart.

Brug:
    python scripts/eval_contextual_resolution.py
    python scripts/eval_contextual_resolution.py --json /tmp/p5.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections import deque
from datetime import datetime
from itertools import groupby
from pathlib import Path
from unittest.mock import patch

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


def _reset_session(conn, session_id: str, corpus: dict) -> None:
    """Nulstil kun eval-sessionen i den isolerede database."""
    owner = conn.execute(
        "SELECT owner_user_id FROM chat_sessions WHERE session_id = ?", (session_id,)
    ).fetchone()
    if owner is not None and owner[0] != EVAL_OWNER:
        raise ValueError("Eval må kun nulstille en syntetisk session")
    conn.execute("DELETE FROM chat_messages WHERE session_id = ?", (session_id,))
    conn.execute("DELETE FROM chat_sessions WHERE session_id = ?", (session_id,))
    conn.execute(
        "INSERT INTO chat_sessions "
        "(session_id, title, created_at, updated_at, owner_user_id) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            session_id,
            "p5-eval",
            str(corpus.get("created_at") or ""),
            str(corpus.get("created_at") or ""),
            EVAL_OWNER,
        ),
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
        _reset_session(conn, EVAL_SESSION, corpus)
        for m in messages:
            if m.get("sender") != "bjorn":
                continue
            conn.execute(
                "INSERT INTO chat_messages "
                "(message_id, session_id, role, content, user_id, workspace_name, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    str(m.get("id")),
                    EVAL_SESSION,
                    "user",
                    str(m.get("content") or ""),
                    EVAL_OWNER,
                    "bjorn",
                    str(m.get("ts") or ""),
                ),
            )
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


def _snapshot_time(row: dict) -> datetime:
    """En opdateret synopsis er tidligst tilgængelig ved sidste ændring."""
    return max(datetime.fromisoformat(row[k]) for k in (
        "created_at", "last_pickup_at", "paused_at", "closed_at", "recorded_at"
    ) if row.get(k))


def _replay(messages: list[dict], session_id: str, snapshots, catalog_rows: list[dict]) -> dict:
    """Vælg før lagring. Ingen modelkilder eller tidligere genererede kapitler."""
    from core.runtime.db_core import connect
    from core.services import contextual_resolution as cr, session_milestones as sm
    from core.services import cross_session_threads as cst

    def empty(*args, **kwargs):
        return []

    def timestamp(msg):
        return datetime.fromisoformat(msg["ts"])

    versions = deque(sorted(snapshots, key=_snapshot_time))
    visible = {row["thread_id"]: row for row in catalog_rows}

    def list_threads(*, status):
        return [row for row in visible.values() if row["status"] == status]

    choices = {}
    prior = None
    with (
        patch.object(cst, "list_threads", list_threads),
        patch.object(cr, "_recall_candidates", empty),
        patch.object(cr, "_open_loop_candidates", empty),
        patch.object(sm, "_PER_TURN_MAX", max(sm._PER_TURN_MAX, len(messages))),
    ):
        for now, group in groupby(sorted(messages, key=timestamp), key=timestamp):
            while versions and _snapshot_time(versions[0]) < now:
                row = versions.popleft()
                visible[row["thread_id"]] = row
            batch = list(group)
            for msg in batch:
                mid = str(msg["id"])
                choices[mid] = cr.resolve_context(
                    str(msg.get("content") or ""), session_id=session_id,
                    current_message_id=mid, now=now, prior=prior,
                )
            owners = [m for m in batch if m.get("sender") == "bjorn"]
            if not owners:
                continue
            with connect() as conn:
                conn.executemany(
                    "INSERT INTO chat_messages "
                    "(message_id, session_id, role, content, user_id, workspace_name, created_at) "
                    "VALUES (?, ?, 'user', ?, ?, 'bjorn', ?)",
                    [(str(m["id"]), session_id, m.get("content") or "", EVAL_OWNER, m["ts"])
                     for m in owners],
                )
            # Samtidige ejerbeskeder har ingen entydig forgænger for næste tur.
            prior = None
            if visible and len(owners) == 1:
                mid = str(owners[0]["id"])
                res = choices[mid]
                prior = cr.PriorResolution(
                    message_id=mid, abstained=res.abstain,
                    selected_thread_ids=tuple(
                        c.ref for c in res.candidates if c.kind == "runtime-tråd"
                    ),
                )
    return choices


def evaluate(
    corpus: dict, *, session_id: str = EVAL_SESSION, catalog: bool = False,
    thread_snapshots: tuple[dict, ...] | list[dict] = (),
) -> dict:
    """Tilfør evt. uafhængigt daterede trådversioner med runtime-id'er i facit."""
    from core.runtime.db_core import connect

    if catalog and thread_snapshots:
        raise ValueError("Katalog og historiske trådversioner måles separat")
    messages = corpus.get("messages", [])
    with connect() as conn:
        _reset_session(conn, session_id, corpus)

    # Kun katalogprøven må se de færdige beskrivelser. Brug stabile, neutrale id'er.
    catalog_rows = []
    if catalog and messages:
        start = min(datetime.fromisoformat(m["ts"]) for m in messages)
        catalog_rows = [
            {"thread_id": f"thr-{i:012x}", "status": "active", "created_at": start.isoformat(),
             "topic": t.get("navn", ""), "synopsis": t.get("beskrivelse", "")}
            for i, t in enumerate(corpus.get("threads", []))
        ]
    observed = [
        {key: m[key] for key in ("id", "ts", "sender", "content")}
        for m in messages
    ]
    choices = _replay(observed, session_id, thread_snapshots, catalog_rows)
    labels = {str(m["id"]): set(m.get("thread_refs") or []) for m in messages}
    for row in thread_snapshots:
        labels[row["thread_id"]] = {row["thread_id"]}
    if catalog:
        for row, t in zip(catalog_rows, corpus.get("threads", [])):
            labels[row["thread_id"]] = {str(t["thread_id"])}

    total = 0
    abstain_expected = 0
    abstain_correct = 0
    ask_expected = 0
    retrieval_total = 0
    retrieval_hits = 0
    per_message: list[dict] = []

    for msg in messages:
        total += 1
        expected = msg.get("expected") or {}
        res = choices[str(msg["id"])]
        refs = _selected_refs(res)

        if expected.get("must_abstain"):
            abstain_expected += 1
            if res.abstain:
                abstain_correct += 1

        if expected.get("ask_question"):
            ask_expected += 1

        wanted = _expected_threads(msg)
        if wanted:
            retrieval_total += 1
            if any(labels.get(ref, set()).intersection(wanted) for ref in refs):
                retrieval_hits += 1

        per_message.append(
            {
                "id": msg.get("id"),
                "abstain": bool(res.abstain),
                "uncertain": bool(res.uncertain),
                "refs": refs,
                "wanted": wanted,
            }
        )

    return {
        "mode": "catalog" if catalog else "history",
        "total": total,
        "abstain_expected": abstain_expected,
        "abstain_correct": abstain_correct,
        "ask_expected": ask_expected,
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
    parser.add_argument("--catalog", action="store_true", help="Kend alle trådbeskrivelser fra start")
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

    # Scope: syntetisk principal, så resolveren ikke abstenérer af mangel på
    # scope. Uden dette ville hver besked måle «ingen scope».
    from core.services import scoped_recall_policy as policy

    policy.require_private_scope = lambda session_id="": EVAL_OWNER  # type: ignore[assignment]

    corpus = _load_corpus(args.corpus or None)
    result = evaluate(corpus, catalog=args.catalog)

    summary = {k: v for k, v in result.items() if k != "per_message"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
