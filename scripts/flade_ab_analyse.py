"""Analyse af adaptiv-ab (rigtig model, neutrale prompts): feedbacktilgaengelighed, adaptiv korrektion, gentagelse, TTFT, tokenvolumen, tidsstempler.

Brug: python scripts/flade_ab_analyse.py <runde-1-ab-resultat.jsonl> [<runde-1-jarvis.db>]
Maaler kun; ingen dom ud over den beskrivende statistik (Mann-Whitney / Fisher, tosidet, uden korrektion — små stikprøver).
"""
from __future__ import annotations

import json
import sqlite3
import statistics
import sys
from datetime import datetime


def _med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 3) if xs else None


def klassificer(m: dict) -> str:
    """tur 1-fladetyper vs tur 2: ingen_flade (prosa) / samme_type / anden_type."""
    t1, t2 = set(m.get("tur1_typer") or []), set(m.get("tur2_typer") or [])
    if not t2:
        return "ingen_flade"
    return "samme_type" if t1 & t2 else "anden_type"


def analyser(raekker: list[dict]) -> dict:
    ud: dict = {"arme": {}}
    for arm in ("A", "B"):
        alle = [r for r in raekker if r["arm"] == arm]
        brug = [r for r in alle if r.get("ack_render_failed") and r.get("tur2_foerste_request")]
        req = [r["tur2_foerste_request"] for r in brug]
        kl = [klassificer(r) for r in brug]
        ud["arme"][arm] = {
            "koersler": len(alle), "brugbare": len(brug),
            "feedback_i_foerste_request": sum(1 for x in req if x["feedback_note"]),
            "note_roller": sorted({ro for x in req for ro in x.get("note_roller", [])}),
            "fallback_som_assistentbesked": sum(1 for x in req if x["fallback_i_assistent"]),
            "adaptiv_korrektion(ingen_flade+anden_type)": sum(1 for k in kl if k != "samme_type"),
            "ingen_flade": kl.count("ingen_flade"), "anden_type": kl.count("anden_type"),
            "gentager_afvist_type": kl.count("samme_type"),
            "ny_render_failed_efter_tur2": sum(1 for r in brug if (r.get("ack_render_failed") or 0) > 2),
            "ttft_s_median": _med([x["ttft_s"] for x in req]), "total_s_median": _med([x["total_s"] for x in req]),
            "prompt_tokens_median": _med([x["prompt_tokens"] for x in req]), "eval_tokens_median": _med([x["eval_tokens"] for x in req]),
            "system_tegn_median": _med([x["system_tegn"] for x in req]),
        }
    try:
        from scipy import stats
        for felt in ("ttft_s", "prompt_tokens", "eval_tokens", "system_tegn", "total_s"):
            v = {a: [r["tur2_foerste_request"][felt] for r in raekker if r["arm"] == a and r.get("ack_render_failed") and r.get("tur2_foerste_request")
                     and r["tur2_foerste_request"].get(felt) is not None] for a in ("A", "B")}
            if len(v["A"]) >= 3 and len(v["B"]) >= 3:
                ud.setdefault("mann_whitney_p", {})[felt] = round(float(stats.mannwhitneyu(v["A"], v["B"], alternative="two-sided").pvalue), 4)
        tabel = [[ud["arme"][a]["adaptiv_korrektion(ingen_flade+anden_type)"], ud["arme"][a]["gentager_afvist_type"]] for a in ("A", "B")]
        ud["fisher_p_adaptiv"] = round(float(stats.fisher_exact(tabel)[1]), 4)
    except Exception as exc:  # noqa: BLE001 — statistik er sekundaer; raa taelling staar altid
        ud["statistik_fejl"] = str(exc)[:80]
    return ud


def tidsstempler(raekker: list[dict], db: str) -> list[dict]:
    """Afstem render_failed: klientens afsendelse/svar, ticketens failed_at og beskedens created_at (pr. session, brugbare kørsler)."""
    ud = []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=15)
    try:
        for r in raekker:
            sid = r.get("session")
            if not sid or not r.get("ack_render_failed"):
                continue
            t = con.execute("SELECT failure_context, followup_id FROM flade_late_tickets WHERE session_id=? AND observation='render_failed' ORDER BY rowid LIMIT 1", (sid,)).fetchone()
            run = con.execute("SELECT finished_at FROM visible_runs WHERE session_id=? ORDER BY started_at LIMIT 1", (sid,)).fetchone()
            msg = con.execute("SELECT created_at FROM chat_messages WHERE session_id=? AND message_id LIKE 'message-render-%' ORDER BY id LIMIT 1", (sid,)).fetchone()
            ep = lambda s: datetime.fromisoformat(s).timestamp() if s else None
            fa = json.loads(t[0])["failed_at"] if t and t[0] else None
            ud.append({"session": sid[-6:], "terminal": ep(run[0]) if run else None, "besked_created_at": ep(msg[0]) if msg else None, "ticket_failed_at": fa})
    finally:
        con.close()
    return ud


