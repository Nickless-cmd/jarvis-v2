from __future__ import annotations

import collections
import json
import logging
import queue
import sqlite3
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.eventbus.events import Event
from core.runtime.db import connect

logger = logging.getLogger(__name__)

_WRITER_QUEUE_MAXSIZE = 10_000
# Hver abonnents in-memory kø er begrænset. Før var den ubegrænset, så en død
# eller langsom forbruger voksede lydløst i hukommelsen (målt 30/11-2026). Ved
# overflow droppes det NYE event for den ene abonnent (writer-tråden blokerer
# aldrig), tælles og logges.
_SUBSCRIBER_QUEUE_MAXSIZE = 10_000
# Overflow-advarsler rate-limites: første, og derefter højst hvert N sekund.
_OVERFLOW_LOG_INTERVAL_SECS = 60.0
# Hvor mange egne event-id'er der huskes. Relæet poller hvert sekund, så
# vinduet skal kun dække det relæet ikke har nået endnu — rigeligt.
_EGNE_IDS_MAX = 50_000
# Batch up to this many already-queued events into ONE SQLite transaction. Under a
# burst (heartbeat storm / busy agentic loop) this collapses hundreds of per-event
# commits into a handful → far fewer WAL write-lock acquisitions → API chat/cost
# writes stop busy-waiting up to busy_timeout (5s) behind the event-writer. At low
# volume the drain finds the queue empty and writes a single event (no added latency).
_WRITER_BATCH_MAX = 128
_FLUSH_POLL_SECS = 0.001
_WRITER_SHUTDOWN_TIMEOUT = 5.0

# Dead-letter: en batch der ikke kunne committes SKRIVES til disk i stedet for at
# blive kastet. Målt 6/10-2026: uden dette var tabet endeligt — rækken nåede
# hverken events-tabellen eller abonnenterne, og hverken krydsproces-relæet
# (krydsproces.py) eller de fem poll-veje (recent_since_id) kunne genskabe den,
# fordi de alle læser tabellen hvor rækken aldrig kom. Filen er append-only og
# rører ikke DB'en, så den kan skrives netop når DB'en er låst.
_DEAD_LETTER_FILENAME = "eventbus_dead_letter.jsonl"
# Korrupte linjer i dead-letter-filen kan ikke genindlæses, men må heller ikke
# forsvinde når filen skrives om — de karantæneres her til manuel inspektion.
_DEAD_LETTER_CORRUPT_FILENAME = "eventbus_dead_letter.corrupt.jsonl"
# Hvor tit writer'en forsøger at genindlæse filen — kun når køen er tom (roligt).
_DRAIN_INTERVAL_SECS = 60.0

# Beslutning 3 (Bjørn 26/12-2026): persisterede events bærer minimal
# revisionshistorik UDEN beskedindhold. Live-abonnenter (subscribe) får den
# fulde payload fra item["payload"]; det der skrives til `events`, til
# dead-letter-filen og tilbage ved drain er minimeret. Kun felter der lader en
# læser slå beskeden op igen (id, rolle, session) bevares.
_MINIMIZED_KINDS = frozenset({"channel.chat_message_appended"})
_MIN_TOP_KEYS = ("session_id", "run_id", "source", "user_id", "turn_id", "role", "status", "ok")
_MIN_MESSAGE_KEYS = ("id", "message_id", "role", "ts", "created_at")


def _skalar(v: Any) -> bool:
    return isinstance(v, (int, float, bool)) or (isinstance(v, str) and len(v) <= 80)


def minimize_event_payload(kind: str, payload: Any) -> Any:
    """Minimal historik for events der bærer beskedindhold (beslutning 3)."""
    if str(kind or "") not in _MINIMIZED_KINDS or not isinstance(payload, dict):
        return payload
    out: dict[str, Any] = {"scrubbed": True}
    for k in _MIN_TOP_KEYS:
        if _skalar(payload.get(k)):
            out[k] = payload[k]
    msg = payload.get("message")
    if isinstance(msg, dict):
        m = {k: msg[k] for k in _MIN_MESSAGE_KEYS if _skalar(msg.get(k))}
        if m:
            out["message"] = m
    return out


def _persisted_payload_json(item: dict[str, Any]) -> str:
    kind = str(item.get("kind") or "")
    if kind not in _MINIMIZED_KINDS:
        return item["payload_json"]
    return json.dumps(minimize_event_payload(kind, item.get("payload")), ensure_ascii=False)


