"""Loop-compliance-sektionen i prompten.

Sektionen læser R2-telemetrien og skriver heed-raten ind i prompten. Den skal
tælle de advarsler der FAKTISK kan måles — ikke alle der blev vist — ellers
rapporterer den en rate der er lavere end den virkelige.
"""

from __future__ import annotations

from core.services.prompt_sections import loop_compliance


def _telemetri(monkeypatch, **vaerdier):
    """Isolér R2-signalet: beslutnings-signalet skal ikke blande sig."""
    monkeypatch.setattr(loop_compliance, "_decision_signal", lambda: (None, ""))
    monkeypatch.setattr(
        loop_compliance, "_r2_telemetry_signal", lambda: (
            vaerdier.get("rate"), vaerdier.get("surfaced", 0), vaerdier.get("heeded", 0)
        )
    )


def test_ingen_telemetri_giver_ingen_rate(monkeypatch):
    _telemetri(monkeypatch, rate=None)
    assert loop_compliance._r2_telemetry_signal() == (None, 0, 0)


def test_for_faa_advarsler_undertrykker_raten(monkeypatch):
    """Under fem målbare advarsler er raten ikke meningsfuld.

    Tærsklen bor i signal-funktionen, ikke i sektionen — derfor skal testen
    ramme signalet gennem telemetri-opslaget i stedet for at mocke signalet selv.
    """
    from core.services import verification_gate_telemetry as telemetri_mod

    monkeypatch.setattr(
        telemetri_mod,
        "get_telemetry_summary",
        lambda *a, **k: {
            "measurable_total": 3,
            "heeded_total": 0,
            "heed_rate": 0.1,
        },
    )
    assert loop_compliance._r2_telemetry_signal() == (None, 3, 0)

    monkeypatch.setattr(loop_compliance, "_decision_signal", lambda: (None, ""))
    sektion = loop_compliance.loop_compliance_section()
    assert "heed-rate" not in sektion


def test_lav_rate_skrives_ind_i_prompten(monkeypatch):
    _telemetri(monkeypatch, rate=0.15, surfaced=13, heeded=2)
    sektion = loop_compliance.loop_compliance_section()
    assert "15%" in sektion
    assert "13" in sektion and "2" in sektion


def test_hoej_rate_giver_ingen_advarsel(monkeypatch):
    _telemetri(monkeypatch, rate=0.9, surfaced=20, heeded=18)
    sektion = loop_compliance.loop_compliance_section()
    assert "heed-rate" not in sektion
