"""Continuity-v1 inkrement 2: deterministisk projektion af observationer til tilstand.

``compute_values`` er en REN funktion af observationerne i en deterministisk rækkefølge
(forekomsttid, kilde, generation, sekvens, nøgle) — ikke i indtagelsesrækkefølge. Derfor er
replay lig den inkrementelle kørsel pr. konstruktion, og en sen observation havner på den
rigtige episode (spec §2 og R2). Ingen modelkald, ingen netværk, intet ur uden for ``now``.

Regler er versionerede (``RULE_VERSION``) og matcher på observationens ``kind``-suffiks, ikke
på hårdkodede kilder: ``.down/.failed/.opened/.degraded/.offline`` åbner en episode,
``.up/.recovered/.closed/.restored/.online`` lukker den. ``source.*`` styrer dækning,
``obligation.*``/``task.*``/``review.*`` forpligtelser og ``group.optional`` valgfrie grupper.

Kernen: et interval uden målinger omsættes ALDRIG til en påstand om stilhed. Et hul står som
hul, med sidste gode observation og uden opfundet årsag (spec §3, §4).
"""
from __future__ import annotations

import hashlib
import logging
import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Any

from core.services.continuity_records import (
    CoverageInterval,
    Episode,
    Observation,
    Revision,
    parse_utc,
    utc_iso,
)
from core.services.continuity_store import PRIVACY_ALL, ContinuityStore

logger = logging.getLogger(__name__)

RULE_VERSION = "continuity.rules.v1"

#: Registrerede hændelsespar pr. FAMILIE (kind = ``<familie>.<overgang>``): hvilke overgange der åbner
#: og hvilke der lukker en episode. En episode åbnes og lukkes kun inden for SIN familie; en genoprettelse
#: fra en anden familie (``bridge.recovered`` for en ``heartbeat.degraded``) lukker intet. En familie der
#: ikke er registreret er neutral og bliver aldrig en episode (ChatGPTs fund på b119c7413: suffiks alene
#: lod ``window.opened`` blive en episode og lod to familier lukke hinanden).
EPISODE_FAMILIES: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "link": (frozenset({"down", "offline", "degraded"}), frozenset({"up", "online", "recovered", "restored"})),
    "heartbeat": (frozenset({"degraded", "down", "failed"}), frozenset({"recovered", "restored", "up"})),
    "bridge": (frozenset({"offline", "down", "degraded"}), frozenset({"recovered", "online", "restored", "up"})),
    "incident": (frozenset({"opened"}), frozenset({"closed", "resolved"})),
    "tool": (frozenset({"failed"}), frozenset({"recovered"})),
}


def register_episode_family(family: str, *, opens: tuple[str, ...], closes: tuple[str, ...]) -> None:
    """Tilmeld en ny hændelsesfamilie. Kræver et navn, mindst én åbner og én lukker, uden overlap."""
    if not family or "." in family or not opens or not closes:
        raise ValueError("en familie kræver et navn uden punktum og mindst én åbner og én lukker")
    if set(opens) & set(closes):
        raise ValueError(f"overlap mellem åbnende og lukkende overgange for {family!r}")
    EPISODE_FAMILIES[family] = (frozenset(opens), frozenset(closes))

#: Så meget må en kildes tid ligge foran vores ur, før den regnes for usikker.
MAX_FUTURE_SKEW_S = 300
_EARLIEST_SANE_YEAR = 2020

#: Et hul opstår når en kilde har været stille i mere end dette antal gange sit forventede interval.
STALE_FACTOR = 2

#: Rangering af opmærksomhed (spec §4): akutte alarmer, åbne forpligtelser, eksplicitte
#: overvågninger, væsentlige ændringer og rutinemæssig baggrund.
ATTENTION_CLASSES = ("alert", "commitment", "watch", "change", "background")

#: Hvad en klasse må udløse. Alder kan løfte en forsømt post inden for sin klasse, men
#: ALDRIG ændre dens autoritet (spec §4: «Age can surface a neglected item, but never expand
#: its authority»).
_AUTHORITY = {"alert": "notify", "commitment": "none", "watch": "none", "change": "none",
              "background": "none"}


