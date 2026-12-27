#!/usr/bin/env python3
"""Tung A/B for Contextual Resolution (L4 §4) — rigtig model, isoleret runtime.

To arme, samme kode og samme corpus, kun flaget ``contextual_resolution_enabled``
varierer. Hver arm kører corpus' 65 beskeder sekventielt mod
``POST /chat/stream/v2`` i én isoleret API-instans med en throwaway-DB.

Måler pr. tur: TTFT (første SSE-delta), total tid, tokens og om svaret kom.
Skriver én JSON-linje pr. tur til ``--out`` så en afbrudt kørsel kan læses.

Brug:
    python scripts/ab_contextual_resolution.py --arm behandling --out /tmp/ab/b.jsonl
        --db /tmp/ab/jarvis.db --token "$TOKEN" --limit 5
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
import sys
import time
from contextlib import closing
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


def _load_corpus() -> dict:
    return json.loads(CORPUS.read_text(encoding="utf-8"))


def _sse_events(resp):
    """Yield (event_name, data_str) fra en Anthropic-style SSE-strøm."""
    event = ""
    for raw in resp.iter_lines():
        if raw is None:
            continue
        line = raw.strip()
        if not line:
            continue
        if line.startswith("event:"):
            event = line[len("event:") :].strip()
        elif line.startswith("data:"):
            yield event, line[len("data:") :].strip()


def run_turn(client, *, session_id: str, message: str, token: str, model: str) -> dict:
    """Én tur mod /chat/stream/v2. Returnerer målte tal — ikke svarets tekst."""
    t0 = time.perf_counter()
    ttft = None
    chars = 0
    usage = {}
    error = ""
    events = 0
    inner_id = ""
    stopped = False
    stop_reason = ""
    try:
        with client.stream(
            "POST",
            "/chat/stream/v2",
            json={
                "message": message,
                "session_id": session_id,
                "provider_choice": "deepseek",
                "model": model,
                "mode": "chat",
                "surface": "desk",
            },
            headers={"Authorization": f"Bearer {token}"},
            timeout=180.0,
        ) as resp:
            if resp.status_code != 200:
                return {
                    "ok": False,
                    "status": resp.status_code,
                    "error": f"HTTP {resp.status_code}",
                    "ttft_s": None,
                    "total_s": round(time.perf_counter() - t0, 3),
                    "chars": 0,
                }
            run_id = resp.headers.get("x-run-id", "").strip()
            for event, data in _sse_events(resp):
                events += 1
                if event == "message_start":
                    start = json.loads(data)["message"]
                    mid = start.get("id")
                    if run_id and mid and run_id != mid:
                        error = "run_id mismatch between HTTP and SSE"
                    run_id = run_id or mid or ""
                elif event == "system_event":
                    frame = json.loads(data)
                    if frame.get("kind") == "run":
                        # Detached streams expose a wrapper id in HTTP. The
                        # ledger and visible_runs use the producer id instead.
                        rid = frame["payload"]["run_id"]
                        if not rid or (inner_id and inner_id != rid):
                            error = "ambiguous producer run_id"
                        inner_id = rid
                elif event == "content_block_delta":
                    delta = json.loads(data).get("delta") or {}
                    text = str(delta.get("text") or "")
                    if text and ttft is None:
                        ttft = time.perf_counter() - t0
                    chars += len(text)
                elif event == "message_delta":
                    payload = json.loads(data)
                    usage = payload.get("usage") or {}
                    stop_reason = (payload.get("delta") or {}).get("stop_reason", "")
                elif event == "message_stop":
                    stopped = True
                elif event == "error":
                    error = "SSE error"
    except Exception as exc:  # Gem en fejlrække før armen afbrydes
        return {
            "ok": False,
            "status": 0,
            "error": type(exc).__name__,
            "ttft_s": None,
            "total_s": round(time.perf_counter() - t0, 3),
            "chars": chars,
        }
    if not error:
        if not chars or not stopped or stop_reason in {"error", "cancelled", "recovering"}:
            error = "empty or incomplete SSE response"
        elif not isinstance(usage, dict) or not any(
            type(usage.get(k)) is int and usage[k] > 0 for k in ("input_tokens", "output_tokens")
        ):
            error = "zero or missing input/output tokens"
    return {
        "ok": not error,
        "run_id": inner_id or run_id,
        "stream_run_id": run_id,
        "status": 200,
        "error": error,
        "ttft_s": round(ttft, 3) if ttft is not None else None,
        "total_s": round(time.perf_counter() - t0, 3),
        "chars": chars,
        "events": events,
        "usage": usage,
    }


def _session(client, db, token, requested):
    if requested:
        sid = requested
    else:
        response = client.post("/chat/sessions", json={"kind": "chat"},
                               headers={"Authorization": f"Bearer {token}"})
        response.raise_for_status()
        sid = response.json()["session"]["id"]
    row = db.execute("SELECT locked FROM chat_sessions WHERE session_id=?", (sid,)).fetchone()
    if not row or row[0]:
        raise SystemExit("A/B session unknown or locked in isolated database; create a fresh session")
    return sid


def _evidence(db, rec, session_id, model, previous_chars, before):
    """Match the current request, never the latest prompt from a previous turn."""
    rec["visible_cost_rows"] = 0
    if not rec["ok"]:
        return
    if rec["chars"] == previous_chars:
        rec.update(ok=False, error="same response length as previous turn")
        return
    # The detached worker can settle the outcome just after message_stop.
    for attempt in range(21):
        run = db.execute("""SELECT status,provider,model,lane FROM visible_runs
                            WHERE run_id=? AND session_id=? AND id>?""",
                         (rec["run_id"], session_id, before)).fetchone()
        if (run and run[0] != "running") or attempt == 20:
            break
        time.sleep(0.1)
    if not run or run[0] != "completed":
        rec.update(ok=False, error="no fresh completed run for this session")
        return
    if run[1:3] != ("deepseek", model) or run[3] not in ("primary", "visible"):
        rec.update(ok=False, error="unexpected provider/model in visible_runs")
        return
    # The visible ledger uses the run's actual lane (normally 'primary').
    n = db.execute("""SELECT COUNT(*) FROM costs WHERE run_id=? AND lane=?
                      AND provider=? AND model=? AND (input_tokens>0 OR output_tokens>0)""",
                   (rec["run_id"], run[3], *run[1:3])).fetchone()[0]
    rec["visible_cost_rows"] = n
    if not n:
        rec.update(ok=False, error="no matching visible model cost record")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", required=True, choices=["baseline", "behandling"])
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, default=0, help="0 = alle 65")
    parser.add_argument("--session", default="")
    parser.add_argument("--token", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:8099")
    parser.add_argument("--model", default="deepseek-flash")
    parser.add_argument("--delay-seconds", "--pause", type=float, default=3.5,
                        help="sekunder mellem ture (rate-limit 20/min)")
    parser.add_argument("--db", default=os.environ.get("JARVIS_ISOLATED_DB"),
                        help="absolut sti til den isolerede API-database")
    args = parser.parse_args(argv)
    if not args.db or args.limit < 0 or args.delay_seconds < 0 or not math.isfinite(args.delay_seconds):
        parser.error("supply --db or JARVIS_ISOLATED_DB and nonnegative limit and delay")
    from scripts.run_isolated_api import resolve_db_path

    db_path = resolve_db_path(args.db)
    if not db_path.is_file():
        parser.error("isolated API database is missing")
    import httpx

    corpus = _load_corpus()
    messages = corpus.get("messages", [])
    if args.limit:
        messages = messages[: args.limit]

    out = Path(args.out)
    if out.exists() and out.samefile(db_path):
        parser.error("output must not overwrite the isolated database")
    out.parent.mkdir(parents=True, exist_ok=True)

    previous_chars = None
    total_costs = 0
    with (httpx.Client(base_url=args.base_url, timeout=180.0, trust_env=False) as client,
          closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db,
          out.open("w", encoding="utf-8") as fh):
        session_id = _session(client, db, args.token, args.session)
        for index, m in enumerate(messages):
            if index:
                time.sleep(args.delay_seconds)
            before = db.execute("SELECT COALESCE(MAX(id), 0) FROM visible_runs").fetchone()[0]
            rec = {
                "arm": args.arm,
                "id": m.get("id"),
                "role": m.get("sender") or m.get("role") or "owner",
            }
            # Simuleret tid: runtime læser beskedens eget tidsstempel pr. tur.
            ts_fil = os.environ.get("JARVIS_SIMULATED_NOW_FILE", "").strip()
            if ts_fil and m.get("ts"):
                try:
                    Path(ts_fil).write_text(str(m.get("ts")), encoding="utf-8")
                except OSError:  # tidsfilen kunne ikke skrives — turen måles med væggens ur i stedet
                    pass
            res = run_turn(
                client,
                session_id=session_id,
                message=str(m.get("text") or m.get("content") or ""),
                token=args.token,
                model=args.model,
            )
            rec.update(res, session_id=session_id)
            _evidence(db, rec, session_id, args.model, previous_chars, before)
            total_costs += rec["visible_cost_rows"]
            rec["arm_visible_cost_rows"] = total_costs
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
            print(
                f"{rec['id']} ok={rec['ok']} ttft={rec['ttft_s']} "
                f"total={rec['total_s']} chars={rec['chars']}",
                flush=True,
            )
            if not rec["ok"]:
                print(f"A/B aborted at {rec['id']}: {rec['error']}", file=sys.stderr)
                return 1
            previous_chars = rec["chars"]
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
