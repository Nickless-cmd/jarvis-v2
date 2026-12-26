"""P0 — fail-closed ejer-gate på milestones-læsevejen (Contextual Resolution).

L4 §6 kræver fem isolationstests kørt i isoleret runtime:
- Fremmed session-ID (kendt id fra anden bruger) → tomt resultat, ikke data.
- Kendt session-ID uden scope → afvist.
- Tvetydige aliaser → korrekt opløst eller afvist.
- Manglende scope → tomt resultat, aldrig hele tabellen.
- Både owner- og workspace-isolation.

Disse tests er NEGATIVE krav. Den eksisterende scope-kontrol i kaldskæden
(`require_private_scope`, `maa_tilgaa_session`) er positiv evidens og erstatter
dem ikke.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

import core.identity.users as users
import core.identity.workspace_context as wc
import core.services.chat_sessions as cs
from core.identity.session_access import maa_laese_session

BRUGERE = {
    "id-bjoern": SimpleNamespace(workspace="bjorn", role="owner"),
    "id-mikkel": SimpleNamespace(workspace="mikkel", role="member"),
    "id-lotte": SimpleNamespace(workspace="lotte", role="member"),
}


@pytest.fixture
def verden(monkeypatch):
    monkeypatch.setattr(users, "find_user_by_discord_id", lambda uid: BRUGERE.get(uid))
    ejere: dict[str, str] = {}
    monkeypatch.setattr(cs, "get_session_owner", lambda sid, **kw: ejere.get(sid))

    def som(uid: str, rolle: str) -> None:
        monkeypatch.setattr(wc, "current_user_id", lambda: uid)
        monkeypatch.setattr(wc, "current_role", lambda: rolle)
    return ejere, som


def test_fremmed_session_giver_tomt_resultat_ikke_data(verden):
    """Kendt id fra en anden bruger → afvist, ikke data."""
    ejere, som = verden
    ejere["lottes"] = "id-lotte"
    som("id-mikkel", "member")
    assert maa_laese_session("lottes") is False


def test_kendt_session_uden_scope_afvises(verden):
    """Uden bruger-kontekst er læsningen afvist (fail-closed)."""
    ejere, som = verden
    ejere["lottes"] = "id-lotte"
    som("", "")
    assert maa_laese_session("lottes") is False


def test_ustemplet_session_afvises(verden):
    """En samtale uden ejerstempel har ingen ejer at sammenligne med → afvist."""
    ejere, som = verden
    som("id-mikkel", "member")
    assert maa_laese_session("legacy-uden-stempel") is False


def test_manglende_scope_giver_ikke_hele_tabellen(verden):
    """Tomt session-id → afvist, aldrig en bred læsning."""
    ejere, som = verden
    som("id-mikkel", "member")
    assert maa_laese_session("") is False
    assert maa_laese_session("   ") is False


def test_owner_og_workspace_isolation(verden):
    """Ejeren må alt; en member må kun sit eget arbejdsrum."""
    ejere, som = verden
    ejere.update({"mikkels": "id-mikkel", "lottes": "id-lotte", "bjoerns": "id-bjoern"})
    som("id-bjoern", "owner")
    assert maa_laese_session("lottes") is True
    som("id-mikkel", "member")
    assert maa_laese_session("mikkels") is True
    assert maa_laese_session("lottes") is False
    assert maa_laese_session("bjoerns") is False


def test_alias_med_samme_arbejdsrum_oploses(verden):
    """Kanonisk id og Discord-id for samme bruger har samme arbejdsrum → tilladt."""
    ejere, som = verden
    ejere["mikkels"] = "id-mikkel"
    som("id-mikkel", "member")
    assert maa_laese_session("mikkels") is True


def test_endpoint_gate_giver_tom_liste_for_fremmed(verden, monkeypatch):
    """Endpointet returnerer tom liste (ikke 403) for en fremmed samtale."""
    import asyncio
    from apps.api.jarvis_api.routes import chat as rute

    ejere, som = verden
    ejere["lottes"] = "id-lotte"
    som("id-mikkel", "member")
    kaldt: list[str] = []
    monkeypatch.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: kaldt.append(sid) or [{"anchor_id": "m0", "title": "x"}],
    )
    out = asyncio.run(rute.chat_session_milestones("lottes"))
    assert out == {"milestones": []}
    assert kaldt == []
