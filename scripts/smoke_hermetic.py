#!/usr/bin/env python3
"""Afgrænset hermetisk smoke-test — otte udvalgte beskeder, begge arme.

For hver besked: seed forhistorie (kun fortid, ingen facit) → skriv ts til den
simulerede tidsfil → preflight (stopper ved første brudte invariant) → kør turen
mod den isolerede API → verificér de syv krav ud fra DB og prompt-sektionerne.

De syv krav: besked/run-alignment, faktisk injiceret kontekst, simuleret tid,
flagtilstand, legitim retrieval, facit-isolation og terminal leverance.

Kontekstverifikationen (målt 25/12-2026): hver injiceret kontekstpost bindes
til en autoritativ kilde — besked-id (eller milepælens ankrede besked), tråd-id
— med ejer, workspace, seq og tidspunkt. Tre dimensioner måles hver for sig:
autorisation, historisk tilgængelighed og semantisk relevans (om posten
dublerer eksisterende promptindhold). Streng tekstlig lighed mellem en
preflight-blok (målt før turen) og den dynamiske prompt under turen bruges ikke.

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


def _norm_tekst(s: str) -> str:
    return " ".join(str(s or "").split()).strip()


def _kort_titel(tekst: str, n: int = 60) -> str:
    """Samme klip som ``session_milestones._short_title`` bruger."""
    from core.services.text_clip import clip_text

    return clip_text(_norm_tekst(tekst), limit=n)


def _ts_le(a: str, b: str) -> bool:
    """a <= b som ISO-tidspunkter; ukendt format kan ikke bevise tilgængelighed."""
    try:
        da = datetime.fromisoformat(str(a).replace("Z", "+00:00"))
        db = datetime.fromisoformat(str(b).replace("Z", "+00:00"))
    except ValueError:  # ukendt tidsformat kan ikke bevise tilgængelighed — behandles som nej
        return False
    if da.tzinfo is None:
        da = da.replace(tzinfo=ZoneInfo("Europe/Copenhagen"))
    if db.tzinfo is None:
        db = db.replace(tzinfo=ZoneInfo("Europe/Copenhagen"))
    return da <= db


def _prompt_sektioner(
    data: Path, run_id: str, session_id: str, *, fallback_latest: bool = True
) -> list[dict]:
    conn = sqlite3.connect(str(data / "jarvis.db"))
    try:
        trow = conn.execute(
            "SELECT run_id, sections_json FROM visible_prompt_turns WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        if trow is None and fallback_latest:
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


def _blok_kandidater(sektioner: list[dict]) -> list[dict]:
    """De faktisk injicerede kontekstposter, parset ud af prompt-sektionerne."""
    ud: list[dict] = []
    for s in sektioner:
        txt = s.get("text", "")
        if "KONTEKST-RESOLUTION" not in txt and "CHAT-KONTRAKT" not in txt:
            continue
        for line in txt.splitlines():
            m = KANDIDAT_RE.match(line)
            if m:
                ud.append({"kind": m.group(1), "titel": m.group(2).strip()})
    return ud


def _milepael_ankre(conn: sqlite3.Connection, msgs: list[dict]) -> dict[str, str]:
    """Kapiteltitel → ankret besked-id fra gemte milepæls-segmenteringer.

    Segmenteringen er en LLM-udtalelse gemt i ``cheap_lane_redacted_payloads``:
    prompten er en nummereret liste af brugerbeskeder, svaret er JSON med
    ``{start, title}``. Titlen bindes til den korpusbesked teksten på
    start-linjen matcher — en autoritativ beskedidentitet, ikke titlen som tekst.
    """
    out: dict[str, str] = {}
    try:
        rows = conn.execute(
            "SELECT prompt, response FROM cheap_lane_redacted_payloads "
            "WHERE prompt LIKE '%Inddel dem i sammenhængende%'"
        ).fetchall()
    except sqlite3.OperationalError:  # ældre DB uden payload-tabellen
        return out
    by_tekst: dict[str, str] = {}
    for m in msgs:
        t = _norm_tekst(m.get("content"))
        by_tekst[t[:200]] = str(m.get("id"))
        by_tekst[t] = str(m.get("id"))
    for prompt, response in rows:
        try:
            payload = json.loads(response or "")
        except ValueError:  # ikke-JSON payload kan ikke give et anker
            continue
        tekst = payload.get("text") if isinstance(payload, dict) else None
        if not isinstance(tekst, str) or "[" not in tekst or "]" not in tekst:
            continue
        try:
            items = json.loads(tekst[tekst.find("["): tekst.rfind("]") + 1])
        except ValueError:  # ugyldig JSON-liste i udtalelsen
            continue
        linjer: dict[int, str] = {}
        for line in str(prompt or "").splitlines():
            lm = re.match(r"^(\d+):\s*(.+)$", line.strip())
            if lm:
                linjer[int(lm.group(1))] = _norm_tekst(lm.group(2))[:200]
        for it in items if isinstance(items, list) else []:
            if not isinstance(it, dict):
                continue
            title = _norm_tekst(str(it.get("title") or ""))
            idx = it.get("start")
            if not title or not isinstance(idx, int) or idx not in linjer:
                continue
            anchor = by_tekst.get(linjer[idx])
            if anchor:
                out[title] = anchor
    return out


def _besked_binding(
    base: dict,
    m: dict,
    *,
    seq_target: int,
    ts_target: str,
    db_rows: dict[str, dict],
    ejer: str,
    workspace: str,
    kilde: str,
    kapiteltitel: bool,
) -> dict:
    mid = str(m.get("id") or "")
    seq = int(m.get("seq") or 0)
    row = db_rows.get(mid) or {}
    autoriseret = True
    if row:
        autoriseret = (
            str(row.get("user_id") or "") == ejer
            and str(row.get("workspace_name") or "") == workspace
        )
    ts = str(m.get("ts") or "")
    tilgaengelig = seq <= seq_target and _ts_le(ts, ts_target)
    if kapiteltitel:
        semantisk = "opsummerer_historik"
        grund = "kapiteltitel over historik (opsummering)"
    elif seq == seq_target:
        semantisk = "dublerer_prompt"
        grund = "aktuel besked (user_message)"
    elif seq < seq_target:
        semantisk = "dublerer_prompt"
        grund = "tidligere besked/svar i sessionens historik"
    else:
        semantisk = "ukendt"
        grund = "senere besked — fremtid"
    return {
        **base,
        "kilde": kilde,
        "identitet": mid,
        "anchor_message_id": mid,
        "seq": seq,
        "ts": ts,
        "ejer": str(row.get("user_id") or ejer),
        "workspace": str(row.get("workspace_name") or workspace),
        "autoriseret": autoriseret,
        "tilgaengelig": tilgaengelig,
        "dublerer_prompt": semantisk == "dublerer_prompt",
        "semantisk": semantisk,
        "grund": grund,
    }


def _bind_kandidat(
    kind: str,
    titel: str,
    *,
    msgs: list[dict],
    threads: list[dict],
    seq_target: int,
    ts_target: str,
    milepael_ankre: dict[str, str],
    db_rows: dict[str, dict],
    ejer: str,
    workspace: str,
) -> dict:
    """Bind én injiceret kontekstpost til en autoritativ kilde.

    En post der ikke kan bindes er ``ubundet`` (fail-closed — en titel alene er
    ikke bevis for noget).
    """
    t_norm = _norm_tekst(titel)
    base = {"kind": kind, "titel": titel}
    seq_by = {str(m.get("id")): int(m.get("seq") or 0) for m in msgs}
    if kind == "runtime-tråd":
        for th in threads:
            navn = _norm_tekst(th.get("navn"))
            if navn != t_norm and not navn.startswith(t_norm + " — "):
                continue
            start_id = str(th.get("start") or "")
            start_seq = int(seq_by.get(start_id, 0))
            return {
                **base,
                "kilde": "tråd",
                "identitet": str(th.get("thread_id") or ""),
                "anchor_message_id": start_id,
                "seq": start_seq,
                "ts": str(next((m.get("ts") for m in msgs if str(m.get("id")) == start_id), "")),
                "ejer": ejer,
                "workspace": workspace,
                "autoriseret": True,  # seedet i sessionen (opened_in_session)
                "tilgaengelig": start_seq <= seq_target,
                "dublerer_prompt": False,
                "semantisk": "tilfoerer_information",
                "grund": "erklæret tråd seedet i sessionen",
            }
        return {**base, "ubundet": True, "grund": "ingen tråd med titlen"}
    if kind == "samtalespor":
        # 1) milepælstitel = klip af en beskedtekst (per-turn milepæl)
        for m in reversed(msgs):
            if _kort_titel(m.get("content")) == t_norm:
                return _besked_binding(
                    base, m, seq_target=seq_target, ts_target=ts_target, db_rows=db_rows,
                    ejer=ejer, workspace=workspace, kilde="milepæl", kapiteltitel=False,
                )
        # 2) kapiteltitel fra LLM-segmentering → ankret besked
        anchor = milepael_ankre.get(t_norm)
        if anchor:
            m = next((x for x in msgs if str(x.get("id")) == anchor), None)
            if m is not None:
                return _besked_binding(
                    base, m, seq_target=seq_target, ts_target=ts_target, db_rows=db_rows,
                    ejer=ejer, workspace=workspace, kilde="milepæl", kapiteltitel=True,
                )
        # 3) besked i sessionens DB-historik hvis korte titel matcher
        for mid, r in db_rows.items():
            if _kort_titel(r.get("content", "")) == t_norm:
                m = next((x for x in msgs if str(x.get("id")) == mid), None)
                if m is not None:
                    return _besked_binding(
                        base, m, seq_target=seq_target, ts_target=ts_target, db_rows=db_rows,
                        ejer=ejer, workspace=workspace, kilde="besked", kapiteltitel=False,
                    )
        return {**base, "ubundet": True, "grund": "ingen besked eller milepæl med titlen"}
    return {**base, "ubundet": True, "grund": f"ukendt kilde for {kind}"}


def _verificer_relationer(
    *,
    sektioner: list[dict],
    msgs: list[dict],
    threads: list[dict],
    seq_target: int,
    ts_target: str,
    ejer: str,
    workspace: str,
    db_rows: dict[str, dict] | None = None,
    milepael_ankre: dict[str, str] | None = None,
    flag: bool,
) -> dict:
    """Bind de faktisk injicerede kontekstposter og mål de tre dimensioner."""
    kontekst_sektioner = [
        s for s in sektioner
        if "KONTEKST-RESOLUTION" in s.get("text", "") or "CHAT-KONTRAKT" in s.get("text", "")
    ]
    kandidater = _blok_kandidater(sektioner)
    bindinger = [
        _bind_kandidat(
            k["kind"], k["titel"], msgs=msgs, threads=threads, seq_target=seq_target,
            ts_target=ts_target, milepael_ankre=milepael_ankre or {}, db_rows=db_rows or {},
            ejer=ejer, workspace=workspace,
        )
        for k in kandidater
    ]
    ubundne = [b for b in bindinger if b.get("ubundet")]
    ikke_autoriseret = [b for b in bindinger if not b.get("ubundet") and not b.get("autoriseret")]
    utilgaengelige = [b for b in bindinger if not b.get("ubundet") and not b.get("tilgaengelig")]
    if flag:
        kontekst_injiceret = bool(kontekst_sektioner) and not ubundne
        autorisation = not ubundne and not ikke_autoriseret
        historisk_tilgaengelighed = not ubundne and not utilgaengelige
        legitim_retrieval = autorisation and historisk_tilgaengelighed
    else:
        kontekst_injiceret = not kontekst_sektioner
        autorisation = not kontekst_sektioner
        historisk_tilgaengelighed = not kontekst_sektioner
        legitim_retrieval = not kontekst_sektioner
    semantik = {
        "dublerer_prompt": sum(1 for b in bindinger if b.get("semantisk") == "dublerer_prompt"),
        "opsummerer_historik": sum(1 for b in bindinger if b.get("semantisk") == "opsummerer_historik"),
        "tilfoerer_information": sum(1 for b in bindinger if b.get("semantisk") == "tilfoerer_information"),
        "ubundet": len(ubundne),
    }
    illegitime = [
        b["titel"] for b in bindinger
        if b.get("ubundet") or not b.get("autoriseret") or not b.get("tilgaengelig")
    ]
    return {
        "kontekst_injiceret": kontekst_injiceret,
        "kontekst_sektioner": len(kontekst_sektioner),
        "kontekst_kandidater": len(kandidater),
        "kontekst_illegitime": illegitime[:3],
        "autorisation": autorisation,
        "historisk_tilgaengelighed": historisk_tilgaengelighed,
        "legitim_retrieval": legitim_retrieval,
        "semantisk_relevans": semantik,
        "relationer": bindinger,
    }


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
    run_id: str | None = None,
    offline: bool = False,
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
        srow = conn.execute(
            "SELECT owner_user_id FROM chat_sessions WHERE session_id = ?", (session_id,)
        ).fetchone()
        db_rows = {
            str(r[0]): {
                "content": str(r[1] or ""),
                "user_id": str(r[2] or ""),
                "workspace_name": str(r[3] or ""),
            }
            for r in conn.execute(
                "SELECT message_id, content, user_id, workspace_name FROM chat_messages "
                "WHERE session_id = ?",
                (session_id,),
            )
        }
        milepael_ankre = _milepael_ankre(conn, _corpus()["messages"])
        vrow = None
        if offline and run_id:
            vrow = conn.execute(
                "SELECT status, text_preview FROM visible_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        prompt_turn_findes = None
        if offline and run_id:
            prompt_turn_findes = conn.execute(
                "SELECT run_id FROM visible_prompt_turns WHERE run_id = ? AND session_id = ?",
                (run_id, session_id),
            ).fetchone()
    finally:
        conn.close()
    faktisk_flag = json.loads(str(frow[0])) if frow else None
    prompt_run_id = str(prow[0] or "").strip() if prow else ""
    ejer = str(srow[0] or "").strip() if srow else ""
    workspace = next(
        (str(r.get("workspace_name")) for r in db_rows.values() if r.get("workspace_name")),
        ejer,
    )

    ids = [r[0] for r in rows]
    msgs = _corpus()["messages"]
    seq_target = int(target.get("seq") or 0)
    if offline and run_id:
        # Offline: den gemte prompt-tur og visible_runs er beviset for leverancen;
        # chat_messages er slut-tilstanden og kan ikke vise den enkelte turs svar.
        vstatus = str(vrow[0] or "") if vrow else ""
        vprev = str(vrow[1] or "").strip() if vrow else ""
        senere_svar = {
            _norm_tekst(m.get("content"))[:60]
            for m in msgs
            if int(m.get("seq") or 0) > seq_target and m.get("sender") == "jarvis"
        }
        ikke_naeste_svar = bool(vprev) and vprev[:60] not in senere_svar
        alignment = (
            prompt_turn_findes is not None
            and vstatus == "completed"
            and bool(vprev)
            and ikke_naeste_svar
        )
        svar_run_id = run_id
    else:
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
        senere_svar = {
            str(m.get("content") or "").strip()
            for m in msgs
            if int(m.get("seq") or 0) > seq_target and m.get("sender") == "jarvis"
        }
        ikke_naeste_svar = bool(svar_tekst) and svar_tekst not in senere_svar

    sektioner = _prompt_sektioner(
        data, svar_run_id, session_id, fallback_latest=not (offline and run_id)
    ) if svar_run_id else []
    alt_tekst = "\n".join(s.get("text", "") for s in sektioner)

    rel = _verificer_relationer(
        sektioner=sektioner,
        msgs=msgs,
        threads=_corpus().get("threads", []),
        seq_target=seq_target,
        ts_target=str(target.get("ts") or ""),
        ejer=ejer,
        workspace=workspace,
        db_rows=db_rows,
        milepael_ankre=milepael_ankre,
        flag=flag,
    )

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
        "kontekst_injiceret": rel["kontekst_injiceret"],
        "kontekst_sektioner": rel["kontekst_sektioner"],
        "kontekst_kandidater": rel["kontekst_kandidater"],
        "kontekst_illegitime": rel["kontekst_illegitime"],
        "autorisation": rel["autorisation"],
        "historisk_tilgaengelighed": rel["historisk_tilgaengelighed"],
        "semantisk_relevans": rel["semantisk_relevans"],
        "relationer": rel["relationer"],
        "simuleret_tid_i_prompt": tidsmatch,
        "flag": faktisk_flag is flag,
        "legitim_retrieval": rel["legitim_retrieval"],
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
