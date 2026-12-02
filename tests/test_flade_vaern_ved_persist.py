"""Flade-værn på den fælles udgang (2/12-2026).

Målt i drift: en brudt ``jarvis-ui``-blok stod RÅ i ``chat_messages.content_json``
efter at være skrevet direkte af modellen. ``jarvis_ui_guard.normalisér`` fandtes
kun på fire udvalgte grene i ``visible_runs.py`` (5589, 6313, 6942, 7198), og den
vej chat mode faktisk tog ramte ingen af dem.

Værnet ligger nu i ``_persist_session_assistant_message`` — det choke-punkt
funktionen selv beskriver: *«ALT der bliver til en assistent-besked passerer
denne funktion, uanset lane og pas.»*

Fixture er den ægte brudte blok fra besked 332067 i sessionen «Sidste nyt inden
for AI»: `values`-arrayet mangler sin lukkende ``]`` før ``}``.
"""
from __future__ import annotations

import importlib


BRUDT_BLOK = (
    '```jarvis-ui\n'
    '{"type":"comparison","title":"Pro-kreditten mod det jeg reelt kan brænde af",'
    '"columns":["A","B"],"rows":[{"label":"Rollover",'
    '"values":["kører hver cyklus","—"}}\n'
    '```'
)


def _make_run(visible_runs):
    return visible_runs.VisibleRun(
        run_id="visible-test-flade-vaern",
        lane="primary",
        provider="deepseek",
        model="deepseek-v4-flash",
        user_message="hej",
        session_id="chat-test-session-flade-vaern",
    )


def _persist_og_laes(monkeypatch, tekst: str) -> str:
    """Kør teksten gennem persist og returnér det der faktisk blev gemt."""
    visible_runs = importlib.import_module("core.services.visible_runs")

    appended: list[dict] = []
    monkeypatch.setattr(
        visible_runs, "append_chat_message",
        lambda **kwargs: appended.append(kwargs) or {"id": "m-fake", **kwargs},
    )
    from core.eventbus import bus as _bus_mod
    monkeypatch.setattr(
        _bus_mod.event_bus, "publish", lambda kind, payload: None,
    )

    visible_runs._persist_session_assistant_message(_make_run(visible_runs), tekst)
    assert len(appended) == 1, f"forventede én gemt besked, fik {len(appended)}"
    return str(appended[0]["content"])


def test_brudt_flade_gemmes_ikke_som_raa_json(monkeypatch) -> None:
    """Den brudte blok må ikke nå brugeren som rå JSON i en kodeblok."""
    gemt = _persist_og_laes(monkeypatch, BRUDT_BLOK)

    assert '"type":"comparison"' not in gemt, (
        "rå JSON blev gemt — flade-værnet kørte ikke på den fælles udgang"
    )
    assert "kunne ikke vises" in gemt, (
        f"blokken skulle være degraderet til den ærlige tekst, fik: {gemt[:200]}"
    )


def test_gyldig_flade_bestraar_persist(monkeypatch) -> None:
    """Værnet må ikke æde en gyldig flade — kun den uparsebare."""
    gyldig = (
        '```jarvis-ui\n'
        '{"type":"stats","title":"Tal","items":['
        '{"label":"A","value":"1","detail":"x"},'
        '{"label":"B","value":"2","detail":"y"},'
        '{"label":"C","value":"3","detail":"z"}]}\n'
        '```'
    )
    gemt = _persist_og_laes(monkeypatch, gyldig)

    assert '"type":"stats"' in gemt or '"type": "stats"' in gemt, (
        f"en gyldig stats-blok blev degraderet — værnet er for hårdt: {gemt[:200]}"
    )


def test_tekst_uden_flade_roeres_ikke(monkeypatch) -> None:
    """Uden en jarvis-ui-fence skal teksten passere urørt."""
    gemt = _persist_og_laes(monkeypatch, "Et helt almindeligt svar uden flader.")
    assert "almindeligt svar" in gemt
    assert "kunne ikke vises" not in gemt
