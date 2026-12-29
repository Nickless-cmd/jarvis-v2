"""Continuity-v1 inkrement 5: uafhængige afbrydere og rollback (spec §11).

«Allow independent disablement of proactive notices, local phrasing, new prompt selection and individual
source refreshes. Stop an affected path immediately on scope leakage, false completion, invalid receipts or
repeated effects.» «Never restore the premature acknowledgment behavior, bypass live rights or revert a
deletion.» «A disabled sensor is a user choice. Never re-enable it to fill a gap.»
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from core.services.continuity_ingest import Ingestor, SourceRegistry, SourceSpec
from core.services.continuity_local import LocalVoice
from core.services.continuity_notices import Notices
from core.services.continuity_projector import Projector
from core.services.continuity_records import Audience
from core.services.continuity_store import ContinuityStore
from core.services.continuity_switches import PATHS, Switches
from core.services.continuity_vocabulary import Vocabulary

NOW = datetime(2026, 12, 28, 13, 0, tzinfo=UTC)
CHAT = Audience(owner_id="u1", workspace="w", mode="chat", destination="local")


def _clock():
    return NOW


class KV:
    """Stedfortræder for runtime-state: det samme dict kan genbruges for at simulere en genstart."""

    def __init__(self):
        self.data: dict = {}

    def get(self, key, default):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value


@pytest.fixture
def kv():
    return KV()


@pytest.fixture
def store(tmp_path):
    return ContinuityStore(tmp_path / "c.db", clock=_clock)


@pytest.fixture
def switches(store, kv):
    return Switches(store, clock=_clock, kv_get=kv.get, kv_set=kv.set)


# ── standard og uafhængighed ────────────────────────────────────────────────

def test_ny_adfaerd_starter_slukket_og_notifikationer_er_en_hovedkontakt_der_ikke_taender_noget(switches):
    assert PATHS == ("handoff", "local_voice", "notices", "ingest")
    assert (switches.is_on("handoff"), switches.is_on("local_voice")) == (False, False)
    assert switches.is_on("notices") is True  # hovedkontakten; hver ejers kategorier er stadig FRA
    assert switches.is_on("ingest") is True  # indtagelsen skriver kun til lageret og udtrykker intet


def test_at_taende_en_sti_kraever_ejeren_selv_men_en_vagt_maa_slukke(switches):
    for who in ("", "system", "model", "guard", "OWNER", None):
        assert switches.set("handoff", True, by=who).status == "refused"
    assert switches.set("handoff", True, by="owner").status == "set" and switches.is_on("handoff") is True
    assert switches.set("handoff", False, by="guard", reason="scope-lækage").status == "set"
    assert switches.is_on("handoff") is False


def test_en_ukendt_sti_afvises(switches):
    assert switches.set("findes-ikke", False, by="owner").reason == "unknown_path"
    assert switches.rollback(["findes-ikke"], reason="x")["refused"] == ["findes-ikke"]


def test_stierne_er_uafhaengige(switches):
    switches.set("handoff", True, by="owner")
    switches.set("local_voice", True, by="owner")
    switches.rollback(["local_voice"], reason="falsk kvittering")
    assert (switches.is_on("handoff"), switches.is_on("local_voice")) == (True, False)


def test_rollback_slukker_de_navngivne_stier_og_logger_hvorfor(switches):
    switches.set("handoff", True, by="owner")
    switches.set("local_voice", True, by="owner")
    out = switches.rollback(["handoff", "local_voice"], reason="ugyldig kvittering", evidence_refs=("git:abc", "t7"))
    assert out["rolled_back"] == ["handoff", "local_voice"]
    assert (switches.is_on("handoff"), switches.is_on("local_voice")) == (False, False)
    entries = [e for e in switches.log() if e["action"] == "rollback"]
    assert [(e["path"], e["reason"], e["by"]) for e in entries] == [
        ("handoff", "ugyldig kvittering", "guard"), ("local_voice", "ugyldig kvittering", "guard")]
    assert entries[0]["evidence"] == ["git:abc", "t7"]


def test_rollback_er_idempotent_og_en_allerede_slukket_sti_er_ikke_en_fejl(switches):
    out = switches.rollback(["handoff"], reason="x")
    assert out["rolled_back"] == ["handoff"] and switches.is_on("handoff") is False
    assert switches.rollback(["handoff"], reason="igen")["rolled_back"] == ["handoff"]


def test_kontakter_og_log_overlever_en_genstart(store, kv):
    first = Switches(store, clock=_clock, kv_get=kv.get, kv_set=kv.set)
    first.set("local_voice", True, by="owner")
    first.rollback(["notices"], reason="gentagen effekt")
    again = Switches(store, clock=_clock, kv_get=kv.get, kv_set=kv.set)
    assert again.is_on("local_voice") is True and again.is_on("notices") is False
    assert [e["path"] for e in again.log() if e["action"] == "rollback"] == ["notices"]


# ── lokal formulering ───────────────────────────────────────────────────────

def test_slukket_lokal_formulering_svarer_ikke_og_siger_det(store, kv, switches):
    voice = LocalVoice(store, Vocabulary(store, clock=_clock), clock=_clock, switches=switches)
    answer = voice.answer(CHAT, "summary", provider_status="unavailable")
    assert [c.kind for c in answer.clauses] == ["disabled"]
    assert answer.text == "Lokale svar er slået fra."
    switches.set("local_voice", True, by="owner")
    assert [c.kind for c in voice.answer(CHAT, "summary", provider_status="unavailable").clauses] != ["disabled"]


# ── notifikationer ──────────────────────────────────────────────────────────

def test_hovedkontakten_slukker_valgfrie_meddelelser_men_aldrig_en_alarm(store, kv, switches):
    notices = Notices(store, clock=_clock, switches=switches)
    notices.set_enabled("u1", "episode", True, by="owner")
    assert notices.decide("u1", "episode", "a", urgency="optional").send is True
    switches.rollback(["notices"], reason="gentagen effekt")
    off = notices.decide("u1", "episode", "b", urgency="optional")
    assert (off.send, off.reason) == (False, "disabled_globally")
    assert notices.decide("u1", "episode", "b", urgency="mandatory").send is True  # en alarm kan ikke slås fra
    assert notices.decide("u1", "obligation", "b", urgency="mandatory").send is True


# ── enkelte kilder ──────────────────────────────────────────────────────────

def _raw(key, kind="source.sample", hhmm="12:00"):
    return {"source": "kilde", "dedupe_key": key, "kind": kind, "subject": "kilde",
            "occurred_at": f"2026-12-28T{hhmm}:00Z", "fields": {}}


@pytest.fixture
def ing(store, switches):
    registry = SourceRegistry()
    registry.register(SourceSpec(name="kilde", scope="shared", expected_interval_s=300))
    registry.register(SourceSpec(name="anden", scope="shared"))
    return Ingestor(store, registry, clock=_clock, switches=switches)


def test_en_slukket_kilde_afvises_og_bliver_et_eksplicit_hul_ikke_stilhed(store, ing, switches):
    assert ing.ingest(_raw("a", hhmm="11:00")) == "added"
    assert ing.disable_source("kilde", by="owner").status == "set"
    assert ing.ingest(_raw("b", hhmm="12:00")) == "rejected:source_disabled"
    values = Projector(store, clock=_clock, partition="shared",
                       expected_intervals={"kilde": 300}).compute()
    gap = values["unknown_intervals"][0]
    assert (gap["state"], gap["reason"], gap["end"]) == ("disabled", "disabled_by_owner", None)
    assert [o.dedupe_key for _, o in store.observations() if o.kind == "source.sample"] == ["a"]


def test_en_kilde_er_uafhaengig_af_de_andre(ing):
    ing.disable_source("kilde", by="owner")
    assert ing.ingest({**_raw("x"), "source": "anden"}) == "added"


def test_en_slukket_kilde_tændes_aldrig_igen_for_at_fylde_et_hul(store, ing, switches):
    ing.disable_source("kilde", by="owner")
    for i in range(3):
        assert ing.ingest(_raw(f"r{i}", hhmm=f"12:0{i}")) == "rejected:source_disabled"
    assert switches.source_enabled("kilde") is False  # kun ejeren kan tænde den igen


def test_kun_ejeren_selv_kan_taende_en_kilde_og_genaktivering_lukker_hullet(store, ing, switches):
    ing.disable_source("kilde", by="owner")
    for who in ("system", "guard", "", None, "OWNER"):
        assert ing.enable_source("kilde", by=who).status == "refused"
    assert switches.source_enabled("kilde") is False
    assert ing.enable_source("kilde", by="owner").status == "set"
    assert ing.ingest(_raw("c", hhmm="12:30")) == "added"
    gap = Projector(store, clock=_clock, partition="shared").compute()["unknown_intervals"][0]
    assert gap["state"] == "disabled" and gap["end"] is not None  # hullet er LUKKET af genaktiveringen


def test_en_vagt_maa_slukke_en_kilde_men_ikke_taende_den(ing, switches):
    assert ing.disable_source("kilde", by="guard").status == "set"
    assert switches.source_enabled("kilde") is False


def test_en_ukendt_kilde_kan_ikke_slukkes_eller_tændes(ing):
    assert ing.disable_source("findes-ikke", by="owner").reason == "unknown_source"
    assert ing.enable_source("findes-ikke", by="owner").reason == "unknown_source"


def test_kildekontakten_overlever_en_genstart(store, kv):
    registry = SourceRegistry()
    registry.register(SourceSpec(name="kilde", scope="shared"))
    first = Ingestor(store, registry, clock=_clock, switches=Switches(store, clock=_clock, kv_get=kv.get, kv_set=kv.set))
    first.disable_source("kilde", by="owner")
    second = Ingestor(store, registry, clock=_clock, switches=Switches(store, clock=_clock, kv_get=kv.get, kv_set=kv.set))
    assert second.ingest(_raw("z")) == "rejected:source_disabled"
