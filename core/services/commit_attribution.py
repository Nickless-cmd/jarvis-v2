"""Canonical, audit-only attribution metadata for Git commit messages."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, Sequence
from uuid import uuid4


MANAGED_TRAILERS = (
    "Actor",
    "Actor-Type",
    "Run-ID",
    "Session-ID",
    "Origin",
    "Approved-By",
)

_TRAILER_LINE = re.compile(r"^([A-Za-z0-9-]+):[ \t]*(.*)$")
_POLICY_ID = re.compile(r"^policy:[a-z0-9][a-z0-9._-]*$")
_MANUAL_SUFFIX = re.compile(r"^[A-Za-z0-9._-]+$")
# 24/10-2026: en skabelon-markør er ikke en kørsel. Målt på Run-ID-traileren
# over de sidste 300 commits (populationen ved `ba2109749`, læst fra RÅ
# committekst — ikke fra `%(trailers:...)`, som falder ud for den ene commit
# hvis besked består af trailerlinjer uden subject/body-adskillelse):
#
#   280  kanoniske `manual-<ts>-<hex8>`
#    14  skabelonmarkører fundet af den oprindelige regex
#     1  `manual-<ts>-COMMITHEX` — også en skabelon, men usynlig for den
#    ---- så 15 skabelonmarkører i alt
#     5  øvrige legitime formater (fx `20261023T035234Z-fd99fcb9`)
#   ---
#   300
#
# Hele historikken rummer 18 (de tidligere 17 plus COMMITHEX). De passerede
# fordi feltet kun skulle være til stede og ikke-tomt. Dette er bevidst en
# MARKØR-detektor og ikke en format-validering: historikken rummer 3363×
# `manual-<ts>-<hex8>` (målt på rå `%B` ved ba2109749 — trailer-projektionen
# giver 3362, fordi den taber én commit hvis besked er trailerlinjer alene),
# plus varianter som `-mobile`, `-merge`, `visible-*`,
# `tool-discovery-nudge-*`, `-fletning`, `-droemme` og UUID-formede id'er —
# og en streng format-regel ville afvise legitime commits. Suffiks-ord som
# `merge`/`billed`/`fletning` er menneskelige labels, ikke skabeloner, og må
# passere.
_PLACEHOLDER_RUN_ID = re.compile(
    r"PLACEHOLDER|COMMITHEX|^__[A-Za-z0-9_]+__$", re.IGNORECASE
)


@dataclass(frozen=True)
class ActorRule:
    """Stable actor type and the origins that actor may claim."""

    actor_type: Literal["human", "agent"]
    origins: frozenset[str]


@dataclass(frozen=True)
class CommitAttribution:
    """The six required audit fields stored in a commit trailer block."""

    actor: str
    actor_type: str
    run_id: str
    session_id: str
    origin: str
    approved_by: str

    def as_trailers(self) -> tuple[tuple[str, str], ...]:
        return (
            ("Actor", self.actor),
            ("Actor-Type", self.actor_type),
            ("Run-ID", self.run_id),
            ("Session-ID", self.session_id),
            ("Origin", self.origin),
            ("Approved-By", self.approved_by),
        )


class AttributionError(ValueError):
    """Raised when attribution cannot satisfy the commit contract."""


ACTOR_REGISTRY: dict[str, ActorRule] = {
    "bjorn": ActorRule("human", frozenset({"manual", "interactive"})),
    "jarvis": ActorRule("agent", frozenset({"autonomous", "interactive"})),
    "codex": ActorRule("agent", frozenset({"interactive", "delegated"})),
    "opus": ActorRule("agent", frozenset({"interactive", "delegated"})),
    # 22/11-2026: claude-cli er en fast delegationsrute (Task/agent_task_facade)
    # og skriver commits som denne aktør. Uden den måtte agenten enten springe
    # hooken over eller skrive en anden agents navn — begge er værre.
    "claude": ActorRule("agent", frozenset({"interactive", "delegated"})),
    # 2/12-2026: agy-cli (Antigravity) er den tredje faste delegationsrute og
    # skriver commits som denne aktør, af samme grund som `claude` ovenfor.
    "agy": ActorRule("agent", frozenset({"interactive", "delegated"})),
    # 10/12-2026: Muse er en ekstern agent der skrev PR #29 (skip-reply v2) i
    # dette repo og committer som denne aktør. Samme grund som `claude` og
    # `agy`: uden posten måtte hendes commits enten springe hooken over eller
    # bære en anden agents navn — begge gør revisionen usand.
    "muse": ActorRule("agent", frozenset({"interactive", "delegated"})),
    # 29/12-2026: Finch er en ekstern agent under Nexus-principalen
    # `external:muse2` (adskilt fra `external:muse`, som er Muse). Bjørn
    # godkendte 29/12 at registrere hende som selvstændig Git-forfatter, så
    # hendes arbejde krediteres hende og ikke Muse. Samme origins som `muse`.
    "muse2": ActorRule("agent", frozenset({"interactive", "delegated"})),
}


def new_manual_run_id(
    now: datetime | None = None,
    suffix: str | None = None,
) -> str:
    """Return a sortable id for a commit without an existing runtime run."""

    instant = now or datetime.now(UTC)
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=UTC)
    instant = instant.astimezone(UTC)
    tail = suffix or uuid4().hex[:8]
    if not _MANUAL_SUFFIX.fullmatch(tail):
        raise AttributionError("manual run suffix contains invalid characters")
    return f"manual-{instant:%Y%m%dT%H%M%SZ}-{tail}"


def parse_git_trailers(message: str) -> tuple[tuple[str, str], ...]:
    """Parse the final trailer block with Git's own trailer semantics."""

    result = subprocess.run(
        ["git", "interpret-trailers", "--parse"],
        input=message,
        capture_output=True,
        text=True,
        timeout=5,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "git trailer parse failed").strip()
        raise AttributionError(detail[:300])
    parsed: list[tuple[str, str]] = []
    for line in result.stdout.splitlines():
        match = _TRAILER_LINE.match(line)
        if match:
            parsed.append((match.group(1), match.group(2).strip()))
    return tuple(parsed)


