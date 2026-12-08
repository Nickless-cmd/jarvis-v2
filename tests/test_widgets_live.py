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
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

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


@pytest.mark.asyncio
@pytest.mark.parametrize("instans", ["", "   ", "to flader", "../anden"])
async def test_live_ruten_afviser_tomt_eller_ugyldigt_instans_id(live, monkeypatch, instans):
    """Manglende validering ville lade streams krydse mellem fladeinstanser."""
    monkeypatch.setattr(live, "_require_owner", lambda: None)

    with pytest.raises(HTTPException) as fejl:
        await live.widgets_live("system", instans=instans)

    assert fejl.value.status_code == 400
    assert "instans" in str(fejl.value.detail).lower()


def test_nye_live_kilder_laeser_eksisterende_runtime_tilstand(live, monkeypatch):
    """Et brud ville erstatte serverens read-only helpers med opdigtede data."""
    fake_db = SimpleNamespace(
        recent_visible_runs=lambda **kw: [{"run_id": "run-1", "status": "running", "valg": kw}],
        get_heartbeat_runtime_state=lambda: {"schedule_state": "active", "due": False},
    )
    monkeypatch.setitem(sys.modules, "core.runtime.db", fake_db)

    runs = live._visible_runs_snapshot()
    heartbeat = live._heartbeat_snapshot()

    assert runs["runs"] == [
        {
            "run_id": "run-1",
            "status": "running",
            "valg": {"limit": 5, "include_running": True},
        }
    ]
    assert heartbeat["state"] == {"schedule_state": "active", "due": False}
    assert {"system", "visible_runs", "heartbeat"} <= set(live._KILDER)


@pytest.mark.asyncio
async def test_ukendt_live_kilde_giver_klar_404(live, monkeypatch):
    monkeypatch.setattr(live, "_require_owner", lambda: None)

    with pytest.raises(HTTPException) as fejl:
        await live.widgets_live("https://example.invalid/data", instans="flade-1")

    assert fejl.value.status_code == 404
    assert fejl.value.detail == "ukendt live-kilde: https://example.invalid/data"

@pytest.mark.asyncio
@pytest.mark.parametrize("uid,role", [("", ""), ("", "owner"), ("peer", "external"), ("guest", "guest")])
async def test_live_stream_refuses_unbound_and_non_owner_before_reading(live, monkeypatch, uid, role):
    from core.identity import users, workspace_context
    from apps.api.jarvis_api.routes import central_auth

    monkeypatch.setattr(workspace_context, "current_user_id", lambda: uid)
    monkeypatch.setattr(workspace_context, "current_role", lambda: role)
    monkeypatch.setattr(users, "find_user_by_discord_id", lambda _: SimpleNamespace(role="guest"))
    monkeypatch.setattr(central_auth, "_unbound_owner_allowed", lambda: True)
    calls = []
    monkeypatch.setitem(live._KILDER, "system", lambda: calls.append(1) or {"load1": 1})
    with pytest.raises(HTTPException) as error:
        await live.widgets_live("system", instans="flade-1")
    assert error.value.status_code == 403
    assert calls == []


@pytest.mark.asyncio
async def test_live_stream_keeps_authenticated_owner_access(live, monkeypatch):
    from core.identity import workspace_context

    monkeypatch.setattr(workspace_context, "current_user_id", lambda: "owner-user")
    monkeypatch.setattr(workspace_context, "current_role", lambda: "owner")
    monkeypatch.setitem(live._KILDER, "system", lambda: {"load1": 1})
    response = await live.widgets_live("system", instans="flade-1")
    frame = await anext(response.body_iterator)
    assert '"load1": 1' in frame
    await response.body_iterator.aclose()
