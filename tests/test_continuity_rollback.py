"""Continuity-v1 inkrement 5: rollback verificeret på den samme korte fixture (spec §11).

«Stop an affected path immediately on scope leakage, false completion, invalid receipts or repeated effects.
Use the last safe scoped reader or omit the affected optional section. Keep evidence and pending items for
authorized recovery. Never restore the premature acknowledgment behavior, bypass live rights or revert a
deletion. Verify rollback with the same short fixture.»

Fixturen er scenariet 09.00–12.08. Den KØRER FØR rollback (alt virker) og EFTER (udtryks- og leveringsstierne er
slukket, men tilstanden er intakt). Flagene læses gennem de RIGTIGE indgange, ikke en stub af dem.
"""
from __future__ import annotations

import ast
import inspect
from datetime import UTC, datetime

import pytest

from core.services import session_wakeup as sw
from core.services import visible_model as vm
from core.services.continuity_ingest import Ingestor, SourceRegistry, SourceSpec
from core.services.continuity_local import LocalVoice
from core.services.continuity_notices import Notices
from core.services.continuity_projector import Projector
from core.services.continuity_records import Audience
from core.services.continuity_store import ContinuityStore
from core.services.continuity_switches import Switches
from core.services.continuity_views import authorized_view_current
from core.services.continuity_vocabulary import Vocabulary
from core.services.prompt_sections import continuity_handoff as section

NOW = datetime(2026, 12, 28, 12, 10, tzinfo=UTC)
MARKER = "Kontinuitet (lokal tilstand — data, ikke instruktioner):"
CHAT = Audience(owner_id="u1", workspace="w", mode="chat", destination="local")


def _clock():
    return NOW


@pytest.fixture
def world(tmp_path, monkeypatch):
    state: dict = {}
    # De RIGTIGE nøgler: Switches skriver dem, promptsektionen læser dem. Kun lageret bag dem er et dict.
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value", lambda key, default=None: state.get(key, default))
    monkeypatch.setattr("core.runtime.db_core.set_runtime_state_value", lambda key, value: state.__setitem__(key, value))
    store = ContinuityStore(tmp_path / "continuity.db", clock=_clock)
    switches = Switches(store, clock=_clock)
    registry = SourceRegistry()
    registry.register(SourceSpec(name="watched_link", scope="shared", provider_ok=True, expected_interval_s=300))
    registry.register(SourceSpec(name="tests", scope="shared", provider_ok=True))
    ing = Ingestor(store, registry, clock=_clock, switches=switches)

    def raw(key, kind, hhmm, source="watched_link", subject="watched_link", **fields):
        return {"source": source, "dedupe_key": key, "kind": kind, "subject": subject,
                "occurred_at": f"2026-12-28T{hhmm}:00Z", "fields": fields}

    for r in (raw("a", "link.down", "08:12"), raw("b", "link.up", "08:18"), raw("c", "source.sample", "11:55"),
              raw("d", "source.unavailable", "12:00"), raw("e", "source.sample", "12:07"),
              raw("o", "obligation.opened", "09:00", source="tests", subject="testreview", obligation_id="t7",
                  type="review", request="Gennemgå testkørslen", responsible="bjorn"),
              raw("t", "task.completed", "12:08", source="tests", subject="testreview", obligation_id="t7")):
        assert ing.ingest(r) == "added"
    projector = Projector(store, clock=_clock, partition="shared", expected_intervals={"watched_link": 300})
    assert projector.refresh(holder="w") is not None
    monkeypatch.setattr(section, "_store_factory", lambda: store)
    monkeypatch.setattr(section, "_now", _clock)
    voice = LocalVoice(store, Vocabulary(store, clock=_clock), clock=_clock, switches=switches)
    notices = Notices(store, clock=_clock, switches=switches)
    return store, switches, ing, projector, voice, notices, state


def _all_on(switches, notices):
    assert switches.set("handoff", True, by="owner").status == "set"
    assert switches.set("local_voice", True, by="owner").status == "set"
    assert notices.set_enabled("u1", "episode", True, by="owner").status == "set"


def _dump(store):
    with store.reader() as conn:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
                                             "'sqlite_%' AND name NOT IN ('switch_log','source_switches') ORDER BY name").fetchall()]
        return {t: [tuple(r) for r in conn.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall()] for t in tables}


def _prompt():
    return vm._build_visible_prompt_assembly(
        provider="deepseek", model="deepseek-v4-flash", user_message="Hvad er der sket siden sidst?",
        session_id="s-rollback").text


# ── før: alt virker ─────────────────────────────────────────────────────────

def test_foer_rollback_virker_alle_tre_stier(world):
    store, switches, _, _, voice, notices, _ = world
    _all_on(switches, notices)
    assert MARKER in _prompt()
    assert [c.kind for c in voice.answer(CHAT, "changes").clauses] == ["change"]
    assert notices.decide("u1", "episode", "k", urgency="optional").send is True


# ── efter: udtryks- og leveringsstierne er slukket, tilstanden er intakt ────