def tidsstempler_fra_poll(raekker: list[dict]) -> list[dict]:
    """Afstemning pr. kørsel fra de tider harnessen selv opsamlede (ticketen er væk efter 120 s). Alle tider i sekunder RELATIVT til førsteturens terminal."""
    ud = []
    for r in raekker:
        po, term = r.get("poll") or {}, r.get("terminal")
        if not (r.get("ack_tider") and term and (po.get("ticket") or {}).get("failure_context")):
            continue
        t0 = datetime.fromisoformat(term).timestamp()
        a = r["ack_tider"][0]
        fa = json.loads(po["ticket"]["failure_context"])["failed_at"]
        bc = datetime.fromisoformat(po["besked"]["created_at"]).timestamp() if po.get("besked") else None
        ud.append({"run": r["navn"], "tilbud_modtaget": round(a["tilbud_modtaget"] - t0, 3), "klient_sendte": round(a["sendt"] - t0, 3),
                   "besked_created_at": None if bc is None else round(bc - t0, 3), "ticket_failed_at": round(fa - t0, 3),
                   "set_i_db_ticket": round(po["ticket"]["set_kl"] - t0, 3), "klient_fik_204": round(a["ts"] - t0, 3)})
    return ud


def udfald_pr_session(apilog: str, db: str) -> dict[str, list[str]]:
    """API-logens `render-ack: udfald …niveau=…` pr. session (run→session via visible_runs). Skelner modtaget (204) / observation accepteret (aktiv tur) /
    evidens PERSISTERET (`persisteret_sen_evidens_*`). Kun `persisteret_*` er bevis for committet failure_context; resten er IKKE persisteret."""
    import re as _re
    run2sid: dict[str, str] = {}
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=15)
    try:
        run2sid = {r[0]: r[1] for r in con.execute("SELECT run_id, session_id FROM visible_runs")}
    finally:
        con.close()
    ud: dict[str, list[str]] = {}
    for linje in open(apilog, encoding="utf-8", errors="replace"):
        m = _re.search(r"render-ack: udfald outcome=render_failed niveau=(\S+) run=(\S+)", linje)
        if m:
            ud.setdefault(run2sid.get(m.group(2), "?"), []).append(m.group(1))
    return ud


def main() -> int:
    """Brug: flade_ab_analyse.py <jsonl[:max_raekker]> [<jsonl[:n]> ...] — flere batches (hver i frisk isoleret db) samles; db'en ligger ved siden af jsonl."""
    import os
    raekker: list[dict] = []
    ts_alle: list[dict] = []
    for arg in sys.argv[1:]:
        sti, _, maks = arg.partition(":")
        batch = [json.loads(x) for x in open(sti, encoding="utf-8") if x.strip()][: int(maks) if maks else None]
        db = os.path.join(os.path.dirname(sti), "runde-1-jarvis.db")
        for r in batch:
            r["batch"] = os.path.basename(os.path.dirname(sti))
        raekker += batch
        log = os.path.join(os.path.dirname(sti), "runde-1-api.log")
        if os.path.exists(db) and os.path.exists(log):
            u = udfald_pr_session(log, db)
            for r in batch:
                r["udfald_niveauer"] = u.get(r.get("session"), [])
        if os.path.exists(db):
            ts_alle += tidsstempler(batch, db)
    print(json.dumps(analyser(raekker), ensure_ascii=False, indent=1))
    from collections import Counter
    print("render_failed-udfald (første, pr. kørsel med 204):", dict(Counter((r.get("udfald_niveauer") or ["ukendt(ingen log)"])[0] for r in raekker if r.get("ack_render_failed"))))
    print("  heraf brugbare kørsler uden persisteret evidens:", [(r["navn"], r.get("udfald_niveauer")) for r in raekker
          if r.get("ack_render_failed") and r.get("tur2_foerste_request") and not any(x.startswith("persisteret") for x in (r.get("udfald_niveauer") or []))])
    print("tidslinje pr. kørsel (s efter førsteturens terminal; poll = harnessens eget 20 Hz-ur):")
    for t in tidsstempler_fra_poll(raekker):
        print(" ", t)
    print("tidsstempler (sekunder efter foerste turs terminal):")
    for t in ts_alle:
        f = lambda k: None if t[k] is None or t["terminal"] is None else round(t[k] - t["terminal"], 3)
        print(" ", t["session"], "besked_created_at", f("besked_created_at"), "ticket_failed_at", f("ticket_failed_at"),
              "ticket−besked", None if not (t["ticket_failed_at"] and t["besked_created_at"]) else round(t["ticket_failed_at"] - t["besked_created_at"], 3))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
