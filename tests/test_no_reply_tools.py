"""no_reply — det terminale stilheds-udfald. Reglen: stilhed kræver et spor.

Målt 10/12-2026: værktøjet fandtes ikke i koden (kun som design). Disse tests
dækker de to halvdele der gør det ærligt:

1. **Værktøjet** (`core/tools/no_reply_tools.py`): validering, fail-closed, og
   at det arver `spring_er_garanteret` i stedet for at opfinde sin egen regel.
2. **Strukturen** (`_no_reply_udfald` i `agentic_execution.py`): stilhed er kun
   terminal når der ikke er leveret tekst, intet tidligere arbejde i turen, og
   kaldet står alene i sin batch.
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