def _sort_key(obs: Observation) -> tuple:
    return (
        parse_utc(obs.occurred_at), obs.source, obs.source_generation,
        obs.seq if obs.seq is not None else -1, obs.dedupe_key,
    )


def is_time_uncertain(obs: Observation, now: datetime) -> bool:
    """Ur i fremtiden, før 2020 eller markeret af indtagelsen: tiden kan ikke bruges til varigheder."""
    occurred = parse_utc(obs.occurred_at)
    return (
        obs.time_uncertain
        or occurred > now + timedelta(seconds=MAX_FUTURE_SKEW_S)
        or occurred.year < _EARLIEST_SANE_YEAR
    )


def _episode_role(kind: str) -> tuple[str, str] | None:
    """(familie, «open»/«close») for en REGISTRERET familie; ellers None (neutral)."""
    family, _, transition = kind.rpartition(".")
    pair = EPISODE_FAMILIES.get(family)
    if pair is None:
        return None
    if transition in pair[0]:
        return family, "open"
    if transition in pair[1]:
        return family, "close"
    return None


def _generation(obs: Observation) -> int | None:
    """Forbindelsens generation hvis hændelsen bærer en læselig; ellers None (så den behandles uden generation)."""
    raw = obs.fields.get("generation")
    return int(raw) if isinstance(raw, str) and raw.isascii() and raw.isdecimal() else None


def _episode_id(subject: str, first_obs_id: str) -> str:
    return "ep_" + hashlib.sha256(f"{subject}|{first_obs_id}".encode("utf-8")).hexdigest()[:12]


# ── episoder ────────────────────────────────────────────────────────────────

def build_episodes(ordered: list[Observation], now: datetime) -> list[Episode]:
    """Episoder pr. (familie, emne, scope) i forekomstrækkefølge."""
    open_by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
    last_closed: dict[tuple[str, str, str], str] = {}
    newest_generation: dict[tuple[str, str, str], int] = {}
    episodes: list[dict[str, Any]] = []
    for obs in ordered:
        typed = _episode_role(obs.kind)
        if typed is None:
            continue
        family, role = typed
        key = (family, obs.subject, obs.scope)
        generation = _generation(obs)
        if generation is not None:
            # En hændelse fra en ÆLDRE forbindelse (generation) end den nyeste vi har set for samme emne må hverken åbne
            # eller lukke noget: en forsinket oprydning fra en død socket er ikke en ny tilstand for den nuværende.
            if generation < newest_generation.get(key, generation):
                continue
            newest_generation[key] = generation
        current = open_by_key.get(key)
        uncertain = is_time_uncertain(obs, now)
        if role == "open":
            if current is None:
                current = {
                    "episode_id": _episode_id(obs.subject, obs.obs_id), "subject": obs.subject,
                    "scope": obs.scope, "opened_at": obs.occurred_at, "closed_at": None,
                    "count": 0, "duration_s": None, "evidence_ids": [],
                    "previous_episode_id": last_closed.get(key), "time_uncertain": False,
                }
                open_by_key[key] = current
                episodes.append(current)
            current["count"] += 1
            current["evidence_ids"].append(obs.obs_id)
            current["time_uncertain"] = current["time_uncertain"] or uncertain
        elif current is not None:  # genoprettelse uden åben episode opfinder ingen
            current["closed_at"] = obs.occurred_at
            current["evidence_ids"].append(obs.obs_id)
            current["time_uncertain"] = current["time_uncertain"] or uncertain
            current["duration_s"] = None if current["time_uncertain"] else int(
                (parse_utc(obs.occurred_at) - parse_utc(current["opened_at"])).total_seconds()
            )
            last_closed[key] = current["episode_id"]
            del open_by_key[key]
    return [
        Episode(
            episode_id=e["episode_id"], subject=e["subject"], scope=e["scope"],
            opened_at=e["opened_at"], closed_at=e["closed_at"], count=e["count"],
            duration_s=e["duration_s"], evidence_ids=tuple(e["evidence_ids"]),
            previous_episode_id=e["previous_episode_id"], time_uncertain=e["time_uncertain"],
        )
        for e in episodes
    ]


# ── dækning ─────────────────────────────────────────────────────────────────

