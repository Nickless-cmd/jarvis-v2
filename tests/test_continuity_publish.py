"""Continuity-v1 inkrement 2, task 5: lease, generation, atomisk revision og replay-lighed.

Spec §3: «a single active writer for each partition with a renewable lease and a generation
check at commit. A second worker may take over after expiry. An old worker must lose
publication rights.» Spec §3.2: «Reject a result built under superseded rights or a stale
writer generation.» Uret er injiceret; der sovnes aldrig.
"""
from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta

import pytest

from core.services.continuity_projector import Projector
from core.services.continuity_records import Observation, Revision
from core.services.continuity_store import ContinuityStore


class Clock:
    def __init__(self):
        # Efter alle testens observationer: ellers er de i fremtiden og dermed tidsusikre.
        self.now = datetime(2026, 12, 28, 13, 0, tzinfo=UTC)

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(tmp_path, clock):
    return ContinuityStore(tmp_path / "c.db", clock=clock)


def O(kind, hhmm, key, *, source="watched_link", subject="watched_link"):
    ts = f"2026-12-28T{hhmm}:00Z"
    return Observation(source=source, source_generation=1, seq=None, dedupe_key=key, subject=subject,
                       scope="shared", kind=kind, occurred_at=ts, ingested_at=ts)


def _rev(n, *, prev=None, partition="shared"):
    return Revision(partition=partition, revision=n, effective_at="2026-12-28T09:00:00Z",
                    rule_version="t", source_positions={}, values={"n": n}, evidence_ids=(),
                    previous_revision=prev)


# ── lease ───────────────────────────────────────────────────────────────────

def test_en_lease_giver_generation_1_og_en_anden_holder_faar_ingenting_foer_udloeb(store, clock):
    assert store.acquire_lease("shared", "a", ttl_s=60) == 1
    assert store.acquire_lease("shared", "b", ttl_s=60) is None
    assert store.acquire_lease("shared", "a", ttl_s=60) == 1  # samme holder: samme generation
    clock.advance(61)
    assert store.acquire_lease("shared", "b", ttl_s=60) == 2  # overtagelse efter udløb


def test_en_gammel_holder_kan_ikke_forny_efter_overtagelse(store, clock):
    gen = store.acquire_lease("shared", "a", ttl_s=60)
    assert store.renew_lease("shared", "a", gen, ttl_s=60) is True
    clock.advance(61)
    assert store.acquire_lease("shared", "b", ttl_s=60) == 2
    assert store.renew_lease("shared", "a", gen, ttl_s=60) is False
    assert store.renew_lease("shared", "b", 2, ttl_s=60) is True


def test_en_udloebet_lease_kan_ikke_fornyes_med_den_gamle_generation(store, clock):
    gen = store.acquire_lease("shared", "a", ttl_s=60)
    clock.advance(61)
    assert store.renew_lease("shared", "a", gen, ttl_s=60) is False


# ── publicering ─────────────────────────────────────────────────────────────

def test_den_gamle_skriver_mister_publiceringsretten(store, clock):
    g1 = store.acquire_lease("shared", "a", ttl_s=60)
    clock.advance(61)
    g2 = store.acquire_lease("shared", "b", ttl_s=60)
    assert store.publish(_rev(1), lease_generation=g2, holder="b",
                         privacy_owner="shared", privacy_generation=0) == "published"
    assert store.publish(_rev(2, prev=1), lease_generation=g1, holder="a",
                         privacy_owner="shared", privacy_generation=0) == "stale_writer"
    assert store.current_revision("shared").revision == 1  # uændret


def test_en_genstartet_arbejder_med_samme_navn_er_stadig_en_gammel_generation(store, clock):
    """Holder-navnet alene beviser intet: en proces der genstartes bruger samme navn. Kun
    generationen skelner den gamle instans fra den nye (spec §3, «generation check at commit»)."""
    old_generation = store.acquire_lease("shared", "worker", ttl_s=60)
    clock.advance(61)
    new_generation = store.acquire_lease("shared", "worker", ttl_s=60)  # samme navn, ny instans
    assert (old_generation, new_generation) == (1, 2)
    assert store.publish(_rev(1), lease_generation=old_generation, holder="worker",
                         privacy_owner="shared", privacy_generation=0) == "stale_writer"
    assert store.publish(_rev(1), lease_generation=new_generation, holder="worker",
                         privacy_owner="shared", privacy_generation=0) == "published"


def test_en_udloebet_lease_kan_ikke_publicere(store, clock):
    g = store.acquire_lease("shared", "a", ttl_s=60)
    clock.advance(61)
    assert store.publish(_rev(1), lease_generation=g, holder="a",
                         privacy_owner="shared", privacy_generation=0) == "stale_writer"


def test_et_resultat_bygget_under_overhalede_rettigheder_afvises(store):
    g = store.acquire_lease("shared", "a", ttl_s=60)
    store.bump_privacy_generation("shared")  # tilbagekaldelse mens beregningen kørte
    assert store.publish(_rev(1), lease_generation=g, holder="a",
                         privacy_owner="shared", privacy_generation=0) == "superseded_rights"
    assert store.current_revision("shared") is None


def test_revisionsnummeret_skal_foelge_den_forrige(store):
    g = store.acquire_lease("shared", "a", ttl_s=60)
    assert store.publish(_rev(1), lease_generation=g, holder="a",
                         privacy_owner="shared", privacy_generation=0) == "published"
    assert store.publish(_rev(3, prev=1), lease_generation=g, holder="a",
                         privacy_owner="shared", privacy_generation=0) == "conflict"
    assert store.current_revision("shared").revision == 1


