"""Continuity-v1 inkrement 3: lukkede danske sætninger af en autoriseret visning.

Spec §6: «Start with closed, deterministic responses in Danish. The local path must work with
every language model disabled.» Hver sætning er guarded af de fakta den kræver og returnerer
INTET — aldrig en gæt-sætning — når guardet ikke holder. Hver sætning bærer de evidens-id'er den
bygger på, og de tal, tider og status den gengiver, i ``facts``.

Regler der aldrig brydes:
- Kun felter fra en AUTORISERET visning bruges; rå sensortekst gengives aldrig.
- Emnenavne og forespørgselstekst renses (kontroltegn, linjeskift, længde) før de står i en sætning.
- En årsag gengives kun hvis den er en kendt kategori; ellers står der «oplyst», aldrig fri tekst.
- Tider vises i visningstidszonen (Europe/Copenhagen) med punktum: «09.12».
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from core.services.continuity_records import parse_utc

DISPLAY_ZONE = ZoneInfo("Europe/Copenhagen")

#: Hvor gammel en revision og en kildes sidste prøve må være, før en sætning om «nu» ikke længere holder.
FRESH_SECONDS = 900

_NUMBER_WORDS = {
    1: "en", 2: "to", 3: "tre", 4: "fire", 5: "fem", 6: "seks", 7: "syv", 8: "otte", 9: "ni",
    10: "ti", 11: "elleve", 12: "tolv", 13: "tretten", 14: "fjorten", 15: "femten", 16: "seksten",
    17: "sytten", 18: "atten", 19: "nitten", 20: "tyve",
}
_KNOWN_REASONS = {
    "unavailable": None,            # ingen årsag nævnes
    "no_samples": None,             # ingen årsag nævnes
    "coverage_lost": "gik tabt",
    "disabled_by_owner": "slået fra",
}
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


@dataclass(frozen=True, slots=True)
class Clause:
    kind: str
    text: str
    evidence_ids: tuple[str, ...]
    facts: dict[str, Any]


@dataclass(frozen=True, slots=True)
class LocalAnswer:
    clauses: tuple[Clause, ...]

    @property
    def text(self) -> str:
        return " ".join(c.text for c in self.clauses)

    @property
    def evidence_ids(self) -> tuple[str, ...]:
        seen: list[str] = []
        for clause in self.clauses:
            for ev in clause.evidence_ids:
                if ev not in seen:
                    seen.append(ev)
        return tuple(seen)


Label = Callable[[str], str]


def clean(text: Any, limit: int = 80) -> str:
    """Fjern kontroltegn og linjeskift og afkort: tekst fra en kilde er data, ikke formatering."""
    return _CONTROL.sub(" ", str(text)).strip()[:limit]


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:] if text else text


def fmt_time(iso: str) -> str:
    return parse_utc(iso).astimezone(DISPLAY_ZONE).strftime("%H.%M")


def _count(n: int, one: str, many: str) -> str:
    word = _NUMBER_WORDS.get(n, str(n))
    return f"{'1' if n == 1 else word} {one if n == 1 else many}"


def fmt_duration(seconds: int) -> str:
    if seconds < 60:
        return "mindre end et minut"
    minutes_total = seconds // 60
    hours, minutes = divmod(minutes_total, 60)
    if hours == 0:
        return _count(minutes, "minut", "minutter")
    hour_part = f"{hours} {'time' if hours == 1 else 'timer'}"
    return hour_part if minutes == 0 else f"{hour_part} og {_count(minutes, 'minut', 'minutter')}"


def _fresh(iso: str, now: datetime) -> bool:
    return 0 <= (now - parse_utc(iso)).total_seconds() <= FRESH_SECONDS


# ── status ──────────────────────────────────────────────────────────────────

def status_clause(view: dict[str, Any], *, provider_status: str | None, now: datetime) -> Clause | None:
    """Guard: et nyligt runtime-signal OG aktuelt udbyderbevis. Ellers intet."""
    if view.get("status") != "ok" or not view.get("effective_at"):
        return None
    if not _fresh(view["effective_at"], now) or provider_status not in ("available", "unavailable"):
        return None
    text = (
        "Jeg kan stadig følge driften. Sprogmodellen svarer ikke lige nu."
        if provider_status == "unavailable" else "Jeg følger driften, og sprogmodellen svarer."
    )
    return Clause("status", text, (view["detail_ref"],),
                  {"provider_status": provider_status, "revision": view.get("revision")})


# ── ændring ─────────────────────────────────────────────────────────────────

def change_clauses(view: dict[str, Any], *, label: Label) -> list[Clause]:
    """Guard: en matchet åbning og genoprettelse for samme emne med pålidelige tidsstempler."""
    clauses = []
    for ep in view.get("episodes", []):
        if ep.get("time_uncertain"):
            continue
        name = _cap(label(clean(ep["subject"])))
        if ep.get("closed_at") is not None and ep.get("duration_s") is not None:
            clauses.append(Clause(
                "change", f"{name} er tilbage efter {fmt_duration(ep['duration_s'])}.",
                tuple(ep["evidence_ids"]),
                {"subject": ep["subject"], "duration_s": ep["duration_s"], "state": "recovered"},
            ))
        elif ep.get("closed_at") is None:
            clauses.append(Clause(
                "change", f"{name} er nede siden kl. {fmt_time(ep['opened_at'])}.",
                tuple(ep["evidence_ids"]),
                {"subject": ep["subject"], "opened_at": ep["opened_at"], "state": "open"},
            ))
    return clauses


# ── forpligtelser ───────────────────────────────────────────────────────────

def obligation_clauses(view: dict[str, Any], *, label: Label, now: datetime) -> list[Clause]:
    """En åben forpligtelse nævnes. En OVERVÅGNING lover «jeg følger stadig» KUN med frisk dækning
    og uden åbent hul for dens kilde; ellers lover vi intet."""
    clauses = []
    open_gaps = {g["source"] for g in view.get("unknown_intervals", []) if g.get("end") is None}
    for ob in view.get("obligations", []):
        if ob.get("state") != "open":
            continue
        request = clean(ob.get("originating_request") or ob["obligation_id"], 120)
        if ob.get("type") == "watch":
            source = ob.get("source", "")
            last = view.get("last_good", {}).get(source)
            if source in open_gaps or last is None or not _fresh(last["at"], now):
                continue
            text = f"Jeg følger stadig: {request}."
        else:
            facets = ob.get("facets", {})
            if facets.get("execution") == "completed" and facets.get("review") == "pending":
                text = f"{request}: udførelsen er færdig, men gennemgangen afventer stadig."
            elif facets.get("execution") == "completed":
                text = f"{request}: udførelsen er færdig."
            else:
                text = f"{request}: er stadig åben."
        clauses.append(Clause(
            "obligation", text, tuple(ob.get("evidence_ids", [])),
            {"obligation_id": ob["obligation_id"], "type": ob.get("type"),
             "facets": dict(ob.get("facets", {}))},
        ))
    return clauses


# ── usikkerhed ──────────────────────────────────────────────────────────────

def safe_reason(reason: str) -> str:
    """Kun en kendt årsagskategori gengives; alt andet er «declared». Gælder også det der sendes til
    en ekstern udbyder: fri tekst fra en kilde forlader aldrig maskinen."""
    return reason if reason in _KNOWN_REASONS else "declared"


def uncertainty_clauses(view: dict[str, Any], *, label: Label) -> list[Clause]:
    """Guard: et UDTRYKKELIGT dækningshul. En årsag nævnes kun hvis den er en kendt kategori;
    en opfundet forklaring gives aldrig."""
    clauses = []
    for gap in view.get("unknown_intervals", []):
        if gap.get("state") == "backfilled":
            continue
        source = clean(label(clean(gap["source"])))
        reason = safe_reason(str(gap.get("reason") or ""))
        cause = _KNOWN_REASONS.get(reason)
        suffix = f" ({cause})" if cause else ""
        last_good = view.get("last_good", {}).get(gap["source"])
        if gap.get("end") is not None:
            text = (f"Jeg mangler data fra kl. {fmt_time(gap['start'])} til {fmt_time(gap['end'])} "
                    f"for {source}{suffix}.")
        elif last_good is not None:
            text = (f"Min sidste måling for {source} var kl. {fmt_time(last_good['at'])}. "
                    f"Jeg mangler data siden da{suffix}.")
        else:
            text = f"Jeg mangler data for {source} siden kl. {fmt_time(gap['start'])}{suffix}."
        clauses.append(Clause(
            "uncertainty", text, tuple(gap.get("evidence_ids", [])),
            {"source": gap["source"], "start": gap["start"], "end": gap.get("end"),
             "reason": reason, "last_good": last_good["at"] if last_good else None},
        ))
    return clauses


# ── ingen aktuel tilstand ───────────────────────────────────────────────────

def pending_clause(view: dict[str, Any]) -> Clause:
    """Ingen publiceret eller en forældet tilstand: svar IKKE ud fra den gamle."""
    return Clause("pending", "Jeg har ikke en aktuel tilstand at svare ud fra lige nu.", (),
                  {"status": view.get("status")})


# ── ukendt spørgsmål ────────────────────────────────────────────────────────

def unknown_clause(*, available_actions: tuple[str, ...]) -> Clause:
    """Tilbyd KUN handlinger der faktisk findes for denne bruger."""
    text = "Det kan jeg ikke afgøre lokalt."
    if "show_measurements" in available_actions:
        text += " Jeg kan vise dig de seneste målinger."
    return Clause("unknown", text, (), {"available_actions": list(available_actions)})
