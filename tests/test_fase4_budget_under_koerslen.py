"""Fase 4, H4: budgettet skal haandhaeves UNDER koerslen, ikke kun ved modelskift.

HVORFOR (7/12-2026, fase 4-gaten): ``retry_admission`` blev kun spurgt naar et forsoeg
skulle erstattes. Et enkelt forsoeg kunne derfor bruge hele loftet og mere til uden at
nogen stoppede det — budgettet var en port ved modelskift, ikke en loebende graense.
Og ``agent_runs`` blev foerst skrevet ved afslutning, saa et koerende forsoeg stod paa
0 tokens og ethvert tjek var blindt midt i koerslen.

To ting maales her, og den anden er den vigtigste:
 1. et naaet loft stopper loekken og baerer grunden ud i udfaldet
 2. et IKKE naaet loft stopper ingenting — en spaerring der rammer legitimt arbejde
    er en regression, ikke en rettelse.

Testen rammer den aegte ``run_tool_loop`` med en falsk IO, saa den maaler loekkens
adfaerd og ikke en genimplementering af den.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROD = Path(__file__).resolve().parents[1]
if str(ROD) not in sys.path:
    sys.path.insert(0, str(ROD))

from core.services.agent_loop_core import run_tool_loop  # noqa: E402

#: Den grund hooket giver naar loftet er naaet. Kontrollen maaler paa DENNE streng,
#: fordi `stop_reason` ogsaa saettes af det eksisterende rundebudget.
_BUDGET_ORD = "budgettet naaet"


class _IO:
    """Mindste IO der opfylder LoopIO: model, tool, after_tool, after_round."""

    def __init__(self, *, max_runder_med_kald: int = 20) -> None:
        self.kald = 0
        self.max_runder_med_kald = max_runder_med_kald
        self.hook_kald: list[tuple[int, int, int, float]] = []

    def model(self, *, messages, tools, requires_tools, provider, model):
        self.kald += 1
        if self.kald > self.max_runder_med_kald:
            return {"text": "faerdig", "tool_calls": [], "input_tokens": 10, "output_tokens": 5}
        return {
            "text": "",
            "tool_calls": [{"id": f"c{self.kald}", "function": {"name": "read_file", "arguments": "{}"}}],
            "input_tokens": 100,
            "output_tokens": 10,
            "cost_usd": 0.001,
        }

    def tool(self, tc):
        return "ok"

    def after_tool(self, tc, tool_out):
        pass

    def after_round(self, rounds, tool_calls):
        pass


class _IOMedBudget(_IO):
    """IO der baerer hooket — som ``_InProcessLoopIO`` goer i drift."""

    def __init__(self, *, stop_efter_runde: int = 2, grund: str = "budgettet naaet", **kw) -> None:
        super().__init__(**kw)
        self.stop_efter_runde = stop_efter_runde
        self.grund = grund

    def over_budget(self, rounds, total_input, total_output, total_cost):
        self.hook_kald.append((rounds, total_input, total_output, total_cost))
        if rounds >= self.stop_efter_runde:
            return f"{self.grund} (runde {rounds})"
        return ""


def _koer(io, *, max_rounds: int = 10) -> dict:
    return run_tool_loop(
        io, prompt="gor noget", tools_payload=[], requires_tools=False,
        provider="p", model="m", scout=False, max_rounds=max_rounds,
        synthesis_directive="saml svaret")


# ── 1. ET NAAET LOFT STOPPER LOEKKEN ────────────────────────────────────────
def test_naaet_loft_stopper_loekken_og_baerer_grunden():
    io = _IOMedBudget(stop_efter_runde=2)
    ud = _koer(io, max_rounds=10)
    assert ud.get("incomplete") is True, "et budgetstop skal meldes som ufuldstaendigt"
    assert "budgettet naaet" in str(ud.get("stop_reason") or ""), (
        f"grunden forsvandt ud af udfaldet: {ud.get('stop_reason')!r}")
    assert ud["rounds"] == 2, f"loekken skulle staa af efter runde 2, stod efter {ud['rounds']}"
    assert io.kald == 2, f"modellen blev kaldt {io.kald} gange — loekken fortsatte efter stoppet"


def test_hooket_faar_de_akkumulerede_tal():
    """Hooket skal maale det FAKTISKE forbrug, ikke nul — ellers er graensen blind."""
    io = _IOMedBudget(stop_efter_runde=2)
    _koer(io, max_rounds=10)
    sidste = io.hook_kald[-1]
    assert sidste[1] == 200 and sidste[2] == 20, (
        f"hooket fik ikke de akkumulerede tokens: {sidste}")


def test_tekst_runde_stoppes_ved_budgetkontrollen_foer_delivery_retry():
    """Et tekstsvar uden tool-calls maa ikke smutte uden om den loebende kontrol."""
    class _TekstIO(_IO):
        def model(self, *, messages, tools, requires_tools, provider, model):
            self.kald += 1
            return {
                "text": "Jeg fortsaetter undersoegelsen i naeste runde.",
                "tool_calls": [],
                "input_tokens": 90,
                "output_tokens": 10,
                "cost_usd": 0.001,
            }

        def over_budget(self, rounds, total_input, total_output, total_cost):
            self.hook_kald.append((rounds, total_input, total_output, total_cost))
            if total_input + total_output >= 100:
                return f"budgettet naaet efter {rounds} runder"
            return ""

    io = _TekstIO()
    ud = run_tool_loop(
        io, prompt="undersoeg fejlen", tools_payload=[], requires_tools=False,
        provider="p", model="m", scout=True, max_rounds=8,
        synthesis_directive="saml svaret", expected_result="en dokumenteret analyse")

    assert io.kald == 1, (
        f"modellen blev kaldt {io.kald} gange; en delivery-retry startede efter budgetstoppet")
    assert ud["rounds"] == 1
    assert ud.get("incomplete") is True
    assert "budgettet naaet" in str(ud.get("stop_reason") or "")
    assert ud["final_text"] == "Jeg fortsaetter undersoegelsen i naeste runde."
    assert io.hook_kald[-1][1:3] == (90, 10)


# ── 2. NEGATIV KONTROL: uden naaet loft sker der INTET ──────────────────────
# `stop_reason` sættes OGSAA af det eksisterende rundebudget, saa kontrollen maaler
# paa BUDGET-grunden specifikt — ikke paa at feltet er tomt.
def test_ikke_naaet_loft_stopper_ingenting():
    io = _IOMedBudget(stop_efter_runde=99)
    ud = _koer(io, max_rounds=3)
    assert _BUDGET_ORD not in str(ud.get("stop_reason") or ""), (
        f"hooket stoppede uden at loftet var naaet: {ud.get('stop_reason')!r}")
    assert ud["rounds"] == 3, "loekken stoppede for tidligt"
    assert len(io.hook_kald) == 3, "hooket skal kaldes hver runde, ogsaa naar det siger fortsaet"


def test_io_uden_hook_koerer_som_foer():
    """Workeren har ikke hooket. Fravaeret maa ikke aendre adfaerden."""
    io = _IO()
    ud = _koer(io, max_rounds=3)
    assert ud["rounds"] == 3
    assert _BUDGET_ORD not in str(ud.get("stop_reason") or "")
    assert not io.hook_kald


def test_hook_der_kaster_doerber_ikke_runnet():
    """En IO der ikke kan maale maa ikke vaelte arbejdet — den svarer «fortsaet»."""
    class _IOKaster(_IO):
        def over_budget(self, rounds, total_input, total_output, total_cost):
            raise RuntimeError("kan ikke laese budgettet")

    io = _IOKaster()
    ud = _koer(io, max_rounds=3)
    assert ud["rounds"] == 3, "en fejl i hooket stoppede loekken"
    assert not ud.get("error_str"), f"hookets fejl lækkede ud som en koerselsfejl: {ud.get('error_str')}"


# ── 3. LOFT-LAESEREN GENBRUGER FAILOVER-PORTENS REGNSKAB ────────────────────
@pytest.fixture()
def at(tmp_path, monkeypatch):
    from core.runtime import db_agent_attempts as A
    from core.runtime import db_core

    p = tmp_path / "state" / "jarvis.db"
    p.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(db_core, "DB_PATH", p)
    import core.runtime.db as db
    monkeypatch.setattr(db, "DB_PATH", p, raising=False)
    db.init_db()
    return A


def _assignment(conn, aid: str, budget: str) -> None:
    conn.execute(
        "INSERT INTO agent_assignments (assignment_id, agent_id, owner_user_id, origin_session_id, "
        "status, goal, budget_json, created_at, updated_at) "
        "VALUES (?, 'a', 'u', 's', 'active', 'g', ?, '2026-12-07T10:00:00+00:00', "
        "'2026-12-07T10:00:00+00:00')", (aid, budget))


def test_assignment_budget_er_ikke_over_uden_forbrug(at):
    conn = at._conn()
    _assignment(conn, "asg-b1", '{"tokens": 1000}')
    conn.commit()
    b = at.assignment_budget("asg-b1")
    assert b["over"] is False, "et ubrugt loft blev meldt overskredet"
    assert b["limit"] == 1000


def test_assignment_budget_er_over_naar_forbruget_naar_loftet(at):
    conn = at._conn()
    _assignment(conn, "asg-b2", '{"tokens": 1000}')
    conn.execute("INSERT INTO agent_runs (run_id, agent_id, assignment_id, status, input_tokens, "
                 "output_tokens, attempt_no, created_at, updated_at) VALUES ('run-b2','a','asg-b2',"
                 "'running',900,200,1,'2026-12-07T10:00:00+00:00','2026-12-07T10:00:00+00:00')")
    conn.commit()
    b = at.assignment_budget("asg-b2")
    assert b["over"] is True, "forbruget over loftet blev ikke set"
    assert "1000" in str(b["reason"]) or "1100" in str(b["reason"])


# ── 4. FORHAANDSKONTROL: loft N kan ikke sprænges af ét kald (side-e8893ee44a) ─
#: Maalt i drift: 29.006 tokens mod loft 18.000 (+61 %) i ét forsoeg.
_MAKS_OVERSKRIDELSE = 0.10


class _StortKaldIO(_IO):
    """Hvert modelkald koster `pris` tokens; loftet er `loft`. Efterligner den driftsmaalte fejl."""

    def __init__(self, *, loft: int, pris: int, forhaand: bool) -> None:
        super().__init__()
        self.loft, self.pris = loft, pris
        if forhaand:
            self.budget_remaining = lambda i, o: self.loft - (i + o)  # type: ignore[attr-defined]

    def model(self, *, messages, tools, requires_tools, provider, model):
        self.kald += 1
        return {"text": "", "tool_calls": [{"id": f"c{self.kald}", "function": {"name": "read_file",
                "arguments": "{}"}}], "input_tokens": self.pris - 100, "output_tokens": 100}

    def over_budget(self, rounds, total_input, total_output, total_cost):
        return "budgettet naaet" if total_input + total_output >= self.loft else ""


def test_loft_overskrides_ikke_med_mere_end_x_procent_i_et_forsoeg():
    loft = 18_000
    io = _StortKaldIO(loft=loft, pris=7_000, forhaand=True)
    ud = _koer(io, max_rounds=20)
    brugt = ud["total_input"] + ud["total_output"]
    assert brugt <= loft * (1 + _MAKS_OVERSKRIDELSE), f"{brugt} tokens mod loft {loft}"
    assert ud.get("incomplete") is True
    assert "budgettet naaet" in str(ud.get("stop_reason") or "")


def test_uden_forhaandskontrol_sprænges_loftet_ved_stort_kald():
    """Kontrol af at testen kan fejle: kun efter-tjekket lader et kald sprænge loftet."""
    io = _StortKaldIO(loft=18_000, pris=7_000, forhaand=False)
    ud = _koer(io, max_rounds=20)
    brugt = ud["total_input"] + ud["total_output"]
    assert brugt == 21_000 and brugt > 18_000 * (1 + _MAKS_OVERSKRIDELSE)  # +16,7 %


def test_forhaandskontrol_stopper_ikke_naar_der_er_plads():
    io = _StortKaldIO(loft=1_000_000, pris=7_000, forhaand=True)
    ud = _koer(io, max_rounds=3)
    assert ud["rounds"] == 3
    assert "foer modelkald" not in str(ud.get("stop_reason") or "")