class EventBus:
    """Thread-safe event bus with async SQLite writes.

    publish() queues the event to a dedicated writer thread for SQLite
    INSERT + causal edges, then notifies subscribers AFTER the write
    commits.  This decouples fast publish-callers (service threads,
    agentic loops) from slow SQLite I/O.

    Thread safety — the writer is a single thread processing a FIFO
    queue, so events are committed in publish order.  Subscriber
    notification runs on the writer thread but is *non-blocking*
    (queue.put_nowait on each subscriber's in-memory queue), so the
    writer is never stalled by slow subscribers.

    flush() is provided for tests that need to read their writes back
    synchronously.
    """

    def __init__(self) -> None:
        self._subscribers: list[queue.Queue[dict[str, Any] | None]] = []
        self._lock = threading.Lock()

        # ---- Async writer machinery ----
        self._writer_queue: queue.Queue[dict[str, Any] | None] = queue.Queue(
            maxsize=_WRITER_QUEUE_MAXSIZE
        )
        self._seq_lock = threading.Lock()
        self._publish_seq: int = 0  # incremented per publish (next seq to hand out)
        self._write_seq: int = 0  # seq of the last event the writer RESOLVED (diagnostik)
        # Antal events der er ACCEPTERET men endnu ikke afgjort af writer-tråden.
        # `flush()` venter på at denne bliver nul. Før ventede den på
        # `_write_seq >= _publish_seq`, hvilket var forkert i to retninger
        # (Bjørn, 12/11-2026): et DROPPET event sprang `_write_seq` frem til sit
        # eget seq, så flush() returnerede mens de forudgående events stadig lå i
        # køen; og writer-tråden rykkede `_write_seq` også når batchen blev spillet
        # til dead-letter, så seq-tallet kunne ikke skelne commit fra spill.
        # En tæller over UAFGJORTE events kan ikke springe over noget: den falder
        # kun når writer-tråden faktisk har behandlet batchen færdig.
        self._pending: int = 0
        # Events droppet fordi writer-køen var fuld. Beskyttet af _seq_lock.
        self._dropped_total: int = 0
        # Events droppet for en abonnent fordi dennes kø var fuld.
        self._subscriber_overflow_total: int = 0
        self._last_overflow_log = 0.0
        # Gange get_current_event() fejlede, så kausalkæden blev brudt.
        self._causal_context_errors: int = 0
        # Korrupte dead-letter-linjer sat i karantæne.
        self._corrupt_total: int = 0

        # Id'er på events DENNE proces har skrevet. Krydsproces-relæet
        # (core/eventbus/krydsproces.py) springer dem over, så en lokal
        # abonnent aldrig får samme event to gange. Noteres FØR commit —
        # en anden forbindelse kan ikke se rækken før den er committed.
        self._egne_ids: collections.deque[int] = collections.deque(maxlen=_EGNE_IDS_MAX)
        self._egne_set: set[int] = set()
        self._egne_lock = threading.Lock()

        # Dead-letter-tilstand (se _DEAD_LETTER_FILENAME). Tællerne lever kun i
        # denne proces; FILEN er den durable sandhed på tværs af genstarter.
        self._dead_letter_lock = threading.Lock()
        self._spilled_total = 0
        self._drained_total = 0
        self._last_drain_attempt = 0.0

        self._writer_shutdown = threading.Event()
        self._writer_thread = threading.Thread(
            target=self._writer_loop,
            daemon=True,
            name="eventbus-writer",
        )
        self._writer_thread.start()

    # ---- Public API ---------------------------------------------------

    def publish(
        self,
        kind: str,
        payload: dict[str, Any] | None = None,
        *,
        caused_by: int | list[int] | None = None,
        edge_kind: str = "triggered",
    ) -> int | None:
        """Publish an event.  Returns immediately — the actual write is async.

        Returnerer eventets `seq` når det blev ACCEPTERET i writer-køen, og `None`
        når køen var fuld og eventet blev droppet. Før returnerede den altid
        `None`, så en kaldende part ikke kunne vide om netop dens event overlevede
        — og en måling af køens størrelse før/efter kan ikke afgøre det, fordi
        writer-tråden dræner køen samtidig (Bjørn, 12/11-2026).

        Niveauet er ACSEPTERET, ikke PERSISTERET: writer-tråden committer senere
        til SQLite, og fejler den, går batchen til dead-letter. En kaldende part
        der har brug for persistens-garanti må læse dead-letter eller `flush()`,
        ikke denne returværdi. Returværdien er bagudkompatibel: ingen af de
        eksisterende kaldere læser den.
        """
        # Resolve parent (EventContext if caller didn't provide explicit).
        if caused_by is None:
            try:
                from core.eventbus.context import get_current_event

                caused_by = get_current_event()
            except Exception:
                # Kausalkæden brydes her — det må ikke ske tavst.
                with self._seq_lock:
                    self._causal_context_errors += 1
                logger.warning(
                    "eventbus: get_current_event fejlede — caused_by=None, "
                    "kausalkæden brydes for kind=%s",
                    kind,
                    exc_info=True,
                )
                caused_by = None

        event = Event.create(kind=kind, payload=payload)
        payload_json = json.dumps(event.payload, ensure_ascii=False)
        created_at = event.ts.isoformat()

        # AKTØR (A3, 2/12-2026): læses fra ContextVar, som KUN den verificerede
        # transport-grænse (`CapabilityGate`) fylder. Er den ikke sat — fx for
        # et heartbeat-event — er den None, og rækken bærer ingen aktør. Det er
        # med vilje: en tom værdi betyder «ikke registreret», ikke «anonym».
        try:
            from core.eventbus.context import get_actor

            _aktor = get_actor()
        except Exception:
            _aktor = None
        actor_json = json.dumps(_aktor, ensure_ascii=False) if _aktor else None

        # Serialise all data the writer needs so we don't hold references.
        item: dict[str, Any] = {
            "kind": event.kind,
            "payload": event.payload,
            "payload_json": payload_json,
            "created_at": created_at,
            "caused_by": caused_by,
            "edge_kind": edge_kind,
            "actor_json": actor_json,
        }

        with self._seq_lock:
            seq = self._publish_seq
            self._publish_seq += 1
        # seq tracks "the Nth event published" (1-based), not the 0-based index.
        # This way flush() can compare write_seq >= publish_seq directly.
        seq = seq + 1
        item["seq"] = seq

        # RÆKKEFØLGEN ER BETYDNINGSBÆRENDE (12/11-2026, Bjørns anden indvending):
        # `_pending` skal være øget FØR eventet bliver synligt i køen. Før blev
        # den øget bagefter, og writer-tråden kunne nå at hente, skrive og
        # decrementere (clampet til nul) i vinduet imellem — så stod tælleren
        # permanent på 1 og flush() ventede til timeout på et event der for
        # længst var committet. `max(0, ...)` i nedtællingen skjulte netop den
        # fejl, fordi den gjorde et brud i invarianten tavst.
        with self._seq_lock:
            self._pending += 1
        try:
            self._writer_queue.put_nowait(item)
        except queue.Full:
            # Eventet blev ALDRIG synligt for writer-tråden, så tælleren skal
            # tilbage — ellers venter flush() på noget der ikke findes.
            with self._seq_lock:
                self._pending -= 1
                self._dropped_total += 1
                dropped_total = self._dropped_total
            logger.error(
                "eventbus-writer queue FULL (limit=%d) — dropping event kind=%s "
                "seq=%d (dropped_total=%d)",
                _WRITER_QUEUE_MAXSIZE,
                kind,
                seq,
                dropped_total,
            )
            # Drop-tælleren i `_write_seq` er FJERNET (12/11-2026). Den sprang
            # flush() frem til et seq hvis forgængere stadig lå i køen: 10.000
            # accepterede + 1 droppet satte `_write_seq` til 10.001, så flush()
            # returnerede straks selvom ingen af de 10.000 var skrevet (Bjørn).
            return None
        return seq

    def pending_count(self) -> int:
        """Antal events der er accepteret, men endnu ikke afgjort af writer-tråden.

        ⚠️ LOKAL for denne proces. jarvis-api og jarvis-runtime har hver sin
        EventBus med hver sin writer-kø (se `core/eventbus/krydsproces.py`), så
        tallet siger INTET om events en anden proces har i flugt. En flade der
        læser det som en global sandhed kan erklære et regnskab præcist mens den
        anden proces stadig behandler events (målt 12/11-2026, Bjørns indvending:
        udfaldene registreres i runtime, men `/mc/gut` svarer fra API).

        Bruges derfor kun som en KONKRET observation af egen kø — aldrig som bevis
        for at «alt er afgjort». Kaster aldrig.
        """
        with self._seq_lock:
            return max(0, int(self._pending))

    def flush(self, timeout: float = 10.0) -> None:
        """Block until the writer has RESOLVED every event accepted so far.

        «Afgjort» betyder at writer-tråden har behandlet eventet færdigt: enten
        committet det til SQLite ELLER spillet batchen til dead-letter. Det er
        ikke det samme som «persisteret i databasen» — vil man vide om noget blev
        spillet, skal man læse `dead_letter_path()`.

        Før ventede denne på `_write_seq >= _publish_seq`, men det tal kunne
        springe over køen (se `_pending`). Intended for tests. Production code
        should not need this.

        Dette er en IDLE-BARRIER, ikke en snapshot-barrier: den venter til hele
        den globale kø er inaktiv, ikke kun på de events der eksisterede da den
        blev kaldt. Under kontinuerlig produktion kan den derfor time out selvom
        alle de oprindelige events er afgjort. Det er et bevidst valg — en
        snapshot-barrier ville kræve at man ventede på et bestemt seq, og det er
        netop den sammenblanding der gjorde den gamle `_write_seq`-måling forkert.
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.pending_count() == 0:
                return
            time.sleep(_FLUSH_POLL_SECS)
        logger.warning(
            "eventbus.flush() timed out after %.1fs — "
            "pending=%d publish_seq=%d write_seq=%d queue_size=%d",
            timeout,
            self.pending_count(),
            self._publish_seq,
            self._write_seq,
            self._writer_queue.qsize(),
        )

    def stop(self) -> None:
        """Graceful shutdown: drain the writer thread."""
        self._writer_shutdown.set()
        self._writer_queue.put(None)  # poison pill wakes writer
        self._writer_thread.join(timeout=_WRITER_SHUTDOWN_TIMEOUT)
        if self._writer_thread.is_alive():
            logger.warning("eventbus-writer did not exit within timeout")

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        with connect() as conn:
            rows = conn.execute(
                """
                SELECT id, kind, payload_json, created_at
                FROM events
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            self._deserialize_row(
                event_id=int(row["id"]),
                kind=row["kind"],
                payload_json=row["payload_json"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def recent_by_kind(self, kind: str, *, limit: int = 50) -> list[dict[str, Any]]:
        """Seneste events af PRÆCIS én kind.

        ``recent()`` giver de seneste N events uanset kind, så et loft på N
        dækker et ukendt tidsrum: målt 13/12-2026 var 200 events = 6,7 min
        under drift-load, hvoraf kun 17 var ``tool.completed``. En læser der
        filtrerer på kind bagefter (som ``verification_gate._scan``) fik
        derfor et vindue der var kortere end det den bad om — uden at det var
        synligt i svaret. Filtrér i SQL, så loftet tæller de rækker læseren
        faktisk bruger.
        """
        kind_clean = str(kind or "").strip()
        if not kind_clean:
            return []
        with connect() as conn:
            rows = conn.execute(
                """
                SELECT id, kind, payload_json, created_at
                FROM events
                WHERE kind = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (kind_clean, max(int(limit), 1)),
            ).fetchall()
        return [
            self._deserialize_row(
                event_id=int(row["id"]),
                kind=row["kind"],
                payload_json=row["payload_json"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def by_kind_since(self, kind: str, *, since: str) -> list[dict[str, Any]]:
        """Alle events af én kind fra en tidsgrænse, uden et skjult antalsloft."""
        kind_clean = str(kind or "").strip()
        if not kind_clean:
            return []
        with connect() as conn:
            rows = conn.execute(
                "SELECT id, kind, payload_json, created_at FROM events "
                "WHERE kind = ? AND created_at >= ? ORDER BY created_at DESC, id DESC",
                (kind_clean, since),
            ).fetchall()
        return [self._deserialize_row(event_id=int(r["id"]), kind=r["kind"],
                                      payload_json=r["payload_json"], created_at=r["created_at"])
                for r in rows]

    def recent_by_family(self, family: str, *, limit: int = 50) -> list[dict[str, Any]]:
        family_clean = str(family or "").strip()
        if not family_clean:
            return []
        with connect() as conn:
            rows = conn.execute(
                """
                SELECT id, kind, payload_json, created_at
                FROM events
                WHERE kind LIKE ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (f"{family_clean}.%", max(int(limit), 1)),
            ).fetchall()
        return [
            self._deserialize_row(
                event_id=int(row["id"]),
                kind=row["kind"],
                payload_json=row["payload_json"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def recent_since_id(self, after_id: int, *, limit: int = 100) -> list[dict[str, Any]]:
        with connect() as conn:
            rows = conn.execute(
                """
                SELECT id, kind, payload_json, created_at
                FROM events
                WHERE id > ?
                ORDER BY id ASC
                LIMIT ?
                """,
                (max(int(after_id), 0), max(int(limit), 1)),
            ).fetchall()
        return [
            self._deserialize_row(
                event_id=int(row["id"]),
                kind=row["kind"],
                payload_json=row["payload_json"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def subscribe(self) -> queue.Queue[dict[str, Any] | None]:
        subscriber: queue.Queue[dict[str, Any] | None] = queue.Queue(
            maxsize=_SUBSCRIBER_QUEUE_MAXSIZE
        )
        with self._lock:
            self._subscribers.append(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: queue.Queue[dict[str, Any] | None]) -> None:
        with self._lock:
            if subscriber in self._subscribers:
                self._subscribers.remove(subscriber)
        # Sentinellen skal ind selv hvis køen er fuld (ellers kaster put_nowait
        # queue.Full og forbrugerens loop får aldrig stop-signalet).
        try:
            subscriber.put_nowait(None)
        except queue.Full:
            try:
                subscriber.get_nowait()
            except queue.Empty:
                # Køen blev tømt af en anden forbruger mellem Full og get_nowait —
                # intet at fjerne; sentinellen prøves sat igen lige nedenfor.
                pass
            try:
                subscriber.put_nowait(None)
            except queue.Full:
                logger.warning("eventbus: kunne ikke levere stop-sentinel til fuld abonnent-kø")

    # ---- Writer thread -------------------------------------------------

    def _writer_loop(self) -> None:
        """Dedicated thread: pull items from queue, write to SQLite, notify."""
        while not self._writer_shutdown.is_set():
            try:
                item = self._writer_queue.get(timeout=0.5)
            except queue.Empty:
                self._maaske_drain()
                continue

            if item is None:  # poison pill
                break

            # Drain any co-queued events into ONE batch/transaction. FIFO preserved.
            batch: list[dict[str, Any]] = [item]
            poison = False
            while len(batch) < _WRITER_BATCH_MAX:
                try:
                    nxt = self._writer_queue.get_nowait()
                except queue.Empty:
                    break
                if nxt is None:
                    poison = True
                    break
                batch.append(nxt)

            try:
                self._write_events_batch(batch)
            except sqlite3.OperationalError:
                # Rygraden: DB-lås trods busy_timeout (fx lang checkpoint) → ét retry efter
                # kort pause. Går det også galt, SPILLES batchen til disk — den kastes
                # aldrig (se _spill_batch). Før 6/10-2026 blev den kastet her.
                time.sleep(0.2)
                try:
                    self._write_events_batch(batch)
                except Exception as retry_exc:
                    self._spill_batch(batch, retry_exc)
            except Exception as exc:
                self._spill_batch(batch, exc)
            finally:
                # Batchen er AFGJORT — committet eller spillet til dead-letter.
                # `_pending` falder derfor uanset udfald; ellers ville flush()
                # hænge på et event der aldrig bliver committet.
                max_seq = max((it.get("seq", -1) for it in batch), default=-1)
                with self._seq_lock:
                    if max_seq >= self._write_seq:
                        self._write_seq = max_seq
                    # Ingen `max(0, ...)` her (12/11-2026): klampen gjorde et brud
                    # i invarianten `pending = accepterede - afgjorte` tavst. Kan
                    # tælleren ikke trækkes ned, er det en fejl der skal ses i
                    # loggen — ikke skjules. Writer-tråden må ikke dø af det, så
                    # tælleren nulstilles og afvigelsen rapporteres.
                    if self._pending < len(batch):
                        logger.error(
                            "eventbus pending-invariant brudt: pending=%d < batch=%d "
                            "(seq %s..%s) — tælleren nulstilles",
                            self._pending,
                            len(batch),
                            min((it.get("seq", -1) for it in batch), default=-1),
                            max_seq,
                        )
                        self._pending = 0
                    else:
                        self._pending -= len(batch)

            if poison:
                break

    # ---- Dead-letter: tab bliver forsinkelse, ikke hul -----------------

    def _dead_letter_path(self) -> Path:
        """Stien til spill-filen. Læses lazy, så DB_PATH kan omdirigeres i tests."""
        from core.runtime.db_core import DB_PATH

        return Path(DB_PATH).parent / _DEAD_LETTER_FILENAME

    def dead_letter_path(self) -> Path:
        """Offentlig sti til dead-letter-filen.

        Findes fordi en observatør skal kunne afgøre om et ACSEPTERET event
        faktisk blev persisteret: `publish` kvitterer kun for køen, mens
        writer-tråden committer senere og spiller fejlede batches hertil.
        Uden denne vej ville en skrive-fejl se ud som om rækken var ryddet.
        """
        return self._dead_letter_path()

    def _spill_batch(
        self, batch: list[dict[str, Any]], exc: BaseException | None
    ) -> None:
        """Skriv en batch der ikke kunne committes til dead-letter-filen.

        Filen er append-only og rører ikke DB'en — derfor kan den skrives netop
        når DB'en er låst, hvilket er den eneste situation hvor vi er her.
        Fejler spillet selv, falder vi tilbage til det gamle tab (logget).
        """
        linjer: list[str] = []
        for item in batch:
            post = dict(item)
            if str(item.get("kind") or "") in _MINIMIZED_KINDS:
                # Beslutning 3: spildfilen er persistens — ingen beskedtekst.
                minim = minimize_event_payload(item["kind"], item.get("payload"))
                post["payload"] = minim
                post["payload_json"] = json.dumps(minim, ensure_ascii=False)
            post["spilled_at"] = datetime.now(UTC).isoformat()
            try:
                linjer.append(json.dumps(post, ensure_ascii=False))
            except (TypeError, ValueError):
                # En payload der ikke kan serialiseres kan ikke genindlæses —
                # den ene linje tabes, resten af batchen reddes.
                logger.warning(
                    "eventbus-writer: kunne ikke serialisere %r til dead-letter",
                    post.get("kind"),
                )
        if not linjer:
            return
        try:
            path = self._dead_letter_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            with self._dead_letter_lock:
                with path.open("a", encoding="utf-8") as fh:
                    fh.write("\n".join(linjer) + "\n")
            self._spilled_total += len(linjer)
            logger.warning(
                "eventbus-writer: %d events spillet til disk efter fejlet skrivning (%s)",
                len(linjer),
                exc,
            )
        except Exception:
            logger.exception(
                "eventbus-writer: dropped %d events — spill til disk fejlede", len(batch)
            )

    def _drain_dead_letter(self) -> int:
        """Genindlæs spillede events. Returnerer antal skrevet tilbage til DB'en.

        Rækkerne får NYE id'er, så krydsproces-relæet og poll-vejene ser dem (de
        læser recent_since_id), og lokale abonnenter får notifikationen gennem
        den normale commit-vej. `created_at` bevares, så eventet beholder sin
        ægte tid. Kun linjer der faktisk blev skrevet fjernes fra filen.
        """
        path = self._dead_letter_path()
        with self._dead_letter_lock:
            if not path.exists():
                return 0
            try:
                raa = path.read_text(encoding="utf-8")
            except OSError:  # filen kan ikke læses — næste drain forsøger igen
                logger.warning(
                    "eventbus-writer: kunne ikke læse dead-letter-filen %s", path, exc_info=True
                )
                return 0
            poster: list[dict[str, Any]] = []
            korrupte: list[str] = []
            for linje in raa.splitlines():
                if not linje.strip():
                    continue
                try:
                    post = json.loads(linje)
                except (TypeError, ValueError):
                    korrupte.append(linje)
                    continue
                if isinstance(post, dict) and str(post.get("kind") or "") in _MINIMIZED_KINDS:
                    # Gamle spildlinjer kan bære beskedtekst fra før beslutning 3 —
                    # minimér også her, så drain og rest-filen aldrig skriver eller
                    # beholder indholdet.
                    minim = minimize_event_payload(post["kind"], post.get("payload"))
                    post["payload"] = minim
                    post["payload_json"] = json.dumps(minim, ensure_ascii=False)
                poster.append(post)
            if korrupte:
                # Linjerne kan ikke genindlæses, men omskrivningen nedenfor ville
                # slette dem for altid. Karantænér dem FØR filen røres; fejler
                # det, røres dead-letter-filen slet ikke.
                try:
                    with path.with_name(_DEAD_LETTER_CORRUPT_FILENAME).open(
                        "a", encoding="utf-8"
                    ) as fh:
                        fh.write("\n".join(korrupte) + "\n")
                except OSError:
                    logger.warning(
                        "eventbus-writer: %d korrupte dead-letter-linjer kunne ikke "
                        "karantæneres — filen er urørt",
                        len(korrupte),
                        exc_info=True,
                    )
                    return 0
                self._corrupt_total += len(korrupte)
                logger.warning(
                    "eventbus-writer: %d korrupte dead-letter-linjer flyttet til %s",
                    len(korrupte),
                    _DEAD_LETTER_CORRUPT_FILENAME,
                )
            if not poster:
                try:
                    path.write_text("", encoding="utf-8")
                except OSError:  # kan ikke tømme filen nu — næste drain forsøger igen
                    logger.warning(
                        "eventbus-writer: kunne ikke tømme dead-letter-filen", exc_info=True
                    )
                return 0

            skrevet = 0
            rest: list[dict[str, Any]] = []
            for i in range(0, len(poster), _WRITER_BATCH_MAX):
                chunk = poster[i : i + _WRITER_BATCH_MAX]
                try:
                    self._write_events_batch(chunk)
                    skrevet += len(chunk)
                except Exception:
                    # Stadig låst — behold alt fra og med denne chunk til næste
                    # rolige vindue. Intet kastes.
                    rest = poster[i:]
                    break

            try:
                tmp = path.with_name(path.name + ".tmp")
                tmp.write_text(
                    "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in rest),
                    encoding="utf-8",
                )
                tmp.replace(path)
            except OSError:
                logger.exception(
                    "eventbus-writer: kunne ikke skrive dead-letter-resten tilbage"
                )

            self._drained_total += skrevet
            return skrevet

    def _maaske_drain(self) -> None:
        """Forsøg genindlæsning — kun når køen er tom, og højst hvert minut."""
        nu = time.monotonic()
        if nu - self._last_drain_attempt < _DRAIN_INTERVAL_SECS:
            return
        self._last_drain_attempt = nu
        try:
            path = self._dead_letter_path()
            if not path.exists() or path.stat().st_size == 0:
                return
        except OSError:  # stat fejlede — kan skjule en fil med spillede events
            logger.warning("eventbus-writer: stat af dead-letter-filen fejlede", exc_info=True)
            return
        try:
            antal = self._drain_dead_letter()
        except Exception:
            logger.exception("eventbus-writer: drain af dead-letter fejlede")
            return
        if antal:
            logger.info("eventbus-writer: genindlæste %d spillede events fra disk", antal)

    def dead_letter_stats(self) -> dict[str, Any]:
        """Tællere + filstørrelse — så «taber vi events?» er et tal, ikke en eftersøgning."""
        path = self._dead_letter_path()
        stat_error = False
        try:
            pending = path.stat().st_size if path.exists() else 0
        except OSError:
            pending = 0
            stat_error = True
        with self._lock:
            subscribers = list(self._subscribers)
            subscriber_overflow = self._subscriber_overflow_total
        with self._seq_lock:
            dropped = self._dropped_total
            causal_errors = self._causal_context_errors
        return {
            "dropped_total": dropped,
            "subscriber_overflow_total": subscriber_overflow,
            "max_subscriber_queue_depth": max((s.qsize() for s in subscribers), default=0),
            "subscriber_queue_maxsize": _SUBSCRIBER_QUEUE_MAXSIZE,
            "causal_context_errors_total": causal_errors,
            "corrupt_total": self._corrupt_total,
            "stat_error": stat_error,
            "spilled_total": self._spilled_total,
            "drained_total": self._drained_total,
            "pending_bytes": pending,
            "file": str(path),
        }

    def _write_event(self, item: dict[str, Any]) -> None:
        """Backward-compat single-event wrapper (tests/callers)."""
        self._write_events_batch([item])

    def _write_events_batch(self, batch: list[dict[str, Any]]) -> None:
        """Write a FIFO batch of events in ONE transaction (single commit), then
        notify subscribers per-event after commit. Collapses N commits into 1 →
        fewer WAL write-lock acquisitions under bursts."""
        if not batch:
            return
        written: list[tuple[dict[str, Any], int]] = []
        with connect() as conn:
            for item in batch:
                cursor = conn.execute(
                    """
                    INSERT INTO events (kind, payload_json, created_at, actor_json)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        item["kind"],
                        _persisted_payload_json(item),
                        item["created_at"],
                        item.get("actor_json"),
                    ),
                )
                event_id = int(cursor.lastrowid)
                self._noter_egen(event_id)

                # Write causal edges. Best-effort — never let edge-write
                # break event publication.
                caused_by = item.get("caused_by")
                if caused_by is not None:
                    edge_kind = item.get("edge_kind", "triggered")
                    parents = caused_by if isinstance(caused_by, list) else [caused_by]
                    for pid in parents:
                        try:
                            conn.execute(
                                """
                                INSERT OR IGNORE INTO causal_edges
                                (child_event_id, parent_event_id, edge_kind,
                                 confidence, source, created_at, reasoning)
                                VALUES (?, ?, ?, 1.0, 'explicit', ?, '')
                                """,
                                (event_id, int(pid), edge_kind, item["created_at"]),
                            )
                        except Exception:
                            pass
                written.append((item, event_id))
            conn.commit()  # ONE commit for the whole batch

        # Notify subscribers *after* the write is committed so their
        # on-read queries see the event.  put_nowait is non-blocking.
        for item, event_id in written:
            serialized = self._serialize_event(
                event_id=event_id,
                event_kind=item["kind"],
                event_payload=item["payload"],
                created_at=item["created_at"],
            )
            self._notify_subscribers(serialized)

    # ---- Krydsproces --------------------------------------------------

    def _noter_egen(self, event_id: int) -> None:
        with self._egne_lock:
            if len(self._egne_ids) == self._egne_ids.maxlen:
                self._egne_set.discard(self._egne_ids[0])
            self._egne_ids.append(event_id)
            self._egne_set.add(event_id)

    def er_egen(self, event_id: int) -> bool:
        """Skrev denne proces eventet? (Så har lokale abonnenter allerede fået det.)"""
        with self._egne_lock:
            return event_id in self._egne_set

    # ---- Internal helpers ---------------------------------------------

    def _notify_subscribers(self, item: dict[str, Any]) -> None:
        with self._lock:
            subscribers = list(self._subscribers)
        for subscriber in subscribers:
            try:
                subscriber.put_nowait(item)
            except queue.Full:
                # En slow/død abonnent må ikke stalle bussen — men tabet skal ses.
                self._note_subscriber_overflow(subscriber, item)
            except Exception:
                logger.warning("eventbus: notifikation af abonnent fejlede", exc_info=True)

    def _note_subscriber_overflow(
        self, subscriber: queue.Queue[dict[str, Any] | None], item: dict[str, Any]
    ) -> None:
        with self._lock:
            self._subscriber_overflow_total += 1
            total = self._subscriber_overflow_total
            nu = time.monotonic()
            if self._last_overflow_log and nu - self._last_overflow_log < _OVERFLOW_LOG_INTERVAL_SECS:
                return
            self._last_overflow_log = nu
        logger.warning(
            "eventbus: abonnent-kø FULD (limit=%d) — dropper event kind=%s for én "
            "abonnent (overflow_total=%d); forbrugeren er død eller for langsom",
            _SUBSCRIBER_QUEUE_MAXSIZE,
            item.get("kind"),
            total,
        )

    def _serialize_event(
        self,
        *,
        event_id: int,
        event_kind: str,
        event_payload: dict[str, Any],
        created_at: str,
    ) -> dict[str, Any]:
        payload_json = json.dumps(event_payload, ensure_ascii=False)
        family = event_kind.split(".", 1)[0]
        return {
            "id": event_id,
            "kind": event_kind,
            "family": family,
            "payload": event_payload,
            "payload_json": payload_json,
            "created_at": created_at,
        }

    def _deserialize_row(
        self,
        *,
        event_id: int,
        kind: str,
        payload_json: str,
        created_at: str,
    ) -> dict[str, Any]:
        payload = json.loads(payload_json)
        try:
            event = Event.from_record(
                kind=kind,
                payload=payload,
                created_at=created_at,
            )
        except ValueError:
            return {
                "id": event_id,
                "kind": kind,
                "family": "unknown",
                "payload": payload,
                "payload_json": payload_json,
                "created_at": created_at,
            }
        return self._serialize_event(
            event_id=event_id,
            event_kind=event.kind,
            event_payload=event.payload,
            created_at=created_at,
        )


event_bus = EventBus()
