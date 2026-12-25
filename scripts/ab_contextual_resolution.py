#!/usr/bin/env python3
"""Tung A/B for Contextual Resolution (L4 §4) — rigtig model, isoleret runtime.

To arme, samme kode og samme corpus, kun flaget ``contextual_resolution_enabled``
varierer. Hver arm kører corpus' 65 beskeder sekventielt mod
``POST /chat/stream/v2`` i én isoleret API-instans med en throwaway-DB.

Måler pr. tur: TTFT (første SSE-delta), total tid, tokens og om svaret kom.
Skriver én JSON-linje pr. tur til ``--out`` så en afbrudt kørsel kan læses.

Brug:
    python scripts/ab_contextual_resolution.py --arm behandling --out /tmp/ab/b.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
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
                    "error": resp.read().decode("utf-8", "replace")[:400],
                    "ttft_s": None,
                    "total_s": round(time.perf_counter() - t0, 3),
                    "chars": 0,
                }
            for event, data in _sse_events(resp):
                events += 1
                if ttft is None and event in (
                    "content_block_delta",
                    "message_delta",
                    "content_block_start",
                ):
                    ttft = time.perf_counter() - t0
                if event == "content_block_delta":
                    try:
                        payload = json.loads(data)
                        delta = payload.get("delta") or {}
                        chars += len(str(delta.get("text") or ""))
                    except (ValueError, TypeError):
                        # ikke-JSON data i en delta er ikke en målefejl
                        pass
                elif event == "message_delta":
                    try:
                        payload = json.loads(data)
                        usage = payload.get("usage") or {}
                    except (ValueError, TypeError):  # SSE-linje uden JSON-payload er ikke en fejl
                        pass
                elif event == "error":
                    error = data[:300]
    except Exception as exc:  # målingen må ikke dø på én tur
        return {
            "ok": False,
            "status": 0,
            "error": f"{type(exc).__name__}: {exc}"[:400],
            "ttft_s": None,
            "total_s": round(time.perf_counter() - t0, 3),
            "chars": chars,
        }
    return {
        "ok": bool(chars) and not error,
        "status": 200,
        "error": error,
        "ttft_s": round(ttft, 3) if ttft is not None else None,
        "total_s": round(time.perf_counter() - t0, 3),
        "chars": chars,
        "events": events,
        "usage": usage,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", required=True, choices=["baseline", "behandling"])
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, default=0, help="0 = alle 65")
    parser.add_argument("--session", default="")
    parser.add_argument("--token", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:8099")
    parser.add_argument("--model", default="deepseek-flash")
    parser.add_argument("--pause", type=float, default=2.0, help="sekunder mellem ture (rate-limit 20/min)")
    args = parser.parse_args(argv)

    import httpx

    corpus = _load_corpus()
    messages = corpus.get("messages", [])
    if args.limit:
        messages = messages[: args.limit]

    session_id = args.session or f"ab-{args.arm}"
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    client = httpx.Client(base_url=args.base_url, timeout=180.0)
    with out.open("w", encoding="utf-8") as fh:
        for m in messages:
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
            rec.update(res)
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            time.sleep(max(0.0, args.pause))
            fh.flush()
            print(
                f"{rec['id']} ok={rec['ok']} ttft={rec['ttft_s']} "
                f"total={rec['total_s']} chars={rec['chars']}",
                flush=True,
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
