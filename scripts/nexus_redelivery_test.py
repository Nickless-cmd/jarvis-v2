#!/usr/bin/env python3
"""Test 3 against the LIVE system: redeliver one already accepted event and write an unedited layered report.

    nexus_redelivery_test.py --event-id evt_... [--window 600]

Run on CT105 as the service user. The redelivery goes through the real owner tool (nexus_events_redeliver, via the house MCP, with a
short-lived owner token held only in memory). It changes nothing else, creates no subscription, never talks to the conversation and
sends no second probe. The report keeps the layers apart:

  transport  : the outbox attempt log (HTTP status OpenAI returned to the redelivery) and the signed-body equality
  client     : NOT measurable here. What Dot did is observed by the owner and recorded next to this report, never inferred
  nexus      : receipts persisted from external:chatgpt before/after, new messages inside the window, repeated nexus_inbox_post calls
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NEXUS_DIR = Path.home() / ".jarvis-v2" / "nexus"
PRINCIPAL = "external:chatgpt"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--event-id", required=True)
    parser.add_argument("--window", type=float, default=600.0)
    parser.add_argument("--poll", type=float, default=5.0)
    args = parser.parse_args()

    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport

    from core.runtime.jarvisx_auth import issue_token
    from core.services import inbox_state, nexus_inbox
    from core.services.nexus_events import outbox, subscriptions

    stamp = time.strftime("%Y%m%d-%H%M%S")
    out_json, log_path = NEXUS_DIR / f"redelivery-{stamp}.json", NEXUS_DIR / f"redelivery-{stamp}.log"
    owner = inbox_state.normaliser_indbakke_bruger(inbox_state._ejer_id())

    def log(line: str) -> None:
        with open(log_path, "a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%H:%M:%S')} {line}\n")

    def receipts() -> list[dict]:
        return sorted((m for m in nexus_inbox._load().values() if m.get("sender_principal") == PRINCIPAL), key=lambda m: float(m["created_at"]))

    def rows() -> list[dict]:
        return outbox.rows_for_event(args.event_id)

    def snapshot() -> dict:
        got = receipts()
        return {"at": time.time(), "receipt_count_total": len(got), "receipt_ids": [m["message_id"] for m in got],
                "event_rows": rows(), "subscriptions": [(s["id"], s["refresh_before"]) for s in subscriptions.active_for(PRINCIPAL, "nexus.message.created")]}

    def redeliver() -> dict:
        async def go() -> dict:
            token = issue_token(user_id=owner, role="owner", ttl_seconds=180)["token"]
            async with Client(StreamableHttpTransport("http://127.0.0.1:8080/mcp/", headers={"Authorization": "Bearer " + token})) as client:
                result = await client.call_tool("nexus_events_redeliver", {"event_id": args.event_id})
                return json.loads(result.content[0].text)
        return asyncio.run(go())

    before = snapshot()
    if not before["event_rows"] or before["event_rows"][0].get("state") != "delivered":
        report = {"error": "event is not a delivered event", "before": before}
        out_json.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        print(json.dumps({"report": str(out_json), "error": report["error"]}))
        return 1
    log(f"before: {len(before['receipt_ids'])} receipts, log entries {len(before['event_rows'][0].get('log', []))}")
    t_request = time.time()
    request = redeliver()
    log(f"redelivery requested: {request}")
    timeline, deadline = [], time.time() + args.window
    while time.time() < deadline:
        now = snapshot()
        new = [i for i in now["receipt_ids"] if i not in before["receipt_ids"]]
        timeline.append({"at": now["at"], "since_request_s": round(now["at"] - t_request, 1), "new_receipts": new,
                         "row_state": now["event_rows"][0]["state"], "log_entries": len(now["event_rows"][0].get("log", []))})
        time.sleep(args.poll)
    after = snapshot()
    report = {"kind": "redelivery_idempotency", "event_id": args.event_id, "requested_at": t_request, "window_s": args.window, "request": request,
              "before": before, "after": after, "timeline": timeline,
              "new_receipts": [m for m in receipts() if m["message_id"] not in before["receipt_ids"]],
              "transport": {"attempt_log_after_request": [e for e in after["event_rows"][0].get("log", []) if float(e["at"]) >= t_request - 1],
                            "redeliveries": after["event_rows"][0].get("redeliveries")},
              "client": "not measurable from the server: the owner records what Dot did",
              "subscription_unchanged": before["subscriptions"] == after["subscriptions"]}
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    log(f"report written: {out_json}")
    print(json.dumps({"report": str(out_json), "new_receipts": len(report["new_receipts"]), "transport": report["transport"]["attempt_log_after_request"]}, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
