"""Continuity-v1 inkrement 2: indtagelse, kilde-register og degraderet tilstand.

En observation tages kun ind fra en TILMELDT kilde (spec §3.2: «Before enrollment, record each
source's owner, allowed audiences…»), og dens scope udledes af registret — aldrig af hvad kilden
selv hævder (spec §7: «Derive scope from the authenticated runtime»). Tekst fra en kilde er
data, aldrig en instruktion: indtagelsen kalder hverken model, netværk eller nogen handling.

Kan lageret ikke commit'e (disk fuld), går indtagelsen i degraderet tilstand (spec §3.1):
observationen er ``unconfirmed`` og ligger i en AFGRÆNSET retry-kø. Løber køen over, tabes den
ældste, og tabet registreres som et eksplicit tabt-dækning-interval frem for at forsvinde.
Køen er kun i hukommelsen: eventbussen er den holdbare kilde, og ``catch_up`` genlæser derfra
efter en genstart (idempotent via dedupe-nøglen).
"""
from __future__ import annotations

import logging
import sqlite3
import uuid
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from core.services.continuity_projector import MAX_FUTURE_SKEW_S
from core.services.continuity_records import (
    MAX_FIELDS,
    MAX_VALUE_CHARS,
    SHARED,
    SHARED_PROVIDER,
    Observation,
    parse_scope,
    parse_utc,
    utc_iso,
)
from core.services.continuity_store import ContinuityStore
from core.services.continuity_switches import SetResult, Switches

logger = logging.getLogger(__name__)

DEFAULT_QUEUE_LIMIT = 500


@dataclass(frozen=True, slots=True)
class SourceSpec:
    """En tilmeldt kilde. Scope og TILLADELSE er tildelt her, aldrig af kilden selv.

    ``provider_ok`` er en SÆRSKILT, udtrykkelig tilladelse til at kilden må indgå i det der sendes til
    en ekstern udbyder (spec §7: udgående data vurderes for sig). Standard er FRA: at et faktum er delt
    internt er ikke en tilladelse til at sende det ud. Kun en delt kilde kan få den; privat aldrig."""

    name: str
    scope: str  # "shared" eller "owner:<id>@<workspace>:<mode>"
    expected_interval_s: int | None = None
    provider_ok: bool = False

    def __post_init__(self) -> None:
        if parse_scope(self.scope) is None or self.scope == SHARED_PROVIDER:
            raise ValueError(f"ugyldigt scope for en kilde: {self.scope!r}")
        if self.provider_ok and self.scope != SHARED:
            raise ValueError("provider_ok kan kun gives til en delt kilde, aldrig en privat")

    @property
    def effective_scope(self) -> str:
        """Scope'et observationerne får: ``shared:provider`` kun med en udtrykkelig tilladelse."""
        return SHARED_PROVIDER if self.provider_ok else self.scope


class SourceRegistry:
    def __init__(self) -> None:
        self._sources: dict[str, SourceSpec] = {}

    def register(self, spec: SourceSpec) -> None:
        self._sources[spec.name] = spec

    def get(self, name: Any) -> SourceSpec | None:
        return self._sources.get(str(name or ""))

    def expected_intervals(self) -> dict[str, int]:
        """Forventet tid mellem målinger pr. kilde (kun de kilder der har et interval); bruges til at opdage huller."""
        return {s.name: s.expected_interval_s for s in self._sources.values() if s.expected_interval_s}


# Eventbussens hændelser → (kilde, normaliseret kind). Kun servicehelbred og opgave-livscyklus:
# sensorer tilmeldes først når de har bestået de offline- og privatlivstests (spec §3.2).
_BUS_KINDS = {
    "heartbeat.degraded": ("heartbeat", "heartbeat.degraded"),
    "heartbeat.recovered": ("heartbeat", "heartbeat.recovered"),
    "channel.bridge_offline": ("bridge", "bridge.offline"),
    "channel.bridge_recovered": ("bridge", "bridge.recovered"),
    "channel.bridge_online": ("bridge", "bridge.online"),
}


#: Forventet tid mellem målinger. Et hul opstår først efter dobbelt så lang stilhed (STALE_FACTOR). Heartbeat er ikke her:
#: dens frist udledes hvert tick af schedulerens egen plan (continuity_probes.heartbeat_expected_interval_s).
DEFAULT_INTERVALS = {"bridge": 300}

# Rigtige events der tæller som en MÅLING af kilden (positiv evidens for at den lever), ikke som et skift. Kun et
# AFSLUTTET heartbeat-tick: et startet tick er ikke et afsluttet, og cadence_tick er en anden løkke (60 s).
_SAMPLE_KINDS = {"heartbeat.tick_completed": "heartbeat"}


