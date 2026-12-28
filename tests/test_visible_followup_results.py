"""Runde-resultater → ToolResult. Udskilt fra visible_runs.py 18/9-2026."""
from __future__ import annotations

import json

from core.services.visible_followup_results import med_react_nudge, to_followup_results


def _kald(*navne: str) -> list[dict]:
    return [{"id": f"c{i}", "name": n} for i, n in enumerate(navne)]


def test_status_foelger_med() -> None:
    r = to_followup_results(_kald("bash"), [{"tool_name": "bash", "status": "error", "result_text": "x"}], {})
    assert r[0].status == "error"


def test_et_kald_der_aldrig_blev_koert_er_ikke_lykkedes() -> None:
    # Loftet for vaerktoejskald i en runde naaet: kaldet fik intet resultat.
    r = to_followup_results(_kald("bash", "read_file"), [{"tool_name": "bash", "status": "ok", "result_text": "ok"}], {})
    assert r[1].status == "error"
    assert "not executed" in r[1].content


def test_tomt_output_er_ikke_en_fejl() -> None:
    r = to_followup_results(_kald("bash"), [{"tool_name": "bash", "status": "ok", "result_text": ""}], {})
    assert r[0].status == "ok"
    assert "no output" in r[0].content


def test_opsloeste_tekster_vinder() -> None:
    r = to_followup_results(_kald("bash"), [{"tool_name": "bash", "status": "ok", "result_text": "raa"}], {0: "opsloest"})
    assert r[0].content.startswith("opsloest")


def test_data_laget_er_rent_og_nudgen_ligger_kun_i_prompt_kopien() -> None:
    """Nudgen er en INSTRUKS til modellen — den maa ikke persisteres.

    Maalt 16/10-2026: nudgen blev skrevet ind i den gemte turs
    `tool_result.content` (besked 198525, position 2630). En JSON-streng med
    nudgen haeftet paa er UGYLDIG JSON, saa enhver laeser der parser blokken
    fejlede — mobilens spoergsmaals-kort døde, og tre klienter kompenserede
    hver for sig med samme regex. Kilden skal vaere ren.
    """
    raa = to_followup_results(
        _kald("a", "b"),
        [{"tool_name": "a", "status": "ok", "result_text": "1"},
         {"tool_name": "b", "status": "error", "result_text": "2"}], {})
    # Data-laget: rent, ingen nudge nogen steder.
    assert "⟳" not in raa[0].content
    assert "⟳" not in raa[1].content
    # Prompt-kopien: nudgen paa det SIDSTE, og kun der.
    kopi = med_react_nudge(raa)
    assert "⟳" not in kopi[0].content
    assert "⟳" in kopi[1].content
    # Omskrivningen af det sidste resultat maa ikke tabe udfaldet.
    assert kopi[1].status == "error"
    # Den raa liste er urørt — kopien skriver ikke i den.
    assert raa[1].content == "2"


def test_et_json_resultat_er_stadig_gyldig_json_efter_data_laget() -> None:
    """Symptomet der udloeste fixet, som test.

    Spoergsmaals-kortet i mobilen døde, fordi `tool_result.content` var en
    JSON-streng med nudgen haeftet paa. Efter fixet skal data-laget levere
    den urørt — saa enhver laeser kan parse den.
    """
    payload = json.dumps(
        {"kind": "pause_and_ask", "question": "Hvilken?", "options": ["a", "b"]}
    )
    raa = to_followup_results(
        _kald("pause_and_ask"),
        [{"tool_name": "pause_and_ask", "status": "ok", "result_text": payload}],
        {},
    )
    # Kaster hvis nudgen ligger i data-laget.
    assert json.loads(raa[0].content)["kind"] == "pause_and_ask"


def test_billede_kun_fra_et_dict() -> None:
    r = to_followup_results(_kald("se"), [{"tool_name": "se", "status": "ok", "result_text": "x",
                                           "result": {"image_data_url": "data:image/png;base64,AA"}}], {})
    assert r[0].image_data_url.startswith("data:image")
    # Et resultat der er en streng kastede foer.
    r = to_followup_results(_kald("se"), [{"tool_name": "se", "status": "ok", "result_text": "x", "result": "tekst"}], {})
    assert r[0].image_data_url == ""


