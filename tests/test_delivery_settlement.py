"""delivery_settlement — terminal levering og afslutningsstier for et synligt run.

Modulet blev udskilt i 738bb30a5 uden en eneste test af sine stier (review
7/12-2026, R10). Her pinnes (1) at omkostningen bogføres FØR den tidlige exit fra
den agentiske gren, og (2) de to fejlstier i ``stream_terminal_delivery``.
"""
from __future__ import annotations

import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.services.visible_runs_sections import delivery_settlement as ds


# ── R10: omkostningen bogføres før exit ──────────────────────────────────────
def test_omkostningen_bogfoeres_med_tokens_og_uden_cost_usd(monkeypatch):
    kald: list[dict] = []
    import core.services.visible_run_cost as vrc
    monkeypatch.setattr(vrc, "bogfoer_koerslens_omkostning", lambda run, **kw: kald.append((run, kw)))
    run = SimpleNamespace(run_id="r1")
    assert ds.book_run_cost_before_exit(run, input_tokens=10, output_tokens=20,
                                        cache_hit_tokens=3, cache_miss_tokens=4) is True
    assert kald == [(run, {"input_tokens": 10, "output_tokens": 20,
                           "cache_hit_tokens": 3, "cache_miss_tokens": 4})], (
        "cost_usd må IKKE sendes med: rundernes rækker bærer beløbet, og en pris her tæller dobbelt")


def test_en_fejlet_bogfoering_vaelter_ikke_afslutningen(monkeypatch):
    import core.services.visible_run_cost as vrc

    def _kaster(*a, **k):
        raise RuntimeError("ledger nede")

    monkeypatch.setattr(vrc, "bogfoer_koerslens_omkostning", _kaster)
    assert ds.book_run_cost_before_exit(SimpleNamespace(run_id="r1"), input_tokens=1,
                                        output_tokens=1, cache_hit_tokens=0,
                                        cache_miss_tokens=0) is False


def test_den_tidlige_exit_i_den_agentiske_gren_bogfoerer_foer_return():
    """AST, ikke grep: find ``if _was_completed_ag and … : return`` og kræv at
    bogføringen står FØR returnen i samme gren. Mutation (fjern kaldet) gør den rød."""
    kilde = Path("core/services/visible_runs.py").read_text(encoding="utf-8")
    fundet = 0
    for node in ast.walk(ast.parse(kilde)):
        if not isinstance(node, ast.If):
            continue
        if "_was_completed_ag" not in ast.dump(node.test):
            continue
        rets = [i for i, n in enumerate(node.body) if isinstance(n, ast.Return)]
        if not rets:
            continue
        fundet += 1
        foer = node.body[: rets[0]]
        assert any("book_run_cost_before_exit" in ast.dump(n) for n in foer), (
            "returnen forlader grenen uden at bogføre arbejdets omkostning")
    assert fundet == 1, f"forventede præcis én tidlig exit, fandt {fundet}"


# ── stream_terminal_delivery: de to fejlstier ───────────────────────────────
class _Turn:
    delivery_text = "delvist svar"

    def build_blocks(self, _fallback):
        return [{"type": "text", "text": "delvist svar"}]


class _Outcome:
    def __init__(self):
        self.marks: list[tuple] = []

    def mark(self, status, error=""):
        self.marks.append((status, error))


@pytest.fixture
def vr_log(monkeypatch):
    from core.services import visible_runs as vr
    log = {"persist": [], "outcome": [], "fail": [], "cancel": 0}
    monkeypatch.setattr(vr, "_persist_session_assistant_message",
                        lambda run, text, blocks=None: log["persist"].append((text, blocks)))
    monkeypatch.setattr(vr, "_observe_persist_failed", lambda run, exc: log.update(persist_failed=exc))
    monkeypatch.setattr(vr, "set_last_visible_run_outcome",
                        lambda run, **kw: log["outcome"].append(kw))
    monkeypatch.setattr(vr, "_visible_run_cancelled", lambda rid: True)
    monkeypatch.setattr(vr, "_fail_visible_run",
                        lambda run, err, partial_text="": log["fail"].append((err, partial_text)) or iter(["F"]))

    def _cancel(run):
        log["cancel"] += 1
        return iter(["C"])

    monkeypatch.setattr(vr, "_cancel_visible_run", _cancel)
    return log


def _kør(monkeypatch, delivery):
    import core.services.visible_delivery as vd
    monkeypatch.setattr(vd, "complete_delivery", delivery)
    outcome = _Outcome()

    async def _samle():
        ud = []
        async for frame in ds.stream_terminal_delivery(
                SimpleNamespace(run_id="r1"), turn=_Turn(), outcome_state=outcome,
                controller=None, work_text="arbejde", reason="agentic-work-closed"):
            ud.append(frame)
        return ud

    return asyncio.run(_samle()), outcome


def test_en_fejlet_levering_gemmer_praefikset_markerer_failed_og_sender_fail_frames(monkeypatch, vr_log):
    async def _fejler(*a, **k):
        raise RuntimeError("transport brød")
        yield  # pragma: no cover

    frames, outcome = _kør(monkeypatch, _fejler)
    assert frames == ["F"]
    assert outcome.marks == [("failed", "delivery-failed: transport brød")]
    assert vr_log["persist"] == [("delvist svar", [{"type": "text", "text": "delvist svar"}])]
    assert vr_log["fail"] == [("delivery-failed: transport brød", "")], "ingen replay af teksten"
    assert vr_log["outcome"][0]["status"] == "failed"


def test_en_annulleret_levering_gemmer_praefikset_markerer_cancelled(monkeypatch, vr_log):
    from core.services.visible_model_types import VisibleModelStreamCancelled

    async def _annulleres(*a, **k):
        raise VisibleModelStreamCancelled("stop")
        yield  # pragma: no cover

    frames, outcome = _kør(monkeypatch, _annulleres)
    assert frames == ["C"]
    assert outcome.marks == [("cancelled", "user-cancelled")]
    assert vr_log["cancel"] == 1
    assert vr_log["persist"][0][0] == "delvist svar"
    assert vr_log["outcome"][0]["status"] == "cancelled"
