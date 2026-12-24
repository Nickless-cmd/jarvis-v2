"""Tests for core/services/premature_stop_guard.py — vagten for ture der
slutter midt i arbejdet med finish_reason=stop.

Baggrund (23/12-2026): DeepSeek afslutter nogle gange med én kort sætning uden
værktøjskald. Exit-grunden stod som «completed» — samme ord som en færdig tur.
Maalt i chat-63e67f8c: 92 ture, 9 under 400 tegn, alle med 1–4 værktøjskald
tidligere i turen.
"""
from __future__ import annotations

from core.services import premature_stop_guard as psg


class TestErPrematureStop:
    def test_kort_svar_efter_vaerktoejskald_er_premature(self):
        assert psg.er_premature_stop(
            finish_reason="stop",
            final_text="Jeg går i koden nu. Først læser jeg exit-grenen.",
            tool_calls_in_turn=3,
        ) is True

    def test_langt_svar_er_ikke_premature(self):
        assert psg.er_premature_stop(
            finish_reason="stop",
            final_text="x" * 400,
            tool_calls_in_turn=3,
        ) is False

    def test_finish_reason_length_er_trunkering_ikke_premature(self):
        """`length` er afkortning og har sin egen grund (completed-truncated)."""
        assert psg.er_premature_stop(
            finish_reason="length",
            final_text="kort",
            tool_calls_in_turn=3,
        ) is False

    def test_tom_finish_reason_er_ikke_premature(self):
        assert psg.er_premature_stop(
            finish_reason="",
            final_text="kort",
            tool_calls_in_turn=3,
        ) is False

    def test_nul_vaerktoejskald_i_turen_er_ikke_premature(self):
        """Et kort svar på et kort spørgsmål er ikke et stop midt i arbejdet."""
        assert psg.er_premature_stop(
            finish_reason="stop",
            final_text="Ja, det er rigtigt.",
            tool_calls_in_turn=0,
        ) is False

    def test_sidste_runde_er_tvunget_ikke_modellens_valg(self):
        assert psg.er_premature_stop(
            finish_reason="stop",
            final_text="kort",
            tool_calls_in_turn=3,
            is_last_round=True,
        ) is False

    def test_spoergsmaal_hale_er_stop_detector_ikke_premature(self):
        """«?» til sidst er `stopped_with_question`-nerverne."""
        assert psg.er_premature_stop(
            finish_reason="stop",
            final_text="Skal jeg grave i de to anomalier?",
            tool_calls_in_turn=3,
        ) is False

    def test_tom_tekst_er_ikke_premature(self):
        assert psg.er_premature_stop(
            finish_reason="stop",
            final_text="   ",
            tool_calls_in_turn=3,
        ) is False


class TestFlag:
    def test_env_false_slaar_fra(self, monkeypatch):
        monkeypatch.setenv("JARVIS_PREMATURE_STOP_GUARD", "0")
        assert psg.premature_stop_guard_enabled() is False

    def test_env_true_slaar_til(self, monkeypatch):
        monkeypatch.setenv("JARVIS_PREMATURE_STOP_GUARD", "1")
        assert psg.premature_stop_guard_enabled() is True


class TestRecord:
    def test_record_er_self_safe_ved_fejl(self, monkeypatch):
        """Fejl i incident-skrivningen må aldrig vælte turen."""
        import core.runtime.db_central_incidents as dci

        def boom(*a, **k):
            raise RuntimeError("db locked")

        monkeypatch.setattr(dci, "record_central_incident", boom)
        assert psg.record_premature_stop(run_id="r1", session_id="s1") is None


# ---- Skub (24/12-2026): modellen lovede en handling og stoppede -> en runde mere ---------------------------------

import pytest  # noqa: E402

from core.services import premature_stop_guard as psg  # noqa: E402


@pytest.mark.parametrize("tekst,forventet", [
    ("Jeg går i koden nu. Først læser jeg curiosity_daemon.", True),
    ("Lad mig tjekke guarden og så rette den.", True),
    ("Næste skridt er at køre testene.", True),
    ("Færdig — alt er pushet.", False),                       # melder noget gjort: intet skub
    ("Jeg vil nu deploye. Det er gjort, alt er deployet.", False),
    ("Okay.", False),                                          # kort, men lover intet
    ("", False),
])
def test_lover_naeste_handling_tabel(tekst, forventet):
    assert psg.lover_naeste_handling(tekst) is forventet


def test_skub_giver_en_systemnote_med_uddrag_og_hoejst_to_gange_pr_run():
    psg._skub_antal.clear()
    t = "Jeg går i koden nu. Først læser jeg filen."
    a, b, c = (psg.naeste_skub("run-1", t) for _ in range(3))
    assert a and b and c == ""                                 # MAX_SKUB = 2
    assert "ikke fra brugeren" in a and "Jeg går i koden nu" in a
    assert psg.naeste_skub("run-2", t) != ""                   # tælles pr. run


@pytest.mark.parametrize("run_id,tekst", [("", "Jeg går i koden nu."), ("run-3", "Færdig — alt er pushet."), ("run-3", "")])
def test_intet_skub_uden_run_id_eller_uden_loefte(run_id, tekst):
    psg._skub_antal.clear()
    assert psg.naeste_skub(run_id, tekst) == ""
    assert psg._skub_antal == {}                               # et nej bruger ikke skub-budgettet


def test_skub_er_self_safe(monkeypatch):
    monkeypatch.setattr(psg, "lover_naeste_handling", lambda t: (_ for _ in ()).throw(RuntimeError("boom")))
    assert psg.naeste_skub("run-4", "Jeg går nu.") == ""


def test_loeftet_stoerrelsen_glemmer_gamle_runs():
    psg._skub_antal.clear()
    for i in range(psg._SKUB_HUKOMMELSE + 5):
        psg.naeste_skub(f"r{i}", "Jeg går i koden nu.")
    assert len(psg._skub_antal) <= psg._SKUB_HUKOMMELSE


def test_visible_runs_kalder_skubbet_foer_exit_grunden_saettes():
    """AST: i premature-grenen skal `naeste_skub` kaldes og `continue` ske FØR `_agentic_loop_exit_reason = "premature-stop"`
    (ellers ville en skubbet tur stadig ende som «premature-stop»)."""
    import ast
    import core.services.visible_runs as vr
    traer = ast.parse(open(vr.__file__, encoding="utf-8").read())
    fundet = []
    for n in ast.walk(traer):
        if isinstance(n, ast.If) and any(isinstance(c, ast.Call) and getattr(c.func, "id", "") == "er_premature_stop"
                                         for c in ast.walk(n.test)):
            fundet.append(n)
    assert len(fundet) == 1
    krop = fundet[0].body
    def er_exit(st):
        return (isinstance(st, ast.Assign) and any(getattr(t, "id", "") == "_agentic_loop_exit_reason" for t in st.targets)
                and getattr(st.value, "value", None) == "premature-stop")
    i_exit = next(i for i, st in enumerate(krop) if er_exit(st))
    foer = krop[:i_exit]
    kalder_skub = any(isinstance(c, ast.Call) and getattr(c.func, "id", "") == "_ps_skub" for st in foer for c in ast.walk(st))
    fortsaetter = any(isinstance(st, ast.If) and any(isinstance(c, ast.Continue) for c in ast.walk(st)) for st in foer)
    assert kalder_skub and fortsaetter
