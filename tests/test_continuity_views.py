"""Continuity-v1 inkrement 2, task 6 (R4): autoriserede visninger.

Spec §7: «A denial must reveal no private counts, titles, references or timestamps.»
«A private entry with missing ownership is ineligible.» «A local owner-only observation does
not automatically qualify for a remote model.» En visning tæller KUN det modtageren må se.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from core.services.continuity_projector import Projector, compute_values
from core.services.continuity_records import Audience, Observation, Revision
from core.services.continuity_store import ContinuityStore
from core.services.continuity_views import authorized_view, authorized_view_current, scope_visible

NOW = datetime(2026, 12, 28, 13, 0, tzinfo=UTC)


def O(kind, hhmm, key, *, scope="shared", subject="watched_link", source="watched_link", fields=None):
    ts = f"2026-12-28T{hhmm}:00Z"
    return Observation(source=source, source_generation=1, seq=None, dedupe_key=key, subject=subject,
                       scope=scope, kind=kind, occurred_at=ts, ingested_at=ts, fields=fields or {})


def _rev(observations, n=1):
    return Revision(partition="shared", revision=n, effective_at="2026-12-28T13:00:00Z",
                    rule_version="t", source_positions={}, values=compute_values(observations, now=NOW),
                    evidence_ids=(), previous_revision=None)


CHAT = Audience(owner_id="u1", workspace="w", mode="chat", destination="local")
CODE = Audience(owner_id="u1", workspace="w", mode="code", destination="local")
OTHER = Audience(owner_id="u2", workspace="w", mode="chat", destination="local")
PROVIDER_CHAT = Audience(owner_id="u1", workspace="w", mode="chat", destination="provider")


def _scenario():
    return [
        O("link.down", "12:00", "d", subject="link"),                       # delt
        O("group.optional", "12:08", "g1", fields={"group": "a"}),           # delt, valgfri
        O("group.optional", "12:08", "g2", fields={"group": "b"}),           # delt, valgfri
        O("group.optional", "12:08", "gp", scope="owner:u1:code", fields={"group": "privat-kode"}),
        O("incident.opened", "12:09", "pc", scope="owner:u1:code", subject="deploy-sti"),
        O("incident.opened", "12:09", "pq", scope="owner:u1:chat", subject="chat-sag"),
    ]


# ── scope-reglen ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("scope,audience,expected", [
    ("shared", CHAT, True), ("shared", OTHER, True), ("shared", PROVIDER_CHAT, True),
    ("owner:u1:chat", CHAT, True), ("owner:u1:chat", CODE, False),   # mode-isolation
    ("owner:u1:code", CODE, True), ("owner:u1:code", CHAT, False),
    ("owner:u1:chat", OTHER, False),                                  # anden ejer
    ("owner:u1:chat", PROVIDER_CHAT, False),                          # intet privat til en udbyder
    ("owner::chat", CHAT, False), ("owner:u1:", CHAT, False), ("", CHAT, False), ("private", CHAT, False),
])
def test_scope_reglen(scope, audience, expected):
    assert scope_visible(scope, audience) is expected


def test_en_tom_ejer_i_publikummet_ser_aldrig_privat():
    blank = Audience(owner_id="", workspace="w", mode="chat", destination="local")
    assert scope_visible("owner::chat", blank) is False
    assert scope_visible("owner:u1:chat", blank) is False
    assert scope_visible("shared", blank) is True


# ── tællinger og skjulte poster ─────────────────────────────────────────────

def test_en_privat_kodepost_er_usynlig_i_chat_og_taeller_ikke_med():
    view = authorized_view(_rev(_scenario()), CHAT)
    assert view["omitted_optional_groups"] == 2          # de to delte, ikke den private kode-gruppe
    subjects = {e["subject"] for e in view["episodes"]}
    assert subjects == {"link", "chat-sag"}              # deploy-sti (privat kode) er ikke med
    assert "deploy-sti" not in repr(view) and "privat-kode" not in repr(view)


def test_koden_ser_sin_egen_private_post_men_ikke_chattens():
    view = authorized_view(_rev(_scenario()), CODE)
    assert {e["subject"] for e in view["episodes"]} == {"link", "deploy-sti"}
    assert view["omitted_optional_groups"] == 3


def test_en_afvisning_afslører_intet_en_anden_ejer_ser_ingen_privat_taelling_eller_reference():
    full = authorized_view(_rev(_scenario()), OTHER)
    shared_only = authorized_view(_rev([o for o in _scenario() if o.scope == "shared"]), OTHER)
    assert full == shared_only  # identisk struktur og tal: de skjulte poster efterlader intet spor
    assert "u1" not in repr(full)


def test_udbyder_destinationen_faar_kun_delte_fakta():
    view = authorized_view(_rev(_scenario()), PROVIDER_CHAT)
    assert {e["subject"] for e in view["episodes"]} == {"link"}
    assert view["omitted_optional_groups"] == 2


def test_en_post_uden_ejer_er_ineligibel_for_alle_selv_i_en_haandbygget_revision():
    values = compute_values(_scenario(), now=NOW)
    values["episodes"].append({"episode_id": "ep_x", "subject": "spoegelse", "scope": "owner::code",
                               "opened_at": "2026-12-28T12:00:00Z", "closed_at": None, "count": 1,
                               "duration_s": None, "evidence_ids": [], "previous_episode_id": None,
                               "time_uncertain": False})
    rev = Revision(partition="shared", revision=1, effective_at="x", rule_version="t",
                   source_positions={}, values=values, evidence_ids=(), previous_revision=None)
    for audience in (CHAT, CODE, OTHER, PROVIDER_CHAT):
        assert "spoegelse" not in repr(authorized_view(rev, audience))


def test_opmaerksomhed_og_dækning_filtreres_ogsaa():
    obs = _scenario() + [
        O("source.sample", "11:00", "s", source="privat-sensor", scope="owner:u1:code"),
        O("obligation.opened", "12:00", "o", subject="privat-opgave", scope="owner:u1:code",
          fields={"obligation_id": "ob1", "type": "task", "request": "hemmelig"}),
    ]
    chat = authorized_view(_rev(obs), CHAT)
    assert "privat-sensor" not in repr(chat) and "hemmelig" not in repr(chat)
    assert all("deploy" not in a["key"] and a.get("subject") != "deploy-sti" for a in chat["attention"])
    code = authorized_view(_rev(obs), CODE)
    assert "privat-sensor" in repr(code) and "hemmelig" in repr(code)


# ── ingen genbrug og tilbagekaldelse ────────────────────────────────────────

def test_samme_revision_giver_forskellige_visninger_for_forskellige_publikummer_uden_genbrug():
    rev = _rev(_scenario())
    first_code = authorized_view(rev, CODE)
    chat = authorized_view(rev, CHAT)  # mode skiftet midt i en opdatering
    again_code = authorized_view(rev, CODE)
    assert chat != first_code and first_code == again_code
    assert "deploy-sti" not in repr(chat)


@pytest.fixture
def store(tmp_path):
    return ContinuityStore(tmp_path / "c.db", clock=lambda: NOW)


def test_en_tilbagekaldelse_goer_den_publicerede_visning_forældet_indtil_naeste_refresh(store):
    p = Projector(store, clock=lambda: NOW, partition="shared")
    for o in _scenario():
        store.add_observation(o)
    assert p.refresh(holder="w") is not None
    assert authorized_view_current(store, "shared", CHAT)["status"] == "ok"
    store.bump_privacy_generation("shared")  # tilbagekaldelse
    stale = authorized_view_current(store, "shared", CHAT)
    assert stale["status"] == "refresh_pending"
    assert stale["episodes"] == [] and stale["omitted_optional_groups"] == 0 and stale["attention"] == []
    store.add_observation(O("link.up", "12:30", "u", subject="link"))
    assert p.refresh(holder="w") is not None
    assert authorized_view_current(store, "shared", CHAT)["status"] == "ok"


def test_ingen_publiceret_revision_er_tom_ikke_en_fejl(store):
    view = authorized_view_current(store, "shared", CHAT)
    assert view["status"] == "empty" and view["episodes"] == []


def test_en_global_tilbagekaldelse_rammer_alle_partitioner(store):
    p = Projector(store, clock=lambda: NOW, partition="shared")
    store.add_observation(O("link.down", "12:00", "d", subject="link"))
    p.refresh(holder="w")
    store.bump_privacy_generation("*")
    assert authorized_view_current(store, "shared", OTHER)["status"] == "refresh_pending"