def build_coverage(
    ordered: list[Observation], now: datetime, expected_intervals: dict[str, int],
) -> tuple[list[CoverageInterval], dict[str, dict[str, str]]]:
    """Intervaller der IKKE er observeret, plus sidste gode observation pr. kilde.

    Et hul er enten udtrykkeligt (``source.unavailable``/``.disabled``/``.backfill``) eller
    udledt af et forventet interval uden prøver. Det udledte hul får årsagen ``no_samples`` og
    aldrig en opfundet forklaring. En deaktiveret kilde er et valg og fyldes aldrig ud.

    Dækning er pr. (kilde, scope): genindskrives en kilde under et andet scope, kan et privat faktum aldrig lukke, forlænge eller
    lægge evidens på et delt interval (det ville blive relabelet og kunne ikke filtreres i visningen). Kun det NUVÆRENDE scope
    (kildens nyeste observation) bedømmes på alder; et ældre scope er historik og beholder sine egne eksplicitte intervaller.

    En kilde der aldrig har målt har en baseline: ``source.monitoring_started`` (tilmeldingen). Fristen regnes fra den ældste
    tilmelding, så en kilde der aldrig leverer en eneste måling stadig ender som et eksplicit hul. Tilmeldingen er hverken en måling
    eller «seneste gode», og den nulstiller aldrig alderen på en måling der findes."""
    by_source: dict[tuple[str, str], list[Observation]] = {}
    current_scope: dict[str, str] = {}
    for obs in ordered:
        if obs.kind.startswith("source.") or obs.kind.endswith(".sample"):
            by_source.setdefault((obs.source, obs.scope), []).append(obs)
            current_scope[obs.source] = obs.scope

    intervals: list[CoverageInterval] = []
    last_good: dict[str, dict[str, str]] = {}
    for (source, scope), events in by_source.items():
        expected = expected_intervals.get(source)
        judge_age = current_scope[source] == scope
        open_iv: dict[str, Any] | None = None
        last_sample: Observation | None = None
        baseline: Observation | None = None  # ældste tilmelding FØR første måling
        skip_gap_check = False

        def _close(at: str, evidence: str) -> None:
            nonlocal open_iv
            if open_iv is not None:
                intervals.append(CoverageInterval(
                    source=source, scope=scope, start=open_iv["start"], end=at,
                    state=open_iv["state"], reason=open_iv["reason"],
                    evidence_ids=tuple(open_iv["evidence"]) + (evidence,),
                ))
                open_iv = None

        for obs in events:
            if obs.kind.endswith(".sample"):
                if open_iv is not None and open_iv["state"] == "unavailable":
                    _close(obs.occurred_at, obs.obs_id)
                    skip_gap_check = True
                reference = last_sample if last_sample is not None else baseline
                if (
                    expected and reference is not None and not skip_gap_check
                    and open_iv is None
                    and (parse_utc(obs.occurred_at) - parse_utc(reference.occurred_at)).total_seconds()
                    > STALE_FACTOR * expected
                ):
                    intervals.append(CoverageInterval(
                        source=source, scope=scope, start=reference.occurred_at, end=obs.occurred_at,
                        state="unknown", reason="no_samples",
                        evidence_ids=(reference.obs_id, obs.obs_id),
                    ))
                skip_gap_check = False
                last_sample = obs
                last_good[source] = {"at": obs.occurred_at, "scope": obs.scope}
            elif obs.kind.endswith(".monitoring_started"):
                if baseline is None:
                    baseline = obs  # den ÆLDSTE tilmelding er baselinen; en genstart rykker den ikke. En måling går forud (se reference)
            elif obs.kind.endswith(".unavailable"):
                if open_iv is None:
                    open_iv = {"state": "unavailable", "start": obs.occurred_at,
                               "reason": str(obs.fields.get("reason") or "unavailable"),
                               "evidence": [obs.obs_id]}
            elif obs.kind.endswith(".disabled"):
                if open_iv is not None and open_iv["state"] != "disabled":
                    _close(obs.occurred_at, obs.obs_id)
                if open_iv is None:
                    open_iv = {"state": "disabled", "start": obs.occurred_at,
                               "reason": str(obs.fields.get("reason") or "disabled_by_owner"),
                               "evidence": [obs.obs_id]}
            elif obs.kind.endswith(".enabled"):
                if open_iv is not None and open_iv["state"] == "disabled":
                    _close(obs.occurred_at, obs.obs_id)
            elif obs.kind.endswith(".coverage_lost"):
                # Indtagelsen kunne ikke commit'e og tabte observationer: et EKSPLICIT hul, aldrig stilhed.
                intervals.append(CoverageInterval(
                    source=source, scope=scope,
                    start=str(obs.fields.get("start") or obs.occurred_at),
                    end=str(obs.fields.get("end") or obs.occurred_at),
                    state="unknown", reason="coverage_lost", evidence_ids=(obs.obs_id,),
                ))
            elif obs.kind.endswith(".backfill"):
                intervals.append(CoverageInterval(
                    source=source, scope=scope,
                    start=str(obs.fields.get("start") or obs.occurred_at),
                    end=str(obs.fields.get("end") or obs.occurred_at),
                    state="backfilled", reason=str(obs.fields.get("reason") or "backfilled"),
                    evidence_ids=(obs.obs_id,),
                ))

        reference = last_sample if last_sample is not None else baseline
        if open_iv is not None:
            intervals.append(CoverageInterval(
                source=source, scope=scope, start=open_iv["start"], end=None,
                state=open_iv["state"], reason=open_iv["reason"],
                evidence_ids=tuple(open_iv["evidence"]),
            ))
        elif (
            expected and judge_age and reference is not None
            and (now - parse_utc(reference.occurred_at)).total_seconds() > STALE_FACTOR * expected
        ):
            intervals.append(CoverageInterval(
                source=source, scope=scope, start=reference.occurred_at, end=None,
                state="unknown", reason="no_samples", evidence_ids=(reference.obs_id,),
            ))
    intervals.sort(key=lambda i: (parse_utc(i.start), i.source, i.scope, i.state))
    return intervals, last_good


