"""Continuity-v1 inkrement 5: Centralens flade og rute (owner-view, skrivebeskyttet)."""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from apps.api.jarvis_api.routes import central_continuity_v1 as route
from core.runtime import state_store
from core.services.continuity_ingest import Ingestor, SourceRegistry, SourceSpec
from core.services.continuity_projector import Projector
from core.services.continuity_store import ContinuityStore
from core.services.continuity_surface import DB_NAME, build_continuity_surface
from core.services.continuity_switches import Switches


def _now():
    return datetime.now(UTC)


@pytest.fixture
def state_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    return tmp_path


def _populate(path):
    store = ContinuityStore(path / DB_NAME, clock=_now)
    registry = SourceRegistry()
    registry.register(SourceSpec(name="watched_link", scope="shared", provider_ok=True))
    ing = Ingestor(store, registry, clock=_now, switches=Switches(store, clock=_now))
    assert ing.ingest({"source": "watched_link", "dedupe_key": "a", "kind": "source.sample", "subject": "watched_link",
                       "occurred_at": _now().strftime("%Y-%m-%dT%H:%M:%SZ"), "fields": {}}) == "added"
    assert Projector(store, clock=_now, partition="shared").refresh(holder="w") is not None


def test_uden_et_lager_er_fladen_not_started_og_opretter_intet(state_dir):
    out = build_continuity_surface()
    # ``ttft`` følger med også uden kontinuitetslager (målingen er uafhængig af det), og er tom og slukket når intet er målt
    assert out == {"status": "not_started", "reason": "no_store",
                   "ttft": {"version": 1, "enabled": False, "lost": 0, "reports": []}}
    assert not (state_dir / DB_NAME).exists()  # en læsning opretter aldrig filen den læser
    assert not (state_dir / "turn_timeline.db").exists()  # og heller ikke målingens egen fil


def test_med_et_lager_viser_fladen_kilden_og_at_levering_er_umaalt(state_dir):
    _populate(state_dir)
    out = build_continuity_surface()
    assert out["status"] == "ok"
    assert [s["source"] for s in out["sources"]] == ["watched_link"] and out["sources"][0]["enabled"] is True
    assert out["pending_delivery"] == {"measured": False}  # driften er ikke koblet på: umålt, ikke nul
    assert out["local_response"] == {"available": False, "reason": "flag_off"}
    assert out["sections"]["handoff"] == {"on": False, "reason": "flag_off"}


def test_en_fejl_bliver_til_unavailable_og_ikke_til_tomhed(state_dir):
    (state_dir / DB_NAME).write_bytes(b"ikke en sqlite-fil" * 100)
    out = build_continuity_surface()
    assert out["status"] == "unavailable" and out["reason"]


def test_ruten_giver_fladen_med_tidsstempel_og_kraever_owner(state_dir, monkeypatch):
    _populate(state_dir)
    out = route.get_continuity_v1()
    assert out["status"] == "ok" and out["ts"]
    calls = []
    monkeypatch.setattr(route, "_require_owner", lambda: calls.append("gate"))
    route.get_continuity_v1()
    assert calls == ["gate"]  # ruten går gennem owner-gaten FØR den læser noget


def test_ruten_afviser_en_der_ikke_er_owner_uden_at_laese_laeget(state_dir, monkeypatch):
    def deny():
        raise PermissionError("403")

    monkeypatch.setattr(route, "_require_owner", deny)
    monkeypatch.setattr("core.services.continuity_surface.build_continuity_surface",
                        lambda: pytest.fail("fladen må ikke læses uden owner"))
    with pytest.raises(PermissionError):
        route.get_continuity_v1()
