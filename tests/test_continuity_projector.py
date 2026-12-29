"""Continuity-v1 inkrement 2, task 2–4: projektoren.

Projektionen er en ren funktion af observationerne i en DETERMINISTISK rækkefølge
(forekomsttid, kilde, generation, sekvens, nøgle) — ikke i indtagelsesrækkefølge. Derfor er
replay lig den inkrementelle kørsel pr. konstruktion, og sen evidens havner på den rigtige
episode (spec §2, R2).
"""
from __future__ import annotations

import itertools
from datetime import UTC, datetime

import pytest

from core.services.continuity_projector import (
    ATTENTION_CLASSES,
    Projector,
    compute_values,
    rank_attention,
)
from core.services.continuity_records import Observation
from core.services.continuity_store import ContinuityStore

NOW = datetime(2026, 12, 28, 12, 10, tzinfo=UTC)


def _clock():
    return NOW


def O(kind, hhmm, *, key=None, day="2026-12-28", subject="watched_link", source="watched_link", **kw):
    ts = f"{day}T{hhmm}:00Z"
    return Observation(
        source=source, source_generation=1, seq=None, dedupe_key=key or f"{kind}@{day}{hhmm}",
        subject=subject, scope="shared", kind=kind, occurred_at=ts, ingested_at=ts, **kw,
    )


@pytest.fixture
def store(tmp_path):
    return ContinuityStore(tmp_path / "c.db", clock=_clock)


@pytest.fixture
def projector(store):
    return Projector(store, clock=_clock, partition="shared")


# ── task 2: episoder ────────────────────────────────────────────────────────

def test_samme_kilde_id_to_gange_er_en_episode_og_opmaerksomheden_aendres_en_gang(store, projector):
    store.add_observation(O("link.down", "08:12", key="e12"))
    before = projector.compute()
    assert store.add_observation(O("link.down", "08:12", key="e12")) == "duplicate"
    after = projector.compute()
    assert after == before
    assert len(after["episodes"]) == 1 and after["episodes"][0]["count"] == 1
    assert [a["key"] for a in after["attention"]] == [f"episode:{after['episodes'][0]['episode_id']}"]


def test_gentagne_fejl_med_forskellige_noegler_er_en_aaben_episode_med_taeller(store, projector):
    for i, hhmm in enumerate(("08:12", "08:13", "08:14")):
        store.add_observation(O("link.down", hhmm, key=f"e{i}"))
    (ep,) = projector.compute()["episodes"]
    assert (ep["count"], ep["closed_at"], ep["duration_s"]) == (3, None, None)
    assert len(ep["evidence_ids"]) == 3


def test_genoprettelse_lukker_episoden_med_varighed_og_bevarer_begge_overgange(store, projector):
    store.add_observation(O("link.down", "08:12", key="e12"))
    store.add_observation(O("link.up", "08:18", key="e18"))
    (ep,) = projector.compute()["episodes"]
    assert ep["opened_at"] == "2026-12-28T08:12:00Z" and ep["closed_at"] == "2026-12-28T08:18:00Z"
    assert ep["duration_s"] == 360 and len(ep["evidence_ids"]) == 2


def test_samme_problem_naeste_dag_er_en_ny_episode_linket_til_den_tidligere(store, projector):
    store.add_observation(O("link.down", "08:12", key="a"))
    store.add_observation(O("link.up", "08:18", key="b"))
    store.add_observation(O("link.down", "08:00", key="c", day="2026-12-29"))
    first, second = projector.compute()["episodes"]
    assert second["previous_episode_id"] == first["episode_id"]
    assert first["previous_episode_id"] is None and second["closed_at"] is None


def test_genoprettelse_uden_aaben_episode_opfinder_ingen(store, projector):
    store.add_observation(O("link.up", "08:18", key="b"))
    assert projector.compute()["episodes"] == []


def test_forskellige_emner_deler_ikke_episode(store, projector):
    store.add_observation(O("incident.opened", "08:12", key="a", subject="A"))
    store.add_observation(O("incident.opened", "08:13", key="b", subject="B"))
    eps = projector.compute()["episodes"]
    assert sorted(e["subject"] for e in eps) == ["A", "B"] and all(e["count"] == 1 for e in eps)


# ── rækkefølge og sen evidens ───────────────────────────────────────────────

