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


# ── tabsfri serialisering og deterministiske fejlsvar ──────────────────
@pytest.mark.parametrize(
    "bad_value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        -0.0,
        2**53,
        2**53 + 1,
        -(2**53),
        -(2**53 + 1),
        {"nested": [1, float("nan")]},
        {"nested": -0.0},
        {"nested": 2**53 + 1},
        {1, 2},
        b"raw-bytes",
        "\ud800",
        {1: "ikke-streng-noegle"},
    ],
)
def test_encode_reply_afviser_tabende_eller_ugyldige_vaerdier_deterministisk(bad_value):
    """Ikke-endelige tal, -0, heltal over 2^53-1 og ikke-JSON giver et gyldigt fejlsvar."""
    data = ptc_bridge.encode_reply(12, ptc_bridge.DispatchResult(True, bad_value))
    assert data.endswith(b"\n")
    parsed = json.loads(
        data.decode("utf-8"),
        parse_constant=lambda c: (_ for _ in ()).throw(AssertionError(f"ugyldig konstant: {c}")),
    )
    assert parsed["reply"] == 12
    assert parsed["ok"] is False
    assert isinstance(parsed["error"], str) and parsed["error"]


def test_encode_reply_afviser_cirkulaer_reference_men_tillader_delt_dag():
    """Cirkulære strukturer giver fejlsvar; delte ikke-cykliske objekter må gå igennem."""
    cyc: list = []
    cyc.append(cyc)
    err_reply = json.loads(ptc_bridge.encode_reply(3, ptc_bridge.DispatchResult(True, cyc)))
    assert err_reply["reply"] == 3 and err_reply["ok"] is False

    shared = {"x": 2**53 - 1, "neg": -(2**53 - 1), "zero": 0.0}
    ok_reply = json.loads(
        ptc_bridge.encode_reply(4, ptc_bridge.DispatchResult(True, [shared, shared]))
    )
    assert ok_reply == {"reply": 4, "ok": True, "value": [shared, shared]}


def test_nan_i_vaertssvar_giver_fangbar_rejection_og_haenger_ikke():
    """Et værktøj der returnerer NaN må ikke hænge sandkassen til timeout."""
    dispatch, calls = _dispatch({"bad": {"x": float("nan")}})
    execution = ptc_runtime.execute(
        'try { await tools.bad({}); inspect("NO-REJECT"); }\n'
        'catch (e) { inspect("fejl: " + e.message); }\n',
        limits=ptc_runtime.Limits(timeout_s=5.0),
        bindings=["bad"],
        dispatch=dispatch,
    )
    assert execution.result["status"] == "ok"
    assert len(calls) == 1
    assert execution.inspected and execution.inspected[0].startswith("fejl:")
    assert execution.bridge is not None
    assert execution.bridge.replies and execution.bridge.replies[0].ok is False


@pytest.mark.parametrize(
    "line,expected_id",
    [
        (b'{"call": 9, "tool": "", "arguments": {}}', 9),
        (b'{"call": 10, "tool": "x", "arguments": [1, 2]}', 10),
        (b'{"call": 11, "tool": "x", "arguments": {"v": NaN}}', 11),
        (b'{"call": 12, "tool": "x", "arguments": {"v": Infinity}}', 12),
        (b'{"call": 13, "tool": "x", "arguments": {"v": -0}}', 13),
        (b'{"call": 14, "tool": "x", "arguments": {"v": -0.0}}', 14),
        (b'{"call": 15, "tool": "x", "arguments": {"v": 9007199254740992}}', 15),
        (b'{"call": 16, "broken": [}', 16),
    ],
)
def test_ugyldig_ramme_med_gyldigt_id_faar_fejlsvar(line, expected_id):
    """En ugyldig call-ramme med gyldigt id må aldrig efterlade promiset hængende."""
    outcome = ptc_bridge.BridgeOutcome()
    dispatch, calls = _dispatch({"x": 1})
    keep, reply = ptc_bridge._handle_line(line, dispatch, outcome, None)
    assert keep is False
    assert calls == []
    assert outcome.dropped
    parsed = json.loads(reply.decode("utf-8"))
    assert parsed["reply"] == expected_id
    assert parsed["ok"] is False
    assert isinstance(parsed["error"], str) and parsed["error"]


@pytest.mark.parametrize(
    "line",
    [
        b'{"call": NaN, "tool": "x", "arguments": {}}',
        b'{"call": -0, "tool": "x", "arguments": {}}',
        b'{"call": 0, "tool": "x", "arguments": {}}',
        b'{"call": 9007199254740993, "tool": "x", "arguments": {}}',
    ],
)
def test_ugyldig_call_id_ekkoes_aldrig_tilbage(line):
    """En ramme uden gyldigt positivt heltals-id må aldrig få et svar."""
    outcome = ptc_bridge.BridgeOutcome()
    dispatch, calls = _dispatch({"x": 1})
    keep, reply = ptc_bridge._handle_line(line, dispatch, outcome, None)
    assert keep is True
    assert reply == b""
    assert calls == []
    assert outcome.dropped