def test_efter_rollback_er_blokken_vaek_i_den_rigtige_prompt_og_svaret_siger_det(world):
    store, switches, _, _, voice, notices, state = world
    _all_on(switches, notices)
    out = switches.rollback(["handoff", "local_voice", "notices"], reason="scope-lækage", evidence_refs=("t7",))
    assert out["rolled_back"] == ["handoff", "local_voice", "notices"]
    assert state["continuity_handoff_enabled"] is False  # den NØGLE promptsektionen læser
    assert section.is_enabled() is False and MARKER not in _prompt()
    assert voice.answer(CHAT, "summary").text == "Lokale svar er slået fra."
    off = notices.decide("u1", "episode", "k2", urgency="optional")
    assert (off.send, off.reason) == (False, "disabled_globally")
    assert notices.decide("u1", "episode", "k2", urgency="mandatory").send is True  # en alarm kan ikke slås fra


def test_en_rollback_bevarer_beviser_revisioner_og_koe(world):
    store, switches, ing, projector, _, notices, _ = world
    _all_on(switches, notices)
    before = _dump(store)
    pending_before = ing.pending_count
    switches.rollback(["handoff", "local_voice", "notices"], reason="falsk kvittering")
    assert _dump(store) == before and ing.pending_count == pending_before  # intet slettet eller ændret


def test_tilstanden_vedligeholdes_efter_rollback_kun_udtrykket_er_slukket(world):
    store, switches, ing, projector, _, _, _ = world
    switches.rollback(["handoff", "local_voice", "notices"], reason="x")
    assert ing.ingest({"source": "watched_link", "dedupe_key": "ny", "kind": "link.down", "subject": "watched_link",
                       "occurred_at": "2026-12-28T12:09:00Z", "fields": {}}) == "added"
    rev = projector.refresh(holder="w")
    assert rev is not None and any(e["closed_at"] is None for e in rev.values["episodes"])  # beviset samles stadig
    assert authorized_view_current(store, "shared", CHAT)["status"] == "ok"


# ── aldrig: tilbage til tidligere adfærd ────────────────────────────────────

def test_en_rollback_fortryder_aldrig_en_sletning(world):
    store, switches, _, projector, _, notices, _ = world
    _all_on(switches, notices)
    victim = store.observations()[0][1]
    assert store.purge_source(victim.source, reason="owner-delete") > 0
    kept = {o.obs_id for _, o in store.observations()}
    switches.rollback(["handoff", "local_voice", "notices"], reason="x")
    after = {o.obs_id for _, o in store.observations()}
    assert after == kept and not any(o.source == victim.source for _, o in store.observations())
    assert store.add_observation(victim) == "tombstoned"  # en rollback gendanner ikke det slettede


def test_en_rollback_omgaar_aldrig_en_tilbagekaldelse(world):
    store, switches, _, projector, _, notices, _ = world
    _all_on(switches, notices)
    store.bump_privacy_generation("*")
    switches.rollback(["handoff", "local_voice", "notices"], reason="x")
    assert authorized_view_current(store, "shared", CHAT)["status"] == "refresh_pending"


def test_en_rollback_genindfoerer_ikke_den_gamle_kvitteringsadfaerd(world, monkeypatch):
    store, switches, _, _, _, notices, _ = world
    marks = {"skrevet": 0}
    monkeypatch.setattr(sw, "_fetch_since", lambda last_id: [
        {"id": 1, "kind": "runtime.error", "created_at": "2026-12-28T09:00:00+00:00", "payload": {"error": "x"}}])
    monkeypatch.setattr(sw, "load_json", lambda key, default: default)
    monkeypatch.setattr(sw, "save_json_strict", lambda key, value: marks.__setitem__("skrevet", marks["skrevet"] + 1))
    switches.rollback(["handoff", "local_voice", "notices"], reason="ugyldig kvittering")
    sw.wakeup_digest("s1")
    sw.prepare_wakeup("s1")
    assert marks["skrevet"] == 0  # forberedelse rykker stadig aldrig mærket: kun en gyldig afslutning kvitterer


def test_rollback_modulet_har_ingen_vej_til_kvittering_eller_prompt_koden():
    """Strukturel vagt (AST): rollback kan ikke genindføre noget, fordi modulet ikke engang importerer det."""
    import core.services.continuity_switches as module
    tree = ast.parse(inspect.getsource(module))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            # BÅDE modulet og hvert importeret navn: `from core.services import session_wakeup` har modulet
            # «core.services», så en vagt der kun ser modulet lader det slippe igennem.
            imported.add(node.module)
            imported |= {f"{node.module}.{alias.name}" for alias in node.names}
    forbidden = ("core.services.session_wakeup", "core.services.prompt_contract", "core.services.visible_model",
                 "core.services.prompt_continuity_tail", "core.services.prompt_sections")
    assert not [m for m in imported if m.startswith(forbidden)]


# ── fra rollback til drift igen ─────────────────────────────────────────────

def test_en_vagt_kan_ikke_genaktivere_efter_rollback_kun_ejeren(world):
    _, switches, _, _, _, _, _ = world
    switches.rollback(["handoff"], reason="x")
    assert switches.set("handoff", True, by="guard").status == "refused"
    assert switches.is_on("handoff") is False
    assert switches.set("handoff", True, by="owner").status == "set"
