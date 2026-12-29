"""Decision review prompter — closes the adherence loop.

Jarvis creates decisions but they sit forever with adherence_score=None
because nothing prompts him to review them. This module fills that gap:
once a day, walk every active decision whose last review is >24h old
(or never reviewed) and run a self-review via daemon_llm_call.

The LLM is given the decision's directive + reason and asked for a
short verdict (kept/partial/broken) plus a one-line evidence note.
We parse the verdict and call review_decision() to record it. The
adherence_score updates naturally from the existing review pipeline.

Run as a periodic job at daily cadence — decisions are typically
behavioral commitments at the day level, so daily review is the
natural granularity.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from core.services.decision_evidence import (
    _CHANNELS,
    evidence_permits_verdict,
    gather_evidence,
)
from core.services.identity_composer import identity_prompt_prefix

logger = logging.getLogger(__name__)


_REVIEW_INTERVAL_HOURS = 24

# GATE-FLAG (2026-07-15): den 24t-anti-gentagelses-gate nedenfor var reelt DØD pga. en
# nøgle-mismatch (læste 'reviews', men get_decision_with_reviews skriver 'recent_reviews'),
# så HVER aktiv beslutning blev genanmeldt på HVER tick → decision_review var den absolut
# største cheap-lane-brænder (~halvdelen af al daemon-LLM-trafik, ~halvdelen til deepseek/
# inner_enrichment-lanen). Gaten er nu rettet + flag-styret så den kan rulles tilbage.
#   'on'/True (DEFAULT) → spring beslutninger anmeldt inden for 24t over (den TILSIGTEDE adfærd).
#   'off'/False         → gammel adfærd (anmeld altid) — kun til fejlsøgning.
_DEDUP_GATE_FLAG = "decision_review_dedup_gate"


def _dedup_gate_enabled() -> bool:
    """Er 24t-skip-gaten aktiv? Default TRUE (den reducerede, tilsigtede adfærd)."""
    try:
        from core.runtime.db_core import get_runtime_state_bool
        return get_runtime_state_bool(_DEDUP_GATE_FLAG, True)
    except Exception:
        return True


def _last_review_time(decision: dict[str, Any]) -> datetime | None:
    """Nyeste review-tidspunkt for en beslutning.

    RETTELSE (2026-07-15): læs 'recent_reviews' (det get_decision_with_reviews faktisk
    udfylder) med 'reviews' som fallback. list_reviews returnerer NYESTE-først (created_at
    DESC), så vi tager det MAKSIMALE gyldige tidsstempel i stedet for et fast indeks —
    robust uanset rækkefølge. FØR: læste 'reviews' (altid tom) + tog [-1] (ældste ved DESC)
    → gaten trippede aldrig → gentagne genanmeldelser."""
    reviews = decision.get("recent_reviews")
    if not isinstance(reviews, list) or not reviews:
        reviews = decision.get("reviews") or []
    if not isinstance(reviews, list):
        reviews = []
    latest: datetime | None = None
    for entry in reviews:
        if not isinstance(entry, dict):
            continue
        # Legacy per-turn LLM suspicions were stored as broken reviews. They
        # must not postpone the independent daily assessment.
        if str(entry.get("note") or "").startswith("Auto-detected breach:"):
            continue
        ts = str(entry.get("created_at") or entry.get("at") or "")
        if not ts:
            continue
        try:
            parsed = datetime.fromisoformat(ts)
        except ValueError:
            continue
        if latest is None or parsed > latest:
            latest = parsed
    if latest is not None:
        return latest
    stored = str(decision.get("last_reviewed_at") or "")
    try:
        return datetime.fromisoformat(stored) if stored else None
    except ValueError:  # a malformed legacy timestamp must not block a due review
        return None


def _vindue_start(decision: dict[str, Any], now: datetime) -> datetime:
    """Nedre grænse for regnskabet — beslutningen kan ikke dømmes på tiden før den.

    Målt 29/12-2026: dec_3266ea0f49e6 blev oprettet 14:42:04 og reviewet
    14:50:04. Uden denne grænse faldt vinduet tilbage på 24 timer og brugte
    10.487 kald og 65 commits fra FØR forpligtelsen som bevis for at den blev
    holdt. Vinduet starter tidligst ved oprettelsen og ved seneste revision.
    """
    start = _last_review_time(decision) or (now - timedelta(hours=_REVIEW_INTERVAL_HOURS))
    for felt in ("created_at", "directive_revised_at"):
        raw = str(decision.get(felt) or "").strip()
        if not raw:
            continue
        try:
            ts = datetime.fromisoformat(raw)
        except ValueError as exc:
            logger.debug("decision_review: ugyldigt %s %r: %s", felt, raw, exc)
            continue
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)
        if ts > start:
            start = ts
    return start


def _build_review_prompt(decision: dict[str, Any], evidence: dict[str, Any] | None = None) -> str:
    directive = str(decision.get("directive") or "").strip()
    reason = str(decision.get("rationale") or decision.get("reason") or "").strip()
    trigger = str(decision.get("trigger_cue") or "").strip()
    regnskab = str((evidence or {}).get("summary") or "").strip()
    timer = (evidence or {}).get("window_hours")
    kanaler = (evidence or {}).get("channels") or {}
    tilstede = ", ".join(k for k, v in kanaler.items() if v) or "ingen"
    return (
        f"{identity_prompt_prefix()}. Du forpligtede dig på en adfærdsbeslutning og skal nu "
        "vurdere om du har holdt den siden sidste review.\n\n"
        f"Beslutning: {directive}\n"
        f"Grund: {reason}\n\n"
        f"Anledning: {trigger or 'udled af beslutningen'}\n\n"
        f"REGNSKAB for de seneste {timer} timer — hentet fra eventbus, git-log, dine "
        "egne svar og din indre tilstand. Ikke fra din hukommelse:\n"
        f"  {regnskab}\n\n"
        f"Kanaler med data i vinduet: {tilstede}\n\n"
        "Regler:\n"
        "  1. Hold vurderingen op mod regnskabet, ikke mod hvad du mener at have gjort.\n"
        "  2. Navngiv den kanal dommen hviler på (CHANNEL).\n"
        "  3. Kræver beslutningen en kanal der IKKE har data, er svaret unknown — "
        "tavshed i et tomt regnskab er ikke et brud.\n"
        "  4. Sig 'broken' når situationen faktisk indtraf og du ikke greb den.\n"
        "  5. Hvis der var ingen relevant anledning i vinduet, svar unknown. "
        "En fyldt kanal er ikke i sig selv en anledning.\n"
        "  6. En positiv dom (kept/partial) skal have et ANCHOR der kan genfindes "
        "i regnskabet — ellers bliver svaret unknown.\n"
        "Format (fire linjer):\n"
        "  VERDICT: kept|partial|broken|unknown\n"
        "  CHANNEL: tools|commits|words|messages|signals|inner|none\n"
        "  ANCHOR: <et konkret uddrag af regnskabet — fx «bash×2», en commit-hash "
        "eller et citat>\n"
        "  REASONING: <kort sætning om hvorfor>\n"
    )


def _parse_review(text: str) -> tuple[str, str, str] | None:
    """Læs dommen. Returnerer (verdict, channel, reasoning) — eller None.

    ``unknown`` er en gyldig dom siden 26/9-2026: regnskabet kan nu indeholde
    kanaler (egne ord, beslutnings-signaler, indre tilstand), og en beslutning
    hvis kanal ikke findes i vinduet må ikke dømmes på sin egen tavshed.
    """
    if not text:
        return None
    verdict = ""
    channel = ""
    reasoning = ""
    for raw in text.splitlines():
        line = raw.strip()
        upper = line.upper()
        if upper.startswith("VERDICT:"):
            v = line.split(":", 1)[1].strip().lower()
            for cand in ("kept", "partial", "broken", "unknown"):
                if cand in v:
                    verdict = cand
                    break
        elif upper.startswith("CHANNEL:"):
            c = line.split(":", 1)[1].strip().lower()
            for cand in (*_CHANNELS, "none"):
                if cand in c:
                    channel = cand
                    break
        elif upper.startswith("REASONING:") or upper.startswith("EVIDENCE:"):
            # EVIDENCE beholdes som fallback: aeldre modelsvar bruger stadig det ord.
            # Uanset hvad, ender teksten i `note` — aldrig i `evidence`.
            reasoning = line.split(":", 1)[1].strip()
    if not verdict:
        return None
    return verdict, channel, reasoning[:280]


def _parse_anchor(text: str) -> str:
    """Læs ANCHOR-linjen — det konkrete uddrag af regnskabet dommen hviler på."""
    if not text:
        return ""
    for raw in text.splitlines():
        line = raw.strip()
        if line.upper().startswith("ANCHOR:"):
            return line.split(":", 1)[1].strip()[:200]
    return ""


# Hoejt nok til at daekke enhver realistisk maengde aktive direktiver. Loftet
# er en BEVIDST beskyttelse af review-belastningen, ikke en teknisk noedvendighed:
# `_db_list` tillader nu `limit=None` (26/9-2026), saa API'et kraever ikke
# laengere en graense. Uden et loft ville en dag med 10.000 aktive direktiver
# koere 10.000 LLM-anmeldelser i eet tick.
_ALL_ACTIVE = 500


def review_pending_decisions(*, max_reviews: int | None = None) -> dict[str, Any]:
    """Run the review loop. Returns counts.

    ``max_reviews`` caps the number of ACTUAL LLM reviews performed in this
    invocation (skips don't count). Bounds burst load on the quality lane even
    if the 24h gate has an edge case. None → no cap (walk all active decisions).
    """
    try:
        from core.services.behavioral_decisions import (
            list_active_decisions, get_decision_with_reviews, review_decision,
        )
    except Exception as exc:
        return {"status": "error", "error": str(exc)}
    try:
        # Decision-review koblet direkte til adherence — quality lane (deepseek-v4-flash).
        from core.services.daemon_llm import quality_daemon_llm_call as daemon_llm_call
    except Exception as exc:
        return {"status": "error", "error": f"daemon_llm import failed: {exc}"}

    try:
        # ALLE aktive, ikke de foerste 20.
        #
        # Maalt 7/9-2026: der var 45 aktive, og `limit=20` gjorde de sidste 25
        # usynlige for anmelderen. Sorteringen er `priority DESC, updated_at
        # DESC`, saa afskaeringen FLYTTER sig — et opdateret direktiv rykker op
        # og skubber et andet ud, uden at nogen kan se hvilke der faldt ud.
        #
        # Hvad der laa i halen: «Brug curiosity-vaerktoejerne» med adherence
        # 0,125 og 933 registrerede brud, og «tjek mails ved ny session» med
        # 0,025 — systemets to daarligst efterlevede direktiver. De kunne
        # hverken genmaales, eskaleres eller pensioneres.
        #
        # Loftet pr. tik (_MAX_REVIEW_PER_TICK=5) er den rigtige bremse paa
        # LLM-belastning og roeres ikke: 4 tik i doegnet giver 20 anmeldelser,
        # og 24-timers-porten roterer nu gennem hele listen paa ~2 doegn i
        # stedet for at koere i ring om de samme 20.
        active = list_active_decisions(limit=_ALL_ACTIVE) or []
    except Exception as exc:
        return {"status": "error", "error": str(exc)}

    now = datetime.now(UTC)
    cutoff = now - timedelta(hours=_REVIEW_INTERVAL_HOURS)
    gate_on = _dedup_gate_enabled()
    reviewed = skipped = failed = downgraded = 0
    for d in active:
        if max_reviews is not None and reviewed >= max_reviews:
            # Per-tick cap reached — remaining overdue decisions wait for the
            # next tick. Counted as skipped so observability stays honest.
            skipped += 1
            continue
        decision_id = str(d.get("decision_id") or "")
        if not decision_id:
            skipped += 1
            continue
        # Get full decision incl. reviews
        try:
            full = get_decision_with_reviews(decision_id) or d
        except Exception:
            full = d
        # 24h anti-repeat gate (flag-guarded; default on = intended behavior).
        if gate_on:
            last = _last_review_time(full)
            if last is not None and last > cutoff:
                skipped += 1
                continue

        # C3: hent regnskabet for vinduet SIDEN sidste review — eller det seneste
        # døgn hvis den aldrig er anmeldt. Vinduet starter tidligst ved
        # beslutningens oprettelse og seneste revision (29/12-2026): en
        # beslutning der blev oprettet for otte minutter siden har ikke et døgn
        # at blive målt i, og aktivitet fra FØR forpligtelsen er ikke bevis.
        vindue_start = _vindue_start(full, now)
        if _last_review_time(full) is None and vindue_start > cutoff:
            skipped += 1
            continue
        task_id = None
        if str(full.get("source_type") or "").strip().lower() == "task":
            task_id = str(full.get("source_record_id") or "").strip() or None
        try:
            evidence = gather_evidence(
                since=vindue_start, until=now, decision_id=decision_id,
                task_id=task_id,
            )
        except Exception as exc:
            logger.debug("decision_review: evidens fejlede %s: %s", decision_id, exc)
            evidence = {"has_evidence": False, "summary": "regnskab utilgængeligt",
                        "window_hours": _REVIEW_INTERVAL_HOURS}

        prompt = _build_review_prompt(full, evidence)
        try:
            text = daemon_llm_call(
                prompt, max_len=200, fallback="",
                daemon_name="decision_review",
            )
        except Exception as exc:
            logger.debug("decision_review: llm fail %s: %s", decision_id, exc)
            failed += 1
            continue
        parsed = _parse_review(text or "")
        if not parsed:
            failed += 1
            continue
        paastand, kanal, reasoning = parsed
        anker = _parse_anchor(text or "")
        # Porten: en positiv dom uden dækning bliver "unknown", som det rullende
        # gennemsnit i append_review ignorerer. Siden 26/9 gælder samme regel for
        # "broken" når ALLE kanaler er tomme — ellers blev hver umålelig beslutning
        # dømt på sin egen tavshed. Dommen skal desuden navngive sin kanal, og en
        # positiv dom skal have et anker der kan genfindes i regnskabet.
        verdict = evidence_permits_verdict(
            paastand, evidence, channel=kanal, anchor=anker,
            scope_tools=full.get("scope_tools"),
        )
        if verdict != paastand:
            downgraded += 1
            logger.info(
                "decision_review: %s nedgraderet %s→%s (kanal=%s, intet spor i %sh)",
                decision_id, paastand, verdict, kanal or "ukendt",
                evidence.get("window_hours"),
            )
        try:
            review_decision(
                decision_id=decision_id,
                verdict=verdict,
                note=reasoning or None,
                evidence=str(evidence.get("summary") or "") or None,
            )
            reviewed += 1
        except Exception as exc:
            logger.debug("decision_review: write fail %s: %s", decision_id, exc)
            failed += 1
    try:  # egress-fri central-binding (kun tal, ingen review-tekst)
        from core.services.central_core import central
        central().observe({"cluster": "review", "nerve": "decision_review",
                           "kind": "review_run", "considered": len(active),
                           "reviewed": reviewed, "failed": failed,
                           "downgraded": downgraded})
    except Exception:
        pass
    return {
        "status": "ok",
        "considered": len(active),
        "reviewed": reviewed,
        "skipped_recent": skipped,
        "failed": failed,
        "downgraded_no_evidence": downgraded,
    }