def test_presentation_pilot_keeps_model_access_to_authorized_result(monkeypatch):
    """Præsentationsflaget styrer klienten — ikke modellens adgang til resultatet."""
    from core.services import tool_client_projection
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    source = to_followup_results(
        _kald('unknown', 'failed'),
        [{'tool_name': 'unknown', 'status': 'ok', 'result_text': 'AUTHORIZED_SENTINEL',
          'result': {'image_data_url': 'data:image/png;base64,AA'}},
         {'tool_name': 'failed', 'status': 'error', 'result_text': 'AUTHORIZED_SENTINEL'}], {})
    prompt = med_react_nudge(source)
    assert all('AUTHORIZED_SENTINEL' in item.content for item in prompt)
    assert prompt[0].image_data_url == 'data:image/png;base64,AA'


def test_prompt_copy_never_carries_a_presentation_card(monkeypatch):
    from core.services import tool_client_projection, registered_tool_cards
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    monkeypatch.setattr(registered_tool_cards, 'verify_card', lambda card, **kw: False)
    source = to_followup_results(_kald('list_my_routines'), [{
        'tool_name': 'list_my_routines', 'status': 'ok', 'result_text': 'AUTHORIZED_SENTINEL',
        '_registered_card': {'tool': 'list_my_routines', 'text': 'SECRET', 'session_id': 's'},
    }], {})
    prompt = med_react_nudge(source)
    assert 'AUTHORIZED_SENTINEL' in prompt[0].content
    assert prompt[0].client_card is None


def test_model_projection_off_preserves_existing_model_content(monkeypatch):
    from core.services import tool_client_projection
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: False)
    source = to_followup_results(_kald('unknown'), [{
        'tool_name': 'unknown', 'status': 'ok', 'result_text': 'legacy value',
        'result': {'image_data_url': 'data:image/png;base64,AA'},
    }], {})
    prompt = med_react_nudge(source)
    assert prompt[0].content.startswith('legacy value')
    assert prompt[0].image_data_url == 'data:image/png;base64,AA'


def test_source_evidence_stays_outside_the_prompt(monkeypatch):
    from core.services import tool_client_projection
    from core.services.visible_followup_events import ToolResult
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    source = {'proof': 'SOURCE_PROOF_SENTINEL'}
    original = ToolResult(tool_call_id='call', tool_name='list_my_routines',
                          content='AUTHORIZED_RESULT_SENTINEL', source_ref=source)
    result = med_react_nudge([original])[0]
    assert result.source_ref is source
    assert 'SOURCE_PROOF_SENTINEL' not in result.content
    assert 'SOURCE_PROOF_SENTINEL' not in repr(result)


def test_shell_batch_hint_once_on_last_prompt_result_only_in_code():
    from core.tools.tool_scoping import tool_scope

    results = to_followup_results(_kald("bash", "bash"), [{"status": "ok", "result_text": "ok"}] * 2, {})
    with tool_scope("code"):
        model = med_react_nudge(results)
        assert model[0].content == "ok"
        assert model[1].content.count("await tools.bash") == 1
        assert "Promise.allSettled" in model[1].content
    with tool_scope("chat"):
        assert "await tools.bash" not in med_react_nudge(results)[-1].content
    assert [r.content for r in results] == ["ok", "ok"]


def test_one_successful_bash_per_code_round_still_gets_script_guidance():
    from core.tools.tool_scoping import tool_scope

    for scope, name, status, expected in (
        ("code", "bash", "ok", True), ("code", "bash", "done", True),
        ("code", "bash", "error", False), ("code", "bash", "approval_needed", False),
        ("chat", "bash", "ok", False), ("code", "run_code", "ok", False),
    ):
        with tool_scope(scope):
            raw = to_followup_results(_kald(name), [{"status": status, "result_text": "ok"}], {})
            model = med_react_nudge(raw)[0]
            assert ("await tools.bash" in model.content) is expected
            if expected:
                assert "one Python script via bash" not in model.content
                assert "one at a time" in model.content and "if listed" in model.content
                assert "bash_read" in model.content and "when listed" in model.content
                assert "Keep writes and approvals separate" in model.content
            assert raw[0].content == "ok" and model.status == status
