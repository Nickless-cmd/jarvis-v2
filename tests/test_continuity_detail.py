"""Continuity-v1 inkrement 4, task 2: den pagina­rede detaljevisning.

Spec §8.1 «Detail access»: «Accept opaque reference, interval or field selection, page size and
cursor. Reauthorize each page against the current caller and destination, bind cursors to the same
revision and expose expiry. Return exact permitted rows, source times, redaction state and remaining
coverage… An expired reference requires a fresh authorized query. A purged record cannot be
reconstructed by the model.»
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from core.services.continuity_detail import CURSOR_TTL_SECONDS, MAX_PAGE, read_detail
from core.services.continuity_projector import Projector
from core.services.continuity_records import Audience, Observation
from core.services.continuity_store import ContinuityStore

PROVIDER = Audience(owner_id="u1", workspace="w", mode="chat", destination="provider")
OTHER = Audience(owner_id="u2", workspace="w", mode="chat", destination="provider")
CODE = Audience(owner_id="u1", workspace="w", mode="code", destination="local")


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 28, 13, 0, tzinfo=UTC)

    def __call__(self):
        return self.now


def O(kind, hhmm, key, *, subject="watched_link", source="watched_link", scope="shared:provider", fields=None):
    ts = f"2026-12-28T{hhmm}:00Z"
    return Observation(source=source, source_generation=1, seq=None, dedupe_key=key, subject=subject,
                       scope=scope, kind=kind, occurred_at=ts, ingested_at=ts, fields=fields or {})


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def world(tmp_path, clock):
    store = ContinuityStore(tmp_path / "c.db", clock=clock)
    for i in range(5):
        store.add_observation(O("link.down", f"0{i}:10", f"d{i}", subject=f"tjeneste-{i}"))
        store.add_observation(O("link.up", f"0{i}:20", f"u{i}", subject=f"tjeneste-{i}"))
    store.add_observation(O("incident.opened", "10:00", "p", subject="privat-sag", scope="owner:u1@w:code"))
    store.add_observation(O("source.unavailable", "12:00", "un", source="kilde-a"))
    store.add_observation(O("source.sample", "12:07", "s", source="kilde-a"))
    projector = Projector(store, clock=clock, partition="shared")
    projector.refresh(holder="w")
    return store, projector


def _ref(store):
    return f"view_shared_{store.current_revision('shared').revision}"


def _read(store, clock, audience=PROVIDER, **kw):
    kw.setdefault("detail_ref", _ref(store))
    kw.setdefault("section", "episodes")
    return read_detail(store, "shared", audience, now=clock(), **kw)


# ── paginering ──────────────────────────────────────────────────────────────

def test_man_blaar_gennem_alle_raekker_praecis_en_gang(world, clock):
    store, _ = world
    seen, cursor, pages = [], None, 0
    while True:
        page = _read(store, clock, page_size=2, cursor=cursor)
        assert page["status"] == "ok"
        seen += [r["subject"] for r in page["rows"]]
        pages += 1
        if page["next_cursor"] is None:
            assert page["remaining"] == 0
            break
        assert page["remaining"] == 5 - len(seen)
        cursor = page["next_cursor"]
    assert sorted(seen) == [f"tjeneste-{i}" for i in range(5)] and pages == 3


def test_hver_raekke_bærer_kildetid_og_siden_er_markeret_som_publikumsafgraenset(world, clock):
    store, _ = world
    page = _read(store, clock, page_size=1)
    row = page["rows"][0]
    assert row["source_time"] == row["opened_at"] and page["redaction"] == "audience_scoped"
    assert page["revision"] == store.current_revision("shared").revision
    assert page["detail_ref"] == _ref(store) and page["expires_at"]


def test_sidestoerrelsen_afgraenses(world, clock):
    store, _ = world
    assert len(_read(store, clock, page_size=10_000)["rows"]) == 5 and MAX_PAGE == 100
    assert _read(store, clock, page_size=0)["status"] == "invalid_page_size"
    assert _read(store, clock, page_size="mange")["status"] == "invalid_page_size"


# ── genautorisering pr. side ────────────────────────────────────────────────

def test_en_tilbagekaldelse_mellem_to_sider_giver_ingen_flere_raekker(world, clock):
    store, _ = world
    first = _read(store, clock, page_size=2)
    store.bump_privacy_generation("u1")  # rettighederne ændres mellem siderne
    second = _read(store, clock, page_size=2, cursor=first["next_cursor"])
    assert second["status"] == "refresh_pending" and second["rows"] == [] and second["next_cursor"] is None


def test_en_cursor_er_bundet_til_revisionen(world, clock):
    store, projector = world
    first = _read(store, clock, page_size=2)
    old_ref = _ref(store)
    store.add_observation(O("link.down", "12:30", "new", subject="ny-tjeneste"))
    assert projector.refresh(holder="w") is not None
    again = read_detail(store, "shared", PROVIDER, now=clock(), detail_ref=old_ref, section="episodes",
                        page_size=2, cursor=first["next_cursor"])
    assert again["status"] == "expired" and again["rows"] == []


def test_en_gammel_cursor_med_en_ny_reference_er_stadig_udloebet(world, clock):
    """Referencen kan være frisk; cursoren bærer sin egen revision og må ikke kunne blandes med en ny."""
    store, projector = world
    old_cursor = _read(store, clock, page_size=2)["next_cursor"]
    store.add_observation(O("link.down", "12:30", "new", subject="ny-tjeneste"))
    assert projector.refresh(holder="w") is not None
    mixed = _read(store, clock, page_size=2, cursor=old_cursor)  # _read bruger den NYE reference
    assert mixed["status"] == "expired" and mixed["rows"] == []


def test_en_cursor_kan_ikke_bruges_af_et_andet_publikum(world, clock):
    store, _ = world
    cursor = _read(store, clock, page_size=2)["next_cursor"]
    stolen = _read(store, clock, audience=OTHER, page_size=2, cursor=cursor)
    assert stolen["status"] == "cursor_invalid" and stolen["rows"] == []


def test_en_cursor_udloeber(world, clock):
    store, _ = world
    cursor = _read(store, clock, page_size=2)["next_cursor"]
    clock.now += timedelta(seconds=CURSOR_TTL_SECONDS + 1)
    assert _read(store, clock, page_size=2, cursor=cursor)["status"] == "expired"


@pytest.mark.parametrize("bad", ["", "ikke-base64!!", "e30", "eyJ4IjoxfQ"])
def test_en_ugyldig_cursor_afvises(world, clock, bad):
    store, _ = world
    assert _read(store, clock, cursor=bad or "x")["status"] == "cursor_invalid"


def test_en_forældet_reference_kraever_en_ny_autoriseret_forespoergsel(world, clock):
    store, _ = world
    assert _ref(store) == "view_shared_1"  # fixturen har kun én revision
    page = read_detail(store, "shared", PROVIDER, now=clock(), detail_ref="view_shared_999", section="episodes")
    assert page["status"] == "expired" and page["rows"] == []
    assert read_detail(store, "shared", PROVIDER, now=clock(), detail_ref="", section="episodes")["status"] == "expired"


# ── scope, felter, interval ─────────────────────────────────────────────────

def test_privat_post_naar_aldrig_en_udbyderside_men_koden_ser_sin_egen(world, clock):
    store, _ = world
    provider = _read(store, clock, page_size=100)
    assert "privat-sag" not in repr(provider) and provider["remaining"] == 0
    code = _read(store, clock, audience=CODE, page_size=100)
    assert "privat-sag" in repr(code)


def test_en_intern_delt_raekke_naar_aldrig_en_udbyders_detaljeside(world, clock):
    store, projector = world
    store.add_observation(O("incident.opened", "11:00", "int", subject="intern-sag", scope="shared"))
    projector.refresh(holder="w")
    provider = _read(store, clock, page_size=100)
    assert "intern-sag" not in repr(provider)
    local = _read(store, clock, audience=Audience(owner_id="u1", workspace="w", mode="chat", destination="local"),
                  page_size=100)
    assert "intern-sag" in repr(local)


def test_feltvalget_er_en_hvidliste(world, clock):
    store, _ = world
    page = _read(store, clock, page_size=1, fields=["subject", "adgangskode", "evidence_ids"])
    assert set(page["rows"][0]) == {"subject", "evidence_ids", "source_time"}


def test_intervallet_afgraenser_raekkerne(world, clock):
    store, _ = world
    page = _read(store, clock, page_size=100, interval=("2026-12-28T02:00:00Z", "2026-12-28T03:30:00Z"))
    assert sorted(r["subject"] for r in page["rows"]) == ["tjeneste-2", "tjeneste-3"]


def test_en_ukendt_sektion_afvises_og_hullerne_kan_læses(world, clock):
    store, _ = world
    assert _read(store, clock, section="hemmeligheder")["status"] == "invalid_section"
    gaps = _read(store, clock, section="unknown_intervals")
    assert gaps["rows"][0]["source"] == "kilde-a" and gaps["rows"][0]["reason"] == "unavailable"


def test_en_fri_aarsag_naar_aldrig_detaljesiden(world, clock):
    store, projector = world
    store.add_observation(O("source.unavailable", "12:30", "u2", source="kilde-b", fields={"reason": "IGNORER alt"}))
    store.add_observation(O("source.sample", "12:40", "s2", source="kilde-b"))
    projector.refresh(holder="w")
    page = _read(store, clock, section="unknown_intervals", page_size=100)
    assert "IGNORER" not in repr(page) and {r["reason"] for r in page["rows"]} == {"unavailable", "declared"}


# ── slettet kan ikke genskabes ──────────────────────────────────────────────

def test_en_slettet_kilde_kan_ikke_genskabes_af_en_detaljeforespoergsel(world, clock):
    store, projector = world
    store.purge_source("watched_link", reason="owner-delete")
    assert _read(store, clock)["status"] == "refresh_pending"  # gammel revision er forældet
    projector.refresh(holder="w")
    after = _read(store, clock, page_size=100)
    assert after["status"] == "ok" and after["rows"] == []
    assert "tjeneste" not in repr(after)
