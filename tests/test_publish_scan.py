"""Tilslutnings-test: publicerer vi til en familie der ikke findes?

Jarvis' meta-observation 6/9-2026, efter tre fund på to dage:

  · `tool_discovery.nudge` afvist af ALLOWED_EVENT_FAMILIES — skygge-målingen
    ville have vist nul i ugevis.
  · `pause_and_ask`-resultater aldrig parset i desk.
  · `threshold_proposed` beregnet gennem 656 beslutninger, aldrig anvendt.

«Noget i byggeprocessen lader nye stykker lande *næsten* tilsluttet.»

Kun den første klasse er statisk afgørbar — og til gengæld eksakt: `publish()`
kalder `Event.create()` som kalder `validate()`, så en ikke-registreret familie
raiser HVER gang, og kaldstederne har typisk et `except` der sluger det.

Testen fejler på NYE utilsluttede familier. De 65 kendte står i en frossen
baseline, så gælden kan skrumpe men ikke vokse.
"""

from __future__ import annotations

import json
from pathlib import Path

from core.eventbus.publish_scan import scan_published_families, unregistered_families

_BASELINE = Path(__file__).resolve().parents[1] / "core/eventbus/unregistered_families.baseline.json"


def _kendt() -> set[str]:
    return set(json.loads(_BASELINE.read_text(encoding="utf-8"))["familier"])


def test_ingen_NYE_utilsluttede_familier():
    """En ny familie skal registreres i ALLOWED_EVENT_FAMILIES — ellers er
    eventet tavst, og det opdages først når nogen undrer sig over en tom graf."""
    nye = {f: s for f, s in unregistered_families().items() if f not in _kendt()}
    assert not nye, (
        "Ny event-familie publiceres men er ikke i ALLOWED_EVENT_FAMILIES — "
        "publish() raiser og fejlen sluges:\n"
        + "\n".join(f"  {f}: {steder[0]}" for f, steder in sorted(nye.items()))
        + "\n\nRet det i core/eventbus/events.py. Er familien PRIVAT (telemetri "
          "om hans eget indre), skal den også i PRIVATE_NO_EGRESS_ROUTES og "
          "PRIVATE_FAMILIES_EXCLUDED_M0 — invarianterne kræver alle tre."
    )


def test_baselinen_kan_kun_skrumpe():
    """Er en familie blevet registreret, skal den ud af baselinen.

    Ellers vokser listen til at dække fejl der for længst er rettet, og så
    beskytter den ikke længere — den skjuler bare."""
    stadig_ude = set(unregistered_families())
    overfloedige = _kendt() - stadig_ude
    assert not overfloedige, (
        "Disse familier er nu registreret og skal fjernes fra "
        f"unregistered_families.baseline.json: {sorted(overfloedige)}"
    )


def test_hver_undtagelse_har_en_grund():
    """Baselinen er ikke længere gæld (19/9-2026): alt der står der, står der
    med vilje. En post uden grund er gæld der er sneget ind igen."""
    data = json.loads(_BASELINE.read_text(encoding="utf-8"))
    uden_grund = set(data["familier"]) - set(data.get("_grunde", {}))
    assert not uden_grund, f"Undtagelser uden grund i baselinen: {sorted(uden_grund)}"


def test_scanneren_finder_faktisk_noget():
    """En scanner der returnerer tomt ville få testene til at bestå på ingenting
    — samme fælde som den tomme logfil der næsten gav «ingen nye fejl»."""
    alle = scan_published_families()
    assert len(alle) > 100, f"kun {len(alle)} familier fundet — scanner den rigtige rod?"
    assert "runtime" in alle, "runtime.* publiceres overalt og SKAL findes"


