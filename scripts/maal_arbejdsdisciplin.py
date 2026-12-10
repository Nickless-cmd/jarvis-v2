#!/usr/bin/env python3
"""Arbejdsdisciplin pr. tur — runder, batching, synteser, slutbesked, flader.

Bygget 10/12-2026 til før/efter-sammenligningen af skærpede arbejdsregler.
Ét script, samme definitioner før og efter, så en ændring kan doemmes mod
dag-til-dag-spredningen i stedet for mod ét foer-tal.

Definitioner (alle på assistant-beskedens `content_json`-blokke):

* **runde**: en `runtime.agentic_round_start`-hændelse pr. run (IKKE
  content_json — dér er værktøjsblokkene par-ordnede, se memory
  `runder_maales_paa_round_start`). Kald pr. runde = `tool.completed` /
  runder over de samme run_ids.
* **syntese**: tekstblok med et værktøjskald EFTER sig i samme besked.
* **slutbesked**: tekstblokkene efter det sidste værktøjskald.
* **genoptaget efter påbegyndt slutbesked** (HEURISTIK): en tekstblok på
  >= SLUT_MIN tegn efterfulgt af endnu et værktøjskald. Svarmarkøren
  `[[jarvis:answer]]` er strippet i lageret, så den kan ikke ses direkte —
  tallet er en øvre grænse, ikke en dom over den enkelte tur.
* **dobbeltproduktion**: to tekstblokke i samme besked med >= 0,8
  lighed (difflib) eller samme første 80 tegn.
* **flade**: ```jarvis-ui-hegn eller vis_graf / vis_widget / render_mermaid
  -kald. `appendiks` = hegnet ligger i de sidste 15 % af slutbeskedens tegn.

Mode kommer fra `chat_sessions.kind` ('chat' / 'code').

Kør på Jarvis-hosten (CT105):
  /opt/conda/envs/ai/bin/python3 scripts/maal_arbejdsdisciplin.py \
      --siden 2026-12-03 --til 2026-12-10 [--mode code] [--json]
"""
from __future__ import annotations

import argparse
import difflib
import json
import sqlite3
import statistics
from pathlib import Path

DB = Path.home() / ".jarvis-v2" / "state" / "jarvis.db"
SYNTESE_LOFT = 180
SYNTESE_MAAL = (90, 150)
SLUT_MIN = 400
FLADE_VAERKTOEJER = ("vis_graf", "vis_widget", "render_mermaid")


def _blokke(raw: str | None) -> list[dict]:
    try:
        data = json.loads(raw or "")
    except (TypeError, ValueError):  # ældre rækker kan bære rå tekst, ikke JSON-blokke — ikke en tur at tælle
        return []
    return [b for b in data if isinstance(b, dict)] if isinstance(data, list) else []


def _lig(a: str, b: str) -> bool:
    if len(a) < 60 or len(b) < 60:
        return False
    if a[:80] == b[:80]:
        return True
    return difflib.SequenceMatcher(None, a[:600], b[:600]).ratio() >= 0.8


def analyser_besked(blokke: list[dict]) -> dict:
    """Tæl ét assistent-svar. Ren funktion — testbar uden DB."""
    sidste_kald = max(
        (i for i, b in enumerate(blokke) if b.get("type") == "tool_use"), default=-1
    )
    kald = [b for b in blokke if b.get("type") == "tool_use"]
    tekst = [
        (i, str(b.get("text") or "").strip())
        for i, b in enumerate(blokke)
        if b.get("type") == "text" and str(b.get("text") or "").strip()
    ]
    synteser = [t for i, t in tekst if i < sidste_kald]
    slut = [t for i, t in tekst if i > sidste_kald]
    genoptaget = sum(1 for i, t in tekst if i < sidste_kald and len(t) >= SLUT_MIN)
    dubletter = sum(
        1
        for x in range(len(tekst))
        for y in range(x + 1, len(tekst))
        if _lig(tekst[x][1], tekst[y][1])
    )
    slut_tekst = "\n".join(slut)
    hegn = slut_tekst.find("```jarvis-ui")
    return {
        "kald": len(kald),
        "synteser": [len(t) for t in synteser],
        "slut_tegn": len(slut_tekst),
        "genoptaget": genoptaget,
        "dubletter": dubletter,
        "flade_hegn": slut_tekst.count("```jarvis-ui"),
        "flade_vaerktoej": sum(1 for b in kald if b.get("name") in FLADE_VAERKTOEJER),
        "appendiks": bool(hegn >= 0 and hegn / max(len(slut_tekst), 1) >= 0.85),
    }


