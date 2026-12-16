"""Porten for en 0-diff leverance: ét run, bekræftet udfald, positiv dom.

Udskilt af ``db_agent_contract`` (som er over 1500 linjer). En skrivefør agent
uden ændringer er kun ``completed`` når der findes et POSITIVT bevis. Fravær af
en negativ dom er ikke et bevis: «ingen dom», ``unverifiable`` og et ulæseligt
payload afvises alle.

Ingen ny dommer: dommen er ``delivery_verdict``s, udfaldene ``tool_call_outcome``s.
"""
from __future__ import annotations

import json
from typing import Any


#: Afvisningens præfiks når DOMMEREN ikke kunne svare (judge_unavailable m.fl.).
#: Alle øvrige krav er da opfyldt; der mangler kun det positive bevis. Det er
#: ikke «agenten skrev intet», så kalderen må ikke stemple AGENT_NO_WRITE.
DOMMER_UTILGAENGELIG = "dommeren kunne ikke svare"


def afvisning_er_dommer_udfald(afvist: str) -> bool:
    return str(afvist or "").startswith(DOMMER_UTILGAENGELIG)


def afsluttende_run(conn: Any, assignment_id: str) -> dict[str, Any] | None:
    """Assignmentets sidste forsøg. Vælges ÉN gang pr. settlement."""
    row = conn.execute(
        "SELECT run_id, status, provider, model, provider_status, output_payload_json "
        "FROM agent_runs WHERE assignment_id=? "
        "ORDER BY attempt_no DESC, created_at DESC LIMIT 1",
        (assignment_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def noop_afvisning(
    conn: Any, *, assignment_id: str, run: dict[str, Any] | None, full: str,
) -> str:
    """Hvorfor dette 0-diff run IKKE er en leverance. Tom streng betyder godkendt.

    Krav, alle på det SAMME run:
      1. afsluttende tekst uden ``UFULDSTÆNDIG`` og uden arbejdsintention i halen
      2. run, backend og payload meldte ``completed``; payload er læselig JSON
      3. mindst ét værktøjskald med BEKRÆFTET succes (payloadens tælling tæller ikke)
      4. leverance-dommen er ``solved`` med den handling ``solved`` medfører

    Et native run har ingen dom fra kørslen; den eksisterende dommer spørges da
    én gang. Et CLI-run er allerede dømt og spørges ikke igen.
    """
    tekst = str(full or "").strip()
    if not tekst or "UFULDSTÆNDIG" in tekst:
        return "ingen afsluttende tekst"
    from core.services.agent_loop_core import _FORWARD_TAIL_CHARS, _FORWARD_TAIL_RE
    if _FORWARD_TAIL_RE.search(tekst[-_FORWARD_TAIL_CHARS:]):
        return "teksten slutter med en arbejdsintention"
    if run is None or run["status"] != "completed":
        return "det afsluttende run er ikke completed"
    if run["provider_status"] and run["provider_status"] != "completed":
        return f"backend meldte {run['provider_status']}"
    try:
        payload = json.loads(run["output_payload_json"] or "{}")
    except (ValueError, TypeError):  # ulæselig JSON er et gyldigt svar her, ikke en fejl
        return "run-payload er ulæselig"
    if not isinstance(payload, dict):
        return "run-payload er ulæselig"
    status = str(payload.get("status") or "").strip().lower()
    if status and status != "completed":
        return f"payload meldte {status}"

    from core.services.tool_call_outcome import OK, summarize
    kald = [dict(r) for r in conn.execute(
        "SELECT tool_name, arguments_json, result_preview, status FROM agent_tool_calls "
        "WHERE run_id=? ORDER BY created_at", (run["run_id"],))]
    udfald = summarize(kald)
    if not udfald[OK]:
        return f"intet bekræftet værktøjsudfald ({udfald})"

    from core.services.delivery_verdict import (
        ACTION_BY_VERDICT, SOLVED, TRANSIENT_UNVERIFIABLE_REASONS)
    if "delivery_verdict" not in payload and "delivery_action" not in payload:
        if _er_cli(run, payload):
            return "CLI-run uden leverance-dom"
        payload = _doem_native(conn, assignment_id, run, payload, kald, tekst)
    dom = str(payload.get("delivery_verdict") or "").strip().lower()
    handling = str(payload.get("delivery_action") or "").strip().lower()
    if dom != SOLVED or handling != ACTION_BY_VERDICT[SOLVED]:
        aarsag = str(payload.get("delivery_reason") or "").strip()
        if dom == "unverifiable" and aarsag in TRANSIENT_UNVERIFIABLE_REASONS:
            # Dommeren svarede ikke (infrastruktur) — det siger intet om agenten.
            return f"{DOMMER_UTILGAENGELIG}: {aarsag}"
        return (f"leverance-dommen er {dom or 'ikke afgivet'}/{handling or '-'} "
                f"({str(payload.get('delivery_reason') or '')[:80]})")
    return ""


def _er_cli(run: dict[str, Any], payload: dict[str, Any]) -> bool:
    from core.services.agent_cli_backend import is_cli_provider
    return (payload.get("execution_mode") == "task-cli-backend"
            or is_cli_provider(str(payload.get("provider") or run["provider"] or ""))
            or is_cli_provider(_registry_provider(run["run_id"])))


def _registry_provider(run_id: str) -> str:
    from core.runtime.db_core import connect
    with connect() as conn:
        row = conn.execute(
            "SELECT g.provider FROM agent_runs r JOIN agent_registry g "
            "ON g.agent_id = r.agent_id WHERE r.run_id=?", (run_id,)).fetchone()
    return str(row["provider"] or "") if row is not None else ""


def _doem_native(
    conn: Any, assignment_id: str, run: dict[str, Any], payload: dict[str, Any],
    kald: list[dict[str, Any]], tekst: str, changed_files: list[str] | None = None,
) -> dict[str, Any]:
    """Spørg den eksisterende dommer og gem dommen på runnet, så udfaldet bærer den."""
    from core.services import delivery_verdict as dv

    a = conn.execute("SELECT goal, expected_result FROM agent_assignments "
                     "WHERE assignment_id=?", (assignment_id,)).fetchone()
    mandat = str(a["goal"] or "")
    if a["expected_result"]:
        mandat += f"\n\nForventet leverance: {a['expected_result']}"
    laest = [{"tool": k["tool_name"], "path": str(k["arguments_json"] or "")[:200],
              "excerpt": str(k["result_preview"] or ""), "verified": k["status"] == "ok"}
             for k in kald if k["status"] in ("ok", "error")]
    # stream_parsed=False: native bogfører ingen testidentiteter, så fraværet af
    # testudfald må ikke læses som «ingen tests blev kørt».
    evidens = dv.gather_delivery_evidence(
        mandate=mandat, provider=str(run["provider"] or ""), model=str(run["model"] or ""),
        delivery_text=tekst, changed_files=list(changed_files or []), files_measured=True,
        read_evidence=laest[-6:], stream_parsed=False)
    dom = dv.judge_delivery(evidens)
    payload = dict(payload,
                   delivery_verdict=str(dom.get("verdict") or dv.UNVERIFIABLE),
                   delivery_action=str(dom.get("action") or "investigate"),
                   delivery_reason=str(dom.get("reason") or "")[:200])
    conn.execute("UPDATE agent_runs SET output_payload_json=? WHERE run_id=?",
                 (json.dumps(payload), run["run_id"]))
    conn.commit()
    return payload
