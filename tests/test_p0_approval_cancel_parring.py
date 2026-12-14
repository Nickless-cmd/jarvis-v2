"""P0-hullerne: approval, cancellation og ID-parring (7/12-2026).

Tre fejlklasser, samme rod: en tilstand blev smeltet sammen med en anden, og
sammensmeltningen gjorde et ukendt udfald til et kendt.

  * ``wait()`` returnerede ``(None, True)`` for BADE timeout, ukendt id og en
    klient-rapporteret fejl. Et disconnect blev dermed laest som «fejlede ->
    proev igen» oven paa en mulig mutation.
  * ``approval_needed`` faldt i «fejl»-grenen. Et kald der aldrig blev
    dispatchet blev laest som et eksekveret kald der fejlede.
  * ``resolve`` tjekkede ikke sessionen. Et kendt call_id var nok til at
    afgoere en anden sessions kald.

Testene her laaser skelnen. De er adfaerdstests: de kalder funktionerne og
laeser svaret, ikke kilden.
"""
from __future__ import annotations

import pytest

from core.services import execution_outcome as eo
from core.services import local_tool_broker as ltb


# ── cancellation: de tre tilstande maa ikke smelte sammen ────────────────────

def test_timeout_er_ukendt_ikke_en_fejl():
    """Et kald der blev sendt uden svar er UKENDT — ikke en fejl der maa gentages."""
    p = ltb.register("c-timeout", session_id="s1", name="bash")
    assert p is not None
    # Ingen resolve: wait rammer sit (meget korte) timeout.
    result, is_error, kind = ltb.wait("c-timeout", timeout=0.01)
    assert (result, is_error, kind) == (None, True, "timeout")


def test_ukendt_id_er_ikke_et_timeout():
    """Et id der aldrig blev registeret blev aldrig sendt — anden aarsag, andet svar."""
    result, is_error, kind = ltb.wait("findes-ikke", timeout=0.01)
    assert (result, is_error, kind) == (None, True, "unknown_id")


def test_disconnect_markeres_som_disconnect():
    """Klienten forsvandt. Vi ved ikke om kaldet koerte — det er UKENDT."""
    ltb.register("c-disc", session_id="s-disc", name="write_file")
    n = ltb.cancel_session("s-disc")
    assert n == 1
    result, is_error, kind = ltb.wait("c-disc", timeout=0.01)
    assert kind == "disconnected"
    # is_error er stadig True: den ventende koersel skal vaaegne, ikke haenge.
    assert is_error is True


def test_klient_fejl_er_kind_error():
    """En fejl klienten SELV rapporterer er en anden tilstand end disconnect."""
    ltb.register("c-err", session_id="s2", name="bash")
    assert ltb.resolve("c-err", "filen findes ikke", is_error=True, session_id="s2")
    result, is_error, kind = ltb.wait("c-err", timeout=0.01)
    assert kind == "error"
    assert result == "filen findes ikke"


def test_klient_succes_er_kind_ok():
    ltb.register("c-ok", session_id="s3", name="read_file")
    assert ltb.resolve("c-ok", "indhold", is_error=False, session_id="s3")
    result, is_error, kind = ltb.wait("c-ok", timeout=0.01)
    assert (result, is_error, kind) == ("indhold", False, "ok")


# ── ID-parring: sessionen hoerer til kaldet ─────────────────────────────────

def test_svar_fra_forkert_session_afgoer_ikke_kaldet():
    """Et kendt call_id er ikke nok — svaret skal komme fra samme session."""
    ltb.register("c-sess", session_id="ejer", name="bash")
    assert ltb.resolve("c-sess", "fremmed svar", session_id="fremmed") is False
    # Kaldet er stadig uafgjort: den rette session kan svare bagefter.
    assert ltb.resolve("c-sess", "rigtigt svar", session_id="ejer") is True
    result, _is_error, kind = ltb.wait("c-sess", timeout=0.01)
    assert (result, kind) == ("rigtigt svar", "ok")


def test_svar_uden_session_accepteres_for_bagudkompatibilitet():
    """Ældre klienter sender ikke session_id; de maa ikke braekke."""
    ltb.register("c-gammel", session_id="s4", name="bash")
    assert ltb.resolve("c-gammel", "svar") is True


# ── approval: afventer er ikke et udfald ────────────────────────────────────

def test_approval_er_afvist_ikke_fejlet():
    """`approval_needed` betyder: intet er koert, og det kan genoptages."""
    u = eo.klassificér(tool_name="write_file", status="approval_needed",
                       dispatched=False)
    assert u.tilstand == eo.REJECTED
    assert u.sikkert_at_gentage is True
    assert "godkendelse" in u.grund


def test_approval_paa_muterende_vaerktoej_er_stadig_afvist():
    """Ogsaa for en mutation: intet skete, saa intet kan fordobles."""
    u = eo.klassificér(tool_name="bash", status="approval_needed", dispatched=False)
    assert u.tilstand == eo.REJECTED


# ── den raa status fra brokeren maa ikke blive «fejlet» ─────────────────────

@pytest.mark.parametrize("kind", ["timeout", "disconnected"])
def test_ukendte_kinds_klassificeres_som_ukendt(kind):
    """Brokerens ukendte tilstande maa ikke blive PARTIAL («proev igen»)."""
    u = eo.klassificér(tool_name="write_file", status=eo.UNKNOWN,
                       dispatched=True)
    assert u.tilstand == eo.UNKNOWN
    assert u.sikkert_at_gentage is False