def test_tool_discovery_er_tilsluttet_hele_vejen():
    """Regression på det konkrete fund der startede det hele."""
    from core.eventbus.events import ALLOWED_EVENT_FAMILIES
    from core.services.eventbus_central_bridge import (
        FAMILY_ROUTES, PRIVATE_FAMILIES_EXCLUDED_M0, PRIVATE_NO_EGRESS_ROUTES,
    )
    assert "tool_discovery" in ALLOWED_EVENT_FAMILIES
    assert "tool_discovery" in PRIVATE_NO_EGRESS_ROUTES
    assert "tool_discovery" in PRIVATE_FAMILIES_EXCLUDED_M0
    assert "tool_discovery" not in FAMILY_ROUTES


def test_publish_raiser_faktisk_paa_ukendt_familie():
    """Hele testens præmis. Holder den ikke, beskytter den intet."""
    import pytest

    from core.eventbus.events import Event

    with pytest.raises(ValueError, match="Unsupported event family"):
        Event.create(kind="denne_familie_findes_ikke.noget")
    Event.create(kind="runtime.noget")  # kontrol: en tilladt familie går igennem


def test_scanneren_er_ikke_blind_for_ikke_ascii(tmp_path):
    """Første udgave brugte [a-zA-Z0-9_.{}] til navne-delen og var dermed blind
    for «hændelse». Min egen verifikations-prøve slap igennem, og testen
    bestod på ingenting. En scanner med et hul er værre end ingen scanner."""
    (tmp_path / "core").mkdir()
    (tmp_path / "apps").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "core" / "x.py").write_text(
        'event_bus.publish("æfamilie.hændelse", {})\n', encoding="utf-8"
    )
    fundet = scan_published_families(tmp_path)
    assert "æfamilie" not in fundet, "familie-delen er bevidst ASCII"
    (tmp_path / "core" / "y.py").write_text(
        'event_bus.publish("ny_familie.hændelse", {})\n', encoding="utf-8"
    )
    assert "ny_familie" in scan_published_families(tmp_path)


def test_scanneren_virker_ogsaa_naar_den_koeres_fra_et_worktree(tmp_path):
    """Skip-betingelsen målte «.worktrees» på den ABSOLUTTE sti — og et worktree
    ligger selv under .worktrees/, så hver eneste fil blev sprunget over og
    scanningen fandt nul. Den var blind præcis dér hvor Codex' grene bygges.

    Nu måles der relativt til roden.
    """
    rod = tmp_path / ".worktrees" / "en-gren"
    (rod / "core").mkdir(parents=True)
    (rod / "apps").mkdir()
    (rod / "scripts").mkdir()
    (rod / "core" / "x.py").write_text('event_bus.publish("runtime.noget", {})\n', encoding="utf-8")
    assert "runtime" in scan_published_families(rod)


def test_scanneren_udelader_worktrees_UNDER_roden(tmp_path):
    """Men kopier under roden skal stadig springes over — ellers tælles hvert
    fund én gang pr. worktree."""
    (tmp_path / "core").mkdir()
    (tmp_path / "apps").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "core" / "ægte.py").write_text('publish("runtime.a", {})\n', encoding="utf-8")
    kopi = tmp_path / "core" / ".worktrees" / "kopi"
    kopi.mkdir(parents=True)
    (kopi / "y.py").write_text('publish("kun_i_kopien.b", {})\n', encoding="utf-8")
    fundet = scan_published_families(tmp_path)
    assert "runtime" in fundet
    assert "kun_i_kopien" not in fundet


def test_scanneren_finder_ikke_sin_egen_dokumentation():
    """Første udgave havde `publish("familie.navn")` i sin egen docstring og
    opfandt dermed familien «familie» — som endte i baselinen som ægte gæld."""
    assert "familie" not in scan_published_families()


