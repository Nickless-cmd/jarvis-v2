"""Mandatintegritet gennem hele opgave-livscyklussen.

MÅLT 2/12-2026: `flag()` og `opdater()` klippede prompten ved 12.000 tegn
uden varsel. Fem poster i lageret stod præcis 12.000 tegn lange; for den
ene kunne originalen findes i `chat_messages` (14.535 tegn), for de fire
kunne den ikke. Halen der forsvandt indeholdt sikkerhedskrav og
acceptkriterier — altså netop det en fremtidig læser har brug for.

Kontrakten der pinnes her:

  persistens    — hele mandatet, uklippet
  projektion    — budgetstyret visning MED eksplicit markør og henvisning
  aktivering    — `get()` giver altid hele mandatet
  præsentation  — titel + tldr

En kontekstgrænse må begrænse hvad der VISES. Den må aldrig blive den
eneste tilbageværende kopi af virkeligheden.
"""
from __future__ import annotations

import pytest

from core.services import side_tasks


@pytest.fixture()
def lager(monkeypatch):
    state: list[dict] = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: list(state))
    monkeypatch.setattr(
        side_tasks, "save_json",
        lambda _key, items: state.__setitem__(slice(None), items),
    )
    return state


def _langt_mandat(n: int = 20000) -> str:
    """Et mandat hvis sidste del er det der typisk tabes: krav og kriterier."""
    krop = "C" * (n - 400)
    hale = (
        "\n## SIKKERHEDSKRAV\nEn ugyldig flade må ikke blive en vej uden om en "
        "sikkerhedskontrol.\n## ACCEPTKRITERIER\n- mandatet bevares komplet\n"
        "- halen er læsbar\n"
    )
    tekst = krop + hale
    return tekst[:n] if len(tekst) >= n else tekst + "x" * (n - len(tekst))


def test_mandat_over_12000_gemmes_komplet(lager):
    """Kernefejlen: 20.000 tegn skal ligge i lageret som 20.000 tegn."""
    mandat = _langt_mandat(20000)
    assert len(mandat) == 20000
    ud = side_tasks.flag(title="Stor", prompt=mandat)
    post = side_tasks.get(ud["side_task_id"])
    assert len(post["prompt"]) == 20000
    assert post["prompt_chars"] == 20000
    assert post["prompt"] == mandat


def test_redigering_klipper_ikke_mandatet(lager):
    """En redigering må ikke være den vej hvor et langt mandat alligevel tabes."""
    tid = side_tasks.flag(title="Stor", prompt="kort")["side_task_id"]
    nyt = _langt_mandat(18000)
    side_tasks.opdater(tid, prompt=nyt)
    post = side_tasks.get(tid)
    assert len(post["prompt"]) == 18000
    assert post["prompt_chars"] == 18000


def test_projektion_klipper_visningen_men_bevarer_originalen(lager):
    """En klippet visning er legitim — hvis originalen stadig findes."""
    mandat = _langt_mandat(20000)
    tid = side_tasks.flag(title="Stor", prompt=mandat)["side_task_id"]
    post = side_tasks.get(tid)

    vis = side_tasks.projektion(post)
    assert vis["afkortet"] is True
    assert len(vis["tekst"]) == side_tasks._PROJEKTION_LOFT
    assert vis["fuld_laengde"] == 20000
    assert vis["persistens_ufuldstaendig"] is False
    assert vis["original"], "en klippet visning skal sige hvor originalen er"

    # og originalen er faktisk der — ikke bare påstået
    assert side_tasks.get(tid)["prompt"] == mandat


def test_projektion_under_loftet_er_ikke_klippet(lager):
    tid = side_tasks.flag(title="Kort", prompt="kort mandat")["side_task_id"]
    vis = side_tasks.projektion(side_tasks.get(tid))
    assert vis["afkortet"] is False
    assert vis["tekst"] == "kort mandat"


def test_projektion_siger_hoejt_naar_persistensen_selv_er_klippet(lager):
    """En post fra før 2/12 har tabt halen ved skrivning — det skal ses."""
    tid = side_tasks.flag(title="Gammel", prompt="k" * 12000)["side_task_id"]
    post = side_tasks.get(tid)
    post["prompt_chars"] = 14535          # den var længere da den blev skrevet
    vis = side_tasks.projektion(post)
    assert vis["persistens_ufuldstaendig"] is True
    assert vis["original"] == "", "en tabt hale har ingen original at pege på"
    assert vis["mandat_fuldstaendigt"] is False


def test_halen_overlever_en_genindlaesning(lager):
    """En genstart ændrer ikke mandatet — halen er stadig der."""
    mandat = _langt_mandat(20000)
    tid = side_tasks.flag(title="Stor", prompt=mandat)["side_task_id"]
    foer = side_tasks.get(tid)["prompt"]
    efter = side_tasks.get(tid)["prompt"]   # frisk læsning fra lageret
    assert foer == efter == mandat
    assert "ACCEPTKRITERIER" in efter[-400:]
    assert "SIKKERHEDSKRAV" in efter[-400:]


def test_negativ_kontrol_opdager_tab_i_halen(lager):
    """Vagten skal FEJLE hvis halen forsvinder — ellers måler den intet.

    Uden denne kontrol er de øvrige tests en påstand om at noget virker,
    ikke et bevis. Her klippes posten bevidst, og testen kræver at tabet
    bliver set.
    """
    mandat = _langt_mandat(20000)
    tid = side_tasks.flag(title="Stor", prompt=mandat)["side_task_id"]
    post = side_tasks.get(tid)
    post["prompt"] = post["prompt"][:12000]   # simulerer den gamle adfærd

    vis = side_tasks.projektion(post)
    assert vis["persistens_ufuldstaendig"] is True
    assert "ACCEPTKRITERIER" not in post["prompt"]
    assert vis["fuld_laengde"] == 20000, "tabet skal kunne måles, ikke gættes"
