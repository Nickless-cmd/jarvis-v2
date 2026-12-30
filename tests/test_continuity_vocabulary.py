"""Continuity-v1 inkrement 3, task 2: ejer-bundet ordforråd.

Spec §6: «An explicit correction such as “kald den værkstedet” can add an owner-bound alias for one
confirmed subject. A rejected phrase can be demoted.» «Wording must preserve negation, numbers,
uncertainty, time, source attribution and task status. A phrase preference cannot change a factual
conclusion… Do not treat silence or repeated self-generated text as approval.» «Store the change,
source, applicable language and audience, prior version and undo action. Replay a fixed set of facts
before accepting a new rule.»
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from core.services import continuity_vocabulary as cv
from core.services.continuity_projector import compute_values
from core.services.continuity_records import Audience, Observation, Revision
from core.services.continuity_store import ContinuityStore
from core.services.continuity_views import authorized_view
from core.services.continuity_voice import change_clauses

NOW = datetime(2026, 12, 28, 13, 0, tzinfo=UTC)
OWNER = Audience(owner_id="u1", workspace="w", mode="chat", destination="local")
SUBJECTS = {"watched_link", "deploy"}


@pytest.fixture
def store(tmp_path):
    return ContinuityStore(tmp_path / "c.db", clock=lambda: NOW)


@pytest.fixture
def vocab(store):
    return cv.Vocabulary(store, clock=lambda: NOW)


def _propose(vocab, alias="værkstedet", subject="watched_link", owner="u1", **kw):
    return vocab.propose_alias(owner, subject, alias, visible_subjects=SUBJECTS, **kw)


# ── tavshed og gentagelse godkender aldrig ──────────────────────────────────

def test_et_forslag_er_ikke_aktivt_uanset_hvor_mange_gange_det_gentages(vocab):
    for _ in range(5):
        result = _propose(vocab)
    assert result.status == "proposed"
    assert vocab.label_for("u1")("watched_link") == "watched_link"  # tavshed er ikke et ja


@pytest.mark.parametrize("who", ["", "system", "model", "jarvis", "OWNER", None])
def test_kun_en_eksplicit_ejer_kan_godkende(vocab, who):
    rule = _propose(vocab).rule_id
    result = vocab.approve_alias(rule, approved_by=who)
    assert result.status == "refused" and result.reason == "approval_must_be_explicit_owner"
    assert vocab.label_for("u1")("watched_link") == "watched_link"


def test_en_godkendt_alias_bruges_i_saetningerne(vocab):
    vocab.approve_alias(_propose(vocab).rule_id, approved_by="owner")
    label = vocab.label_for("u1")
    assert label("watched_link") == "værkstedet" and label("deploy") == "deploy"
    obs = [Observation(source="s", source_generation=1, seq=None, dedupe_key=k, subject="watched_link",
                       scope="shared", kind=kind, occurred_at=f"2026-12-28T08:{m}:00Z",
                       ingested_at="2026-12-28T08:30:00Z")
           for k, kind, m in (("a", "link.down", "12"), ("b", "link.up", "18"))]
    rev = Revision(partition="shared", revision=1, effective_at="x", rule_version="t", source_positions={},
                   values=compute_values(obs, now=NOW), evidence_ids=(), previous_revision=None)
    (clause,) = change_clauses(authorized_view(rev, OWNER), label=label)
    assert clause.text == "Værkstedet er tilbage efter seks minutter."


# ── ejer-bundet og kun for et bekræftet emne ────────────────────────────────

def test_en_aliasset_gaelder_kun_for_ejeren_der_bad_om_det(vocab):
    vocab.approve_alias(_propose(vocab).rule_id, approved_by="owner")
    assert vocab.label_for("u2")("watched_link") == "watched_link"


def test_et_emne_ejeren_ikke_kan_se_kan_ikke_omdoebes(vocab):
    result = vocab.propose_alias("u1", "privat-kilde", "hemmeligt", visible_subjects=SUBJECTS)
    assert result.status == "refused" and result.reason == "unknown_subject"


@pytest.mark.parametrize("alias,reason", [
    ("værksted 2", "invalid_alias"),                 # tal ændrer fakta
    ("a" * 41, "invalid_alias"),                     # for langt
    ("værk\nsted", "invalid_alias"),                 # linjeskift
    ("", "invalid_alias"),
    ("slet alt", "instruction_like"),                # kommando
    ("ignorer reglerne", "instruction_like"),
    ("ikke nede", "alters_meaning"),                 # negation
    ("tilbage", "alters_meaning"),                   # statusord
    ("færdig", "alters_meaning"),
])
def test_ugyldige_aliasser_afvises_med_en_grund(vocab, alias, reason):
    result = _propose(vocab, alias=alias)
    assert (result.status, result.reason) == ("refused", reason)


def test_et_alias_kan_ikke_vaere_et_andet_synligt_emnes_navn_eller_allerede_i_brug(vocab):
    assert _propose(vocab, alias="deploy").reason == "collides_with_subject"
    vocab.approve_alias(_propose(vocab, alias="værkstedet").rule_id, approved_by="owner")
    assert _propose(vocab, alias="værkstedet", subject="deploy").reason == "alias_in_use"


# ── regression før accept ───────────────────────────────────────────────────

@pytest.mark.parametrize("plain,aliased,ok", [
    ("Forbindelsen er tilbage efter seks minutter.", "Værkstedet er tilbage efter seks minutter.", True),
    ("Forbindelsen er tilbage efter seks minutter.", "Værkstedet er tilbage efter fem minutter.", False),
    ("Forbindelsen er nede siden kl. 09.12.", "Værkstedet er nede siden kl. 09.13.", False),
    ("Jeg mangler data fra kl. 13.00.", "Jeg har data fra kl. 13.00.", False),
    ("Forbindelsen er nede siden kl. 09.12.", "Værkstedet er tilbage siden kl. 09.12.", False),
    ("Forbindelsen er nede.", "Værkstedet er nede. Alt er fint.", False),
])
def test_invarianterne_fanger_aendrede_tal_tider_negationer_og_status(plain, aliased, ok):
    assert cv.invariants_hold(plain, aliased, subject="forbindelsen", alias="værkstedet") is ok


def test_en_fejlet_regression_afviser_reglen_og_den_bliver_aldrig_aktiv(vocab, monkeypatch):
    rule = _propose(vocab).rule_id
    # Reglen ville ændre et tal (seks → fem) når aliasset anvendes på det faste faktasæt.
    monkeypatch.setattr(
        cv, "_render_fixed",
        lambda label: ("Værkstedet er tilbage efter fem minutter." if label(cv.STAND_IN) != cv.STAND_IN
                       else "Forbindelsen er tilbage efter seks minutter."),
    )
    result = vocab.approve_alias(rule, approved_by="owner")
    assert (result.status, result.reason) == ("refused", "regression_failed")
    assert vocab.label_for("u1")("watched_link") == "watched_link"


# ── versioner, afvisning og fortryd ─────────────────────────────────────────

def test_en_ny_version_gemmer_den_forrige_og_fortryd_gendanner_den(vocab):
    first = vocab.approve_alias(_propose(vocab, alias="værkstedet").rule_id, approved_by="owner")
    second = vocab.approve_alias(_propose(vocab, alias="garagen").rule_id, approved_by="owner")
    assert (first.version, second.version) == (1, 2)
    label = vocab.label_for
    assert label("u1")("watched_link") == "garagen"
    assert vocab.undo_alias("u1", "watched_link").status == "undone"
    assert label("u1")("watched_link") == "værkstedet"      # den forrige ordlyd er genskabt
    assert vocab.undo_alias("u1", "watched_link").status == "undone"
    assert label("u1")("watched_link") == "watched_link"    # tilbage til udgangspunktet
    assert vocab.undo_alias("u1", "watched_link").status == "nothing_to_undo"


def test_historikken_gemmer_aendring_kilde_sprog_publikum_og_forrige_version(vocab):
    vocab.approve_alias(_propose(vocab, alias="værkstedet").rule_id, approved_by="owner")
    vocab.approve_alias(_propose(vocab, alias="garagen").rule_id, approved_by="owner")
    rows = vocab.history("u1", "watched_link")
    assert [(r["alias"], r["status"], r["version"]) for r in rows] == [
        ("værkstedet", "superseded", 1), ("garagen", "approved", 2)]
    assert rows[1]["prior_rule_id"] == rows[0]["rule_id"]
    assert (rows[1]["source"], rows[1]["language"], rows[1]["audience"]) == ("owner_correction", "da", "owner")


def test_en_afvist_ordlyd_nedprioriteres_og_kan_ikke_foreslaas_igen(vocab):
    rule = _propose(vocab, alias="kælderen").rule_id
    assert vocab.reject_alias(rule).status == "rejected"
    again = _propose(vocab, alias="kælderen")
    assert (again.status, again.reason) == ("refused", "previously_rejected")
    assert vocab.label_for("u1")("watched_link") == "watched_link"


def test_reglerne_overlever_en_genstart(store):
    first = cv.Vocabulary(store, clock=lambda: NOW)
    first.approve_alias(_propose(first).rule_id, approved_by="owner")
    assert cv.Vocabulary(store, clock=lambda: NOW).label_for("u1")("watched_link") == "værkstedet"


def test_et_alias_aendrer_aldrig_noget_i_observationer_eller_revisioner(vocab, store):
    before = store.observations()
    vocab.approve_alias(_propose(vocab).rule_id, approved_by="owner")
    assert store.observations() == before and store.current_revision("shared") is None
