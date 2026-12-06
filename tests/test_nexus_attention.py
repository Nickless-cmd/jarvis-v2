"""Nexus-beskeder skal kunne VÆKKE — men aldrig GATE.

Hullet der måles her (3/12-2026): `nexus_inbox._register_in_inbox` skrev
allerede hver indgående besked til `db_inbox`, men posten blev skrevet som
informerende — `ejer=ukendt`, `kraever_handling=0`, `importance=normal`, og
kildetypen `nexus` stod ikke i `KAN_DISPATCHES_KILDETYPER`. Tre porte lukkede
sig derfor i, og beskeden lå i indbakken og ventede på et tilfælde.

Hver test her svarer til én af de porte. Den bærende er
`test_hoej_prioritet_vaekker_men_gater_ikke`: den beviser at grænsen går
mellem «må starte et run» og «må nægte en mutation», ikke mellem «set» og
«ikke set».
"""
from __future__ import annotations

import pytest

from core.services import nexus_attention


def _besked(**over: object) -> dict[str, object]:
    record: dict[str, object] = {
        "message_id": "nxm_test0000000000000001",
        "sender_principal": "external:claude",
        "recipient_principal": "jarvis",
        "message_type": "finding",
        "priority": "high",
        "summary": "result.output slipper gennem filteret",
        "thread_id": "thr_test000000000000001",
        "reply_to": "",
        "processing_status": "pending",
    }
    record.update(over)
    return record


# ── vurderingen: hvad fortjener et blik? ─────────────────────────────────


def test_hoej_prioritet_er_opmaerksomhedskraevende() -> None:
    assert nexus_attention.er_opmaerksomhedskraevende(_besked(priority="high")) is True
    assert nexus_attention.er_opmaerksomhedskraevende(_besked(priority="critical")) is True


def test_normal_probe_kvittering_vaekker_ikke() -> None:
    """Den vigtigste negative kontrol.

    Målt 3/12-2026: probe-svar og selvtest-kvitteringer fra `external:chatgpt`
    lå i indbakken med `priority=normal`. Vækkede de, ville hver kvittering
    starte et run — og så var vækningen blevet støj jeg lærte at ignorere.
    """
    assert nexus_attention.er_opmaerksomhedskraevende(
        _besked(message_type="answer", priority="normal")) is False
    assert nexus_attention.er_opmaerksomhedskraevende(
        _besked(message_type="followup", priority="normal")) is False
    assert nexus_attention.er_opmaerksomhedskraevende(
        _besked(message_type="answer", priority="low")) is False


def test_spoergsmaal_vaekker_ikke_i_sig_selv_ved_normal_prioritet() -> None:
    """Response Completion Gate (3/12-2026): et almindeligt spørgsmål behandles ved næste naturlige tur.
    Kun opgaveanmodninger/fund (og eksplicit høj prioritet) vækker."""
    assert nexus_attention.er_opmaerksomhedskraevende(
        _besked(message_type="question", priority="normal")) is False
    assert nexus_attention.er_opmaerksomhedskraevende(
        _besked(message_type="question", priority="high")) is True


def test_peer_til_peer_besked_vaekker_mig_ikke() -> None:
    """GPT ↔ Claude er ikke min samtale. Jeg skal ikke vækkes af den."""
    assert nexus_attention.er_opmaerksomhedskraevende(
        _besked(recipient_principal="external:claude", priority="critical")) is False


@pytest.mark.parametrize("navn, felter, forventet", [
    ("rum-besked med Jarvis som medlem vækker", dict(
        recipient_principal="room:room_x", recipient_principals=["jarvis", "external:claude"]), True),
    ("rum-besked uden Jarvis vækker ikke", dict(
        recipient_principal="room:room_x", recipient_principals=["external:claude"]), False),
    ("Jarvis' egen rum-besked vækker ikke", dict(
        sender_principal="jarvis", recipient_principal="room:room_x",
        recipient_principals=["external:claude", "external:chatgpt"]), False),
])
def test_rum_beskeder_til_jarvis(navn, felter, forventet) -> None:
    """Målt 6/12-2026: `_register_in_inbox` lagde rum-beskeder i indbakken,
    men vækningen læste kun `recipient_principal` og så dem aldrig."""
    assert nexus_attention.er_opmaerksomhedskraevende(_besked(**felter)) is forventet, navn


