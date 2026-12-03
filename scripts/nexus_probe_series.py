#!/usr/bin/env python3
"""Run a sequential series of Nexus event probes against the LIVE system and write an unedited report.

    nexus_probe_series.py [--count 3] [--timeout 300] [--wait-for-go 7200]

Run on CT105 as the service user. It waits until (1) a live subscription for nexus.message.created exists for external:chatgpt and
(2) the owner opens the gate by creating ~/.jarvis-v2/nexus/probe-series.go (meaning: "the conversation has confirmed the subscription").
Probes go out ONE AT A TIME through the real owner tool (nexus_events_emit_probe, via the house MCP with a short-lived owner token held only in
memory); the next is sent only when the previous was answered or reached its timeout. The runner never talks to the conversation, never
resets or retries anything, and never touches the subscription. See core/services/nexus_events/probe_series.py for the rules.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NEXUS_DIR = Path.home() / ".jarvis-v2" / "nexus"
GATE = NEXUS_DIR / "probe-series.go"
PRINCIPAL, EVENT = "external:chatgpt", "nexus.message.created"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--wait-for-go", type=float, default=7200.0)
    args = parser.parse_args()

    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport

    from core.runtime import db_inbox
    from core.runtime.jarvisx_auth import issue_token
    from core.services import inbox_state, nexus_inbox
    from core.services.nexus_events import outbox, probe_series, subscriptions

    stamp = time.strftime("%Y%m%d-%H%M%S")
    ids = probe_series.plan(args.count, stamp=stamp)
    NEXUS_DIR.mkdir(parents=True, exist_ok=True)
    out_json, log_path = NEXUS_DIR / f"probe-series-{stamp}.json", NEXUS_DIR / f"probe-series-{stamp}.log"
    owner = inbox_state.normaliser_indbakke_bruger(inbox_state._ejer_id())

    def log(line: str) -> None:
        with open(log_path, "a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%H:%M:%S')} {line}\n")

    log(f"planned correlation ids: {ids}")

    def emit_probe(cid: str) -> dict:
        async def go() -> dict:
            token = issue_token(user_id=owner, role="owner", ttl_seconds=180)["token"]
            async with Client(StreamableHttpTransport("http://127.0.0.1:8080/mcp/", headers={"Authorization": "Bearer " + token})) as client:
                result = await client.call_tool("nexus_events_emit_probe", {"principal_id": PRINCIPAL, "correlation_id": cid})
                return json.loads(result.content[0].text)
        return asyncio.run(go())

    def observe_probe(cid: str) -> dict:
        return probe_series.observe(cid, outbox_rows=outbox._load, messages=nexus_inbox._load,
                                    inbox_lookup=lambda mid: db_inbox.hent(bruger_id=owner, kilde_id=mid), can_dispatch=inbox_state.kan_dispatch)

    def active() -> list[str]:
        return [s["id"] for s in subscriptions.active_for(PRINCIPAL, EVENT)]

    report = probe_series.run_series(correlation_ids=ids, emit_probe=emit_probe, observe_probe=observe_probe, active_subscriptions=active,
                                     go=GATE.exists, timeout_s=args.timeout, wait_for_go_s=args.wait_for_go, log=log)
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    log(f"report written: {out_json}")
    print(json.dumps({"report": str(out_json), "answered": report.get("answered"), "gate": report["gate"].get("result"),
                      "sequential": report.get("sequential"), "subscription_survived": report.get("subscription_survived")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