@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
def test_projektionen_er_uafhaengig_af_indtagelsesraekkefoelgen(tmp_path, order):
    events = [O("link.down", "08:12", key="a"), O("link.down", "08:13", key="b"),
              O("link.up", "08:18", key="c")]
    s = ContinuityStore(tmp_path / f"c{''.join(map(str, order))}.db", clock=_clock)
    for i in order:
        s.add_observation(events[i])
    reference = ContinuityStore(tmp_path / "ref.db", clock=_clock)
    for e in events:
        reference.add_observation(e)
    p = Projector(s, clock=_clock, partition="shared").compute()
    assert p == Projector(reference, clock=_clock, partition="shared").compute()
    assert p["episodes"][0]["duration_s"] == 360 and p["episodes"][0]["count"] == 2


def test_sen_evidens_reviderer_den_rigtige_episode(store, projector):
    store.add_observation(O("link.down", "08:12", key="a"))
    store.add_observation(O("link.up", "08:18", key="c"))
    assert projector.compute()["episodes"][0]["count"] == 1
    store.add_observation(O("link.down", "08:14", key="late"))  # ankommer sent, hører inde i episoden
    (ep,) = projector.compute()["episodes"]
    assert ep["count"] == 2 and ep["closed_at"] == "2026-12-28T08:18:00Z"


# ── opmærksomhedskø ─────────────────────────────────────────────────────────

def _item(cls, key, *, deadline=None, relevance=0, since="2026-12-28T08:00:00Z"):
    return {"key": key, "class": cls, "deadline": deadline, "relevance": relevance, "since": since}


def test_klasserne_er_i_den_foreskrevne_raekkefoelge():
    assert ATTENTION_CLASSES == ("alert", "commitment", "watch", "change", "background")


def test_kloesserne_rangerer_foer_deadline_relevans_og_alder():
    items = [
        _item("background", "bg"), _item("change", "ch"), _item("watch", "wa"),
        _item("commitment", "co"), _item("alert", "al"),
    ]
    assert [i["key"] for i in rank_attention(items, NOW)] == ["al", "co", "wa", "ch", "bg"]


def test_inden_for_en_klasse_gaar_deadline_foer_relevans_foer_alder():
    items = [
        _item("commitment", "ingen-deadline", relevance=9),
        _item("commitment", "senere", deadline="2026-12-30T00:00:00Z"),
        _item("commitment", "tidligst", deadline="2026-12-28T13:00:00Z"),
        _item("commitment", "samme-deadline-mere-relevant", deadline="2026-12-30T00:00:00Z", relevance=2),
        _item("commitment", "aeldst-uden", since="2026-12-01T00:00:00Z"),
    ]
    order = [i["key"] for i in rank_attention(items, NOW)]
    # deadline først (tidligst først, ingen deadline sidst), derefter relevans, derefter alder
    assert order == ["tidligst", "samme-deadline-mere-relevant", "senere",
                     "ingen-deadline", "aeldst-uden"]


def test_alder_bryder_kun_uafgjort_naar_alt_andet_er_ens():
    items = [
        _item("watch", "ny", since="2026-12-28T12:00:00Z"),
        _item("watch", "gammel", since="2026-12-20T00:00:00Z"),
    ]
    assert [i["key"] for i in rank_attention(items, NOW)] == ["gammel", "ny"]


def test_alder_loefter_en_forsomt_post_men_udvider_aldrig_dens_autoritet():
    items = [
        _item("background", "gammel", since="2025-01-01T00:00:00Z"),
        _item("alert", "ny", since="2026-12-28T12:09:00Z"),
    ]
    ranked = rank_attention(items, NOW)
    assert [i["key"] for i in ranked] == ["ny", "gammel"]  # en gammel baggrundspost overhaler aldrig en alarm
    assert {i["key"]: i["authority"] for i in ranked} == {"ny": "notify", "gammel": "none"}


def test_en_genoprettet_episode_falder_til_aendring_men_beholdes(store, projector):
    store.add_observation(O("link.down", "08:12", key="a"))
    assert projector.compute()["attention"][0]["class"] == "alert"
    store.add_observation(O("link.up", "08:18", key="b"))
    values = projector.compute()
    assert values["attention"][0]["class"] == "change" and len(values["episodes"]) == 1


def test_compute_values_er_ren_og_ens_for_samme_input():
    obs = [O("link.down", "08:12", key="a"), O("link.up", "08:18", key="b")]
    assert compute_values(obs, now=NOW) == compute_values(list(reversed(obs)), now=NOW)
