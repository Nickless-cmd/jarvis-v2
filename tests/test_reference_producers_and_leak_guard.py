"""G2: producentintegrationer og lækage-værn (8/12-2026).

Krav (Bjørn):
- Spill storage, media artifacts og legacy-adaptere skal producere referencer.
- Den gamle resultatvej må IKKE føre rådata tilbage i modelkonteksten når den
  nye vej leverer en afgrænset projektion.
- Et mandat-ID alene er ikke bevis for delegerbar myndighed.
"""
from __future__ import annotations

import json

import pytest


@pytest.fixture()
def prod(monkeypatch, isolated_runtime):
    """Produktionskontekst UDEN harness — kontrakten er fail-closed.

    Samme form som den vertikale produktionsvej bruger: de ContextVars
    ``principal_from_runtime`` laeser patcher vi direkte, saa en groen test
    ikke kan vaere et resultat af en lempelig testkontekst.
    """
    from core.eventbus import context as _ebc
    from core.identity import workspace_context as _ws
    from core.services.reference_contract import test_harness

    _ws_current_user = "bjorn"
    _ws_current_ws = "bjorn"
    _ws_current_sess = "sess-prod"
    monkeypatch.setattr(_ws, "current_user_id", lambda: _ws_current_user)
    monkeypatch.setattr(_ws, "current_workspace_name", lambda: _ws_current_ws)
    monkeypatch.setattr(_ws, "current_session_id", lambda: _ws_current_sess)
    monkeypatch.setattr(
        _ebc, "get_actor",
        lambda: {"principal_id": "bjorn", "state": "authenticated", "agent_id": None},
    )
    with test_harness(False):
        yield monkeypatch


def _caller(audience: str = "model"):
    from core.services import reference_contract as rc

    return rc.AccessContext(user_id="bjorn", workspace_id="bjorn", audience=audience)


# ── 1. lækage-værnet: gammel vej må ikke hente rådata ────────────────────

def test_gammel_vej_giver_projektion_ikke_raadata(prod, monkeypatch):
    """Når referencen har en projektion, må read_tool_result ikke levere blobben."""
    from pathlib import Path

    from core.runtime import config as _runtime_config
    from core.services import reference_contract as rc
    from core.services import tool_result_store as trs
    from core.tools import file_tools_exec as fte

    store = rc.create_reference_contract(Path(_runtime_config.JARVIS_HOME))
    rows = {"raekker": [{"i": i, "tekst": "x" * 40} for i in range(400)]}
    ref = store.put(
        payload=rows,
        kind="tool_result",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="bjorn",
        provenance={"producer": "demo"},
        caller=_caller("client"),
    )
    assert ref is not None
    # Den gamle store peger på referencen, præcis som chat_sessions gør.
    rid = trs.save_tool_result(
        "demo", {}, json.dumps(rows),
        extra_fields={"reference_id": ref.id, "reference_revision": ref.revision},
    )
    out = fte._exec_read_tool_result({"result_id": rid})
    assert out["status"] == "ok"
    assert out.get("reference_id") == ref.id
    assert out.get("projection") is True
    # Projektionen er FORMEN, ikke de 400 rækker.
    assert len(out["text"]) < 2000
    assert "i" in out["text"]


def test_lille_resultat_uden_projektion_er_uaendret(prod, monkeypatch):
    """Små resultater leveres direkte som før — værnet må ikke ændre dem."""
    from core.services import tool_result_store as trs
    from core.tools import file_tools_exec as fte

    rid = trs.save_tool_result("demo", {}, "kort svar")
    out = fte._exec_read_tool_result({"result_id": rid})
    assert out["status"] == "ok"
    assert out["text"] == "kort svar"
    assert out.get("projection") is None


# ── 2. media-producenten ──────────────────────────────────────────────────

def test_media_artifact_producerer_reference(prod, tmp_path):
    from core.services import media_artifact as ma

    saved = ma.save_media_artifact(
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 64,
        prompt="test",
        gen_id="gen-1",
        provider="test",
        model="test",
        mime_type="image/png",
        funding_source="test",
        save_dir=tmp_path / "gen",
    )
    assert saved["status"] == "ok"
    assert saved.get("reference_id"), "mediet skal være en reference"
    assert saved["reference_id"].startswith("rr:")


# ── 3. spill-producenten ──────────────────────────────────────────────────

def test_spill_producerer_reference(prod, monkeypatch, tmp_path):
    from core.services import spild

    sti, ref_id = spild.gem_med_reference("x" * 50_000, vaerktoej="bash")
    assert sti and ref_id
    assert ref_id.startswith("rr:")


def test_spill_uden_reference_giver_stadig_sti(prod, monkeypatch):
    """Fejler referencen, er stien stadig gyldig — spild er en fallback."""
    from core.services import spild

    sti, ref_id = spild.gem_med_reference("kort", vaerktoej="bash")
    assert sti
    # Lille tekst kan stadig blive reference; pointen er at stien altid findes.


# ── 4. legacy-adapteren ───────────────────────────────────────────────────

def test_legacy_adapter_bruger_projektion_for_store_resultater(prod):
    from core.services import reference_contract as rc

    stort = {"raekker": [{"i": i, "tekst": "y" * 40} for i in range(400)]}
    view = rc.model_view_for_result("demo", stort, limit=1000)
    assert view is not None
    assert "[ref:" in view
    # Rådata er ikke med i visningen.
    assert len(view) < 3000


def test_legacy_adapter_lille_resultat_uaendret(prod):
    from core.services import reference_contract as rc

    assert rc.model_view_for_result("demo", {"a": 1}, limit=8000) is None


# ── 5. mandat-id alene er ikke bevis ─────────────────────────────────────

def test_opdigtet_mandat_id_afvises(isolated_runtime):
    from core.services import child_authority as ca

    falsk = ca.AgentIdentity(
        agent_id="a1", authority=ca.DELEGATED, mandate_id="man-opdigtet"
    )
    assert ca.may_delegate(falsk, authority=ca.DELEGATED) is False
