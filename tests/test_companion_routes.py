"""Companion-ruterne — og især husstands-gaten på Sansernes Arkiv.

Jarvis skrev: «Grænsen skal ligge i auth-laget ... ikke kun ved at skjule UI'et.»
Derfor testes RUTEN, ikke en klient. En fane kan skiftes ud; en dependency kan
ikke omgås af en anden app — heller ikke af en fremtidig desktop-flade.

Bjørn præciserede grænsen 2026-09-02: arkivet er for ham OG Michelle, som bor i
hjemmet. Mikkel, Rune og Lotte er familie med hver deres samtale, men de bor her
ikke. Testene navngiver derfor rollerne efter mennesker, så det er tydeligt hvad
de faktisk beskytter.
"""
from __future__ import annotations

import pytest


# ── 2. SANSERNES ARKIV — OWNER-ONLY ─────────────────────────────────────────
#
# Jarvis skrev: «Grænsen skal ligge i auth-laget (owner-verifikation), ikke kun
# ved at skjule UI'et.» Derfor testes RUTEN, ikke en klient. En fane kan skiftes
# ud; en dependency kan ikke omgås af en anden app.

def _client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes.companion import router
    app = FastAPI()
    app.include_router(router)
    return TestClient(app, raise_server_exceptions=False)


def _token(role: str) -> str:
    from core.runtime.jarvisx_auth import issue_token
    return issue_token(user_id="tester", role=role)["token"]


def test_senses_kraever_token():
    r = _client().get("/companion/senses")
    assert r.status_code == 401


def test_familie_afvises_med_403():
    """Mikkel, Rune og Lotte er `member`. Arkivet rager dem ikke."""
    r = _client().get("/companion/senses",
                      headers={"Authorization": f"Bearer {_token('member')}"})
    assert r.status_code == 403
    assert "household" in r.json()["detail"].lower()


def test_michelle_slipper_ind(monkeypatch):
    """Michelle er `partner`: hun deler det rum Jarvis sanser."""
    import core.services.visual_memory as vm
    monkeypatch.setattr(vm, "get_visual_memories",
                        lambda **kw: [{"description": "lys på bordet"}], raising=False)
    r = _client().get("/companion/senses",
                      headers={"Authorization": f"Bearer {_token('partner')}"})
    assert r.status_code == 200
    assert r.json()["count"] == 1


def test_senses_afviser_guest_med_403():
    r = _client().get("/companion/senses",
                      headers={"Authorization": f"Bearer {_token('guest')}"})
    assert r.status_code == 403


def test_senses_afviser_forfalsket_token():
    r = _client().get("/companion/senses",
                      headers={"Authorization": "Bearer ikke.et.token"})
    assert r.status_code == 401


def test_senses_slipper_owner_ind(monkeypatch):
    import core.services.visual_memory as vm
    monkeypatch.setattr(vm, "get_visual_memories",
                        lambda **kw: [{"description": "lys på bordet"}], raising=False)
    r = _client().get("/companion/senses",
                      headers={"Authorization": f"Bearer {_token('owner')}"})
    assert r.status_code == 200
    assert r.json()["count"] == 1


def test_partner_faar_ikke_ekstra_magt_af_adgangen():
    """Husstands-adgangen aabner ÉT navngivet rum — ikke medlems-fladen.

    Maalt 22/11-2026 (Bjørn): «husagang er tilgængelige for både Michelle og
    jeg.. resten er ikk brugere her i huset, de er externe.» Husadgangen ligger
    derfor som et NAVNGIVET tillæg kun for `partner` — ikke i medlems-saettet,
    som ogsaa daekker eksterne. Denne test maaler at tillægget er praecis det,
    og at det ikke kan vokse ubemærket: den gamle form kraevede et TOMT tillæg
    og fangede derfor hverken tillægget eller en laekage ind i det.
    """
    from core.services.permission_engine import _PARTNER_BY_MODE, allowed_tools
    partner = allowed_tools(role="partner", mode="chat")
    member = allowed_tools(role="member", mode="chat")
    tillæg = _PARTNER_BY_MODE.get("chat", frozenset())
    assert partner == member | tillæg
    assert tillæg <= {"home_assistant", "search_sessions", "search_chat_history"}, (
        "husadgangen maa kun aabne huset og brugerens EGNE samtaler"
    )


def test_gaten_sidder_paa_ruten_ikke_i_handleren(monkeypatch):
    """Selv hvis arkivet var utilgængeligt, må familie ALDRIG nå handleren.
    403 skal komme før noget som helst forsøg på at læse data."""
    import core.services.visual_memory as vm

    def _boom(**kw):
        raise AssertionError("handleren blev kørt for en ikke-owner")

    monkeypatch.setattr(vm, "get_visual_memories", _boom, raising=False)
    r = _client().get("/companion/senses",
                      headers={"Authorization": f"Bearer {_token('member')}"})
    assert r.status_code == 403


def test_companion_weather(monkeypatch):
    from core.tools import simple_tools_web
    calls = []

    def weather(args):
        calls.append(args)
        return {"city": "Århus, DK", "status": "ok", "temp_c": 0, "forecast_error": "private",
                "now": {"wind_ms": 3, "sunrise": "2026-12-29T08:30", "lat": 99},
                "hourly": [{"temp_c": 2, "time": "2026-12-29 21:00", "debug": "private", "chance_pct": 0}]}

    monkeypatch.setattr(simple_tools_web, "_exec_get_weather", weather)
    client = _client()

    def post(city, role="owner"):
        headers = {"Authorization": f"Bearer {_token(role)}"} if role else {}
        return client.post("/companion/weather", headers=headers, json={"city": city})

    assert post("Århus", "").status_code == 401
    assert post("Århus", "guest").status_code == 403
    assert post("   ").status_code == 422
    assert post("55.2,10.4").status_code == 422
    assert calls == []
    r = post(" Århus ")
    assert calls == [{"city": "Århus", "mode": "hourly", "hours": 12}]
    assert r.status_code == 200
    assert r.headers["cache-control"] == "private, no-store"
    assert r.json() == {"city": "Århus, DK", "temp_c": 0, "feels_like_c": None, "description": None,
                        "wind_ms": 3, "sunrise": "2026-12-29T08:30",
                        "hourly": [{"temp_c": 2, "time": "2026-12-29 21:00", "chance_pct": 0, "description": None}]}
    monkeypatch.setattr(simple_tools_web, "_exec_get_weather", lambda args: {"error": "private"})
    failed = post("Århus")
    assert failed.status_code == 503 and "private" not in failed.text
