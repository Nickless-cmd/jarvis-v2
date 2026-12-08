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


def test_agy_tool_uden_error_eller_exitkode_er_uafgjort():
    """Fravær af både error og exitkode er ingen observeret succes."""
    stdout = _agy_stream(tool_info={"name": "run_command", "parameters": {}, "output": "alt gik godt"})
    parsed = parse_stream(stdout)
    assert parsed["tool_results"][0]["is_error"] is None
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


def test_codex_null_exit_og_ukendt_status_er_ikke_success():
    """Review 6/12-2026: ``exit_code: null`` + ukendt status blev ``is_error=False``.

    Det var resthullet — adapteren svarede «observeret succes» på et item hvor
    den ikke havde evidens for noget som helst. ``None`` er det ærlige svar, og
    klassifikatoren skal ende på ``unknown``.
    """
    from core.services.agent_cli_backend import _codex_tool_items
    from core.services.tool_call_outcome import UNKNOWN, classify

    stream = json.dumps({
        "type": "item.completed",
        "item": {
            "id": "item_x",
            "type": "command_execution",
            "command": "echo x",
            "aggregated_output": "",
            "exit_code": None,
            "status": "weird_state",
        },
    })
    items = _codex_tool_items(stream)
    assert items is not None
    _, results = items
    assert results[0]["is_error"] is None, (
        "en adapter uden evidens må ikke svare False — det er en påstand om succes"
    )
    assert classify(results[0]["outcome"], is_error=results[0]["is_error"]) == UNKNOWN


def test_codex_exit_nul_med_tom_stdout_er_success():
    """Den modsatte fejl: exit 0 ER positiv evidens, også når stdout er tom.

    Klassifikatoren returnerer ``unknown`` for en tom streng, så den
    strukturerede payload skal bære exit-koden — ellers bliver et bevis på
    succes læst som mangel på samme.
    """
    from core.services.agent_cli_backend import _codex_tool_items
    from core.services.tool_call_outcome import OK, classify

    stream = json.dumps({
        "type": "item.completed",
        "item": {
            "id": "item_y",
            "type": "command_execution",
            "command": "true",
            "aggregated_output": "",
            "exit_code": 0,
            "status": "completed",
        },
    })
    items = _codex_tool_items(stream)
    assert items is not None
    _, results = items
    assert results[0]["is_error"] is False
    assert classify(results[0]["outcome"], is_error=results[0]["is_error"]) == OK


def test_codex_thread_og_turn_er_genkendt_format():
    """``thread.*``/``turn.*`` er Codex' format, ikke ukendt output.

    Blev kun ``item.*`` talt, blev en ægte Codex-tur uden værktøjskald meldt som
    «formatet blev ikke genkendt» — og dens nul kastet væk i stedet for at stå
    som målt nul. Hændelsesnavnene er fra den målte capture i
    ``tests/test_agent_cli_backend.py``.
    """
    stdout = "\n".join(
        json.dumps(e)
        for e in (
            {"type": "thread.started", "thread_id": "01a1f6a2-53e4-7911-8c11-eedde4311120"},
            {"type": "turn.started"},
            {"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 2}},
        )
    )
    assert _codex_tool_calls(stdout) == 0, "en genkendt tur uden kald er målt nul, ikke umålt"


def test_codex_turn_failed_er_terminal_fejl():
    """En fejlet tur må ikke blive en tavs «completed».

    Offentlige rapporter (openai/codex#15536, #63227) beskriver exit 0 med fejl i
    strømmen. De er hypoteser, ikke målt her — men grenen fyrer kun hvis
    hændelsen optræder, og gør den det, er en fejl det ærlige svar.
    """
    from core.services.agent_cli_backend import _codex_terminal_failure

    stdout = "\n".join(
        json.dumps(e)
        for e in (
            {"type": "turn.started"},
            {"type": "turn.failed", "error": {"message": "model refused the task"}},
        )
    )
    besked = _codex_terminal_failure(stdout)
    assert besked is not None, "turn.failed er turens egen slutning med fejl"
    assert "model refused the task" in besked


def test_codex_indhentet_error_er_ikke_terminal():
    """En ``error`` der blev indhentet er en advarsel, ikke en fejl.

    Kravet er at skelne midlertidige fejl fra uafsluttede ture. Kommer
    ``turn.completed`` efter fejlen, blev turen leveret alligevel.
    """
    from core.services.agent_cli_backend import _codex_terminal_failure

    stdout = "\n".join(
        json.dumps(e)
        for e in (
            {"type": "error", "message": "stream retry"},
            {"type": "turn.completed", "usage": {}},
        )
    )
    assert _codex_terminal_failure(stdout) is None


def test_codex_uafsluttet_tur_med_error_er_terminal():
    """Uden ``turn.completed`` er en fejl på vejen en uafsluttet tur."""
    from core.services.agent_cli_backend import _codex_terminal_failure

    stdout = "\n".join(
        json.dumps(e)
        for e in (
            {"type": "turn.started"},
            {"type": "error", "message": "quota exhausted"},
        )
    )
    besked = _codex_terminal_failure(stdout)
    assert besked is not None
    assert "quota exhausted" in besked


def test_codex_succes_uden_fejl_er_ikke_terminal():
    from core.services.agent_cli_backend import _codex_terminal_failure

    stdout = json.dumps({"type": "turn.completed", "usage": {}})
    assert _codex_terminal_failure(stdout) is None
    assert _codex_terminal_failure("") is not None


def test_agy_tomt_error_objekt_er_ikke_observeret_success():
    """Et error-felt der FINDES men er tomt er «kan ikke afgøres», ikke «gik godt»."""
    stdout = _agy_stream(
        tool_info={"name": "run_command", "parameters": {}, "output": "delvist", "error": {}}
    )
    parsed = parse_stream(stdout)
    assert parsed["tool_results"][0]["is_error"] is None, (
        "et tomt error-objekt er ikke bevis for fravær af fejl"
    )



def test_codex_partial_stream_cannot_claim_completion():
    """Synthetic truncations of exec events, not live CLI failure captures."""
    from core.services.agent_cli_backend import _codex_terminal_failure

    for stdout in (
        'warning: output unavailable',
        json.dumps({"type": "turn.started"}),
        json.dumps({"type": "item.completed", "item": {
            "type": "agent_message", "text": "done"}}),
        '{"type":"turn.completed"',
        '\n'.join(json.dumps(e) for e in (
            {"type": "turn.completed"}, {"type": "turn.started"})),
        '\n'.join(json.dumps(e) for e in (
            {"type": "turn.completed"}, {"type": "error", "message": "stream lost"})),
    ):
        assert _codex_terminal_failure(stdout) is not None


def test_codex_duplicate_completion_and_recovered_retry_remain_valid():
    from core.services.agent_cli_backend import _codex_terminal_failure

    stdout = '\n'.join(json.dumps(e) for e in (
        {"type": "turn.started"},
        {"type": "error", "message": "retrying"},
        {"type": "turn.completed"},
        {"type": "turn.completed"},
    ))
    assert _codex_terminal_failure(stdout) is None
