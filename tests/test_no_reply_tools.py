"""no_reply — det terminale stilheds-udfald. Reglen: stilhed kræver et spor.

Målt 10/12-2026: værktøjet fandtes ikke i koden (kun som design). Disse tests
dækker de tre halvdele der gør det ærligt:

1. **Værktøjet** (`core/tools/no_reply_tools.py`): validering, fail-closed, og
   at det arver `spring_er_garanteret` i stedet for at opfinde sin egen regel.
2. **Strukturen** (`_no_reply_udfald` i `agentic_execution.py`): stilhed er kun
   terminal når der ikke er leveret tekst, intet tidligere arbejde i turen, og
   kaldet står alene i sin batch.
3. **Grebet i den lane produktionen faktisk kører** (`_no_reply_terminal` i
   `visible_runs.py`): `execute_agentic` kaldes aldrig af den synlige tur, så
   reglerne bor nu i én delt funktion — med en AST-vagt der kræver at
   `_stream_visible_run` kalder den, og at den inline blok ikke genopstår.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest


# ── Værktøjet ─────────────────────────────────────────────────────────────


def _args(**over):
    base = {
        "reason": "acknowledgement",
        "reaction": "🙂",
        "_runtime_session_id": "chat-test",
        "_runtime_user_id": "u1",
    }
    base.update(over)
    return base


@pytest.fixture
def stubbet(monkeypatch):
    """Isolér værktøjet fra DB og præferencer — men lad REGLEN være ægte."""
    from core.tools import no_reply_tools as m

    monkeypatch.setattr(m, "_nyeste_brugerbesked", lambda sid: "msg-1")

    from core.services import reply_decision as rd

    monkeypatch.setattr(rd, "reaktion_er_tillaadt", lambda uid: True)
    # `spring_er_garanteret` er den vedtagne regel — den stubber vi IKKE.

    from core.services import message_feedback as mf

    monkeypatch.setattr(
        mf, "registrer_jarvis_reaktion",
        lambda **kw: {"status": "ok", "reaction": kw.get("reaction")},
    )

    # De to kilder til «uafsluttet» stubbes TOMME, så de øvrige tests ikke
    # læser husets rigtige godkendelseskort og åbne side-opgaver. Reglen selv
    # (at et fund afviser) er ægte — de fire scenarier nedenfor måler den.
    from core.services import side_tasks as st
    from core.services import visible_runs as vr

    monkeypatch.setattr(vr, "godkendelser_nu", lambda: {})
    monkeypatch.setattr(st, "list_open", lambda: [])
    return m


def test_ugyldig_grund_er_fail_closed(stubbet):
    res = stubbet._exec_no_reply(_args(reason="fordi"))
    assert res["status"] == "error"
    assert res["error"] == "ugyldig_grund"


def test_ugyldig_reaktion_afvises(stubbet):
    res = stubbet._exec_no_reply(_args(reaction="ikke-et-emoji"))
    assert res["status"] == "error"
    assert res["error"] == "ugyldig_reaktion"


def test_uden_session_tier_den_ikke(stubbet):
    res = stubbet._exec_no_reply(_args(_runtime_session_id=""))
    assert res["status"] == "error"
    assert res["error"] == "ingen_session"


def test_gyldigt_kald_tier_med_registreret_spor(stubbet):
    res = stubbet._exec_no_reply(_args())
    assert res["status"] == "ok"
    assert res["kind"] == "no_reply"
    assert res["tie"] is True
    assert res["reaction_registered"] is True
    assert res["message_id"] == "msg-1"


def test_uden_reaktion_tier_den_ikke(stubbet):
    """Stilhed uden spor er det hul `spring_er_garanteret` lukker."""
    res = stubbet._exec_no_reply(_args(reaction=""))
    assert res["status"] == "error"
    assert res["error"] == "intet_spor"


def test_reaktioner_slaaet_fra_tier_uden_emoji(stubbet, monkeypatch):
    """Fravalget gælder GESTUSSEN, ikke svaret (reply_decision docstring).

    Har brugeren slået reaktioner fra, må turen godt tie — men uden at der
    registreres et emoji. Det er `spring_er_garanteret`s dokumenterede
    kontrakt: de har bedt om at der ikke nikkes, ikke om at der ikke svares.
    """
    from core.services import reply_decision as rd

    monkeypatch.setattr(rd, "reaktion_er_tillaadt", lambda uid: False)
    res = stubbet._exec_no_reply(_args())
    assert res["status"] == "ok"
    assert res["tie"] is True
    assert res["reaction_registered"] is False


def test_reaktion_der_ikke_landede_giver_svar(stubbet, monkeypatch):
    from core.services import message_feedback as mf

    monkeypatch.setattr(
        mf, "registrer_jarvis_reaktion",
        lambda **kw: {"status": "error", "error": "beskeden er ikke brugerens"},
    )
    res = stubbet._exec_no_reply(_args())
    assert res["status"] == "error"
    assert res["error"] == "intet_spor"


# ── Strukturen i execute_agentic ──────────────────────────────────────────


def _kald(navn="no_reply"):
    return SimpleNamespace(name=navn, call_id="c1", arguments={})


def _resultat(output):
    return SimpleNamespace(output=output)


def test_udfald_kraever_eneste_kald_og_intet_arbejde():
    from core.services.agentic_execution import _no_reply_udfald

    ok = {"status": "ok", "kind": "no_reply", "tie": True,
          "reason": "acknowledgement", "reaction": "🙂",
          "reaction_registered": True, "message_id": "m1"}
    # Kaldet selv ligger allerede i prior_results (appendet før dette punkt).
    ud = _no_reply_udfald(
        _kald(), _resultat(ok), text_parts=[], prior_results=[None], batch_size=1,
    )
    assert ud is not None and ud["reaction"] == "🙂"


def test_udfald_afvises_naar_der_er_tekst():
    from core.services.agentic_execution import _no_reply_udfald

    ok = {"status": "ok", "tie": True, "reaction": "🙂"}
    assert _no_reply_udfald(
        _kald(), _resultat(ok), text_parts=["noget skrevet"],
        prior_results=[None], batch_size=1,
    ) is None


def test_udfald_afvises_naar_turen_har_arbejdet():
    from core.services.agentic_execution import _no_reply_udfald

    ok = {"status": "ok", "tie": True, "reaction": "🙂"}
    assert _no_reply_udfald(
        _kald(), _resultat(ok), text_parts=[],
        prior_results=[None, None], batch_size=1,
    ) is None


def test_udfald_afvises_naar_kaldet_deler_batch():
    from core.services.agentic_execution import _no_reply_udfald

    ok = {"status": "ok", "tie": True, "reaction": "🙂"}
    assert _no_reply_udfald(
        _kald(), _resultat(ok), text_parts=[],
        prior_results=[None], batch_size=2,
    ) is None


def test_udfald_afvises_naar_vaerktoejet_fejlede():
    from core.services.agentic_execution import _no_reply_udfald

    assert _no_reply_udfald(
        _kald(), _resultat({"status": "error", "error": "intet_spor"}),
        text_parts=[], prior_results=[None], batch_size=1,
    ) is None


def test_andet_vaerktoej_er_aldrig_no_reply():
    from core.services.agentic_execution import _no_reply_udfald

    ok = {"status": "ok", "tie": True, "reaction": "🙂"}
    assert _no_reply_udfald(
        _kald("bash"), _resultat(ok), text_parts=[],
        prior_results=[None], batch_size=1,
    ) is None


# ── Terminal klassificering (10/12-2026) ────────────────────────────────────
# Målt: `no-reply` faldt igennem til `is_recoverable_exit_reason` → True, og
# turen blev genoptaget automatisk. Stilhed er et bevidst valg, ikke en
# afbrydelse — den må ikke starte turen igen.


def test_no_reply_er_ikke_genoptagelig():
    from core.services.visible_terminal_policy import is_recoverable_exit_reason

    assert is_recoverable_exit_reason("no-reply") is False


def test_no_reply_lukkes_som_completed_uden_genoptagelse():
    from core.services.visible_terminal_policy import (
        TerminalEvidence, TerminalState, classify_terminal,
    )

    dom = classify_terminal(TerminalEvidence(exit_reason="no-reply"))
    assert dom.state is TerminalState.COMPLETED
    assert dom.should_continue is False


# ── Grebet i den visible-lane produktionen faktisk kører (10/12-2026) ──────
# `execute_agentic` importeres i `visible_runs.py` med F401 og kaldes ALDRIG —
# den faktiske tur kører `_stream_visible_run`. Grebet sad derfor et sted
# produktionen ikke ramte, og reglerne stod i to kopier med forskellig styrke.
# De bor nu i `_no_reply_terminal`, og testene her bruger de rå former
# `run_tool_batch` faktisk lægger i `out["results"]`.


def _batch_resultat(navn="no_reply", **result):
    base = {
        "status": "ok", "kind": "no_reply", "tie": True,
        "reason": "acknowledgement", "reaction": "🙂",
        "reaction_registered": True, "message_id": "m1",
    }
    base.update(result)
    return {
        "tool_name": navn, "arguments": {}, "result": base,
        "result_text": "", "status": "ok",
    }


def test_visible_grebet_tier_paa_et_enkeltstaaende_kald():
    from core.services.visible_runs import _no_reply_terminal

    ud = _no_reply_terminal([_batch_resultat()], [], batch_size=1)
    assert ud is not None
    assert ud["reason"] == "acknowledgement"
    assert ud["reaction"] == "🙂"
    assert ud["message_id"] == "m1"


def test_visible_grebet_afvises_naar_der_er_tekst():
    """Er der tekst i runden, er det ikke stilhed — turen svarer normalt."""
    from core.services.visible_runs import _no_reply_terminal

    assert _no_reply_terminal([_batch_resultat()], ["et svar"], batch_size=1) is None


def test_visible_grebet_afvises_naar_kaldet_deler_batch():
    """Divergensen der blev rettet: `no_reply` sammen med `bash` tav her og
    svarede i `execute_agentic`. Samme værktøj må ikke have to kontrakter."""
    from core.services.visible_runs import _no_reply_terminal

    batch = [_batch_resultat(), {"tool_name": "bash", "result": {"status": "ok"}}]
    assert _no_reply_terminal(batch, [], batch_size=2) is None


def test_visible_grebet_afvises_naar_vaerktoejet_fejlede():
    from core.services.visible_runs import _no_reply_terminal

    assert _no_reply_terminal(
        [_batch_resultat(status="error", error="intet_spor")], [], batch_size=1,
    ) is None


def test_visible_grebet_afvises_naar_tie_mangler():
    from core.services.visible_runs import _no_reply_terminal

    assert _no_reply_terminal([_batch_resultat(tie=False)], [], batch_size=1) is None


def test_visible_grebet_ignorerer_andre_vaerktoejer():
    from core.services.visible_runs import _no_reply_terminal

    assert _no_reply_terminal([_batch_resultat(navn="bash")], [], batch_size=1) is None


def test_visible_grebet_taaler_tom_batch():
    from core.services.visible_runs import _no_reply_terminal

    assert _no_reply_terminal([], [], batch_size=0) is None
    assert _no_reply_terminal(None, None, batch_size=None) is None


def test_visible_loekken_kalder_grebet():
    """Strukturel vagt — AST, ikke grep.

    Fejlformen der blev fanget 10/12-2026 var et greb i en funktion
    produktionen aldrig kalder. Vagtens krav er derfor ikke at strengen findes
    i filen, men at kaldet står i `_stream_visible_run`s krop.
    """
    import ast
    import pathlib

    sti = pathlib.Path(__file__).resolve().parents[1] / "core/services/visible_runs.py"
    trae = ast.parse(sti.read_text(encoding="utf-8"))

    krop = None
    for node in ast.walk(trae):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == "_stream_visible_run":
            krop = node
            break
    assert krop is not None, "_stream_visible_run findes ikke"

    kaldt = [
        n for n in ast.walk(krop)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == "_no_reply_terminal"
    ]
    assert kaldt, "_stream_visible_run kalder ikke _no_reply_terminal"


def test_visible_grebet_er_ikke_laengere_inline_i_loekken():
    """Den inline blok må ikke genopstå ved siden af kaldet: to kopier af
    reglen er præcis hvordan de gled fra hinanden første gang.

    Kendetegnet er ikke variabelnavnet — kaldets eget resultat hedder stadig
    `_nr_hit` — men at løkken selv SAMMENLIGNER med strengen `"no_reply"`.
    Det gjorde den inline blok; kaldet gør det ikke.

    Værnets form er præcis med vilje: kun `ast.Compare` rammes. Løkken må
    gerne BÆRE navnet som værdi — `system_event` sender `kind: "no_reply"`
    til klienten — for det er en erklæring, ikke en anden kopi af reglen.
    Rettet 10/12-2026 efter at vagten ellers fældede den legitime udsendelse.
    """
    import ast
    import pathlib

    sti = pathlib.Path(__file__).resolve().parents[1] / "core/services/visible_runs.py"
    trae = ast.parse(sti.read_text(encoding="utf-8"))

    def _er_no_reply_konstant(n: ast.AST) -> bool:
        return isinstance(n, ast.Constant) and n.value == "no_reply"

    for node in ast.walk(trae):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == "_stream_visible_run":
            for indre in ast.walk(node):
                if isinstance(indre, ast.Compare) and any(
                    _er_no_reply_konstant(o)
                    for o in [indre.left, *indre.comparators]
                ):
                    raise AssertionError(
                        "inline no_reply-sammenligning er genopstået i "
                        f"_stream_visible_run (linje {getattr(indre, 'lineno', '?')})"
                    )


# ── Fjerde betingelse: intet uafsluttet i sessionen ───────────────────────
#
# Spec 2026-12-10 (del B): no_reply må kun bruges når der hverken ligger et
# ventende godkendelseskort eller en åben opgave i sessionen. Uden den kunne
# turen tie mens Bjørn sad og ventede på svar — og stilhed dér er at efterlade
# ham, ikke en gestus. Alle fem nedenfor er fail-closed-scenarier.


def test_ventende_approval_i_sessionen_afviser(stubbet, monkeypatch):
    from core.services import visible_runs as vr

    monkeypatch.setattr(vr, "godkendelser_nu", lambda: {
        "approval-1": {"session_id": "chat-test", "tool_name": "bash"},
    })
    res = stubbet._exec_no_reply(_args())
    assert res["status"] == "error"
    assert res["error"] == "ventende_approval"


def test_approval_i_en_anden_session_blokerer_ikke(stubbet, monkeypatch):
    """Kortet hører til en anden samtale — så venter der ikke NOGEN her."""
    from core.services import visible_runs as vr

    monkeypatch.setattr(vr, "godkendelser_nu", lambda: {
        "approval-1": {"session_id": "en-helt-anden-session"},
    })
    res = stubbet._exec_no_reply(_args())
    assert res["status"] == "ok"


def test_aaben_opgave_i_sessionen_afviser(stubbet, monkeypatch):
    from core.services import side_tasks as st

    monkeypatch.setattr(st, "list_open", lambda: [
        {"side_task_id": "side-1", "session_id": "chat-test", "status": "running"},
    ])
    res = stubbet._exec_no_reply(_args())
    assert res["status"] == "error"
    assert res["error"] == "aaben_opgave"


def test_laesefejl_paa_kilderne_er_fail_closed(stubbet, monkeypatch):
    """Kan vi ikke afgøre om noget er uafsluttet, svarer turen."""
    from core.services import visible_runs as vr

    def _braek():
        raise RuntimeError("disken er væk")

    monkeypatch.setattr(vr, "godkendelser_nu", _braek)
    res = stubbet._exec_no_reply(_args())
    assert res["status"] == "error"
    assert res["error"] == "ukendt_tilstand"


def test_reaktion_registreres_ikke_naar_kaldet_afvises(stubbet, monkeypatch):
    """En afvist stilhed må ikke efterlade et emoji på beskeden.

    Rækkefølgen ER reglen: valideringen sker før `registrer_jarvis_reaktion`.
    Blev reaktionen sat først, ville et afvist kald efterlade et spor der ligner
    en gennemført stilhed — og så kunne turen ikke engang ses at være afvist.
    """
    from core.services import message_feedback as mf
    from core.services import visible_runs as vr

    kaldt: list[dict] = []
    monkeypatch.setattr(vr, "godkendelser_nu", lambda: {
        "approval-1": {"session_id": "chat-test"},
    })
    monkeypatch.setattr(
        mf, "registrer_jarvis_reaktion",
        lambda **kw: kaldt.append(kw) or {"status": "ok"},
    )
    res = stubbet._exec_no_reply(_args())
    assert res["status"] == "error"
    assert kaldt == []
