"""Medie-bro: Desk har én reserveret plads (`image_generation_call`), mobil har
en DOKUMENTERET degradering.

Mobil kender ikke parten. Server-streamen sender `image`/`video`-blokke med
`tool_use_id`, og mobilens reducer lægger dem som almindelige blokke (med
AuthImage/AuthVideo) — billedet VISES, men uden reserveret plads (kan løfte
layoutet når det ankommer). Et fejlet kald viser ingen part, kun
værktøjslinjen. Denne test låser den antagelse: ændrer nogen mobil til at
kende parten, eller fjerner blok-grenene, skal dokumentationen følge med.
"""
from pathlib import Path

ROD = Path(__file__).resolve().parent.parent


def _l(sti: str) -> str:
    return (ROD / sti).read_text(encoding="utf-8")


def test_mobil_kender_image_og_video_blokke_men_ikke_parten():
    reducer = _l("apps/mobile/src/lib/streamReducer.ts")
    assert "cb.type === 'image'" in reducer
    assert "cb.type === 'video'" in reducer
    assert "image_generation_call" not in reducer, (
        "Mobil kender nu parten — fjern degraderingsnoten og tilføj paritetstest."
    )


def test_desk_kender_parten_og_lukker_den_paa_resultat():
    reducer = _l("apps/jarvis-desk/src/lib/streamReducer.ts")
    assert "lukMediePart" in reducer
    assert "image_generation_call" in reducer


def test_server_sender_video_og_billede_som_blokke_med_tool_use_id():
    from core.services.published_files import as_blocks
    blokke = as_blocks([
        {"filename": "a.png", "mime_type": "image/png", "attachment_id": "x", "tool_use_id": "t1"},
        {"filename": "a.mp4", "mime_type": "video/mp4", "attachment_id": "y", "tool_use_id": "t2"},
    ])
    assert [(b["type"], b["tool_use_id"]) for b in blokke] == [("image", "t1"), ("video", "t2")]
