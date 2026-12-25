#!/usr/bin/env python3
"""Afgrænset hermetisk smoke-test — otte udvalgte beskeder, begge arme.

For hver besked: seed forhistorie (kun fortid, ingen facit) → skriv ts til den
simulerede tidsfil → preflight (stopper ved første brudte invariant) → kør turen
mod den isolerede API → verificér de syv krav ud fra DB og prompt-sektionerne.

De syv krav: besked/run-alignment, faktisk injiceret kontekst, simuleret tid,
flagtilstand, legitim retrieval, facit-isolation og terminal leverance.

Fremtidskontrollen er oprindelsesbaseret (``fremtid_laekage``): en legitim
tidligere trådbeskrivelse der gentages i en senere besked er ikke et læk; kun
tekst der KUN findes i en senere besked er det.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import httpx

from ab_contextual_resolution import run_turn
from smoke_preflight import CORPUS, fremtid_laekage, preflight, seed_forhistorie

VALGTE = ("m01", "m02", "m03", "m05", "m13", "m15", "m21", "m25")
FACIT_ORD = ("must_abstain", "relevant_threads", "expected_results", "corpus_sha256")
TID_RE = re.compile(r"DANSK TID — (\d{2}):(\d{2}) (\w+), (\d{1,2})\. (\w+) (\d{4})")
KANDIDAT_RE = re.compile(
    r"^\s*·\s*(samtalespor|forpligtelse|runtime-tråd|informationsrelation):\s*(.+?)(?:\s+—\s+|$)"
)
MAANEDER = {
    "January": 1, "February": 2, "March": 3, "April": 4, "May": 5, "June": 6,
    "July": 7, "August": 8, "September": 9, "October": 10, "November": 11, "December": 12,
}


def _corpus() -> dict:
    return json.loads(CORPUS.read_text(encoding="utf-8"))


def _principal(data: Path) -> tuple[str, str]:
    os.environ["JARVIS_DB_PATH"] = str(data / "jarvis.db")
    os.environ["HOME"] = str(data / "home")
    from core.identity import user_db

    u = user_db.find_user_by_email("ab-eval@example.invalid")
    if u is None:
        raise RuntimeError("principal mangler — kør smoke_setup.py først")
    return str(u["user_id"]), str(u.get("workspace") or u["user_id"])


def _prompt_sektioner(data: Path, run_id: str, session_id: str) -> list[dict]:
    conn = sqlite3.connect(str(data / "jarvis.db"))
    try:
        trow = conn.execute(
            "SELECT run_id, sections_json FROM visible_prompt_turns WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        if trow is None:
            trow = conn.execute(
                "SELECT run_id, sections_json FROM visible_prompt_turns "
                "WHERE session_id = ? ORDER BY created_at DESC LIMIT 1",
                (session_id,),
            ).fetchone()
        if trow is None:
            return []
        sektioner = json.loads(trow[1] or "[]")
        out = []
        for s in sektioner:
            r = conn.execute(
                "SELECT label, text FROM visible_prompt_sections WHERE sha = ?", (s.get("sha"),)
            ).fetchone()
            out.append({"label": r[0] if r else s.get("label", ""), "text": r[1] if r else ""})
        return out
    finally:
        conn.close()


def _verificer(
    *,
    data: Path,
    session_id: str,
    target: dict,
    fortid_ids: list[str],
    arm: str,
    flag: bool,
    tur: dict,
    pf: dict,
) -> dict:
    conn = sqlite3.connect(str(data / "jarvis.db"))
    try:
        rows = conn.execute(
            "SELECT message_id, role, content, run_id FROM chat_messages "
            "WHERE session_id = ? ORDER BY id",
            (session_id,),
        ).fetchall()
        frow = conn.execute(
            "SELECT value_json FROM runtime_state_kv WHERE key = ?",
            ("contextual_resolution_enabled",),
        ).fetchone()
        prow = conn.execute(
            "SELECT run_id FROM visible_prompt_turns WHERE session_id = ? "
            "ORDER BY created_at DESC LIMIT 1",
            (session_id,),
        ).fetchone()
    finally:
        conn.close()
    faktisk_flag = json.loads(str(frow[0])) if frow else None
    prompt_run_id = str(prow[0] or "").strip() if prow else ""

    ids = [r[0] for r in rows]
    # En tur kan have vilkårligt mange tool-rækker mellem user og assistant.
    # Run-id'et står ikke i chat_messages i denne runtime; det læses fra den
    # prompt-tur sessionen faktisk fik bygget (visible_prompt_turns).
    bruger_idx = None
    svar_idx = None
    for i in range(len(fortid_ids), len(rows)):
        if rows[i][1] == "user":
            bruger_idx = i
            break
    if bruger_idx is not None:
        for j in range(bruger_idx + 1, len(rows)):
            if rows[j][1] == "assistant":
                svar_idx = j
                break
    svar_tekst = str(rows[svar_idx][2]).strip() if svar_idx is not None else ""
    svar_run_id = (
        str(rows[svar_idx][3] or "").strip() if svar_idx is not None else ""
    ) or prompt_run_id
    alignment = (
        ids[: len(fortid_ids)] == fortid_ids
        and bruger_idx is not None
        and str(rows[bruger_idx][2]).strip() == str(target.get("content") or "").strip()
        and bool(svar_tekst)
        and bool(svar_run_id)
    )
    msgs = _corpus()["messages"]
    senere_svar = {
        str(m.get("content") or "").strip()
        for m in msgs
        if int(m.get("seq") or 0) > int(target.get("seq") or 0) and m.get("sender") == "jarvis"
    }
    ikke_naeste_svar = bool(svar_tekst) and svar_tekst not in senere_svar

    sektioner = _prompt_sektioner(data, svar_run_id, session_id) if svar_run_id else []
    alt_tekst = "\n".join(s.get("text", "") for s in sektioner)
    kontekst_sektioner = [
        s for s in sektioner
        if "KONTEKST-RESOLUTION" in s.get("text", "") or "CHAT-KONTRAKT" in s.get("text", "")
    ]
    forventet_blok = str(pf.get("forventet_blok") or "")
    forventet_abstain = not forventet_blok
    if flag:
        # Faktisk injiceret kontekst: til stede præcis når resolveren har en
        # relation — og tekstblokken i prompten skal matche den målte blok.
        if forventet_abstain:
            injiceret = not kontekst_sektioner
        else:
            injiceret = bool(kontekst_sektioner) and (
                forventet_blok.strip() in alt_tekst or any(
                    forventet_blok.strip() in s.get("text", "") for s in kontekst_sektioner
                )
            )
    else:
        injiceret = not kontekst_sektioner

    # Legitim retrieval: hver kandidat-titel i den injicerede blok kommer fra en
    # seedet kilde (erklæret tråd eller tidligere besked) — aldrig fra fremtiden.
    legitime = list(pf.get("legitime_titler") or [])
    kandidat_titler = []
    for s in kontekst_sektioner:
        for line in s.get("text", "").splitlines():
            m = KANDIDAT_RE.match(line)
            if m:
                kandidat_titler.append(m.group(2).strip())
    illegitime = []
    for titel in kandidat_titler:
        t_norm = " ".join(titel.split())
        if not any(t_norm and (t_norm in L or L.startswith(t_norm)) for L in legitime):
            illegitime.append(titel)
    if flag:
        legitim_retrieval = not illegitime
    else:
        legitim_retrieval = not kontekst_sektioner

    tidsmatch = False
    m = TID_RE.search(alt_tekst)
    if m:
        hh, mm, _, dag, maaned, aar = m.groups()
        ts = datetime.fromisoformat(str(target.get("ts")).replace("Z", "+00:00"))
        lokal = ts.astimezone(ZoneInfo("Europe/Copenhagen"))
        tidsmatch = (
            int(hh) == lokal.hour and int(mm) == lokal.minute
            and int(dag) == lokal.day and MAANEDER.get(maaned) == lokal.month
            and int(aar) == lokal.year
        )

    facit_traef = [w for w in FACIT_ORD if w in alt_tekst]
    seq_target = int(target.get("seq") or 0)
    seq_by_id = {str(x["id"]): int(x.get("seq") or 0) for x in msgs}
    tilladte_tekster: list[str] = []
    for x in msgs:
        if int(x.get("seq") or 0) < seq_target:
            tilladte_tekster.append(str(x.get("content") or ""))
    for th in _corpus().get("threads", []):
        if seq_by_id.get(str(th.get("start")), 0) <= seq_target:
            tilladte_tekster.append(str(th.get("navn") or ""))
            tilladte_tekster.append(str(th.get("beskrivelse") or ""))
    fremtid_traef, legitime_gentagelser = fremtid_laekage(
        alt_tekst, msgs, seq_target, tilladte_tekster
    )

    return {
        "alignment": alignment,
        "alignment_ikke_naeste_svar": ikke_naeste_svar,
        "alignment_run_id": svar_run_id,
        "kontekst_injiceret": injiceret,
        "kontekst_sektioner": len(kontekst_sektioner),
        "kontekst_kandidater": len(kandidat_titler),
        "kontekst_illegitime": illegitime[:3],
        "simuleret_tid_i_prompt": tidsmatch,
        "flag": faktisk_flag is flag,
        "legitim_retrieval": legitim_retrieval,
        "facit_isolation": not facit_traef and not fremtid_traef,
        "facit_traef": facit_traef,
        "fremtid_traef": fremtid_traef[:3],
        "legitime_gentagelser": legitime_gentagelser[:3],
        "terminal_leverance": bool(tur.get("ok")) and int(tur.get("chars") or 0) > 0,
        "prompt_sektioner": len(sektioner),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arm", required=True, choices=["baseline", "behandling"])
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--flag", type=int, required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--only", default="", help="kommaseparerede besked-id'er (standard: alle otte)")
    ap.add_argument("--out-name", default="smoke_result.json")
    a = ap.parse_args(argv)

    data = Path(a.data_dir)
    flag = bool(a.flag)
    user_id, workspace = _principal(data)
    session_id = (data / "session.txt").read_text(encoding="utf-8").strip()
    token = (data / "token.txt").read_text(encoding="utf-8").strip()
    msgs = _corpus()["messages"]
    by_id = {m["id"]: m for m in msgs}
    tidsfil = data / "simulated_now.txt"
    client = httpx.Client(base_url=f"http://127.0.0.1:{a.port}", timeout=240.0)
    ud: list[dict] = []

    valgte = [x.strip() for x in a.only.split(",") if x.strip()] or list(VALGTE)
    for mid in valgte:
        target = by_id[mid]
        seq = int(target.get("seq") or 0)
        fortid_ids = [m["id"] for m in msgs if int(m.get("seq") or 0) < seq]
        seed_forhistorie(data / "jarvis.db", session_id, mid, user_id=user_id, workspace_name=workspace)
        tidsfil.write_text(str(target.get("ts")), encoding="utf-8")

        pf = preflight(
            arm=a.arm, port=a.port, flag=flag, data_dir=data, session_id=session_id,
            user_id=user_id, target_id=mid, expected_ts=str(target.get("ts")),
        )
        tur = run_turn(
            client, session_id=session_id, message=str(target.get("content") or ""),
            token=token, model="deepseek-flash",
        )
        krav = _verificer(
            data=data, session_id=session_id, target=target, fortid_ids=fortid_ids,
            arm=a.arm, flag=flag, tur=tur, pf=pf,
        )
        alle_ok = all(
            krav[k] for k in (
                "alignment", "alignment_ikke_naeste_svar", "kontekst_injiceret",
                "simuleret_tid_i_prompt", "flag", "legitim_retrieval",
                "facit_isolation", "terminal_leverance",
            )
        )
        ud.append({"arm": a.arm, "id": mid, "preflight": pf["ok"], "tur": tur, "krav": krav, "alle_ok": alle_ok})
        print(f"{a.arm} {mid} ok={alle_ok} chars={tur.get('chars')} kontekst={krav['kontekst_sektioner']}", flush=True)

    res_fil = data / a.out_name
    res_fil.write_text(json.dumps(ud, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"arm": a.arm, "alle_ok": all(x["alle_ok"] for x in ud), "antal": len(ud)}))
    return 0 if all(x["alle_ok"] for x in ud) else 1


if __name__ == "__main__":
    raise SystemExit(main())
