"""En fejlet verify afløses kun af en SENERE bestået verify af samme påstand.

Events bygges af den ægte producent (``byg_completed_payload``) og de ægte
verify-/skrive-handlere, så testen måler samme søm som driften.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from core.services import r2_5_blocking_gate as r25
from core.services import r2_5_haandhaevelse as haand
from core.services import verification_gate as vg
from core.tools.tool_call_telemetry import byg_completed_payload
from core.tools.verify_tools import _exec_verify_file_contains

T0 = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def _ev(navn, args, result, sek):
    return {"kind": "tool.completed",
            "payload": byg_completed_payload(navn, result["status"], args, result),
            "created_at": (T0 + timedelta(seconds=sek)).isoformat()}


def _verify(sti, forventet, sek, **ekstra):
    args = {"path": str(sti), "expected_substring": forventet, **ekstra}
    return _ev("verify_file_contains", args, _exec_verify_file_contains(args), sek)


def _endpoint(status, forventet, sek):
    args = {"url": "http://localhost/h", "expected_status": forventet}
    return _ev("verify_endpoint_responds", args,
               {"status": status, "url": args["url"]}, sek)


@pytest.fixture
def gate(monkeypatch):
    """R2.5 med lav heed-rate, så kun gatens egne tal afgør om der blokeres."""
    events: list[dict] = []
    # Nyeste først, som event_bus.recent.
    monkeypatch.setattr(vg, "_recent_events",
                        lambda minutes=10: list(reversed(events)))
    monkeypatch.setattr(r25, "_heed_rate_24h", lambda: 0.0)
    monkeypatch.setattr(r25, "_last_block_at", None)
    haand.nulstil()
    yield events
    haand.nulstil()


def _blok():
    return r25.should_block_for_verification(reasoning_tier="deep")


def test_verificeret_mutation_passerer_efter_rettet_fejl(gate, tmp_path):
    fil = tmp_path / "a.txt"
    fil.write_text("gammel")
    gate.append(_verify(fil, "ny", 1))                       # rød
    fil.write_text("ny")
    gate.append(_ev("edit_file", {"path": str(fil)},
                    {"status": "ok", "path": str(fil), "readback": True}, 2))
    gate.append(_verify(fil, "ny", 3))                       # grøn, samme påstand

    assert vg.evaluate_verification_gate()["failed_verify_count"] == 0
    assert _blok() is None
    assert haand.afvis_mutation("edit_file", {"path": str(fil)}) is None


def test_uverificerede_mutationer_blokeres_stadig(gate, tmp_path):
    for i in range(3):
        sti = str(tmp_path / f"u{i}")
        gate.append(_ev("write_file", {"path": sti},
                        {"status": "ok", "path": sti, "readback": False}, i))
    blok = _blok()
    assert blok and blok["unverified_effective"] == 3
    assert haand.afvis_mutation("write_file", {"path": "x"})


@pytest.mark.parametrize("senere", [
    "anden_paastand", "anden_fil", "kun_eksistens", "stadig_roed"])
def test_fejl_staar_naar_samme_paastand_ikke_er_bestaaet(gate, tmp_path, senere):
    fil, anden = tmp_path / "a.txt", tmp_path / "b.txt"
    fil.write_text("gammel")
    anden.write_text("ny")
    gate.append(_verify(fil, "ny", 1))
    gate.append({"anden_paastand": lambda: _verify(fil, "gammel", 2),
                 "anden_fil": lambda: _verify(anden, "ny", 2),
                 "kun_eksistens": lambda: _verify(fil, "", 2),
                 "stadig_roed": lambda: _verify(fil, "ny", 2)}[senere]())

    assert vg.evaluate_verification_gate()["failed_verify_count"] >= 1
    assert _blok()
    assert haand.afvis_mutation("edit_file", {"path": str(fil)})


def test_fejl_EFTER_groen_staar(gate, tmp_path):
    fil = tmp_path / "a.txt"
    fil.write_text("ny")
    gate.append(_verify(fil, "ny", 1))
    fil.write_text("gammel")
    gate.append(_verify(fil, "ny", 2))
    assert vg.evaluate_verification_gate()["failed_verify_count"] == 1


def test_manglende_fil_som_ventet_afloeser_ikke(gate, tmp_path):
    fil = tmp_path / "findes_ikke"
    gate.append(_verify(fil, "", 1))
    gate.append(_verify(fil, "", 2, must_exist=False))
    assert vg.evaluate_verification_gate()["failed_verify_count"] == 1


def test_klippet_forventning_afloeser_ikke(gate, tmp_path):
    fil = tmp_path / "a.txt"
    faelles = "x" * 200
    fil.write_text(faelles + "A")
    gate.append(_verify(fil, faelles + "B", 1))
    gate.append(_verify(fil, faelles + "A", 2))
    assert vg.evaluate_verification_gate()["failed_verify_count"] == 1


def test_endpoint_forventet_status_er_del_af_paastanden(gate):
    gate.append(_endpoint("failed", 200, 1))
    gate.append(_endpoint("ok", 500, 2))
    assert vg.evaluate_verification_gate()["failed_verify_count"] == 1
    gate.append(_endpoint("ok", 200, 3))
    assert vg.evaluate_verification_gate()["failed_verify_count"] == 0