def test_en_laeser_ser_altid_en_hel_revision(store):
    g = store.acquire_lease("shared", "a", ttl_s=600)
    stop = threading.Event()
    seen: list[tuple[int, int]] = []

    def reader():
        while not stop.is_set():
            rev = store.current_revision("shared")
            if rev is not None:
                seen.append((rev.revision, rev.values["n"]))

    t = threading.Thread(target=reader)
    t.start()
    for n in range(1, 21):
        assert store.publish(_rev(n, prev=n - 1 or None), lease_generation=g, holder="a",
                             privacy_owner="shared", privacy_generation=0) == "published"
    stop.set()
    t.join()
    assert seen and all(rev == n for rev, n in seen)  # aldrig en halv revision


# ── refresh ─────────────────────────────────────────────────────────────────

def _projector(store, clock, **kw):
    return Projector(store, clock=clock, partition="shared", **kw)


def test_refresh_publicerer_revision_1_derefter_uaendret_og_saa_revision_2(store, clock):
    p = _projector(store, clock)
    store.add_observation(O("link.down", "09:12", "e12"))
    rev1 = p.refresh(holder="w1")
    assert rev1 is not None and rev1.revision == 1 and p.last_outcome == "published"
    assert p.refresh(holder="w1") is None and p.last_outcome == "unchanged"
    assert store.current_revision("shared").revision == 1
    store.add_observation(O("link.up", "09:18", "e18"))
    rev2 = p.refresh(holder="w1")
    assert rev2.revision == 2 and rev2.previous_revision == 1
    assert rev2.values["episodes"][0]["duration_s"] == 360


def test_revisionen_baerer_kildepositioner_og_regelversion(store, clock):
    p = _projector(store, clock)
    store.add_observation(O("link.down", "09:12", "e12"))
    rev = p.refresh(holder="w1")
    assert rev.rule_version == "continuity.rules.v1"
    assert rev.source_positions == {"watched_link": (1, 1)}
    assert rev.effective_at == "2026-12-28T13:00:00Z" and len(rev.evidence_ids) == 1


def test_ny_input_midt_i_beregningen_holder_enheden_markeret_og_dækkes_ikke(store, clock):
    p = _projector(store, clock)
    store.add_observation(O("link.down", "09:12", "e12"))
    p._after_read = lambda: store.add_observation(O("link.up", "09:18", "e18"))  # midt i beregningen
    rev = p.refresh(holder="w1")
    assert rev.source_positions == {"watched_link": (1, 1)}   # dækker kun det der blev læst
    assert rev.values["episodes"][0]["closed_at"] is None       # påstår ikke at e18 er med
    assert p.needs_refresh is True
    p._after_read = None
    rev2 = p.refresh(holder="w1")
    assert rev2.revision == 2 and rev2.values["episodes"][0]["duration_s"] == 360
    assert p.needs_refresh is False


def test_en_gammel_arbejder_kan_ikke_publicere_gennem_refresh(store, clock):
    old = _projector(store, clock)
    store.add_observation(O("link.down", "09:12", "e12"))
    assert old.refresh(holder="old", ttl_s=60) is not None
    clock.advance(61)
    new = _projector(store, clock)
    store.add_observation(O("link.up", "09:18", "e18"))
    assert new.refresh(holder="new", ttl_s=60).revision == 2
    old_gen = old._lease_generation
    assert old_gen == 1
    # Den gamle arbejder vågner og forsøger at publicere med sin forældede generation:
    assert store.publish(_rev(3, prev=2), lease_generation=old_gen, holder="old",
                         privacy_owner="shared", privacy_generation=0) == "stale_writer"
    assert store.current_revision("shared").revision == 2


def test_tilbagekaldelse_under_refresh_afviser_publiceringen(store, clock):
    p = _projector(store, clock)
    store.add_observation(O("link.down", "09:12", "e12"))
    p._after_read = lambda: store.bump_privacy_generation("shared")
    assert p.refresh(holder="w1") is None and p.last_outcome == "superseded_rights"
    assert store.current_revision("shared") is None


def test_en_lagringsfejl_ved_publicering_er_storage_error_ikke_succes(store, clock, monkeypatch):
    p = _projector(store, clock)
    store.add_observation(O("link.down", "09:12", "e12"))

    def boom(*a, **k):
        raise OSError("disk fuld")

    monkeypatch.setattr(store, "publish", boom)
    assert p.refresh(holder="w1") is None and p.last_outcome == "storage_error"


# ── replay ──────────────────────────────────────────────────────────────────

def test_replay_fra_en_frisk_fil_giver_samme_tilstand_som_den_inkrementelle_koersel(tmp_path, clock):
    events = [O("link.down", "09:12", "a"), O("link.down", "09:13", "b"), O("link.up", "09:18", "c"),
              O("source.unavailable", "12:00", "u"), O("source.sample", "12:07", "s")]
    live = ContinuityStore(tmp_path / "live.db", clock=clock)
    p_live = _projector(live, clock)
    for e in events:  # indtaget ét ad gangen med en refresh imellem, som i drift
        live.add_observation(e)
        p_live.refresh(holder="w")
    fresh = ContinuityStore(tmp_path / "fresh.db", clock=clock)
    for e in reversed(events):  # anden indtagelsesrækkefølge
        fresh.add_observation(e)
    replayed = _projector(fresh, clock).replay_values()
    assert replayed == live.current_revision("shared").values