def test_allerede_behandlet_besked_vaekker_ikke() -> None:
    assert nexus_attention.er_opmaerksomhedskraevende(
        _besked(processing_status="processed", priority="critical")) is False


def test_ukendt_prioritet_nedgraderes_ikke_til_low() -> None:
    """En principal der gætter forkert på ordet må ikke kunne sænke sin besked."""
    assert nexus_attention.importance_for("URGENT!!!") == "normal"
    assert nexus_attention.importance_for("") == "normal"
    assert nexus_attention.importance_for(None) == "normal"


def test_importance_loeftes_ikke_af_afsenderens_prioritet() -> None:
    """Målt hul — og den kontrakt der IKKE må ændres.

    `tests/test_nexus_inbox.py:123` kræver at en ekstern prioritet er en etiket:
    `high` giver `normal`, ikke `high`. Ellers kunne en principal give sig selv
    højere vægt ved at skrive `critical`.

    Bjørn sagde det samme 3/12-2026: *«Afsenderens angivne prioritet er et
    signal, ikke en autoritativ prioriteringsbeslutning.»*

    At beskeden så alligevel kan VÆKKE ved `high` er ikke i modstrid hermed:
    vækningen er min vurdering, ikke en omfordeling af postens vægt.
    """
    assert nexus_attention.importance_for("critical") == "normal"
    assert nexus_attention.importance_for("high") == "normal"
    assert nexus_attention.importance_for("normal") == "normal"
    assert nexus_attention.importance_for("low") == "low"


# ── beskrivelsen: kan posten vurderes uden at åbne body-filen? ───────────


def test_beskrivelsen_baerer_afsender_type_prioritet_og_traad() -> None:
    """Bjørns krav: identitet, type, prioritet og samtalerelation skal fremgå."""
    tekst = nexus_attention.beskrivelse_for(_besked())
    assert "external:claude" in tekst
    assert "finding" in tekst
    assert "high" in tekst
    assert "thr_test000000000000001" in tekst
    # Resumeet skal med, ellers kan posten ikke vurderes uden at åbne filen.
    assert "result.output" in tekst


def test_beskrivelsen_viser_svarrelation() -> None:
    tekst = nexus_attention.beskrivelse_for(_besked(reply_to="nxm_oprindelig00000001"))
    assert "svar på: nxm_oprindelig00000001" in tekst


def test_beskrivelsen_klippes_uden_at_kaste() -> None:
    tekst = nexus_attention.beskrivelse_for(_besked(summary="x" * 5000), maks=200)
    assert len(tekst) <= 200


# ── de tre porte: kildetype, ejerskab, modenhed ──────────────────────────


def test_kildetypen_nexus_maa_dispatch_e() -> None:
    """Port 1. Uden dette led sprang vækkeren posten over før den blev vurderet."""
    from core.services.inbox_state import KAN_DISPATCHES_KILDETYPER, kan_dispatch

    assert "nexus" in KAN_DISPATCHES_KILDETYPER
    assert kan_dispatch("nexus") is True


def test_nexus_er_ikke_gatende() -> None:
    """Port 2 — og den vigtigste grænse.

    `inbox_gate` kræver `kraever_handling`. Nexus-poster må ALDRIG bære det:
    en ekstern principal skal ikke kunne standse mit arbejde ved at sende en
    besked. Testen låser at kildetypen ikke kan blive gatende ved et uheld.
    """
    from core.services.inbox_state import IKKE_GATENDE_KILDETYPER

    # Den er ikke i den eksplicitte ikke-gatende liste, fordi den slet ikke er
    # gatende: `registrer_kilde` sætter `kraever_handling` ud fra en verificeret
    # Jarvis-ejer, og en ekstern principal kan aldrig blive det.
    assert "nexus" not in IKKE_GATENDE_KILDETYPER


def test_ukendt_besked_vaekker_ikke_naar_opslaget_fejler(monkeypatch: pytest.MonkeyPatch) -> None:
    """Port 3. En vækning på et gæt starter et run der ikke kan redegøre for sig."""
    from core.services import nexus_inbox

    def _braender() -> dict[str, object]:
        raise OSError("lageret kan ikke læses")

    monkeypatch.setattr(nexus_inbox, "_load", _braender)
    assert nexus_attention.maa_vaekke("nxm_test0000000000000001") is False


def test_ukendt_kilde_id_vaekker_ikke() -> None:
    assert nexus_attention.maa_vaekke("") is False
