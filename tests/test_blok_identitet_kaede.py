"""Stabil blokidentitet gennem hele produktionskæden.

SSE-stempling -> akkumulator -> gemt content-protokol -> historik-API (genindlæsning)
-> korrektion. Den rigtige runtime og v2-oversætteren; kun provideren er erstattet.
Genbruger køren fra ``test_flade_reparation_stream``.
"""
import pytest

from core.services.flade_runde_repair import _indsaet
from core.services.flade_stream_gate import _DEGRADERET
from core.services.visible_turn_accumulator import TurnAccumulator
from tests.test_flade_reparation_stream import (  # noqa: F401  (fixtures)
    _koer, runtime, uden_baggrundsarbejde,
)


@pytest.mark.asyncio
async def test_blokidentiteten_overlever_streaming_persistering_genindlaesning_og_korrektion(
        isolated_runtime, runtime, uden_baggrundsarbejde, monkeypatch):
    frames, besked = await _koer(monkeypatch)

    data = [d for _, d in frames]
    foedt = [f["content_block"]["blok_id"] for f in data
             if f.get("type") == "content_block_start" and f["content_block"]["type"] == "text"]
    assert foedt and len(set(foedt)) == len(foedt)

    # Persisteret og genindlæst (historik-API): hver tekstblok bærer den identitet streamen fødte den med.
    gemt = [b for b in besked["content_json"] if b["type"] == "text"]
    assert all(b.get("blok_id") for b in gemt), "persisterede tekstblokke mangler blok_id"
    assert [b["blok_id"] for b in gemt if b.get("flade_bindinger")]
    assert {b["blok_id"] for b in gemt} <= set(foedt)
    assert len({b["blok_id"] for b in gemt}) == len(gemt)

    # Korrektionen adresserer netop den blok der er gemt med fladen — og reparationen
    # (som ændrer teksten på stedet) har bevaret identiteten.
    rettelser = [f["payload"] for f in data if f.get("kind") == "scan_correction"]
    assert rettelser
    pr_flade = {f["surface_id"]: b["blok_id"] for b in gemt for f in b.get("flade_bindinger", [])}
    assert {r["surface_id"]: r["block_id"] for r in rettelser} == pr_flade
    # Bindingen bærer sin bloks identitet.
    assert all(f.get("blok_id") == b["blok_id"]
               for b in gemt for f in b.get("flade_bindinger", []))
    assert _DEGRADERET not in "".join(b["text"] for b in gemt)


def test_akkumulatoren_giver_blokken_ét_id_gennem_vaekst_fase_og_runder():
    turn = TurnAccumulator(content_protocol=True)
    reserveret = turn.tekst_blok_id()          # før blokken findes
    assert reserveret == turn.tekst_blok_id()  # idempotent
    turn.add_text("Hej ")
    turn.add_text("verden.\n")
    foerste, = (b["blok_id"] for b in turn.arbejds_tekstblokke())
    assert foerste == reserveret == turn.tekst_blok_id()
    # En ny runde føder en ny blok med et nyt id; den gamle røres ikke.
    turn.note_tool({"id": "t1", "function": {"name": "read_file", "arguments": "{}"}})
    andet = turn.tekst_blok_id()
    assert andet != foerste
    turn.add_text("Næste.")
    assert [b["blok_id"] for b in turn.arbejds_tekstblokke()] == [foerste, andet]


def test_indsaet_lader_en_anden_bloks_binding_vaere():
    a = {"surface_id": "a", "revision": 1, "nr": 0, "blok_id": "blk_x"}
    b = {"surface_id": "b", "revision": 1, "nr": 0, "blok_id": "blk_y"}
    tekst = f"{_DEGRADERET}\nslut"
    ny, bindinger = _indsaet(tekst, [a, b], {"a": "A", "b": "B"}, "blk_x")
    assert ny == "A\nslut"
    assert bindinger == [{"surface_id": "a", "revision": 1, "blok_id": "blk_x"}, b]