def _pct(n: int, d: int) -> float:
    return round(100 * n / d, 1) if d else 0.0


def sammenfat(raekker: list[dict], runder: int, kald_i_runder: int) -> dict:
    n = len(raekker)
    alle_syn = [x for r in raekker for x in r["synteser"]]
    med_kald = [r for r in raekker if r["kald"]]
    return {
        "beskeder": n,
        "beskeder_med_vaerktoej": len(med_kald),
        "runder": runder,
        "kald_pr_runde": round(kald_i_runder / runder, 2) if runder else 0.0,
        "runder_pr_besked_med_vaerktoej": round(runder / len(med_kald), 1) if med_kald else 0.0,
        "synteser": len(alle_syn),
        "synteser_pr_besked_med_vaerktoej": round(len(alle_syn) / len(med_kald), 1) if med_kald else 0.0,
        "syntese_median_tegn": int(statistics.median(alle_syn)) if alle_syn else 0,
        "syntese_p90_tegn": int(statistics.quantiles(alle_syn, n=10)[-1]) if len(alle_syn) >= 10 else 0,
        "syntese_over_loft_pct": _pct(sum(1 for x in alle_syn if x > SYNTESE_LOFT), len(alle_syn)),
        "syntese_i_maal_pct": _pct(sum(1 for x in alle_syn if SYNTESE_MAAL[0] <= x <= SYNTESE_MAAL[1]), len(alle_syn)),
        "genoptaget_efter_slut_pct": _pct(sum(1 for r in med_kald if r["genoptaget"]), len(med_kald)),
        "dobbeltproduktion_pct": _pct(sum(1 for r in raekker if r["dubletter"]), n),
        "slut_median_tegn": int(statistics.median([r["slut_tegn"] for r in raekker if r["slut_tegn"]] or [0])),
        "flade_pct": _pct(sum(1 for r in raekker if r["flade_hegn"] or r["flade_vaerktoej"]), n),
        "flade_appendiks_pct": _pct(sum(1 for r in raekker if r["appendiks"]), sum(1 for r in raekker if r["flade_hegn"])),
    }


def _hent(siden: str, til: str, mode: str | None) -> tuple[list[dict], int, int]:
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        sql = (
            "SELECT m.session_id, m.content_json FROM chat_messages m "
            "JOIN chat_sessions s ON s.session_id = m.session_id "
            "WHERE m.role='assistant' AND m.content_json IS NOT NULL "
            "AND m.created_at >= ? AND m.created_at < ?"
        )
        args: list[str] = [siden, til]
        if mode:
            sql += " AND s.kind = ?"
            args.append(mode)
        raekker = [analyser_besked(_blokke(c)) for _, c in conn.execute(sql, args)]
        # Runder/kald maales paa run_id'er med synlig session af den valgte mode.
        run_sql = (
            "SELECT e.payload_json FROM events e WHERE e.kind='runtime.visible_run_tail' "
            "AND e.created_at >= ? AND e.created_at < ?"
        )
        koer = {}
        for (p,) in conn.execute(run_sql, (siden, til)):
            try:
                d = json.loads(p)
            except ValueError:  # ulæseligt event-payload tæller ikke som et run med kendt session
                continue
            koer[d.get("run_id")] = d.get("session_id")
        if mode:
            gyldige = {
                r[0] for r in conn.execute("SELECT session_id FROM chat_sessions WHERE kind=?", (mode,))
            }
            koer = {k: v for k, v in koer.items() if v in gyldige}
        runder = kald = 0
        for rid in koer:
            runder += conn.execute(
                "SELECT count(*) FROM events WHERE kind='runtime.agentic_round_start' "
                "AND json_extract(payload_json,'$.run_id')=?", (rid,)
            ).fetchone()[0]
            kald += conn.execute(
                "SELECT count(*) FROM events WHERE kind='tool.completed' "
                "AND json_extract(payload_json,'$.run_id')=?", (rid,)
            ).fetchone()[0]
        return raekker, runder, kald
    finally:
        conn.close()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--siden", required=True)
    p.add_argument("--til", default="9999")
    p.add_argument("--mode", choices=("chat", "code"))
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    raekker, runder, kald = _hent(a.siden, a.til, a.mode)
    res = sammenfat(raekker, runder, kald)
    if a.json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        for k, v in res.items():
            print(f"{k:38s} {v}")


if __name__ == "__main__":
    main()
