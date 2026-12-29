"""Continuity-v1 inkrement 3, task 3: opt-in-notifikationer.

Spec §6: «Default to passive availability. Reserve interruption for already authorized
notifications.» «A phrase preference cannot … mute a mandatory alarm.» Spec §11: «Opt-in notices
remain independently switchable.» Denne modul BESLUTTER kun om en meddelelse må sendes; den sender
intet og genopfinder ikke levering, stille timer eller kanaler (de findes allerede).
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from core.services import continuity_notices as cn
from core.services.continuity_store import ContinuityStore


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 28, 13, 0, tzinfo=UTC)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def notices(tmp_path, clock):
    return cn.Notices(ContinuityStore(tmp_path / "c.db", clock=clock), clock=clock)


def test_alt_valgfrit_er_fra_som_standard(notices):
    for category in cn.CATEGORIES:
        d = notices.decide("u1", category, "k", urgency="optional")
        assert (d.send, d.reason) == (False, "not_opted_in")


def test_kategorierne_er_uafhaengige_kontakter(notices):
    assert notices.set_enabled("u1", "episode", True, by="owner").status == "set"
    assert notices.decide("u1", "episode", "a", urgency="optional").send is True
    assert notices.decide("u1", "obligation", "a", urgency="optional").send is False
    assert notices.decide("u1", "coverage_gap", "a", urgency="optional").send is False
    assert notices.decide("u2", "episode", "a", urgency="optional").send is False  # ejer-bundet


@pytest.mark.parametrize("by", ["", "system", "model", "jarvis", "OWNER", None])
def test_kun_ejeren_selv_kan_taende_en_kontakt(notices, by):
    result = notices.set_enabled("u1", "episode", True, by=by)
    assert (result.status, result.reason) == ("refused", "must_be_explicit_owner")
    assert notices.decide("u1", "episode", "a", urgency="optional").send is False


def test_en_ukendt_kategori_afvises(notices):
    assert notices.set_enabled("u1", "findes-ikke", True, by="owner").reason == "unknown_category"


def test_slukning_virker_med_det_samme(notices):
    notices.set_enabled("u1", "episode", True, by="owner")
    notices.set_enabled("u1", "episode", False, by="owner")
    assert notices.decide("u1", "episode", "a", urgency="optional").send is False


def test_nedkoeling_daemper_gentagne_valgfri_meddelelser_for_samme_nogle(notices, clock):
    notices.set_enabled("u1", "episode", True, by="owner")
    assert notices.decide("u1", "episode", "link", urgency="optional").send is True
    again = notices.decide("u1", "episode", "link", urgency="optional")
    assert (again.send, again.reason) == (False, "cooldown")
    assert notices.decide("u1", "episode", "andet", urgency="optional").send is True  # anden nøgle
    clock.now += timedelta(seconds=cn.COOLDOWN_SECONDS + 1)
    assert notices.decide("u1", "episode", "link", urgency="optional").send is True


def test_en_alarm_kan_ikke_mutes_af_kontakt_nedkoeling_eller_ordforraad(notices, clock, tmp_path):
    # Ingen kontakt tændt, og alarmen sendes alligevel — gentagne gange (ingen nedkøling).
    for _ in range(3):
        d = notices.decide("u1", "episode", "link", urgency="mandatory")
        assert (d.send, d.reason) == (True, "mandatory")
    # Et ordforråds-alias ændrer ikke beslutningen: beslutningen tager intet navn som input.
    from core.services import continuity_vocabulary as cv
    vocab = cv.Vocabulary(notices.store, clock=clock)
    rule = vocab.propose_alias("u1", "link", "værkstedet", visible_subjects={"link"}).rule_id
    vocab.approve_alias(rule, approved_by="owner")
    assert notices.decide("u1", "episode", "link", urgency="mandatory").send is True
    notices.set_enabled("u1", "episode", False, by="owner")
    assert notices.decide("u1", "episode", "link", urgency="mandatory").send is True


def test_en_ukendt_haster_er_aldrig_en_alarm(notices):
    notices.set_enabled("u1", "episode", True, by="owner")
    d = notices.decide("u1", "episode", "x", urgency="haster-lidt")
    assert d.send is False and d.reason == "unknown_urgency"


def test_kontakter_overlever_en_genstart(tmp_path, clock):
    store = ContinuityStore(tmp_path / "c.db", clock=clock)
    cn.Notices(store, clock=clock).set_enabled("u1", "obligation", True, by="owner")
    assert cn.Notices(store, clock=clock).decide("u1", "obligation", "a", urgency="optional").send is True


def test_en_afvist_beslutning_efterlader_intet_i_noticeloggen(notices):
    notices.decide("u1", "episode", "a", urgency="optional")  # fra → ingen logpost
    notices.set_enabled("u1", "episode", True, by="owner")
    assert notices.decide("u1", "episode", "a", urgency="optional").send is True  # ikke i nedkøling
