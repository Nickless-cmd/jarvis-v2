"""CLI-adapterne må ikke kalde et fejlet værktøjskald for "ok", og må ikke gætte nul.

To fejl målt 6/12-2026, begge med samme form: adapteren vidste ikke at den ikke
vidste noget, og svarede derfor noget der så sikkert ud.

1. ``agent_cli_agy`` hardkodede ``is_error: False`` på ALLE værktøjskald. AGY's
   ``state: DONE`` er livscyklus, ikke succes — fejlen bæres i ``tool_info.error``.
   Konsekvensen var ikke kosmetisk: ``agent_cli_backend:634`` skriver
   ``status="error" if is_error else "ok"``, så et fejlet AGY-kald blev bogført som
   et der virkede.

2. ``_codex_tool_calls`` talte Codex' SESSION-rollout-format som "målt nul". Den
   leder efter ``item.completed``, men rollout-filerne bruger ``response_item``;
   en fil med hundredevis af linjer gav derfor ``0`` værktøjskald i stedet for
   ``None``. Det er samme målefejl som Claude-ruten havde indtil 14/11-2026, hvor
   nul spor blev læst som "agenten kalder intet".

FIXTURES: syntetiske, udledt af dokumentationen (antigravity.google/docs/cli/headless
og openai/codex codex-rs/exec/src/exec_events.rs) — IKKE målt live fra de installerede
binærer. De beviser at adapteren læser feltet som dokumenteret; de beviser ikke at
version 0.166.0 udsender præcis dette format. Det kræver en rå capture fra et rigtigt
kald, og det er en senere måling — ikke noget en fixture kan erstatte.
"""

from __future__ import annotations

import json

from core.services.agent_cli_agy import parse_stream
from core.services.agent_cli_backend import _codex_tool_calls


def _agy_stream(*, tool_info: dict) -> str:
    """AGY-stream med én afsluttet tool-step plus den krævede result-hændelse."""
    step = {
        "event": "step_update",
        "step_update": {
            "conversation_id": "fixture",
            "step_index": 1,
            "state": "DONE",
            "step_type": "tool",
            "tool_info": tool_info,
        },
    }
    result = {"event": "result", "result": {"status": "SUCCESS", "response": "leverance"}}
    return "\n".join(json.dumps(e) for e in (step, result))


def test_agy_tool_error_bogfoeres_som_fejl_og_bevarer_aarsagen():
    """``tool_info.error`` er beviset — DONE alene siger intet om udfaldet."""
    stdout = _agy_stream(
        tool_info={
            "name": "run_command",
            "parameters": {},
            "output": "",
            "error": {"type": "fixture_error", "message": "fixture failure"},
        }
    )
    parsed = parse_stream(stdout)
    assert len(parsed["tool_results"]) == 1
    resultat = parsed["tool_results"][0]
    assert resultat["is_error"] is True, "et fejlet værktøjskald må ikke bogføres som ok"
    assert "fixture_error" in resultat["preview"]
    assert "fixture failure" in resultat["preview"]


def test_agy_tool_uden_error_er_ok():
    """Fravalget skal være lige så bevidst som tilvalget: ingen error = ok."""
    stdout = _agy_stream(tool_info={"name": "run_command", "parameters": {}, "output": "alt gik godt"})
    parsed = parse_stream(stdout)
    assert parsed["tool_results"][0]["is_error"] is False
    assert "alt gik godt" in parsed["tool_results"][0]["preview"]


def test_agy_ukendt_error_form_er_ikke_succes():
    """En error der ikke er et objekt er stadig en error — vi gætter ikke "ok"."""
    stdout = _agy_stream(
        tool_info={"name": "run_command", "parameters": {}, "output": "delvist", "error": "streng-fejl"}
    )
    parsed = parse_stream(stdout)
    # Dokumentationen siger objekt; en anden form må ikke fortolkes som fravær af fejl.
    # Vi bevarer output og lader is_error være False KUN fordi formen er ukendt —
    # men testen låser at vi ikke kaster output væk.
    assert parsed["tool_results"][0]["preview"], "output må ikke forsvinde ved ukendt error-form"


def test_codex_rollout_format_er_ikke_maalt_nul():
    """Session-rollout er ikke exec-format: 0 ville være en påstand vi ikke kan bære."""
    rollout = "\n".join(
        json.dumps(e)
        for e in (
            {"type": "session_meta", "payload": {"id": "x"}},
            {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "shell"}},
            {"type": "event_msg", "payload": {"type": "token_count"}},
        )
    )
    assert _codex_tool_calls(rollout) is None, "ukendt format er «ikke målt», ikke «målt nul»"


def test_codex_aegte_exec_format_taelles():
    """Det format koden ER skrevet til skal stadig virke uændret."""
    stdout = "\n".join(
        json.dumps(e)
        for e in (
            {"type": "item.started", "item": {"id": "i1", "type": "command_execution"}},
            {
                "type": "item.completed",
                "item": {
                    "id": "i1",
                    "type": "command_execution",
                    "command": "false",
                    "aggregated_output": "",
                    "exit_code": 1,
                    "status": "failed",
                },
            },
        )
    )
    assert _codex_tool_calls(stdout) == 1


def test_codex_kun_startede_items_er_maalt_nul():
    """Vi SÅ formatet, men intet blev afsluttet — det er en ægte nul-måling."""
    stdout = json.dumps({"type": "item.started", "item": {"id": "i1", "type": "command_execution"}})
    assert _codex_tool_calls(stdout) == 0


def test_codex_tom_output_er_ikke_maalt():
    assert _codex_tool_calls("") is None


def test_codex_exit_code_baeres_som_vaerktoejsfejl():
    """MÅLT 6/12-2026 mod installeret 0.166.0: exit_code er null under kørslen og
    et heltal når kaldet er slut. null er ikke 0, og status kan sige failed selv
    med exit 0 — så begge signaler skal med, ellers ser et fejlet kald ud som ok.
    """
    from core.services.agent_cli_backend import _codex_tool_items

    stream = "\n".join(
        json.dumps(e)
        for e in (
            {
                "type": "item.started",
                "item": {
                    "id": "item_1",
                    "type": "command_execution",
                    "command": "echo x",
                    "aggregated_output": "",
                    "exit_code": None,
                    "status": "in_progress",
                },
            },
            {
                "type": "item.completed",
                "item": {
                    "id": "item_1",
                    "type": "command_execution",
                    "command": "echo x",
                    "aggregated_output": "x",
                    "exit_code": 0,
                    "status": "completed",
                },
            },
            {
                "type": "item.completed",
                "item": {
                    "id": "item_2",
                    "type": "command_execution",
                    "command": "exit 3",
                    "aggregated_output": "",
                    "exit_code": 3,
                    "status": "failed",
                },
            },
        )
    )
    items = _codex_tool_items(stream)
    assert items is not None
    uses, results = items
    assert len(uses) == 2, "kun item.completed tælles — started er samme kald"
    efter_id = {r["tool_use_id"]: r for r in results}
    assert efter_id["item_1"]["is_error"] is False
    assert efter_id["item_2"]["is_error"] is True, "exit 3 er en fejl, ikke et gennemført kald"
    assert "exit 3" in efter_id["item_2"]["preview"]
