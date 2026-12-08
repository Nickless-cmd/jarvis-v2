"""PT-004: broen mellem sandkassen og værts-gatewayen.

Kravene der testes her er de tre der gør PTC sikkert at bruge:

* kun det programmet eksplicit giver til ``inspect()`` når modellen —
  ``console.log`` og lokale variable bliver i sandkassen;
* en indgående ramme er fjendtlig og genbygges, så et forfalsket felt eller et
  opdigtet call-id ikke kan snige sig ind i et svar;
* værten afgør hvert kald: et afvist kald bliver en fangbar rejection i
  programmet, ikke et svar der ligner succes.
"""
from __future__ import annotations

import json

import pytest

from core.services import ptc_bridge, ptc_runtime


def _dispatch(svar):
    calls = []

    def _call(call):
        calls.append(call)
        if call.tool in svar:
            return ptc_bridge.DispatchResult(True, svar[call.tool])
        return ptc_bridge.DispatchResult(False, error=f"ukendt værktøj: {call.tool}")

    return _call, calls


# ── protokollen ────────────────────────────────────────────────────────
def test_kun_inspicerede_vaerdier_naar_modellen():
    """console.log og lokale variable må ikke dukke op i det modellen ser."""
    dispatch, calls = _dispatch({"echo": {"ok": True}})
    execution = ptc_runtime.execute(
        'const s = await tools.echo({a: 1});\n'
        'const hemmelig = "INTERMEDIATE-SECRET";\n'
        'console.log("STDOUT-NOISE", hemmelig);\n'
        'inspect(s);\n',
        bindings=["echo"], dispatch=dispatch,
    )
    assert execution.result["status"] == "ok"
    assert execution.inspected == ({"ok": True},)
    assert execution.stdout_bytes > 0
    samlet = json.dumps(list(execution.inspected))
    assert "INTERMEDIATE-SECRET" not in samlet
    assert "STDOUT-NOISE" not in samlet
    assert len(calls) == 1


def test_vaertens_afvisning_bliver_en_fangbar_rejection():
    """Et afvist kald må ikke ligne et svar programmet kan bruge."""
    dispatch, _ = _dispatch({})
    execution = ptc_runtime.execute(
        'try { await tools.forbudt({}); inspect("NO-REJECT"); }\n'
        'catch (e) { inspect("afvist: " + e.message); }\n',
        bindings=["forbudt"], dispatch=dispatch,
    )
    assert execution.result["status"] == "ok"
    assert execution.inspected[0].startswith("afvist: ukendt værktøj")


def test_svar_kan_vaere_et_objekt_og_et_tal():
    """Lossless JSON begge veje — også når svaret bruges i beregning."""
    dispatch, _ = _dispatch({"tal": 41})
    execution = ptc_runtime.execute(
        "const n = await tools.tal({});\ninspect(n + 1);\n",
        bindings=["tal"], dispatch=dispatch,
    )
    assert execution.inspected == (42,)


def test_uden_dispatch_er_der_ingen_bindinger():
    """Den oprindelige overflade må ikke ændre sig: uden dispatch kaldes intet."""
    execution = ptc_runtime.execute("inspect(1 + 1);")
    assert execution.result["status"] == "ok"
    assert execution.inspected == (2,)
    assert execution.bridge is None


def test_dispatch_uden_bindinger_afvises_foer_koersel():
    """En bro uden autoriserede navne ville være en tom tilladelse."""
    execution = ptc_runtime.execute(
        "inspect(1);", bindings=[], dispatch=lambda call: ptc_bridge.DispatchResult(True, 1))
    assert execution.result["status"] == "denied"
    assert execution.bridge is None