def bus_sources() -> list[str]:
    """Kilder hvis observationer kommer fra eventbussen (skift og målinger), sorteret. Et sprunget bus-bagkatalog rammer præcis dem."""
    return sorted({source for source, _ in _BUS_KINDS.values()} | set(_SAMPLE_KINDS.values()))


def default_registry(*, provider_ok: frozenset[str] = frozenset()) -> SourceRegistry:
    """Standardkilderne er delt LOKALT men IKKE tilladt til en ekstern udbyder. Ejeren tilmelder en kilde
    til udbyder-udlevering ved navn (``provider_ok={"heartbeat"}``); en fri ``payload.subject`` fra en
    helbredskilde er aldrig i sig selv en tilladelse (ChatGPTs fund B)."""
    registry = SourceRegistry()
    for source in sorted({source for source, _ in _BUS_KINDS.values()}):
        registry.register(SourceSpec(name=source, scope=SHARED, provider_ok=source in provider_ok,
                                     expected_interval_s=DEFAULT_INTERVALS.get(source)))
    return registry


def bus_event_to_raw(event: dict[str, Any]) -> dict[str, Any] | None:
    """Map en eventbus-hændelse til en rå observation, eller None for det vi ikke kender."""
    event_kind = str(event.get("kind") or "")
    sample_source = _SAMPLE_KINDS.get(event_kind)
    mapped = _BUS_KINDS.get(event_kind)
    if (mapped is None and sample_source is None) or "id" not in event or not event.get("created_at"):
        return None
    if sample_source is not None:
        try:
            occurred_at = utc_iso(parse_utc(str(event["created_at"])))
        except ValueError:  # ulæselig tid: ingen måling uden en troværdig tid
            return None
        # Nøglen er minuttet, ikke eventet: en travl bus bliver til højst én måling pr. minut (resten er duplikater).
        return {
            "source": sample_source, "source_generation": 1, "seq": int(event["id"]),
            "dedupe_key": f"sample:{sample_source}:{occurred_at[:16]}", "subject": sample_source,
            "kind": f"{sample_source}.sample", "occurred_at": occurred_at, "fields": {},
        }
    source, kind = mapped
    payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
    subject = str(payload.get("subject") or payload.get("channel") or source)
    try:
        occurred_at = utc_iso(parse_utc(str(event["created_at"])))
    except ValueError:  # ulæselig tidsstempel: en hændelse uden troværdig tid tages ikke ind
        return None
    return {
        "source": source, "source_generation": 1, "seq": int(event["id"]),
        "dedupe_key": f"bus:{int(event['id'])}", "subject": subject, "kind": kind,
        "occurred_at": occurred_at,
        "fields": {k: v for k, v in payload.items()
                   if k in ("channel", "reason", "error", "generation", "previous_generation")},
    }