# ── forpligtelser ───────────────────────────────────────────────────────────

def build_obligations(
    ordered: list[Observation],
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Åbne forpligtelser forbliver åbne indtil en GYLDIG lukning med evidens.

    Udførelse og gennemgang er uafhængige facetter: en gennemført test lader gennemgangen stå.

    En forpligtelse er identificeret af (scope, id): samme id i to scopes er to forpligtelser. En overgang gælder kun
    forpligtelsen i SIN egen scope, så en privat lukning aldrig kan lukke en delt forpligtelse eller lægge sin evidens på den."""
    obligations: dict[tuple[str, str], dict[str, Any]] = {}
    rejected: list[dict[str, str]] = []
    for obs in ordered:
        oid = str(obs.fields.get("obligation_id") or "")
        slot = (obs.scope, oid)
        if obs.kind == "obligation.opened" and oid and slot not in obligations:
            kind = str(obs.fields.get("type") or "task")
            obligations[slot] = {
                "obligation_id": oid, "scope": obs.scope, "type": kind,
                "originating_request": str(obs.fields.get("request") or ""),
                "responsible": str(obs.fields.get("responsible") or ""),
                "source": str(obs.fields.get("source") or obs.source),
                "due_at": obs.fields.get("due_at"), "opened_at": obs.occurred_at,
                "facets": {"execution": "open", **({"review": "pending"} if kind == "review" else {})},
                "state": "open", "completion_evidence": [], "evidence_ids": [obs.obs_id],
            }
        elif slot in obligations and obligations[slot]["state"] == "open":
            ob = obligations[slot]
            if obs.kind == "task.completed":
                ob["facets"]["execution"] = "completed"
                ob["evidence_ids"].append(obs.obs_id)
            elif obs.kind == "review.completed":
                ob["facets"]["review"] = "done"
                ob["evidence_ids"].append(obs.obs_id)
            elif obs.kind == "obligation.closed":
                evidence = obs.evidence_ref or str(obs.fields.get("evidence") or "")
                if not evidence:
                    rejected.append({"obs_id": obs.obs_id, "scope": obs.scope,
                                     "reason": "no_completion_evidence"})
                    continue
                ob["state"] = "closed"
                ob["completion_evidence"] = [evidence]
                ob["evidence_ids"].append(obs.obs_id)
    return sorted(obligations.values(), key=lambda o: (o["opened_at"], o["obligation_id"], o["scope"])), rejected


def build_optional_groups(ordered: list[Observation]) -> list[dict[str, Any]]:
    groups = {}
    for obs in ordered:
        if obs.kind == "group.optional":
            name = str(obs.fields.get("group") or obs.dedupe_key)
            groups.setdefault((obs.scope, name), {
                "group": name, "scope": obs.scope, "evidence_ids": [],
            })["evidence_ids"].append(obs.obs_id)
    return sorted(groups.values(), key=lambda g: (g["group"], g["scope"]))


# ── opmærksomhed ────────────────────────────────────────────────────────────

def rank_attention(items: Iterable[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
    """Klasse, så deadline (tidligst først, ingen sidst), så relevans, så alder (ældst først).

    Hver post får den autoritet klassen tillader. Alder ændrer aldrig klassen eller
    autoriteten: en gammel baggrundspost overhaler aldrig en alarm."""
    far = "9999-12-31T23:59:59Z"

    def key(item: dict[str, Any]) -> tuple:
        return (
            ATTENTION_CLASSES.index(item["class"]),
            parse_utc(item.get("deadline") or far),
            -int(item.get("relevance") or 0),
            parse_utc(item["since"]),
            item["key"],
        )

    return [{**item, "authority": _AUTHORITY[item["class"]]} for item in sorted(items, key=key)]


def _attention_items(
    episodes: list[Episode], obligations: list[dict[str, Any]], active_subjects: frozenset[str],
) -> list[dict[str, Any]]:
    items = []
    for ep in episodes:
        items.append({
            "key": f"episode:{ep.episode_id}",
            "class": "alert" if ep.closed_at is None else "change",
            "deadline": None,
            "relevance": 1 if ep.subject in active_subjects else 0,
            "since": ep.opened_at if ep.closed_at is None else ep.closed_at,
            "subject": ep.subject, "scope": ep.scope,
        })
    for ob in obligations:
        if ob["state"] != "open":
            continue
        items.append({
            "key": f"obligation:{ob['scope']}:{ob['obligation_id']}",
            "class": "watch" if ob["type"] == "watch" else "commitment",
            "deadline": ob["due_at"], "relevance": 0, "since": ob["opened_at"],
            "subject": ob["obligation_id"], "scope": ob["scope"],
        })
    return items


def compute_values(
    observations: Iterable[Observation],
    *,
    now: datetime,
    active_subjects: frozenset[str] = frozenset(),
    expected_intervals: dict[str, int] | None = None,
) -> dict[str, Any]:
    ordered = sorted(observations, key=_sort_key)
    episodes = build_episodes(ordered, now)
    gaps, last_good = build_coverage(ordered, now, expected_intervals or {})
    obligations, rejected = build_obligations(ordered)
    return {
        "episodes": [asdict(e) | {"evidence_ids": list(e.evidence_ids)} for e in episodes],
        "unknown_intervals": [asdict(g) | {"evidence_ids": list(g.evidence_ids)} for g in gaps],
        "last_good": last_good,
        "obligations": obligations,
        "rejected_transitions": rejected,
        "optional_groups": build_optional_groups(ordered),
        "attention": rank_attention(_attention_items(episodes, obligations, active_subjects), now),
        "uncertain_ordering": sorted(
            ({"obs_id": o.obs_id, "scope": o.scope} for o in ordered if is_time_uncertain(o, now)),
            key=lambda item: item["obs_id"],
        ),
    }


def _collect_evidence(values: dict[str, Any]) -> tuple[str, ...]:
    ids: set[str] = set()
    for key in ("episodes", "unknown_intervals", "obligations", "optional_groups"):
        for item in values.get(key, []):
            ids.update(item.get("evidence_ids", []))
    return tuple(sorted(ids))


class Projector:
    def __init__(
        self,
        store: ContinuityStore,
        *,
        clock: Callable[[], datetime],
        partition: str,
        active_subjects: frozenset[str] = frozenset(),
        expected_intervals: dict[str, int] | None = None,
    ) -> None:
        self.store = store
        self._clock = clock
        self.partition = partition
        self.active_subjects = active_subjects
        self.expected_intervals = dict(expected_intervals or {})
        # En revision rummer data fra flere ejere: den binder sig til SUMMEN af rettighedsgenerationer.
        self._privacy_owner = PRIVACY_ALL
        self._lease_generation: int | None = None
        self._after_read: Callable[[], None] | None = None
        self.needs_refresh = False
        self.last_outcome = "none"

    def compute(self) -> dict[str, Any]:
        """Tilstand udledt af ALLE observationer lige nu. Ingen publicering (task 5)."""
        observations = [o for _, o in self.store.all_observations()]
        return compute_values(
            observations, now=self._clock(), active_subjects=self.active_subjects,
            expected_intervals=self.expected_intervals,
        )

    def now_iso(self) -> str:
        return utc_iso(self._clock())

    def replay_values(self) -> dict[str, Any]:
        """Tilstand genopbygget fra observationerne alene, uden at røre revisioner eller lease.

        Samme funktion som den inkrementelle kørsel bruger, så de må give samme resultat. Den
        udfører aldrig en ekstern handling: projektoren kender ikke noget effekt-lag (spec §3.2,
        «Never repeat an external action during replay»)."""
        return self.compute()

    def refresh(self, *, holder: str, ttl_s: int = 60) -> Revision | None:
        """Beregn og publicér ÉN revision under leasen. None = intet publiceret (se last_outcome).

        Kildepositioner og rettighedsgeneration læses FØR beregningen. Kommer der input midtvejs,
        dækker revisionen kun det der blev læst, og ``needs_refresh`` står tændt til næste kørsel.
        En lagringsfejl er ``storage_error`` — aldrig en stille succes."""
        self.needs_refresh = False
        high_water = 0
        try:
            generation = self.store.acquire_lease(self.partition, holder, ttl_s)
            if generation is None:
                self.last_outcome = "stale_writer"
                return None
            self._lease_generation = generation
            privacy = self.store.privacy_generation(self._privacy_owner)
            rows = self.store.all_observations()
            high_water = max((i for i, _ in rows), default=0)
            positions: dict[str, tuple[int, int]] = {}
            for ingest_id, obs in rows:
                gen, last = positions.get(obs.source, (0, 0))
                positions[obs.source] = (max(gen, obs.source_generation), max(last, ingest_id))
            if self._after_read is not None:
                self._after_read()  # prøve-krog: input der ankommer midt i beregningen
            values = compute_values(
                [o for _, o in rows], now=self._clock(), active_subjects=self.active_subjects,
                expected_intervals=self.expected_intervals,
            )
            current = self.store.current_revision(self.partition)
            # En tilbagekaldt revision (privatlivsgenerationen er rykket) SKAL genudgives, selv om værdierne er ens: ellers
            # bliver authorized_view_current ved med at svare refresh_pending til uafhængigt input ændrer noget.
            if (current is not None and current.values == values and current.source_positions == positions
                    and current.privacy_generation == privacy):
                self.last_outcome = "unchanged"
                return None
            rev = Revision(
                partition=self.partition, revision=(current.revision + 1) if current else 1,
                effective_at=self.now_iso(), rule_version=RULE_VERSION, source_positions=positions,
                values=values, evidence_ids=_collect_evidence(values),
                previous_revision=current.revision if current else None,
                privacy_generation=privacy,
            )
            result = self.store.publish(
                rev, lease_generation=generation, holder=holder,
                privacy_owner=self._privacy_owner, privacy_generation=privacy,
            )
        except (sqlite3.Error, OSError) as exc:
            logger.warning("continuity: publicering fejlede: %s", exc)
            self.last_outcome = "storage_error"
            return None
        finally:
            try:
                self.needs_refresh = self.store.max_ingest_id() > high_water
            except (sqlite3.Error, OSError):  # lageret kan ikke læses nu: næste kørsel afgør
                self.needs_refresh = True
        self.last_outcome = "published" if result == "published" else (
            "superseded_rights" if result == "superseded_rights" else "stale_writer"
        )
        return rev if result == "published" else None
