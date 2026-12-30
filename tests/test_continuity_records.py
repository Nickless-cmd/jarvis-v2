"""Continuity-v1 inkrement 2, Task 1: rene datatyper.

En observations identitet er (kilde, kildens generation, dedupe-nøgle) — IKKE hvornår vi
tog den ind. Et privat scope uden ejer er ineligibelt (spec §7): det kan ikke oprettes,
så det aldrig kan ende i en visning.
"""
from __future__ import annotations

import pytest

from core.services.continuity_records import (
    Audience,
    Observation,
    make_owner_scope,
    parse_scope,
)

T0 = "2026-12-28T08:12:00Z"


def _obs(**over):
    base = dict(
        source="watched_link", source_generation=1, seq=1, dedupe_key="e12",
        subject="watched_link", scope="shared", kind="link.down",
        occurred_at=T0, ingested_at="2026-12-28T08:12:01Z", fields={},
    )
    base.update(over)
    return Observation(**base)


def test_obs_id_afhaenger_af_kilde_generation_og_noegle_ikke_af_indtagelsestid():
    a = _obs(ingested_at="2026-12-28T08:12:01Z")
    b = _obs(ingested_at="2026-12-28T09:00:00Z")
    assert a.obs_id == b.obs_id and a.obs_id.startswith("obs_")
    assert _obs(dedupe_key="e13").obs_id != a.obs_id
    assert _obs(source_generation=2).obs_id != a.obs_id
    assert _obs(source="andet").obs_id != a.obs_id


def test_for_mange_felter_eller_for_lang_vaerdi_afvises():
    with pytest.raises(ValueError, match="felter"):
        _obs(fields={f"k{i}": "x" for i in range(21)})
    with pytest.raises(ValueError, match="værdi"):
        _obs(fields={"k": "x" * 201})


@pytest.mark.parametrize("ts", ["2026-12-28 08:12:00", "2026-12-28T08:12:00", "ikke-en-tid", ""])
def test_tidsstempel_skal_vaere_utc_med_zone(ts):
    with pytest.raises(ValueError, match="UTC"):
        _obs(occurred_at=ts)


@pytest.mark.parametrize("scope", [
    "owner::chat", "owner:u1:", "owner:u1:ukendt", "private", "", "owner:u1",
    # Et privat scope skal binde til ejer OG workspace (spec §7). Uden workspace — det gamle format
    # `owner:<id>:<mode>` — kan det vises i ethvert workspace for samme ejer, så det er ineligibelt.
    "owner:u1:code", "owner:u1@:code", "owner:@w:code", "owner:u1@w@x:code", "owner:u1@w:ukendt",
    "shared:andet", "shared:", "provider",
])
def test_privat_scope_uden_ejer_workspace_eller_mode_er_ineligibelt(scope):
    with pytest.raises(ValueError, match="scope"):
        _obs(scope=scope)


def test_scope_roundtrip():
    scope = make_owner_scope("u1", "w1", "code")
    assert scope == "owner:u1@w1:code"
    assert parse_scope(scope) == ("u1@w1", "code")
    assert parse_scope("shared") == ("", "shared")
    assert parse_scope("shared:provider") == ("", "shared:provider")
    assert parse_scope("owner::chat") is None  # utilstrækkeligt → ineligibelt, ikke en fejl
    assert parse_scope("owner:u1:code") is None  # det gamle format uden workspace


@pytest.mark.parametrize("owner,workspace,mode", [("", "w", "code"), ("u1", "", "code"), ("u1", "w", "x"),
                                                   ("u1@x", "w", "code"), ("u1", "w@x", "code")])
def test_make_owner_scope_kraever_ejer_workspace_og_mode(owner, workspace, mode):
    with pytest.raises(ValueError):
        make_owner_scope(owner, workspace, mode)


def test_forskellige_workspaces_giver_forskellige_scopes():
    assert make_owner_scope("u1", "w1", "code") != make_owner_scope("u1", "w2", "code")


def test_audience_validerer_mode_og_destination():
    assert Audience(owner_id="u1", workspace="w", mode="chat", destination="local")
    with pytest.raises(ValueError):
        Audience(owner_id="u1", workspace="w", mode="ukendt", destination="local")
    with pytest.raises(ValueError):
        Audience(owner_id="u1", workspace="w", mode="chat", destination="ukendt")