class Ingestor:
    def __init__(
        self,
        store: ContinuityStore,
        registry: SourceRegistry,
        *,
        clock: Callable[[], datetime],
        queue_limit: int = DEFAULT_QUEUE_LIMIT,
        switches: Switches | None = None,
    ) -> None:
        self.store = store
        self.registry = registry
        self.switches = switches
        self._clock = clock
        self.queue_limit = queue_limit
        self._pending: deque[Observation] = deque()
        self._lost: dict[str, dict[str, Any]] = {}
        self.degraded = False
        self.last_bus_id = 0
        self.last_batch = 0

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    @property
    def lost_count(self) -> int:
        return sum(item["count"] for item in self._lost.values())

    # ── bygning ──────────────────────────────────────────────────────────────
    def _build(self, raw: dict[str, Any], spec: SourceSpec) -> Observation:
        now = self._clock()
        fields = {
            str(k): str(v)[:MAX_VALUE_CHARS]
            for k, v in list((raw.get("fields") or {}).items())[:MAX_FIELDS]
        }
        occurred_at = str(raw["occurred_at"])
        uncertain = parse_utc(occurred_at) > now + timedelta(seconds=MAX_FUTURE_SKEW_S)
        return Observation(
            source=spec.name, source_generation=int(raw.get("source_generation") or 1),
            seq=raw.get("seq"), dedupe_key=str(raw["dedupe_key"]), subject=str(raw["subject"]),
            scope=spec.effective_scope,  # fra registret, aldrig fra råt input
            kind=str(raw["kind"]), occurred_at=occurred_at, ingested_at=utc_iso(now),
            fields=fields, evidence_ref=str(raw.get("evidence_ref") or ""),
            retention_class=str(raw.get("retention_class") or "normal"), time_uncertain=uncertain,
        )

    # ── indtagelse ───────────────────────────────────────────────────────────
    def ingest(self, raw: dict[str, Any]) -> str:
        spec = self.registry.get(raw.get("source"))
        if spec is None:
            return "rejected:unregistered_source"
        if self.switches is not None and not self.switches.source_enabled(spec.name):
            # Et brugervalg: afvist med en grund, og hullet står som «disabled» i dækningen. Kilden
            # tændes ALDRIG igen af at der kommer data (spec §3.1).
            return "rejected:source_disabled"
        try:
            obs = self._build(raw, spec)
        except (ValueError, KeyError, TypeError):  # afvist med en returneret grund, ikke tiet: kalderen ser den
            return "rejected:invalid_observation"
        return self._commit(obs)

    def _commit(self, obs: Observation) -> str:
        if self._pending:
            self.drain()
        if self._pending:  # lageret er stadig nede: bevar rækkefølgen
            self._enqueue(obs)
            return "unconfirmed"
        try:
            result = self.store.add_observation(obs)
        except (sqlite3.Error, OSError) as exc:
            logger.warning("continuity: lageret kunne ikke commit'e (%s); degraderet tilstand", exc)
            self.degraded = True
            self._enqueue(obs)
            return "unconfirmed"
        self.degraded = False
        return result

    # ── kontakt pr. kilde ────────────────────────────────────────────────────
    def _switch_source(self, name: str, on: bool, by: Any) -> SetResult:
        spec = self.registry.get(name)
        if spec is None:
            return SetResult("refused", "unknown_source")
        if self.switches is None:
            return SetResult("refused", "no_switches")
        result = self.switches.set_source(name, on, by=by)
        if result.status != "set":
            return result
        now = self._clock()
        self._commit(Observation(
            source=name, source_generation=1, seq=None,
            dedupe_key=f"{'enabled' if on else 'disabled'}:{name}:{utc_iso(now)}:{uuid.uuid4().hex[:8]}",
            subject=name, scope=spec.effective_scope, kind="source.enabled" if on else "source.disabled",
            occurred_at=utc_iso(now), ingested_at=utc_iso(now),
            fields={} if on else {"reason": "disabled_by_owner"},
        ))
        return result

    def disable_source(self, name: str, *, by: Any) -> SetResult:
        """Sluk én kilde. Ejeren eller en vagt må; hullet bliver eksplicit i dækningen."""
        return self._switch_source(name, False, by)

    def enable_source(self, name: str, *, by: Any) -> SetResult:
        """Tænd én kilde igen. KUN ejeren selv; hullet lukkes af genaktiveringen."""
        return self._switch_source(name, True, by)

    def _enqueue(self, obs: Observation) -> None:
        self._pending.append(obs)
        while len(self._pending) > self.queue_limit:
            dropped = self._pending.popleft()
            lost = self._lost.setdefault(
                dropped.source, {"start": dropped.occurred_at, "end": dropped.occurred_at, "count": 0},
            )
            lost["start"] = min(lost["start"], dropped.occurred_at, key=parse_utc)
            lost["end"] = max(lost["end"], dropped.occurred_at, key=parse_utc)
            lost["count"] += 1

    def drain(self) -> int:
        """Tøm køen i rækkefølge, og skriv derefter de tabte intervaller. Returnerer antal bekræftede."""
        confirmed = 0
        try:
            while self._pending:
                self.store.add_observation(self._pending[0])
                self._pending.popleft()
                confirmed += 1
            for source, lost in list(self._lost.items()):
                spec = self.registry.get(source)
                if spec is None:
                    del self._lost[source]
                    continue
                self.store.add_observation(Observation(
                    source=source, source_generation=1, seq=None,
                    dedupe_key=f"lost:{source}:{lost['start']}:{lost['end']}", subject=source,
                    scope=spec.effective_scope, kind="source.coverage_lost", occurred_at=lost["end"],
                    ingested_at=utc_iso(self._clock()),
                    fields={"start": lost["start"], "end": lost["end"], "count": str(lost["count"])},
                ))
                del self._lost[source]
        except (sqlite3.Error, OSError):
            self.degraded = True
            return confirmed
        self.degraded = False
        return confirmed

    def catch_up(self, bus: Any, *, limit: int = 200, since: int | None = None) -> int:
        """Genlæs eventbussen fra den sidst indtagne position. Idempotent via dedupe-nøglen.

        ``since`` er kaldens egen markør (et kørende job husker den); uden den genfindes positionen i lageret.
        ``last_bus_id`` og ``last_batch`` fortæller kalderen hvor langt bussen er læst."""
        cursor = since if since is not None else self.store.max_bus_seq()
        added = 0
        events = bus.recent_since_id(cursor, limit=limit)
        self.last_batch = len(events)
        self.last_bus_id = max([cursor] + [int(e["id"]) for e in events if "id" in e])
        for event in events:
            raw = bus_event_to_raw(event)
            if raw is not None and self.ingest(raw) == "added":
                added += 1
        return added