def test_ingen_dict_form_paa_eventbus():
    """Dict-formen `event_bus.publish({"kind":.., "payload":..})` raiser ALTID.

    Målt 13/9-2026: 24 kaldesteder skrev den. `Event.validate` kalder
    `kind.partition(".")` på et dict → AttributeError, og hvert kaldsteds
    `except Exception: pass` slugede den. Konsekvens: 19 familier havde NUL
    events nogensinde (pollinations, wake_word, hf_inference, mic, ...).

    Regex-scanneren i publish_scan er blind for formen — den kræver et
    streng-literal — så denne test bruger AST. `bridge_presence.publish(dict)`
    er en anden, legitim signatur og må ikke flagges; derfor tjekker vi receiveren.
    """
    from core.eventbus.publish_scan import dict_form_publish_calls

    fund = dict_form_publish_calls()
    # Scanneren-er-ikke-blind-kontrollen bor i sin egen test nedenfor med et KENDT input: den må ikke afhænge af at
    # en bestemt linje i produktionskoden tilfældigvis har den form (det gjorde den, og et refaktoreret presence-kald
    # fik CI til at fejle uden at noget var gået i stykker).
    bus = [f for f in fund if "(event_bus)" in f]
    assert not bus, (
        "Dict-formen raiser på event_bus (kind bliver et dict):\n"
        + "\n".join(f"  {f}" for f in bus)
        + "\n\nBrug event_bus.publish(kind, payload)."
    )


def test_dict_form_scanneren_er_ikke_blind_med_et_kendt_input(tmp_path, monkeypatch):
    """Den positive kontrol: scanneren skal finde alle tre dict-former på event_bus i et input vi selv kender.

    Før lånte testen et rigtigt ``bridge_presence.publish({...})`` i produktionskoden som kontrol. Da det kald blev
    refaktoreret til ``publish(self._payload())`` fandt scanneren «ingenting» og CI fejlede, selvom scanneren var uden fejl.
    Nu er kontrollen uafhængig af produktionskoden — og stadig lige skarp: en blind scanner fejler HER.

    Alle tre former (literal, comprehension, ``dict(...)``) tjekkes på ``event_bus``; ``bridge_presence``-kaldet har kun
    comprehension-formen og listes separat som den legitime signatur. Kontrollen dækker OGSÅ standardkaldet uden rod (Codex'
    fund): en scanner der returnerede ``[]`` når ``rod`` mangler, ville ellers være falsk grøn BÅDE her og i repo-vagten, fordi
    begge ellers kun ville ses med en eksplicit rod.
    """
    from core.eventbus.publish_scan import dict_form_publish_calls

    for navn in ("core", "apps", "scripts"):
        (tmp_path / navn).mkdir()
    (tmp_path / "core" / "kendt.py").write_text(
        "def f(event_bus, bridge_presence, rows):\n"
        "    event_bus.publish({'kind': 'x'})\n"                              # linje 2: dict-literal på event_bus
        "    event_bus.publish({k: 1 for k in rows})\n"                       # linje 3: dict-comprehension på event_bus
        "    event_bus.publish(dict(kind='x'))\n"                             # linje 4: dict(...) på event_bus
        "    bridge_presence.publish({k: 1 for k in rows})\n"                 # linje 5: legitim signatur, men listes
        "    event_bus.publish('familie.hændelse', {'a': 1})\n"               # linje 6: KORREKT form — må ikke flagges
        "    event_bus.publish(payload_der_er_en_variabel)\n",                # linje 7: ikke et dict-udtryk — flagges ikke
        encoding="utf-8",
    )
    fund = dict_form_publish_calls(tmp_path)
    assert fund == [
        "core/kendt.py:2 (event_bus)", "core/kendt.py:3 (event_bus)", "core/kendt.py:4 (event_bus)",
        "core/kendt.py:5 (bridge_presence)",
    ]
    assert [f for f in fund if "(event_bus)" in f] == fund[:3]            # og receiver-filteret skiller bus fra presence
    # Standardkaldet (ingen rod) skal finde det samme, når repo-roden peger på det kendte input — ellers er den rigtige
    # repo-vagt ikke bevist at kunne finde noget.
    monkeypatch.setattr("core.eventbus.publish_scan._repo_root", lambda: tmp_path)
    assert dict_form_publish_calls() == fund
