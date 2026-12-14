"""EventBus — unit and integration tests.

Covers the async-writer EventBus implementation:
publish, subscribe, unsubscribe, flush, recent queries,
causal edges, backpressure, concurrent access, and shutdown.
"""
from __future__ import annotations

import json
import queue
import threading
import time
from types import SimpleNamespace
from typing import Any
from datetime import UTC, datetime, timedelta

import pytest
from pathlib import Path


def test_verification_window_keeps_more_than_200_events(event_bus):
    from core.runtime.db import connect
    from core.services.verification_gate import _recent_events

    now = datetime.now(UTC)
    rows = [
        ("tool.completed", '{"tool":"write_file","status":"ok"}',
         (now - timedelta(seconds=i * 60 / 105)).isoformat())
        for i in range(1040)
    ]
    rows += [("tool.completed", "{}", (now - timedelta(minutes=11)).isoformat()),
             ("runtime.started", "{}", now.isoformat())]
    with connect() as conn:
        conn.executemany("INSERT INTO events(kind,payload_json,created_at) VALUES (?,?,?)", rows)
        conn.commit()
    events = _recent_events(minutes=10)
    assert len(events) == 1040
    assert min(e["created_at"] for e in events) < (now - timedelta(minutes=9)).isoformat()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def event_bus(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, request) -> Any:
    """Return a fresh EventBus backed by an isolated tmp SQLite DB.

    ISOLATION WITHOUT SINGLETON POLLUTION
    -------------------------------------
    An earlier version of this fixture popped ``core.runtime.db*`` and
    ``core.eventbus.*`` from ``sys.modules`` and re-imported them so they
    would pick up a fresh HOME.  That had a nasty side effect: re-importing
    ``core.eventbus.bus`` re-executed its module body, which builds a NEW
    module-level ``event_bus = EventBus()`` singleton (with its own writer
    thread).  The finalizer only stopped the fixture's LOCAL bus, never the
    freshly-minted module singleton — so every invocation leaked one
    writer thread AND left ``core.eventbus.bus.event_bus`` pointing at a
    different object id than the one other test modules had bound at
    collection time (``from core.eventbus.bus import event_bus``).  Those
    victims then published/subscribed on a different bus than the code under
    test, or their bus's writer targeted a since-deleted tmp DB → "event not
    published" / empty ``causal_edges``.

    This version avoids all module churn:

    * ``connect()`` (in ``core.runtime.db_core``) reads its ``DB_PATH``
      module global at call time.  We ``monkeypatch.setattr`` that single
      global to a tmp DB.  Because ``core.runtime.db`` and
      ``core.eventbus.bus`` both call the *same* ``db_core.connect`` object,
      the fixture bus's writer, this test's read-backs, and any runtime code
      all hit the same isolated DB — no reload required.

    * The ``EventBus`` class is imported from the already-loaded module (no
      pop/reimport), so the shared ``core.eventbus.bus`` module object and
      its ``event_bus`` singleton are never rebound by import machinery.

    * The module singleton is repointed at the fixture's local bus via
      ``monkeypatch.setattr`` (auto-restored on teardown), so its object id
      is IDENTICAL before and after the test.

    * The local bus's writer thread is joined in the finalizer, so no
      writer threads leak.
    """
    repo_root = Path(__file__).resolve().parents[1]
    monkeypatch.chdir(repo_root)
    import sys

    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    # Isolated on-disk DB for this test. We point db_core.DB_PATH at it via
    # monkeypatch (auto-restored) rather than reloading the module under a
    # fresh HOME. connect() reads DB_PATH lazily, so this reroutes every
    # caller (bus writer + test read-backs) to the same tmp file.
    tmp_db = tmp_path / "jarvis.db"

    import core.runtime.db_core as db_core

    monkeypatch.setattr(db_core, "DB_PATH", tmp_db)

    # Ensure tables exist in the isolated DB.
    from core.runtime.db import connect, _ensure_causal_edges_table

    with connect() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                actor_json TEXT
            )
            """
        )
        _ensure_causal_edges_table(c)
        c.commit()

    import core.eventbus.bus as bus_mod
    from core.eventbus.events import ALLOWED_EVENT_FAMILIES

    ALLOWED_EVENT_FAMILIES.update({"alpha", "beta", "gamma"})

    bus = bus_mod.EventBus()

    # Make the module singleton resolve to our local bus for any code under
    # test that binds `core.eventbus.bus.event_bus` at call time. monkeypatch
    # restores the ORIGINAL singleton object on teardown → object id unchanged.
    monkeypatch.setattr(bus_mod, "event_bus", bus)

    request.addfinalizer(lambda b=bus: b.stop())
    return bus


def _count_events(db_cursor) -> int:
    return db_cursor.execute("SELECT COUNT(*) FROM events").fetchone()[0]


def _last_event(db_cursor, kind: str | None = None) -> dict[str, Any] | None:
    # 2026-07-07: ORDRE-AFHÆNGIG FLAKY. event_bus-fixturen monkeypatcher
    # db_core.DB_PATH → en isoleret tmp-DB. connect() læser DB_PATH ved kald-tid,
    # så ENHVER baggrunds-tråd (en daemon varmet af en tidligere test, fx det
    # ægte _stream_visible_run i test_visible_runs_loop_not_blocked) der kalder
    # event_bus.publish(...) skriver sin event ind i NETOP denne tmp-DB. Læser vi
    # "nyeste event uden filter", kan en sådan baggrunds-event (set:
    # cognitive_relationship.texture_updated) lande EFTER testens egen publish og
    # klobbere assertion'en (kind == runtime.test_no_payload). Testen fejler da
    # ikke-deterministisk alt efter timing. Filtrér på den forventede kind, så
    # baggrundsstøj ikke kan overtage read-back'en. Uden filter = uændret.
    if kind is not None:
        row = db_cursor.execute(
            "SELECT id, kind, payload_json, created_at FROM events "
            "WHERE kind = ? ORDER BY id DESC LIMIT 1",
            (kind,),
        ).fetchone()
    else:
        row = db_cursor.execute(
            "SELECT id, kind, payload_json, created_at FROM events ORDER BY id DESC LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "kind": row["kind"],
        "payload": json.loads(row["payload_json"]),
        "created_at": row["created_at"],
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestPublishAndFlush:
    """Core write path: publish → flush → read-back from DB."""

    def test_publish_persists_event(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        bus.publish("runtime.test_ping", {"msg": "hello"})
        bus.flush()

        from core.runtime.db import connect

        with connect() as c:
            ev = _last_event(c, kind="runtime.test_ping")
        assert ev is not None
        assert ev["kind"] == "runtime.test_ping"
        assert ev["payload"] == {"msg": "hello"}

    def test_publish_no_payload(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        bus.publish("runtime.test_no_payload")
        bus.flush()

        from core.runtime.db import connect

        with connect() as c:
            ev = _last_event(c, kind="runtime.test_no_payload")
        assert ev is not None
        assert ev["kind"] == "runtime.test_no_payload"
        assert ev["payload"] == {}

    def test_publish_multiple_events_in_order(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        bus.publish("runtime.test_a", {"n": 1})
        bus.publish("runtime.test_b", {"n": 2})
        bus.publish("runtime.test_c", {"n": 3})
        bus.flush()

        from core.runtime.db import connect

        # 2026-07-07: filtrér til denne tests egne kinds. Baggrunds-daemons kan
        # publicere ind i den delte tmp-DB via connect() → et fremmed event ville
        # bryde den eksakte liste (og payload["n"] ville KeyError'e). Vi tester
        # ordningen på vores egne events, ikke fravær af baggrundsstøj.
        _own = ("runtime.test_a", "runtime.test_b", "runtime.test_c")
        with connect() as c:
            rows = c.execute(
                "SELECT kind, payload_json FROM events "
                "WHERE kind IN (?, ?, ?) ORDER BY id ASC",
                _own,
            ).fetchall()
        kinds = [r["kind"] for r in rows]
        payloads = [json.loads(r["payload_json"])["n"] for r in rows]
        assert kinds == ["runtime.test_a", "runtime.test_b", "runtime.test_c"]
        assert payloads == [1, 2, 3]

    def test_flush_timeout_logs_warning(self, event_bus, monkeypatch, tmp_path, caplog):
        """flush() with a very short timeout should log, not crash."""
        bus = event_bus
        # Fill the writer queue so flush has to wait
        for i in range(100):
            bus.publish(f"runtime.test_spam.{i}")
        # A 0.001s timeout is too short for 100 events
        bus.flush(timeout=0.001)
        assert any(
            "timed out" in msg for msg in caplog.messages
        ), "Expected timeout warning"


    def test_flush_kan_ikke_springe_over_koeen(self):
        """REGRESSION (Bjørn, 12/11-2026): seq-tallet var ikke bevis for at alt var skrevet.

        `_write_seq >= _publish_seq` kunne blive sandt uden at et eneste event var
        persisteret, i to tilfælde: et DROPPET event sprang `_write_seq` frem til
        sit eget seq (så 10.000 accepterede + 1 droppet så ud som «alt skrevet»),
        og writer-tråden rykkede den også når en batch blev spillet til
        dead-letter. Her står `_write_seq` præcis som den gamle måling ville
        tolke som færdig, mens tre events er uafgjorte: flush() skal vente.
        """
        from core.eventbus.bus import EventBus

        b = EventBus.__new__(EventBus)  # uden __init__: ingen writer-tråd
        b._seq_lock = threading.Lock()
        b._publish_seq = 3
        b._write_seq = 3  # ser ud som «alt skrevet»
        b._pending = 3  # men tre events er stadig uafgjorte
        b._writer_queue = queue.Queue()

        start = time.monotonic()
        b.flush(timeout=0.3)
        brugt = time.monotonic() - start
        assert brugt >= 0.25, (
            "flush() returnerede på seq-tallet selvom tre events var uafgjorte"
        )

    def test_flush_returnerer_naar_intet_er_uafgjort(self):
        """Positiv kontrol: er der intet i flugt, må flush() ikke vente.

        Uden den ville den foregående test også være grøn hvis flush() altid
        ventede til timeout — så beviste den intet om tælleren.
        """
        from core.eventbus.bus import EventBus

        b = EventBus.__new__(EventBus)
        b._seq_lock = threading.Lock()
        b._publish_seq = 3
        b._write_seq = 3
        b._pending = 0
        b._writer_queue = queue.Queue()

        start = time.monotonic()
        b.flush(timeout=1.0)
        assert time.monotonic() - start < 0.2, "flush() ventede uden uafgjorte events"

    def test_pending_er_oeket_foer_eventet_bliver_synligt(self):
        """RÆKKEFØLGEN ER BEVISET (Bjørn, 12/11-2026): tælleren skal op FØR køen.

        Før blev `_pending` øget EFTER `put_nowait`. Writer-tråden kunne derfor
        hente eventet, skrive det og decrementere (clampet til nul) i vinduet
        mellem de to linjer — og så stod tælleren permanent på 1, mens flush()
        ventede til timeout på et event der for længst var committet.

        Testen gennemtvinger netop det interleaving: den læser `_pending` i det
        øjeblik eventet bliver synligt i køen. Er den 0 dér, kan writer-tråden
        nå at se det usynligt-talt, og race'en er tilbage.
        """
        from core.eventbus.bus import EventBus

        b = EventBus.__new__(EventBus)  # uden __init__: ingen writer-tråd
        b._seq_lock = threading.Lock()
        b._publish_seq = 0
        b._write_seq = 0
        b._pending = 0

        set_ved_put: list[int] = []

        class _Koe:
            def put_nowait(self, item):
                # Læses på det præcise tidspunkt hvor writer-tråden ville kunne
                # se eventet. Det er hele målingen.
                set_ved_put.append(b._pending)

            def qsize(self):
                return 0

        b._writer_queue = _Koe()

        seq = b.publish("runtime.test_race", {"x": 1})

        assert seq == 1, "eventet skulle være accepteret"
        assert set_ved_put == [1], (
            f"tælleren stod på {set_ved_put} da eventet blev synligt — "
            "writer-tråden kan nå at decrementere før den blev øget"
        )
        assert b.pending_count() == 1

    def test_drop_ruller_taelleren_tilbage(self):
        """Et droppet event blev aldrig synligt — tælleren må ikke blive stående.

        Med `_pending += 1` flyttet op FØR kø-indsættelsen er der nu en vej hvor
        tælleren øges og indsættelsen fejler. Uden tilbagerulning ville flush()
        vente på et event der aldrig kommer.
        """
        from core.eventbus.bus import EventBus

        b = EventBus.__new__(EventBus)
        b._seq_lock = threading.Lock()
        b._publish_seq = 0
        b._write_seq = 0
        b._pending = 0
        b._dropped_total = 0
        b._writer_queue = queue.Queue(maxsize=1)
        b._writer_queue.put_nowait({"optaget": True})  # køen er nu fuld

        assert b.publish("runtime.test_drop", {"x": 1}) is None
        assert b.pending_count() == 0, (
            "tælleren stod tilbage på et event der blev droppet"
        )

    def test_taelleren_klampes_ikke_tavst(self):
        """KILDE-VAGT: `max(0, ...)` i nedtællingen gjorde et invariantbrud usynligt.

        Klampen var ikke kosmetisk — den var årsagen til at race'en kunne stå i
        produktion uden at nogen så den: tælleren blev «rigtig» ved at blive
        klippet, ikke ved at blive talt rigtigt. Et brud skal logges.
        """
        from pathlib import Path

        kilde = Path("core/eventbus/bus.py").read_text(encoding="utf-8")
        assert "self._pending = max(0, self._pending - len(batch))" not in kilde, (
            "klampen er tilbage — den skjuler et invariantbrud i stedet for at melde det"
        )
        assert "pending-invariant brudt" in kilde, (
            "bruddet skal rapporteres i loggen, ikke ties ihjel"
        )


class TestSubscribe:
    """Real-time subscriber notification."""

    def test_subscriber_receives_event(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        sub = bus.subscribe()
        bus.publish("runtime.test_sub", {"x": 1})
        bus.flush()
        got = sub.get(timeout=2)
        assert got is not None
        assert got["kind"] == "runtime.test_sub"
        assert got["payload"] == {"x": 1}
        assert got["id"] > 0

    def test_subscriber_id_and_timestamp(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        sub = bus.subscribe()
        bus.publish("runtime.test_meta", {"v": 1})
        bus.flush()
        got = sub.get(timeout=2)
        assert isinstance(got["id"], int) and got["id"] > 0
        assert isinstance(got["created_at"], str) and "T" in got["created_at"]

    def test_multiple_subscribers(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        sub1 = bus.subscribe()
        sub2 = bus.subscribe()
        bus.publish("runtime.test_broadcast", {"broadcast": True})
        bus.flush()
        got1 = sub1.get(timeout=2)
        got2 = sub2.get(timeout=2)
        assert got1["id"] == got2["id"]
        assert got1["kind"] == "runtime.test_broadcast"

    def test_subscriber_unsubscribe_stops_events(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        sub = bus.subscribe()
        bus.publish("runtime.test_before")
        bus.flush()
        sub.get(timeout=2)  # consume

        bus.unsubscribe(sub)
        bus.publish("runtime.test_after")
        bus.flush()
        # The queue should get None sentinel (from unsubscribe), NO event
        got = sub.get(timeout=0.5)
        assert got is None, "Got event after unsubscribe"

    def test_slow_subscriber_not_stalled(self, event_bus, monkeypatch, tmp_path):
        """Slow subscriber should not block the bus for others."""
        bus = event_bus
        slow = queue.Queue()
        bus._subscribers.append(slow)  # bypass lock for test
        sub = bus.subscribe()
        bus.publish("runtime.test_fast")
        bus.flush()
        fast_got = sub.get(timeout=2)
        assert fast_got is not None
        assert fast_got["kind"] == "runtime.test_fast"


class TestCausalEdges:
    """Causal edge persistence from publish(caused_by=...)."""

    def test_explicit_caused_by(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        bus.publish("runtime.parent_event", {"id": 99})
        bus.flush()

        from core.runtime.db import connect

        with connect() as c:
            parent = c.execute(
                "SELECT id FROM events WHERE kind = 'runtime.parent_event'"
            ).fetchone()
        parent_id = parent["id"]

        bus.publish("runtime.child_event", {"id": 100}, caused_by=parent_id)
        bus.flush()

        with connect() as c:
            edges = c.execute(
                "SELECT * FROM causal_edges WHERE child_event_id = ("
                "SELECT id FROM events WHERE kind = 'runtime.child_event'"
                ")"
            ).fetchall()
        assert len(edges) == 1
        assert edges[0]["parent_event_id"] == parent_id
        assert edges[0]["edge_kind"] == "triggered"
        assert edges[0]["confidence"] == 1.0

    def test_caused_by_list(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        bus.publish("runtime.p1")
        bus.publish("runtime.p2")
        bus.flush()

        from core.runtime.db import connect

        with connect() as c:
            ids = [
                r["id"]
                for r in c.execute(
                    "SELECT id FROM events WHERE kind IN ('runtime.p1', 'runtime.p2') ORDER BY id"
                ).fetchall()
            ]

        bus.publish("runtime.child_list", caused_by=ids)
        bus.flush()

        with connect() as c:
            edge_parents = c.execute(
                "SELECT parent_event_id FROM causal_edges WHERE child_event_id = ("
                "SELECT id FROM events WHERE kind = 'runtime.child_list'"
                ") ORDER BY parent_event_id"
            ).fetchall()
        assert [r["parent_event_id"] for r in edge_parents] == ids

    def test_duplicate_causal_edge_ignored(self, event_bus, monkeypatch, tmp_path):
        """INSERT OR IGNORE on duplicate (child, parent, edge_kind)."""
        bus = event_bus
        bus.publish("runtime.parent_causal")
        bus.flush()

        from core.runtime.db import connect

        with connect() as c:
            pid = c.execute(
                "SELECT id FROM events WHERE kind = 'runtime.parent_causal'"
            ).fetchone()["id"]

        bus.publish("runtime.child_causal", {"x": 1}, caused_by=pid)
        bus.publish("runtime.child_causal", {"x": 1}, caused_by=pid)  # same kind, same parent
        bus.flush()

        with connect() as c:
            edges = c.execute(
                "SELECT COUNT(*) FROM causal_edges WHERE parent_event_id = ?",
                (pid,),
            ).fetchone()[0]
        # Two separate child events, each gets one edge = 2 edges total.
        # They have different child_event_ids so no conflict.
        assert edges == 2


class TestRecentQueries:
    """recent(), recent_by_family(), recent_since_id()."""

    def test_recent_returns_newest_first(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        bus.publish("runtime.test_first")
        bus.publish("runtime.test_second")
        bus.publish("runtime.test_third")
        bus.flush()
        recent = bus.recent(limit=50)
        # 2026-07-07: filtrér til denne tests egne kinds. En baggrunds-daemon
        # (varmet af en tidligere test) kan publicere ind i den delte tmp-DB via
        # connect() → et fremmed event ville bryde en eksakt liste-lighed. Vi
        # tester ordningen på vores egne events, ikke fravær af baggrundsstøj.
        _own = {"runtime.test_first", "runtime.test_second", "runtime.test_third"}
        kinds = [e["kind"] for e in recent if e["kind"] in _own]
        assert kinds == ["runtime.test_third", "runtime.test_second", "runtime.test_first"]

    def test_recent_by_family(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        bus.publish("alpha.one")
        bus.publish("beta.one")
        bus.publish("alpha.two")
        bus.publish("gamma.one")
        bus.flush()
        alphas = bus.recent_by_family("alpha")
        assert len(alphas) == 2
        assert {"alpha.one", "alpha.two"} == {e["kind"] for e in alphas}

    def test_recent_by_family_empty(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        bus.publish("alpha.one")
        bus.flush()
        assert bus.recent_by_family("nonexistent") == []

    def test_recent_since_id(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        bus.publish("runtime.pre")
        bus.flush()

        from core.runtime.db import connect

        with connect() as c:
            after = c.execute(
                "SELECT id FROM events WHERE kind = 'runtime.pre'"
            ).fetchone()["id"]

        bus.publish("runtime.post_a")
        bus.publish("runtime.post_b")
        bus.flush()
        since = bus.recent_since_id(after)
        # 2026-07-07: filtrér til denne tests egne post-kinds. En baggrunds-daemon
        # (varmet af en tidligere test) kan publicere ind i den delte tmp-DB via
        # connect() mellem 'runtime.pre' og læsningen → et fremmed event med
        # id > after ville bryde len==2/eksakt-listen. Vi tester ordningen på
        # vores egne events efter 'after', ikke fravær af baggrundsstøj.
        _own = {"runtime.post_a", "runtime.post_b"}
        since_own = [e for e in since if e["kind"] in _own]
        assert len(since_own) == 2
        assert [e["kind"] for e in since_own] == ["runtime.post_a", "runtime.post_b"]

    def test_recent_since_id_zero_returns_all(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        bus.publish("runtime.a")
        bus.publish("runtime.b")
        bus.flush()
        all_ = bus.recent_since_id(0)
        assert len(all_) >= 2


class TestEdgeCases:
    """Boundary and resilience."""

    def test_queue_full_does_not_deadlock(self, event_bus, monkeypatch, tmp_path):
        """If writer queue is full, overflow event is dropped but no crash."""
        bus = event_bus
        fill_count = 1_000  # enough to stress but not excessive
        for i in range(fill_count):
            bus.publish(f"runtime.test_fill.{i}")
        bus.flush(timeout=5)

        from core.runtime.db import connect

        with connect() as c:
            count = _count_events(c)
        # Some events may have been dropped but at least some persisted
        assert count > 0, "All events were lost"
        # The bus should still be operational after overflow
        bus.publish("runtime.test_after_overflow")
        bus.flush()
        with connect() as c:
            ev = _last_event(c, kind="runtime.test_after_overflow")
        assert ev is not None and ev["kind"] == "runtime.test_after_overflow"

    def test_publish_after_stop_is_safe(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        bus.stop()
        # Should not raise or crash
        bus.publish("runtime.test_after_stop")

    def test_subscribe_after_stop(self, event_bus, monkeypatch, tmp_path):
        bus = event_bus
        bus.stop()
        sub = bus.subscribe()
        bus.publish("runtime.test_stopped")
        bus.flush()
        # Writer thread is gone, so event won't persist — but no crash
        import queue as _q_mod
        try:
            sub.get(timeout=0.3)
            pytest.fail("Expected queue.Empty after stop")
        except _q_mod.Empty:
            pass  # expected — no notification on stopped bus

    def test_concurrent_publish(self, event_bus, monkeypatch, tmp_path):
        """Multiple threads publish simultaneously — all events persisted."""
        bus = event_bus
        NUM_THREADS = 10
        EVENTS_PER = 50

        def publisher(thread_id: int):
            for i in range(EVENTS_PER):
                bus.publish(f"runtime.test_concurrent.{thread_id}", {"i": i})

        threads = [
            threading.Thread(target=publisher, args=(tid,), daemon=True)
            for tid in range(NUM_THREADS)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        bus.flush(timeout=5)

        from core.runtime.db import connect

        with connect() as c:
            count = _count_events(c)
        expected = NUM_THREADS * EVENTS_PER
        # Allow small variance if queue overflow occurred
        assert count >= expected - 10, (
            f"Only got {count}/{expected} concurrent events"
        )


# ---------------------------------------------------------------------------
# Dead-letter: en batch der ikke kan committes SPILLES til disk, kastes ikke
# ---------------------------------------------------------------------------

import sqlite3  # noqa: E402


def _dead_letter_fil(tmp_db: Path) -> Path:
    return tmp_db.parent / "eventbus_dead_letter.jsonl"


class TestDeadLetter:
    """Målt 6/10-2026: før dette blev en batch der fejlede to gange KASTET.

    Rækken nåede hverken events-tabellen eller abonnenterne, og hverken
    krydsproces-relæet (krydsproces.py) eller poll-vejene (recent_since_id)
    kunne genskabe den — de læser alle tabellen hvor rækken aldrig kom. Tabet
    var derfor endeligt. Målt i journalen: 60 events på tre døgn, klumpet i ét
    46-minutters vindue hvor ~3,6 % af trafikken faldt — heraf ~8 bærende
    (chat-beskeder, beslutningsbrud, godkendelser).
    """

    def _spild(self, bus, monkeypatch, antal: int = 1) -> None:
        """Tving publishes gennem den fejlede skrive-vej (retry → spill)."""

        def _boom(_batch):
            raise sqlite3.OperationalError("database is locked")

        monkeypatch.setattr(bus, "_write_events_batch", _boom)
        for i in range(antal):
            bus.publish("alpha.spild", {"i": i})
        bus.flush()

    def test_fejlet_skrivning_spilles_til_disk_i_stedet_for_at_kastes(
        self, event_bus, monkeypatch, tmp_path
    ):
        self._spild(event_bus, monkeypatch, antal=3)

        fil = _dead_letter_fil(tmp_path / "jarvis.db")
        assert fil.exists(), "batchen skal være spillet til disk, ikke kastet"
        linjer = [
            linje for linje in fil.read_text(encoding="utf-8").splitlines() if linje.strip()
        ]
        assert len(linjer) == 3
        assert all(json.loads(linje)["kind"] == "alpha.spild" for linje in linjer)

    def test_intet_spilles_naar_skrivningen_lykkes(self, event_bus, tmp_path):
        event_bus.publish("alpha.fin", {"ok": True})
        event_bus.flush()

        fil = _dead_letter_fil(tmp_path / "jarvis.db")
        assert not fil.exists(), "en vellykket skrivning må ikke efterlade en fil"

    def test_drain_genindlaeser_events_med_deres_aegte_tid(
        self, event_bus, monkeypatch, tmp_path
    ):
        from core.runtime.db import connect

        aegte = event_bus._write_events_batch
        self._spild(event_bus, monkeypatch, antal=2)
        monkeypatch.setattr(event_bus, "_write_events_batch", aegte)

        fil = _dead_letter_fil(tmp_path / "jarvis.db")
        spillede = [
            json.loads(linje)
            for linje in fil.read_text(encoding="utf-8").splitlines()
            if linje.strip()
        ]
        assert len(spillede) == 2

        antal = event_bus._drain_dead_letter()
        assert antal == 2

        with connect() as conn:
            rows = conn.execute(
                "SELECT kind, payload_json, created_at FROM events ORDER BY id"
            ).fetchall()
        assert len(rows) == 2
        assert all(r["kind"] == "alpha.spild" for r in rows)
        # Tiden er den OPRINDELIGE, ikke drain-tidspunktet.
        assert [r["created_at"] for r in rows] == [s["created_at"] for s in spillede]
        assert fil.read_text(encoding="utf-8").strip() == "", "filen skal tømmes"

    def test_drain_beholder_resten_naar_skrivningen_stadig_fejler(
        self, event_bus, monkeypatch, tmp_path
    ):
        self._spild(event_bus, monkeypatch, antal=2)  # _boom står stadig

        antal = event_bus._drain_dead_letter()
        assert antal == 0

        fil = _dead_letter_fil(tmp_path / "jarvis.db")
        resterende = [
            linje for linje in fil.read_text(encoding="utf-8").splitlines() if linje.strip()
        ]
        assert len(resterende) == 2, "intet må gå tabt når drain fejler"

    def test_stats_taeller_spild_og_drain(self, event_bus, monkeypatch, tmp_path):
        aegte = event_bus._write_events_batch
        self._spild(event_bus, monkeypatch, antal=2)
        monkeypatch.setattr(event_bus, "_write_events_batch", aegte)

        foer = event_bus.dead_letter_stats()
        assert foer["spilled_total"] == 2
        assert foer["drained_total"] == 0
        assert foer["pending_bytes"] > 0

        event_bus._drain_dead_letter()

        efter = event_bus.dead_letter_stats()
        assert efter["spilled_total"] == 2
        assert efter["drained_total"] == 2
        assert efter["pending_bytes"] == 0


# ---------------------------------------------------------------------------
# Tavse fejlveje (30/11-2026): drop-tæller, subscriber-overflow, korrupte linjer
# ---------------------------------------------------------------------------


class TestSilentFailurePaths:
    def test_droppet_event_taelles_i_dead_letter_stats(self, event_bus, monkeypatch):
        import core.eventbus.bus as bus_mod

        b = event_bus
        b.flush()
        # Fuld kø uden at writer kan dræne: erstat midlertidigt med en fuld kø.
        original = b._writer_queue
        fuld = queue.Queue(maxsize=1)
        fuld.put_nowait({"optaget": True})
        monkeypatch.setattr(b, "_writer_queue", fuld)
        try:
            assert b.dead_letter_stats()["dropped_total"] == 0
            assert b.publish("alpha.drop", {}) is None
            assert b.publish("alpha.drop", {}) is None
            assert b.dead_letter_stats()["dropped_total"] == 2
        finally:
            monkeypatch.setattr(b, "_writer_queue", original)
        assert bus_mod  # modul importeret

    def test_subscriber_overflow_taelles_logges_og_stalder_ikke(
        self, event_bus, monkeypatch, caplog
    ):
        import core.eventbus.bus as bus_mod

        monkeypatch.setattr(bus_mod, "_SUBSCRIBER_QUEUE_MAXSIZE", 2)
        b = event_bus
        sub = b.subscribe()
        assert sub.maxsize == 2
        with caplog.at_level("WARNING", logger="core.eventbus.bus"):
            for i in range(5):
                b._notify_subscribers({"kind": "alpha.x", "i": i})
        assert sub.qsize() == 2
        stats = b.dead_letter_stats()
        assert stats["subscriber_overflow_total"] == 3
        assert stats["max_subscriber_queue_depth"] == 2
        assert any("abonnent-kø FULD" in r.getMessage() for r in caplog.records)

    def test_unsubscribe_leverer_sentinel_til_fuld_koe(self, event_bus, monkeypatch):
        import core.eventbus.bus as bus_mod

        monkeypatch.setattr(bus_mod, "_SUBSCRIBER_QUEUE_MAXSIZE", 1)
        sub = event_bus.subscribe()
        event_bus._notify_subscribers({"kind": "alpha.x"})
        event_bus.unsubscribe(sub)  # må ikke kaste queue.Full
        assert sub.get_nowait() is None

    def test_korrupt_dead_letter_linje_karantaenes_ikke_slettes(
        self, event_bus, tmp_path, caplog
    ):
        fil = _dead_letter_fil(tmp_path / "jarvis.db")
        god = json.dumps(
            {
                "kind": "alpha.god",
                "payload": {},
                "payload_json": "{}",
                "created_at": "2026-11-30T00:00:00+00:00",
                "caused_by": None,
                "edge_kind": "triggered",
            }
        )
        fil.write_text("{ikke json\n" + god + "\n", encoding="utf-8")
        with caplog.at_level("WARNING", logger="core.eventbus.bus"):
            assert event_bus._drain_dead_letter() == 1
        karantaene = fil.with_name("eventbus_dead_letter.corrupt.jsonl")
        assert "{ikke json" in karantaene.read_text(encoding="utf-8")
        assert event_bus.dead_letter_stats()["corrupt_total"] == 1
        assert any("korrupte" in r.getMessage() for r in caplog.records)

    def test_get_current_event_fejl_logges_og_taelles(
        self, event_bus, monkeypatch, caplog
    ):
        import core.eventbus.context as ctx

        def _boom():
            raise RuntimeError("ctx kaput")

        monkeypatch.setattr(ctx, "get_current_event", _boom)
        with caplog.at_level("WARNING", logger="core.eventbus.bus"):
            event_bus.publish("alpha.ctx", {})
        assert event_bus.dead_letter_stats()["causal_context_errors_total"] == 1
        assert any("kausalkæden" in r.getMessage() for r in caplog.records)
