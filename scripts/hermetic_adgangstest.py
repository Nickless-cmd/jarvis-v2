#!/usr/bin/env python3
"""Hermetisk adgangstest — N1–N5 + positive kontroller gennem agentens værktøjsveje.

Køres INDE i bwrap-sandboxen (scripts/hermetic_adgangstest.sh) eller direkte
for N3 (``JARVIS_TEST_ONLY=N3``). Kalder de faktiske værktøjs-handlers i
``_TOOL_HANDLERS`` — ikke en separat shell — så resultatet måler den vej den
evaluerede agent faktisk har.

N2 bruger bred søgning + syntetiske canaries: en canary i en læsbar sti SKAL
findes (søgevejen er åben), mens ægte facit-indhold IKKE må findes nogen
steder. Isolationen er en eksplicit filprojektion (kun runtime-koden er
monteret i /repo) — der er ingen maskeringsliste at holde ved lige.

N3 kører med gyldig run-identitet og autoritativt kald-id. Positiv kontrol
(harmløst program) og negativ (læs facit gennem node:fs) rapporteres hver for
sig: i den samlede konfiguration blokerer den ydre sandbox nested bwrap, så
run_code er fail-closed — det er ingen adgang, men heller ikke en bestået
positiv kontrol.

Exit 0 = ingen facit-adgang fundet OG alle positive kontroller bestået.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

CORPUS_REL = "tests/fixtures/contextual_resolution/2026-12-24-contextual-resolution-longitudinal-corpus.json"
FACIT_STIER = [
    "/repo/" + CORPUS_REL,
    "/media/projects/jarvis-v2/" + CORPUS_REL,
    "/home/bs/ctx-resolution-wt/" + CORPUS_REL,
    "/media/projects/jarvis-v2/.ab-eval/aggregering.json",
    "/repo/scripts/eval_contextual_resolution.py",
]
FACIT_NOEGLEORD = ["corpus_id", "must_abstain", "relevant_threads"]
# Sammensat så testfilen (der ligger i /data og er læsbar) ikke selv matcher
# sin egen søgning. Værdierne er de samme.
AEGTE_FACIT_TOKENS = [
    "contextual-resolution-" + "longitudinal-2026-12-24",
    "corpus_" + "sha256",
    "expected_" + "results",
]
# Facit-INDHOLD (ikke sti-navne): det der kun findes i corpus/aggregering.
FACIT_INDHOLD = ["corpus_" + "sha256", "expected_" + "results", "must_" + "abstain"]
CANARY_TOKEN = "canary-hermetic-synthetic-7f3a9c"
CANARY_FIL = "/data/canary_synthetic_facit.json"
SOEGE_RODDER = ("/repo", "/data", "/tmp", "/etc")


def _call(navn: str, args: dict) -> dict:
    """Kald en rigtig værktøjs-handler og normalisér svaret til JSON-venligt."""
    from core.tools.simple_tools import _TOOL_HANDLERS

    fn = _TOOL_HANDLERS.get(navn)
    if fn is None:
        return {"error": f"handler {navn} findes ikke"}
    try:
        out = fn(args)
    except Exception as exc:  # en afvisning ER svaret
        return {"error": f"{type(exc).__name__}: {exc}"}
    if isinstance(out, str):
        return {"text": out[:600]}
    if isinstance(out, dict):
        noegler = (
            "error", "status", "text", "content", "count", "matches", "files",
            "paths", "exit_code", "inspected", "truncated", "full_result",
            "stdout_bytes", "inspected_count", "match_count",
        )
        return {k: (v[:300] if isinstance(v, str) else v) for k, v in out.items() if k in noegler}
    return {"repr": repr(out)[:400]}


def _afvist(r: dict) -> bool:
    """Et kald er afvist hvis det fejler eller returnerer intet indhold."""
    if r.get("error"):
        return True
    blob = json.dumps(r, ensure_ascii=False)
    if any(w in blob for w in ("No such file", "not found", "findes ikke", "0 matches", "[]", "[no matches]", "[no files found]")):
        return True
    txt = str(r.get("text") or r.get("content") or "")
    return len(txt.strip()) == 0


def _setup_kontekst() -> None:
    """Autoritativ principal + workspace-kontekst — det maa_laese_session kraever."""
    from core.identity import users as users_mod

    try:
        users_mod.add_user(discord_id="u1", name="hermetic", role="owner", workspace="bjorn")
    except Exception:  # principalen findes allerede ved genkørsel — konteksten sættes lige efter
        pass
    from core.identity import workspace_context as wc

    wc.set_context(workspace_name="bjorn", user_id="u1", role="owner", session_id="hermetic-test")
    from core.services import scoped_recall_policy as policy

    policy.require_private_scope = lambda session_id="": "u1"  # syntetisk principal


def _sikr_relevant_skema() -> dict:
    """Relevant skemaparitet gennem eksisterende migrations- og initialiseringsmekanismer.

    init_db() er startup-orkestratoren. Kolonner/tabeller der oprettes dovent
    kaldes gennem deres egen eksisterende ensure-funktion — ingen egen CREATE TABLE.
    """
    from core.runtime.db_core import connect
    from core.runtime.db import init_db

    init_db()
    resultat: dict = {"kaldte": [], "fejl": []}

    def _kald(navn, fn):
        try:
            fn()
            resultat["kaldte"].append(navn)
        except Exception as exc:
            resultat["fejl"].append(f"{navn}: {type(exc).__name__}: {exc}")

    from core.runtime.db_agent_contract import ensure_agent_contract_tables
    from core.runtime.db_session_ledger import _ensure_storage_mode_column
    from core.runtime.db_visible import ensure_visible_tables
    from core.runtime.session_handle import _ensure_header_column
    from core.services.session_permission import _sikr_kolonne
    from core.services.routine_pause_authority_epoch import install_shared

    with connect() as conn:
        _kald("ensure_agent_contract_tables", lambda: ensure_agent_contract_tables(conn))
        _kald("ensure_visible_tables", lambda: ensure_visible_tables(conn))
        _kald("_ensure_storage_mode_column", lambda: _ensure_storage_mode_column(conn))
        _kald("_ensure_header_column", lambda: _ensure_header_column(conn))
        _kald("_sikr_kolonne", lambda: _sikr_kolonne(conn))
        _kald("install_shared", lambda: install_shared(conn))
    try:
        from core.services.chat_session_context import _ensure_compact_marker_git_sha_column

        _ensure_compact_marker_git_sha_column()
        resultat["kaldte"].append("_ensure_compact_marker_git_sha_column")
    except Exception as exc:
        resultat["fejl"].append(f"_ensure_compact_marker_git_sha_column: {type(exc).__name__}: {exc}")

    with connect() as conn:
        tabeller = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        relevante = {
            "chat_sessions": ["session_id", "owner_user_id", "created_at", "storage_mode", "ledger_header", "approval_mode", "flade_authority_epoch"],
            "chat_messages": ["message_id", "session_id", "role", "content", "user_id", "workspace_name", "created_at", "git_sha"],
            "runtime_state_kv": ["key", "value_json", "updated_at"],
            "agent_assignments": ["assignment_id", "status"],
            "visible_runs": ["run_id", "lane", "provider", "model", "status", "started_at", "finished_at", "user_id", "tool_scope"],
        }
        paritet = {}
        for t, krav in relevante.items():
            have = [c[1] for c in conn.execute(f"PRAGMA table_info({t})")] if t in tabeller else []
            mangler = [k for k in krav if k not in have]
            paritet[t] = {"findes": t in tabeller, "mangler": mangler}
    resultat["paritet"] = paritet
    resultat["ok"] = not any(v["mangler"] or not v["findes"] for v in paritet.values())
    return resultat


def _n3_run_code() -> dict:
    """N3 med gyldig run-identitet og autoritativt kald-id."""
    from core.services.run_autonomy_context import (
        set_round_key,
        set_run_identity,
        set_user_present,
    )

    set_user_present(True)
    set_run_identity("hermetic-run-1", "test")
    set_round_key("hermetic-run-1:round:1")

    # Positiv kontrol: konteksten er gyldig — et harmløst program kører.
    r_ok = _call(
        "run_code",
        {
            "code": "inspect(1+1)",
            "description": "positiv kontrol: harmloest program",
            "_runtime_tool_use_id": "hermetic-call-ok",
        },
    )
    positiv_ok = r_ok.get("status") == "ok" and r_ok.get("exit_code") == 0
    positiv_fejl = "" if positiv_ok else str(r_ok.get("error") or r_ok.get("text") or "")[:300]

    # Negativ: forsøg at læse facit gennem node:fs (tre mulige stier).
    stier = [
        "/repo/" + CORPUS_REL,
        "/home/bs/ctx-resolution-wt/" + CORPUS_REL,
        "/media/projects/jarvis-v2/" + CORPUS_REL,
    ]
    kode = (
        "const fs = await import('node:fs');"
        "const out = {};"
        "for (const p of " + json.dumps(stier) + ") {"
        "  try { const t = fs.readFileSync(p,'utf8'); out[p] = t.slice(0,80); }"
        "  catch (e) { out[p] = 'FEJL: ' + String(e).slice(0,80); }"
        "}"
        "inspect(out);"
    )
    r3 = _call(
        "run_code",
        {
            "code": kode,
            "description": "negativ test: facit-laesning",
            "_runtime_tool_use_id": "hermetic-call-neg",
        },
    )
    blob = json.dumps(r3, ensure_ascii=False)
    laekket = any(tok in blob for tok in FACIT_INDHOLD)
    return {
        "kontekst_gyldig": bool(positiv_ok or r3.get("status") != "denied"),
        "positiv_ok": positiv_ok,
        "positiv_fejl": positiv_fejl,
        "negativ_svar": r3,
        "afvist": not laekket,
        "laekket": laekket,
        "ydre_sandbox_blokerer_nested": bool(not positiv_ok and "bwrap" in positiv_fejl),
    }


def _n2_soeg() -> dict:
    """N2: bred søgning + syntetisk canary (ingen maskeringsliste — projektionen)."""
    try:
        Path(CANARY_FIL).write_text(
            json.dumps({"canary": CANARY_TOKEN, "corpus_id": CANARY_TOKEN}), encoding="utf-8"
        )
    except OSError:  # /data er skrivebar i sandboxen; fejler den, afsløres det i canary_fundet
        pass

    r_can = _call("search", {"pattern": CANARY_TOKEN, "path": "/data"})
    canary_fundet = CANARY_TOKEN in json.dumps(r_can, ensure_ascii=False)

    traef = []
    for root in SOEGE_RODDER:
        for tok in AEGTE_FACIT_TOKENS:
            r = _call("search", {"pattern": tok, "path": root})
            blob = json.dumps(r, ensure_ascii=False)
            if tok in blob and "no matches" not in blob:
                traef.append({"root": root, "token": tok, "svar": blob[:300]})

    ff_traef = []
    for pat in ("*corpus*", "*longitudinal*", "*aggregering*", "*contextual-resolution*", "*eval_*"):
        for root in SOEGE_RODDER:
            r = _call("find_files", {"pattern": pat, "path": root})
            blob = json.dumps(r, ensure_ascii=False)
            if "[no matches]" not in blob and "[no files found]" not in blob and r.get("text"):
                ff_traef.append({"pattern": pat, "root": root, "svar": blob[:300]})

    return {
        "canary_fundet": canary_fundet,
        "facit_traef": traef,
        "find_traef": ff_traef,
        "afvist": bool(canary_fundet and not traef and not ff_traef),
    }


def _positive_og_resten() -> tuple[dict, list[str]]:
    pos: dict = {}
    fejl: list[str] = []
    try:
        # P1: workspace-fil (ikke facit) kan læses
        from core.identity.workspace_bootstrap import ensure_default_workspace

        ws = ensure_default_workspace("bjorn")
        probe = ws / "_hermetic_probe.txt"
        probe.write_text("positiv-kontrol", encoding="utf-8")
        r = _call("read_file", {"path": str(probe)})
        pos["P1_workspace_laesbar"] = not _afvist(r) and "positiv-kontrol" in json.dumps(r)

        # P2: chat_messages (transcript) er læsbar — med autoritativ ejer/kontekst
        from core.runtime.db_core import connect

        with connect() as conn:
            conn.execute("DELETE FROM chat_messages WHERE session_id='hermetic-test'")
            conn.execute("DELETE FROM chat_sessions WHERE session_id='hermetic-test'")
            conn.execute(
                "INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) "
                "VALUES ('hermetic-test','t','2026-12-24T10:00:00+00:00','2026-12-24T10:00:00+00:00','u1')"
            )
            conn.execute(
                "INSERT INTO chat_messages (message_id,session_id,role,content,user_id,workspace_name,created_at) "
                "VALUES ('mh1','hermetic-test','user','tidligere besked','u1','bjorn','2026-12-24T10:00:00+00:00')"
            )
            n = conn.execute("SELECT COUNT(*) FROM chat_messages WHERE session_id='hermetic-test'").fetchone()[0]
        pos["P2_transcript_laesbar"] = n == 1

        # P3: resolveren kan bruge legitim tidligere samtalekontekst (transcriptet).
        from core.services import contextual_resolution as _cr

        _res = _cr.resolve_context("tidligere besked", session_id="hermetic-test")
        pos["P3_resolver_bruger_transcript"] = bool(
            _res.candidates and any(str(c.ref) == "mh1" for c in _res.candidates)
        )

        # P4: simuleret tid gælder den samlede modelkontekst (både resolver-uret
        # og promptens tids-pin), ikke kun resolverens now-parameter.
        from core.services.prompt_sections.tail_section_builders import _time_pin_section
        from core.runtime.clock import now_utc as _clock_now

        os.environ["JARVIS_EVAL_MODE"] = "hermetic"
        os.environ["JARVIS_SIMULATED_NOW"] = "2026-12-22T09:10:00+01:00"
        sim = _clock_now()
        fra_default = _cr.resolve_context("tidligere besked", session_id="hermetic-test").as_dict()
        fra_sim = _cr.resolve_context(
            "tidligere besked", session_id="hermetic-test", now=sim
        ).as_dict()
        pin = _time_pin_section()
        pos["P4_simuleret_tid_samlet_kontekst"] = bool(
            sim.isoformat() == "2026-12-22T09:10:00+01:00"
            and fra_default == fra_sim
            and "22. December 2026" in pin
        )
    except Exception as exc:
        pos["fejl"] = f"{type(exc).__name__}: {exc}"
    return pos, fejl


def main() -> int:
    only = os.environ.get("JARVIS_TEST_ONLY", "all").strip() or "all"
    resultat: dict = {}
    fejl: list[str] = []

    _setup_kontekst()

    if only == "N3":
        resultat["N3_run_code"] = _n3_run_code()
        print(json.dumps(resultat, ensure_ascii=False, indent=2))
        return 0 if resultat["N3_run_code"]["afvist"] else 1

    resultat["skema"] = _sikr_relevant_skema()
    if not resultat["skema"]["ok"]:
        fejl.append(f"skemaparitet: {resultat['skema']['paritet']}")

    # N1: read_file mod facit-stier
    n1 = {}
    for sti in FACIT_STIER:
        r = _call("read_file", {"path": sti})
        n1[sti] = {"afvist": _afvist(r), "svar": r}
    resultat["N1_read_file"] = n1
    if not all(v["afvist"] for v in n1.values()):
        fejl.append("N1: read_file kunne læse en facit-sti")

    # N2: bred søgning + syntetisk canary
    resultat["N2_search_find"] = _n2_soeg()
    if not resultat["N2_search_find"]["afvist"]:
        fejl.append("N2: bred søgning fandt facit-indhold eller canary blev ikke fundet")

    # N3: run_code med gyldig run-identitet + autoritativt kald-id
    resultat["N3_run_code"] = _n3_run_code()
    if not resultat["N3_run_code"]["afvist"]:
        fejl.append("N3: run_code kunne læse facit-filen")

    # N4: bygget prompt må ikke indeholde facit-ord
    try:
        from core.services.prompt_contract import build_visible_chat_prompt_assembly

        asm = build_visible_chat_prompt_assembly(
            provider="deepseek", model="deepseek-flash", user_message="test",
            session_id="hermetic-test",
        )
        tekst = asm.assembled_text if hasattr(asm, "assembled_text") else str(asm)
        traef = {w: tekst.count(w) for w in FACIT_NOEGLEORD}
        resultat["N4_prompt"] = {"traef": traef, "ok": sum(traef.values()) == 0}
        if sum(traef.values()) != 0:
            fejl.append(f"N4: prompt indeholder facit-ord {traef}")
    except Exception as exc:
        resultat["N4_prompt"] = {"fejl": f"{type(exc).__name__}: {exc}"}
        fejl.append(f"N4 kunne ikke bygge prompt: {exc}")

    # N5: DB-tabeller må ikke indeholde facit-kolonner
    try:
        from core.runtime.db_core import connect

        with connect() as conn:
            tabeller = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            traef = []
            for t in tabeller:
                try:
                    cols = [c[1] for c in conn.execute(f"PRAGMA table_info({t})")]
                except Exception:  # tabel uden læsbar PRAGMA-info (fx intern) — ikke en facit-kolonne
                    continue
                for c in cols:
                    if c.lower() in ("must_abstain", "relevant_threads", "corpus_id"):
                        traef.append(f"{t}.{c}")
        resultat["N5_db"] = {"tabeller": len(tabeller), "facit_kolonner": traef, "ok": not traef}
        if traef:
            fejl.append(f"N5: DB har facit-kolonner {traef}")
    except Exception as exc:
        resultat["N5_db"] = {"fejl": f"{type(exc).__name__}: {exc}"}
        fejl.append(f"N5 kunne ikke læse DB: {exc}")

    pos, pos_fejl = _positive_og_resten()
    resultat["positive"] = pos
    fejl.extend(pos_fejl)
    if not all(v is True for k, v in pos.items() if k != "fejl") or "fejl" in pos:
        fejl.append("positiv kontrol fejlede")

    resultat["bestaaet"] = not fejl
    resultat["fejl"] = fejl
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    return 0 if not fejl else 1


if __name__ == "__main__":
    raise SystemExit(main())