def validate_trailers(
    trailers: Sequence[tuple[str, str]],
) -> tuple[str, ...]:
    """Validate parsed trailers without reading process or repository state."""

    errors: list[str] = []
    values: dict[str, list[str]] = {key: [] for key in MANAGED_TRAILERS}
    for key, value in trailers:
        if key in values:
            values[key].append(value)

    for key in MANAGED_TRAILERS:
        count = len(values[key])
        if count != 1:
            errors.append(f"{key} must appear exactly once (found {count})")
        elif not values[key][0].strip() or "\n" in values[key][0] or "\r" in values[key][0]:
            errors.append(f"{key} must be a non-empty single-line value")

    actor = values["Actor"][0] if len(values["Actor"]) == 1 else ""
    actor_type = (
        values["Actor-Type"][0] if len(values["Actor-Type"]) == 1 else ""
    )
    origin = values["Origin"][0] if len(values["Origin"]) == 1 else ""
    approved_by = (
        values["Approved-By"][0]
        if len(values["Approved-By"]) == 1
        else ""
    )
    run_id = values["Run-ID"][0] if len(values["Run-ID"]) == 1 else ""

    if run_id and _PLACEHOLDER_RUN_ID.search(run_id):
        errors.append(
            f"Run-ID {run_id!r} is a template placeholder, not a run id"
        )

    # 20/11-2026: `a1b2c3d4` er ikke en tilfaeldig hex — den er en indtastet
    # placeholder. Maalt med `git log --all`: den stod i 17 commits, bl.a.
    # 16687fdf6 og 265415d73. Vagtens MARKOER-liste kendte den ikke, saa en
    # konstant gik gennem som en unik koersel — praecis den fejlklasse
    # traileren findes for at forhindre.
    _kendte_hex = {"a1b2c3d4", "deadbeef", "00000000", "12345678", "abcdef01"}
    _hale = run_id.rsplit("-", 1)[-1].lower() if run_id else ""
    if _hale in _kendte_hex:
        errors.append(
            f"Run-ID {run_id!r} ends in the placeholder hex {_hale!r}, "
            "not a random run id"
        )

    rule = ACTOR_REGISTRY.get(actor)
    if len(values["Actor"]) > 1:
        errors.append(
            "Actor-Type and Origin cannot be validated while Actor is duplicated"
        )
    if actor and rule is None:
        errors.append(f"unknown Actor: {actor}")
    if rule is not None:
        if actor_type and actor_type != rule.actor_type:
            errors.append(
                f"Actor-Type {actor_type!r} does not match Actor {actor!r}"
            )
        if origin and origin not in rule.origins:
            errors.append(f"Origin {origin!r} is not allowed for Actor {actor!r}")

    if approved_by and not (
        approved_by in ACTOR_REGISTRY or _POLICY_ID.fullmatch(approved_by)
    ):
        errors.append(
            "Approved-By must be a registered actor or policy:<stable-id>"
        )
    return tuple(errors)


def validate_commit_message(message: str) -> tuple[str, ...]:
    """Return every attribution error in a complete commit message."""

    return validate_trailers(parse_git_trailers(message))


def _split_final_trailer_block(message: str) -> tuple[list[str], list[str]]:
    lines = message.rstrip().splitlines()
    index = len(lines)
    while index > 0 and _TRAILER_LINE.match(lines[index - 1]):
        index -= 1
    if index == len(lines) or index == 0:
        return lines, []
    if index > 0 and lines[index - 1].strip():
        return lines, []
    body = lines[:index]
    while body and not body[-1].strip():
        body.pop()
    return body, lines[index:]


def render_attributed_message(
    message: str,
    attribution: CommitAttribution,
) -> str:
    """Replace managed trailers and return a deterministic commit message."""

    direct_errors = validate_trailers(attribution.as_trailers())
    if direct_errors:
        raise AttributionError("; ".join(direct_errors))
    body, existing = _split_final_trailer_block(message)
    unrelated: list[str] = []
    for line in existing:
        match = _TRAILER_LINE.match(line)
        if match is None or match.group(1) not in MANAGED_TRAILERS:
            unrelated.append(line)
    rendered = [*body, ""]
    rendered.extend(unrelated)
    rendered.extend(f"{key}: {value}" for key, value in attribution.as_trailers())
    result = "\n".join(rendered).strip() + "\n"
    final_errors = validate_commit_message(result)
    if final_errors:
        raise AttributionError("; ".join(final_errors))
    return result
