"""Local-tool broker: identiteten baerer resultatet — og HVORDAN det sluttede.

Indtil 7/12-2026 returnerede ``wait()`` ``(None, True)`` for bade et timeout, et
ukendt id og en klient-rapporteret fejl. For en mutation betyder den
sammensmeltning at et disconnect blev laest som «fejlede -> proev igen» oven pa
en mulig virkning. Testene her laaser skelnen, og at et svar kun maa afgoere et
kald der blev registeret for SAMME session.
"""
from __future__ import annotations

import pytest

from core.services import local_tool_broker as ltb


# ── de fem maader et kald kan slutte ────────────────────────────────────────

def test_timeout_er_ukendt_ikke_en_fejl():
    """Et kald der blev sendt uden svar er UKENDT — ikke en fejl der maa gentages."""
    ltb.register("c-timeout", session_id="s1", name="bash")
    result, is_error, kind = ltb.wait("c-timeout", timeout=0.01)
    assert (result, is_error, kind) == (None, True, "timeout")


def test_ukendt_id_er_ikke_et_timeout():
    """Et id der aldrig blev registeret blev aldrig sendt — anden aarsag, andet svar."""
    result, is_error, kind = ltb.wait("findes-ikke", timeout=0.01)
    assert (result, is_error, kind) == (None, True, "unknown_id")


def test_disconnect_markeres_som_disconnect():
    """Klienten forsvandt. Vi ved ikke om kaldet koerte — det er UKENDT."""
    ltb.register("c-disc", session_id="s-disc", name="write_file")
    assert ltb.cancel_session("s-disc") == 1
    result, is_error, kind = ltb.wait("c-disc", timeout=0.01)
    assert kind == "disconnected"
    # is_error er stadig True: den ventende koersel skal vaaegne, ikke haenge.
    assert is_error is True


def test_klient_fejl_er_kind_error():
    """En fejl klienten SELV rapporterer er en anden tilstand end disconnect."""
    ltb.register("c-err", session_id="s2", name="bash")
    assert ltb.resolve("c-err", "filen findes ikke", is_error=True, session_id="s2")
    result, is_error, kind = ltb.wait("c-err", timeout=0.01)
    assert (result, kind) == ("filen findes ikke", "error")


def test_klient_succes_er_kind_ok():
    ltb.register("c-ok", session_id="s3", name="read_file")
    assert ltb.resolve("c-ok", "indhold", is_error=False, session_id="s3")
    result, is_error, kind = ltb.wait("c-ok", timeout=0.01)
    assert (result, is_error, kind) == ("indhold", False, "ok")


def test_collect_results_baerer_kind_videre():
    """Batch-formen maa ikke tabe skelnen undervejs."""
    ltb.register("c-batch", session_id="s5", name="bash")
    ltb.resolve("c-batch", "svar", session_id="s5")
    ud = ltb.collect_results(["c-batch"], timeout=0.01)
    assert ud["c-batch"] == ("svar", False, "ok")


def test_fire_kodekald_kobles_efter_id_ved_omvendt_svarorden():
    ids = [f"code-{i}" for i in range(4)]
    for cid in ids:
        ltb.register(cid, session_id="code-session", name="read_file")
    assert not ltb.resolve(ids[2], "fremmed", session_id="other-session")
    for cid in reversed(ids):
        assert ltb.resolve(cid, f"result:{cid}", session_id="code-session")
    result = ltb.collect_results(ids, timeout=0.01)
    assert list(result) == ids
    assert result == {cid: (f"result:{cid}", False, "ok") for cid in ids}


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
    """Aeldre klienter sender ikke session_id; de maa ikke braekke."""
    ltb.register("c-gammel", session_id="s4", name="bash")
    assert ltb.resolve("c-gammel", "svar") is True


def test_doedt_svar_efter_timeout_afgoer_intet():
    """Et svar der kommer efter timeout maa ikke genoplive et afgjort kald."""
    ltb.register("c-sent", session_id="s6", name="bash")
    assert ltb.wait("c-sent", timeout=0.01)[2] == "timeout"
    assert ltb.resolve("c-sent", "for sent", session_id="s6") is False


# ── klientens EGET udfald maa ikke do i transporten ─────────────────────────

def test_klient_rapporteret_partial_bevares():
    """Klienten ved bedst: noget blev udfoert. Det maa ikke blive «error».

    Uden kind-feltet paa resolve() kunne klienten kun sige ok/fejl, og et
    afbrudt kald midt i en mutation blev laest som en ren fejl — hvilket
    inviterer til et gentag oven paa en mulig virkning (arkitekt-fund 8).
    """
    ltb.register("c-partial", session_id="s7", name="bash")
    assert ltb.resolve("c-partial", "afbrudt efter 3 af 5 filer",
                       is_error=True, session_id="s7", kind="partial")
    _result, _is_error, kind = ltb.wait("c-partial", timeout=0.01)
    assert kind == "partial"


def test_klient_rapporteret_unknown_outcome_bevares():
    """Klienten ved det ikke. Det er en anden tilstand end en rapporteret fejl."""
    ltb.register("c-unknown", session_id="s8", name="bash")
    assert ltb.resolve("c-unknown", "", is_error=True, session_id="s8",
                       kind="unknown_outcome")
    _result, _is_error, kind = ltb.wait("c-unknown", timeout=0.01)
    assert kind == "unknown_outcome"


def test_kind_follows_through_collect_results():
    """Batch-formen maa heller ikke tabe klientens udfald."""
    ltb.register("c-batch-partial", session_id="s9", name="bash")
    ltb.resolve("c-batch-partial", "halvt", is_error=True, session_id="s9",
                kind="partial")
    ud = ltb.collect_results(["c-batch-partial"], timeout=0.01)
    assert ud["c-batch-partial"][2] == "partial"
