"""Den levende ressource-bro: revisionen er en AENDRINGS-detektor.

Broen blev bygget og maalt manuelt (8/12-2026), men havde ingen testfil. Den
foerste maaling i drift afsloerede hvorfor det betyder noget: `tid` laa i det
snapshot der blev hashet, saa revisionen steg ved HVERT tick — ogsaa naar load,
hukommelse og værktøjstællere stod stille. Dermed kunne «foraeldet» aldrig
indtraede, fordi der altid kom en frisk ramme. Testene her beviser baade
ændrings-detektionen og den graense der goer den meningsfuld.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

_ROUTE = (
    Path(__file__).resolve().parents[1]
    / "apps"
    / "api"
    / "jarvis_api"
    / "routes"
    / "widgets_live.py"
)


def _modul():
    """Importér routen uden at gaa gennem app-fabrikken (den kraever hele app'en)."""
    spec = importlib.util.spec_from_file_location("widgets_live_testmod", _ROUTE)
    assert spec and spec.loader, f"kunne ikke loade {_ROUTE}"
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def live():
    """Frisk modul pr. test — revisionstilstanden er proces-global."""
    return _modul()


def test_revision_staar_stille_naar_kun_tidsstemplet_aendrer_sig(live):
    """Kernen i rettelsen: `tid` er et maaletidspunkt, ikke en aendring.

    Uden dette ville revisionen stige hvert tick, fladen ville aldrig kunne
    vise «foraeldet», og hver ramme ville se ny ud selv om intet var nyt.
    """
    foerste = {"tid": "2026-12-08T19:51:29.957074+00:00", "load1": 1.74}
    anden = {"tid": "2026-12-08T19:51:32.026891+00:00", "load1": 1.74}

    rev_1 = live._revision_for("system", foerste)
    rev_2 = live._revision_for("system", anden)

    assert rev_1 == rev_2, "revisionen steg paa et tidsstempel alene"
    assert rev_2 == 1, "revisionen skal staa paa 1 naar intet indhold er skiftet"


def test_revision_stiger_naar_indholdet_aendrer_sig(live):
    """En faktisk aendring SKAL give en ny revision — ellers er broen doed."""
    foerste = {"tid": "2026-12-08T19:51:29.957074+00:00", "load1": 1.74}
    aendret = {"tid": "2026-12-08T19:51:29.957074+00:00", "load1": 2.91}

    rev_1 = live._revision_for("system", foerste)
    rev_2 = live._revision_for("system", aendret)

    assert rev_2 > rev_1, "en aendret load gav ingen ny revision"


def test_revision_stiger_naar_en_vaerktoejstaeller_aendrer_sig(live):
    """Den mindste substantielle aendring skal fanges, ikke kun de store felter."""
    foerste = {"tid": "t1", "tool_usage": [{"tool": "bash", "kald": 122105, "fejl": 6932}]}
    aendret = {"tid": "t1", "tool_usage": [{"tool": "bash", "kald": 122106, "fejl": 6932}]}

    # Rækkefølgen er en del af testen: revisionen er en tæller, så den FØRSTE
    # observation skal være den gamle. Ellers måler vi bare at tælleren stiger.
    rev_foer = live._revision_for("system", foerste)
    rev_efter = live._revision_for("system", aendret)

    assert rev_efter > rev_foer, "en aendret værktøjstæller gav ingen ny revision"


def test_revisionen_er_pr_kilde(live):
    """To kilder maa ikke dele revision — ellers ser en flade en andens skridt."""
    snap = {"tid": "t1", "x": 1}
    live._revision_for("system", snap)
    anden = live._revision_for("anden_kilde", snap)
    assert anden == 1, "en ny kilde skal starte sin egen revision paa 1"


def test_flygtige_felter_indeholder_kun_tid(live):
    """Vagten: tilfoejer nogen et nyt flygtigt felt, skal det vaere et bevidst valg.

    Fejler denne, er det fordi `_FLYGTIGE_FELTER` blev aendret — og saa skal
    testen ovenfor (revision stille) læses igen med det nye felt for oeje.
    """
    assert live._FLYGTIGE_FELTER == ("tid",)
