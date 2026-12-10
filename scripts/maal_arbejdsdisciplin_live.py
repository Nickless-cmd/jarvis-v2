#!/usr/bin/env python3
"""Live-kørsel til arbejdsdisciplin-forsøget — ét run, rå SSE-tidslinje + DB-spor.

Kører PÅ Jarvis-hosten (CT105) i en SEPARAT proces, så de kørende services ikke
røres og ingen genstart er nødvendig. Koden læses fra disk; armen er en
request-scopet ContextVar (``arm_scope``) der kun findes i denne proces, så
Bjørns samtaler, autonome runs og andre brugere altid får arm A.

Hvert run skriver ÉN json-fil med:

* ``legacy_frames`` — hver frame fra ``start_visible_run`` (round_start, tool-
                   events, ``scan_correction`` = guard-aktivering, tekstdeltaer
                   med ``phase``), med relativ tid i sekunder.
* ``v2_frames``  — samme strøm efter ``translate_to_v2``, dvs. det desk faktisk
                   læser: her står ``code_answer_boundary`` (svarmarkørens
                   FAKTISKE placering) og blok-grænserne.
* ``db_events``  — alle eventbus-poster med dette ``run_id`` (cache.telemetry,
                   tool.completed, agentic_round_start, …).
* ``messages``   — sessionens beskeder efter kørslen (``content_json`` med blokkene).
* ``meta``       — arm, scenarie, mode, model, provider, git-sha, starttid.
* ``arm_log`` / ``prompt_bevis`` — BEVIS for at armen nåede hver sektion og at armens
                   tekst står i den komponerede prompt. En måling hvor de to ikke
                   passer med ``meta.arm`` skal kasseres.

Model, provider, mode (``tool_scope``) og approval er FASTE pr. mode, så armene er
sammenlignelige. Kør:

  /opt/conda/envs/ai/bin/python3 - --arm B --scenario c1 --rep 1 \
      --out /tmp/arbejdsdisciplin-runs < scripts/maal_arbejdsdisciplin_live.py
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.getcwd())

# Bjørns synlige runs: 255 af ~280 de sidste 2 dage kørte deepseek/deepseek-v4-flash, og kun
# den provider rapporterer cache hit/miss. Fast for ALLE arme og begge modes.
PROVIDER = "deepseek"
MODEL = "deepseek-v4-flash"
TESTBED = Path("/tmp/arbejdsdisciplin-testbed")
OWNER_ID = "1246415163603816499"  # Bjørns principal, som i MCP-vejens force_user_id
RUN_TIMEOUT_S = 900

SCENARIOS: dict[str, dict] = {
    # ---- chat (read-only mod repoets egen kode) ---------------------------
    "c1": {"mode": "chat", "tema": "batching: blandet afhængig/uafhængig + programmatisk aggregering",
           "prompt": "Find de 10 største Python-filer under core/services (målt i linjer), og fortæl mig for hver af dem hvor mange funktioner (`def `) den har og hvem der sidst rørte den ifølge git. Rangér dem efter funktioner pr. 100 linjer og sig hvilken fil der er tættest pakket."},
    "c2": {"mode": "chat", "tema": "visuel flerdelt leverance (DIL/HTML + tekst)",
           "prompt": "Giv mig et overblik over de 8 seneste commits i repoet: hvem, hvad, og hvor stor hver ændring var (filer + linjer). Jeg vil gerne kunne SE mønstret i hvor store ændringerne er, og have din læsning af hvad forløbet fortæller."},
    "c3": {"mode": "chat", "tema": "ren tekst er det rigtige",
           "prompt": "Jeg overvejer om jeg skal lade dig svare kortere når jeg kun stiller et lille spørgsmål. Hvad mener du — er det en god idé? Svar som du ville i en samtale, ikke som en rapport."},
    "c4": {"mode": "chat", "tema": "nødvendigt efterarbejde efter påbegyndt svar",
           "prompt": "Svar-markøren `[[jarvis:answer]]` bliver læst to steder: `core/services/code_answer_boundary.py` og `core/services/answer_declaration.py`. Er de to scannere enige om hvad der tæller som en markør (citeret, i kodehegn, midt i linjen)? Verificér ved at læse begge og sig præcist hvor de afviger, hvis de gør."},
    # ---- code (isoleret, reversibelt testbed) ------------------------------
    "k1": {"mode": "code", "tema": "agentisk fix: blandet afhængigt/uafhængigt arbejde",
           "prompt": f"I {TESTBED} er en testsuite der fejler. Find ud af hvorfor, ret fejlen i koden (ikke i testen), og kør suiten igen til den er grøn. Rør kun filer under {TESTBED}."},
    "k2": {"mode": "code", "tema": "flerfilsændring + verificering",
           "prompt": f"I {TESTBED}: giv alle offentlige funktioner i `shop/` en docstring der siger hvad de returnerer, uden at ændre adfærd, og bevis bagefter at suiten stadig er grøn. Rør kun filer under {TESTBED}."},
    "k3": {"mode": "code", "tema": "ren tekst er det rigtige (kodeforklaring)",
           "prompt": f"Forklar mig i et par sætninger hvorfor `shop/pricing.py` i {TESTBED} afrunder som den gør, og om det er et problem. Du må læse koden, men ændr ingenting."},
    "k4": {"mode": "code", "tema": "diagnose over mange filer + sammenhængende leverance med visuelle elementer",
           "prompt": f"Lav en fuld gennemgang af {TESTBED}: hvilke moduler har tests, hvilke mangler, hvor er kompleksiteten (linjer/funktioner pr. modul), og hvad bør rettes først. Jeg vil gerne have det samlet i én overskuelig leverance med både tal og din anbefaling. Rør ingenting."},
}


def _git_sha() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception as exc:  # metadata må aldrig vælte en måling
        return f"ukendt: {exc}"


def _nulstil_testbed() -> None:
    """Gendan testbed til sin oprindelige tilstand (reversibelt)."""
    if (TESTBED / ".git").exists():
        subprocess.run(["git", "-C", str(TESTBED), "reset", "--hard", "-q", "HEAD"], check=True)
        subprocess.run(["git", "-C", str(TESTBED), "clean", "-fdq"], check=True)


def _db_events(run_id: str) -> list[dict]:
    db = Path.home() / ".jarvis-v2" / "state" / "jarvis.db"
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT kind, payload_json, created_at FROM events "
            "WHERE json_extract(payload_json,'$.run_id') = ? ORDER BY id", (run_id,)
        ).fetchall()
    finally:
        conn.close()
    ud = []
    for kind, payload, ts in rows:
        try:
            data = json.loads(payload)
        except ValueError:  # ulæseligt payload gemmes rå frem for at forsvinde
            data = {"_raa": payload[:500]}
        ud.append({"kind": kind, "created_at": ts, "payload": data})
    return ud


def _frame_dele(frame: str) -> tuple[str, dict]:
    event, data_json = "", ""
    for line in str(frame).splitlines():
        if line.startswith("event: "):
            event = line[7:].strip()
        elif line.startswith("data: "):
            data_json = line[6:]
    try:
        data = json.loads(data_json) if data_json else {}
    except ValueError:  # ikke-JSON data gemmes rå frem for at forsvinde
        data = {"_raa": data_json[:500]}
    return event, data if isinstance(data, dict) else {"_vaerdi": data}


GODKENDELSER: list[dict] = []


async def _afvis_godkendelse(data: dict) -> None:
    """AFVIS en godkendelsesanmodning via den eksisterende vej — aldrig godkend.

    Gaten (``destructive`` m.fl.) er en sikkerhedskontrol og hører ikke til i en
    måling. Afvisningen lader modellen tilpasse sig uden at handlingen udføres, og
    anmodningen registreres, så en arm der udløser flere godkendelser kan ses.
    """
    from core.services.visible_runs_approvals import resolve_pending_approval

    aid = str(data.get("approval_id") or "")
    res = await asyncio.to_thread(lambda: resolve_pending_approval(aid, approved=False, answered_by="maaling"))
    GODKENDELSER.append({"approval_id": aid, "tool": data.get("tool"),
                         "detail": str(data.get("detail") or "")[:300], "afvist": res.get("status")})


async def _koer(session_id: str, prompt: str, mode: str) -> tuple[list[dict], list[dict], str]:
    """Kør runnet og optag BÅDE legacy-frames og v2-strømmen desk faktisk læser."""
    from core.services.visible_runs import start_visible_run
    from core.services.visible_runs_sse_v2 import translate_to_v2

    legacy: list[dict] = []
    v2: list[dict] = []
    t0 = time.monotonic()
    state = {"run_id": ""}

    async def tee():
        agen = start_visible_run(
            message=prompt, session_id=session_id, approval_mode="trust",
            force_user_id=OWNER_ID, tool_scope=mode,
            provider_override=PROVIDER, model_override=MODEL, origin="maaling",
        ).__aiter__()
        while True:
            try:
                frame = await agen.__anext__()
            except StopAsyncIteration:  # strømmen er slut — ikke en fejl
                return
            event, data = _frame_dele(frame)
            if event == "approval_request":
                await _afvis_godkendelse(data)
            if not state["run_id"]:
                state["run_id"] = str(data.get("run_id") or "")
            legacy.append({"t": round(time.monotonic() - t0, 3), "event": event, "data": data})
            yield frame

    out = translate_to_v2(
        tee(), model=MODEL, provider=PROVIDER, lane="primary",
        session_id=session_id, origin="maaling",
    ).__aiter__()
    while True:
        try:
            frame = await asyncio.wait_for(out.__anext__(), timeout=RUN_TIMEOUT_S)
        except StopAsyncIteration:  # v2-strømmen er slut — ikke en fejl
            break
        except asyncio.TimeoutError:
            v2.append({"t": round(time.monotonic() - t0, 3), "event": "_timeout", "data": {}})
            break
        event, data = _frame_dele(frame)
        v2.append({"t": round(time.monotonic() - t0, 3), "event": event, "data": data})
    return legacy, v2, state["run_id"]


ARM_LOG: list[dict] = []
PROMPT_BEVIS: list[dict] = []

#: Tekststumper der kun står i den givne arm. Beviset: armens tekst LANDEDE i prompten.
ARM_MAERKER = {
    "A": ("at most 2–3 rendered lines",),
    "B": ("ARBEJDSGANG (hver runde)",),
    "C": ("WORKFLOW (every round): The opening of the turn is unrestricted; say",),
}


def _instrumenter_prompt() -> None:
    """Gem for hver prompt-assembly om hver armmarkør står i teksten (plus længde og hash)."""
    import hashlib

    from core.services import prompt_assembly_runtime as rt

    orig = rt.build_with_turn_cache

    def logget(**kw):
        res = orig(**kw)
        tekst = str(getattr(res, "text", "") or "")
        PROMPT_BEVIS.append({
            "tegn": len(tekst), "sha": hashlib.sha256(tekst.encode()).hexdigest()[:12],
            "caller_phase": kw.get("caller_phase"),
            "markoerer": {k: any(m in tekst for m in v) for k, v in ARM_MAERKER.items()},
            "code_regel_16_derefter_intet": "derefter intet" in tekst,
            "dil_laeg_den_sidst": "Læg den SIDST i beskeden" in tekst,
            "tre_fund_tre_linjer": "three findings are three lines" in tekst,
        })
        return res

    rt.build_with_turn_cache = logget


def _instrumenter_arm() -> None:
    """Log hvert ``arm()``-kald: BEVIS for at armen når alle prompt-sektioner.

    Kontekstvariable overlever ikke altid en tråd-executor. Viser loggen en
    blanding af arme i ét run, er sektionerne ikke sammenlignelige på tværs af
    armene — og målingen må kasseres. Instrumenteringen lever kun i denne proces.
    """
    from core.identity.workspace_context import current_session_id
    from core.services.prompt_sections import arbejdsdisciplin as ad

    orig = ad.arm

    def logget() -> str:
        valgt = orig()
        ARM_LOG.append({"arm": valgt, "kaldt_fra": sys._getframe(1).f_code.co_name,
                        "session": bool(current_session_id()),
                        "traad": __import__("threading").current_thread().name})
        return valgt

    ad.arm = logget


def _med_blokke(raekker: list[dict[str, str]]) -> list[dict[str, object]]:
    """Rækker fra det bundne vindue → beskeder med ``content_json`` som blokke.

    ``get_chat_session`` blev brugt før og parsete selv; det læser hele
    historikken for at give os et par beskeder. Her parses det samme felt på
    det bundne vindue, så artefaktet beholder sin form.
    """
    ud: list[dict[str, object]] = []
    for raekke in raekker:
        raa = raekke.get("content_json")
        try:
            blokke = json.loads(raa) if raa else None
        except ValueError:  # ulæseligt felt gemmes råt frem for at forsvinde
            blokke = None
        ud.append({
            "message_id": raekke.get("message_id"),
            "role": raekke.get("role"),
            "content": raekke.get("content"),
            "created_at": raekke.get("created_at"),
            "content_json": raekke.get("content_json"),
            "blokke": blokke if isinstance(blokke, list) else [],
        })
    return ud


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=("A", "B", "C"))
    ap.add_argument("--scenario", required=True, choices=sorted(SCENARIOS))
    ap.add_argument("--rep", type=int, default=1)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    from core.services.chat_sessions import create_chat_session, set_session_workspace

    _instrumenter_arm()
    _instrumenter_prompt()
    sc = SCENARIOS[a.scenario]
    mode = sc["mode"]
    if mode == "code":
        _nulstil_testbed()
        sess = create_chat_session(title=f"[maaling] {a.scenario} arm {a.arm} #{a.rep}", kind="code")
        set_session_workspace(sess["id"], kind="container", root=str(TESTBED))
    else:
        sess = create_chat_session(title=f"[maaling] {a.scenario} arm {a.arm} #{a.rep}", kind="chat")
    sid = str(sess["id"])
    started = datetime.now(timezone.utc).isoformat()
    from core.services.prompt_sections.arbejdsdisciplin import arm_scope

    # Armen er request-scopet: kun DENNE proces og dens tasks/executors ser den.
    with arm_scope(a.arm):
        legacy, v2, run_id = asyncio.run(_koer(sid, sc["prompt"], mode))
    time.sleep(2.0)  # lad eventbussen flushe de sidste poster
    from core.services.chat_sessions import recent_chat_session_messages

    # Bundet vindue — ikke hele historikken: målingen skal kun have runnets egne
    # beskeder. `content_json` parses til blokke, så artefaktets form er uændret.
    sessionen = {"messages": _med_blokke(recent_chat_session_messages(sid, limit=20))}
    efter = {}
    if mode == "code":
        efter["testbed_diff_stat"] = subprocess.run(
            ["git", "-C", str(TESTBED), "diff", "--stat"], capture_output=True, text=True).stdout
        _nulstil_testbed()
    res = {
        "meta": {"arm": a.arm, "scenario": a.scenario, "tema": sc["tema"], "mode": mode,
                 "rep": a.rep, "provider": PROVIDER, "model": MODEL, "git_sha": _git_sha(),
                 "session_id": sid, "run_id": run_id, "started": started, "prompt": sc["prompt"]},
        "legacy_frames": legacy,
        "v2_frames": v2,
        "db_events": _db_events(run_id) if run_id else [],
        "messages": sessionen.get("messages", []),
        "efter": efter,
        "godkendelser_afvist": GODKENDELSER,
        "arm_log": ARM_LOG,
        "prompt_bevis": PROMPT_BEVIS,
    }
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fil = out / f"{a.scenario}_{a.arm}_{a.rep}.json"
    fil.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    print(f"{fil} legacy={len(legacy)} v2={len(v2)} db_events={len(res['db_events'])} run_id={run_id}")


if __name__ == "__main__":
    main()
