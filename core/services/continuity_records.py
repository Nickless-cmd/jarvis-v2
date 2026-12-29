"""Continuity-v1 inkrement 2: rene datatyper for lokal kontinuitet.

Ingen I/O. En observations identitet er (kilde, kildens generation, dedupe-nøgle) og
IKKE hvornår vi tog den ind (spec §4: «One logical event per source identity»). Et privat
scope uden ejer kan ikke oprettes (spec §7: «A private entry with missing ownership is
ineligible»), så det aldrig kan ende i en visning.

Tid er altid UTC med eksplicit zone (spec §3.2). Visningstidszone er en præsentationssag.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

SHARED = "shared"
SHARED_PROVIDER = "shared:provider"
MODES = ("chat", "code")
DESTINATIONS = ("local", "provider")
COVERAGE_STATES = ("observed", "unknown", "disabled", "unavailable", "backfilled")

MAX_FIELDS = 20
MAX_VALUE_CHARS = 200

Scope = str  # "shared" | "shared:provider" | "owner:<user_id>@<workspace>:<mode>"


def parse_utc(value: str) -> datetime:
    """ISO-8601 med eksplicit zone → aware UTC. ValueError ellers."""
    if not isinstance(value, str) or not value:
        raise ValueError("UTC-tidsstempel mangler")
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"UTC-tidsstempel kan ikke læses: {value!r}") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"UTC-tidsstempel uden zone: {value!r}")
    return parsed.astimezone(UTC)


def utc_iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _clean_id(value: str) -> bool:
    text = str(value or "")
    return bool(text.strip()) and not any(c in text for c in ":@\n\x00")


def make_owner_scope(owner_id: str, workspace: str, mode: str) -> Scope:
    """Et privat scope binder til ejer, workspace OG mode (spec §7): samme ejer ser ikke privat
    Code-arbejde fra et andet workspace."""
    if not _clean_id(owner_id):
        raise ValueError("scope kræver en ejer uden ':' og '@'")
    if not _clean_id(workspace):
        raise ValueError("scope kræver et workspace uden ':' og '@'")
    if mode not in MODES:
        raise ValueError(f"scope kræver en kendt mode: {mode!r}")
    return f"owner:{owner_id}@{workspace}:{mode}"


def parse_scope(scope: str) -> tuple[str, str] | None:
    """('', 'shared') og ('', 'shared:provider') for fælles; ('<ejer>@<workspace>', mode) for privat;
    None for ugyldigt.

    ``shared`` er lokalt delt; ``shared:provider`` er desuden UDTRYKKELIGT tilladt til en ekstern udbyder.
    None er «ineligibelt», ikke en fejl: ældre eller ødelagte rækker — og det gamle private format uden
    workspace — må aldrig kunne vises, men skal heller ikke vælte en læsning."""
    if scope in (SHARED, SHARED_PROVIDER):
        return ("", scope)
    parts = str(scope or "").split(":")
    if len(parts) == 3 and parts[0] == "owner" and parts[2] in MODES:
        owner, _, workspace = parts[1].partition("@")
        if _clean_id(owner) and _clean_id(workspace):
            return (parts[1], parts[2])
    return None


@dataclass(frozen=True, slots=True)
class Observation:
    source: str
    source_generation: int
    seq: int | None
    dedupe_key: str
    subject: str
    scope: Scope
    kind: str
    occurred_at: str  # kildens tid, UTC
    ingested_at: str  # vores tid, UTC (injiceret ur)
    fields: dict[str, Any] = field(default_factory=dict)
    evidence_ref: str = ""
    retention_class: str = "normal"
    time_uncertain: bool = False

    def __post_init__(self) -> None:
        if not self.source or not self.dedupe_key or not self.kind:
            raise ValueError("observation kræver kilde, dedupe-nøgle og kind")
        if parse_scope(self.scope) is None:
            raise ValueError(f"ugyldigt eller ejerløst scope: {self.scope!r}")
        parse_utc(self.occurred_at)
        parse_utc(self.ingested_at)
        if len(self.fields) > MAX_FIELDS:
            raise ValueError(f"for mange felter ({len(self.fields)} > {MAX_FIELDS})")
        for key, value in self.fields.items():
            if len(str(value)) > MAX_VALUE_CHARS:
                raise ValueError(f"værdi for {key!r} er over {MAX_VALUE_CHARS} tegn")

    @property
    def obs_id(self) -> str:
        raw = f"{self.source}|{self.source_generation}|{self.dedupe_key}"
        return "obs_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True, slots=True)
class Episode:
    episode_id: str
    subject: str
    scope: Scope
    opened_at: str
    closed_at: str | None
    count: int
    duration_s: int | None
    evidence_ids: tuple[str, ...]
    previous_episode_id: str | None = None
    # En åbning eller lukning har usikker tid (ur i fremtiden, før 2020 eller markeret af
    # indtagelsen). Varigheden er da ukendt i stedet for opfundet.
    time_uncertain: bool = False


@dataclass(frozen=True, slots=True)
class CoverageInterval:
    source: str
    scope: Scope
    start: str
    end: str | None
    state: Literal["observed", "unknown", "disabled", "unavailable", "backfilled"]
    reason: str
    evidence_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.state not in COVERAGE_STATES:
            raise ValueError(f"ukendt dækningstilstand: {self.state!r}")


@dataclass(frozen=True, slots=True)
class Obligation:
    obligation_id: str
    scope: Scope
    originating_request: str
    responsible: str
    due_at: str | None
    facets: dict[str, str]
    completion_evidence: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Revision:
    partition: str
    revision: int
    effective_at: str
    rule_version: str
    source_positions: dict[str, tuple[int, int]]
    values: dict[str, Any]
    evidence_ids: tuple[str, ...]
    previous_revision: int | None
    # Rettighedsgenerationen revisionen er bygget under. En visning af en revision hvis
    # generation er overhalet er forældet og udleveres ikke (spec §7, tilbagekaldelse).
    privacy_generation: int = 0


@dataclass(frozen=True, slots=True)
class Audience:
    owner_id: str
    workspace: str
    mode: Literal["chat", "code"]
    destination: Literal["local", "provider"]

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"ukendt mode: {self.mode!r}")
        if self.destination not in DESTINATIONS:
            raise ValueError(f"ukendt destination: {self.destination!r}")