# ── fjendtlig input ────────────────────────────────────────────────────
def test_forfalsket_ekstrafelt_folger_ikke_med():
    """Rammen genbygges: et felt værten ikke kender må ikke overleve."""
    frame = ptc_bridge.parse_frame(
        b'{"call": 3, "tool": "read_file", "arguments": {"path": "/x"}, "grants": ["alt"]}')
    assert frame == {"kind": "call", "call_id": 3, "tool": "read_file",
                     "arguments": {"path": "/x"}}
    assert "grants" not in frame


@pytest.mark.parametrize("line", [
    b'{"call": 0, "tool": "x", "arguments": {}}',      # id 0 findes ikke
    b'{"call": -1, "tool": "x", "arguments": {}}',     # negativt id
    b'{"call": 1.5, "tool": "x", "arguments": {}}',    # ikke heltal
    b'{"call": true, "tool": "x", "arguments": {}}',   # bool er ikke et id
    b'{"call": 1, "tool": "", "arguments": {}}',       # intet værktøjsnavn
    b'{"call": 1, "tool": "x", "arguments": []}',      # argumenter skal vaere objekt
    b'{"ukendt": 1}',                                   # ukendt rammetype
    b'[1, 2, 3]',                                       # ikke et objekt
    b'ikke json',
])
def test_ugyldige_rammer_kastes(line):
    with pytest.raises(ptc_bridge.FrameError):
        ptc_bridge.parse_frame(line)


def test_ukendt_done_kind_giver_ingen_kind():
    """``done.error.kind`` må kun vaere en af de kendte — ellers er den tom."""
    frame = ptc_bridge.parse_frame(b'{"done": true, "error": {"kind": "opdigtet"}}')
    assert frame == {"kind": "done", "error_kind": ""}


def test_svaret_indeholder_kun_reply_og_resultat():
    """Intet fra kaldet lækker med tilbage i svaret."""
    data = ptc_bridge.encode_reply(7, ptc_bridge.DispatchResult(True, {"a": 1}))
    assert json.loads(data) == {"reply": 7, "ok": True, "value": {"a": 1}}
    fejl = json.loads(ptc_bridge.encode_reply(8, ptc_bridge.DispatchResult(False, error="nej")))
    assert fejl == {"reply": 8, "ok": False, "error": "nej"}


# ── grænser ────────────────────────────────────────────────────────────
def test_kald_ud_over_loftet_afvises_og_taelles():
    """Loftet gælder uanset hvad programmet selv prøver."""
    outcome = ptc_bridge.BridgeOutcome()
    dispatch, calls = _dispatch({"echo": 1})
    svar = b""
    for index in range(ptc_bridge.MAX_CALLS + 2):
        line = json.dumps({"call": index + 1, "tool": "echo", "arguments": {}}).encode()
        keep, reply = ptc_bridge._handle_line(line, dispatch, outcome, None)
        assert keep is False
        svar += reply
    assert len(calls) == ptc_bridge.MAX_CALLS
    assert outcome.refused == 2
    assert b"loftet" in svar


def test_afbrudt_koersel_svarer_nej_uden_at_kalde_vaerktoejet():
    """Cancellation skal stoppe FØR sideeffekten, ikke efter."""
    outcome = ptc_bridge.BridgeOutcome()
    dispatch, calls = _dispatch({"echo": 1})
    line = json.dumps({"call": 1, "tool": "echo", "arguments": {}}).encode()
    keep, reply = ptc_bridge._handle_line(line, dispatch, outcome, lambda: True)
    assert keep is False
    assert calls == []
    assert outcome.cancelled is True
    assert json.loads(reply)["ok"] is False


def test_ugyldig_ramme_draber_ikke_koerslen_men_registreres():
    """En forfalsket linje kasseres med en navngivet grund — aldrig tavst."""
    outcome = ptc_bridge.BridgeOutcome()
    dispatch, calls = _dispatch({"echo": 1})
    keep, reply = ptc_bridge._handle_line(b'{"call": "x"}', dispatch, outcome, None)
    assert keep is True
    assert reply == b""
    assert calls == []
    assert outcome.dropped and "call-id" in outcome.dropped[0]
