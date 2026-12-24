"""Thought stream daemon — continuous associative fragment stream for Jarvis."""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

logger = logging.getLogger(__name__)

from core.eventbus.bus import event_bus
from core.runtime.db import insert_private_brain_record
from core.services.identity_composer import build_identity_preamble

_CADENCE_MINUTES: int = 2
_BUFFER_MAX: int = 20

_last_fragment: str = ""
_last_fragment_at: datetime | None = None
_fragment_buffer: list[str] = []
_cached_fragment: str = ""
# Fragmenter uden egen private-brain-række: genfundne minder (dubletter af
# allerede gemte) og fragmenter hvor DB-skrivningen fejlede. Kortet giver dem
# en eksplicit kilde-reference i stedet for at falde tilbage til den bare
# curiosity-daemon:thought-stream-konstant.
_BUFFER_ONLY_REF: str = "curiosity-daemon:thought-stream:buffer-only"
_buffer_only_sources: dict[str, str] = {}
_prior_cursor: int = 0
_SIM_THRESHOLD: float = 0.8
_TOPIC_OVERLAP_THRESHOLD: float = 0.5


def _norm(text: str) -> str:
    import re
    return re.sub(r"\W+", " ", (text or "").lower()).strip()


def _content_words(text: str) -> set[str]:
    return {w for w in _norm(text).split() if len(w) > 4}


def _too_similar(a: str, b: str) -> bool:
    """True when fragment a echoes b: near-identical normalised text OR heavy
    content-word overlap (the measured loop was topical, not verbatim)."""
    if not a or not b:
        return False
    import difflib
    if difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio() >= _SIM_THRESHOLD:
        return True
    wa, wb = _content_words(a), _content_words(b)
    if len(wa) < 3 or len(wb) < 3:
        return False
    return len(wa & wb) / min(len(wa), len(wb)) >= _TOPIC_OVERLAP_THRESHOLD


def _text_signal(value: str) -> float:
    """Deterministic 0..1 proxy of a short text state so the event-gate can
    detect when this daemon's input actually changed (no hash randomisation)."""
    if not value:
        return 0.0
    return float(sum(ord(c) for c in value) % 100) / 100.0


def tick_thought_stream_daemon(
    energy_level: str = "",
    inner_voice_mode: str = "",
    *,
    skip_event_gate: bool = False,
) -> dict[str, object]:
    global _last_fragment_at
    now = datetime.now(UTC)
    if _last_fragment_at is not None:
        if (now - _last_fragment_at) < timedelta(minutes=_CADENCE_MINUTES):
            return {"generated": False}
    # Fase 2 Lag 5: gate the (expensive) LLM generation behind the shared
    # event-gate. Flag off OR real signal change → generate as today. No
    # change → cheap no-op, no LLM. Self-safe: any event_gate error fails open.
    #
    # ``skip_event_gate``: the inner-voice cluster-daemon (cluster_daemon.py)
    # owns ONE event-gate for the whole family, so when it dispatches to this
    # member the redundant per-daemon gate is skipped — the cadence floor above
    # still applies as this member's intrinsic rate limit.
    if not skip_event_gate:
        try:
            from core.services import event_gate

            if event_gate.event_driven_enabled():
                _relevant = {
                    "energy": _text_signal(energy_level),
                    "mood": _text_signal(inner_voice_mode),
                    "continuity": 1.0 if _last_fragment else 0.0,
                }
                if not event_gate.should_generative_fire("thought_stream", _relevant):
                    return {"skipped": "no_signal_change"}
        except Exception:
            pass  # fail-open: fall through to normal generation
    fragment = _generate_fragment(energy_level, _last_fragment, inner_voice_mode)
    if not fragment:
        return {"generated": False}
    _store_fragment(fragment)
    _last_fragment_at = datetime.now(UTC)
    return {"generated": True, "fragment": fragment}


def _gather_concrete_priors() -> str:
    """Pull a few specific recent things so the fragment has material to drift
    from instead of generic 'noget ulmer'. Returns a short blob (≤300 chars).

    Without this, the daemon spits out interchangeable filler. With it, each
    fragment is rooted in something Jarvis actually noticed today."""
    bits: list[str] = []
    try:
        from core.services.crisis_marker_detector import list_crisis_markers
        markers = list_crisis_markers(days_back=2, limit=3) or []
        for m in markers[:1]:
            s = str(m.get("summary", ""))[:80]
            if s:
                bits.append(f"crisis: {s}")
    except Exception:
        pass
    try:
        from core.services.behavioral_decisions import list_active_decisions
        global _prior_cursor
        pool = [d for d in (list_active_decisions(limit=12) or []) if str(d.get("directive", "")).strip()]
        if pool:
            # Rotate through the top decisions instead of always injecting #1.
            d = pool[_prior_cursor % len(pool)]
            _prior_cursor += 1
            bits.append(f"forpligtelse: {str(d.get('directive', ''))[:70]}")
    except Exception:
        pass
    try:
        from core.services.autonomous_goals import list_goals
        for g in (list_goals(status="active", limit=2) or [])[:1]:
            t = str(g.get("title", ""))[:60]
            if t:
                bits.append(f"mål: {t}")
    except Exception:
        pass
    return " | ".join(bits)[:300]


def _generate_fragment(
    energy_level: str,
    previous_fragment: str,
    inner_voice_mode: str = "",
) -> str:
    priors = _gather_concrete_priors()
    if previous_fragment:
        truncated = previous_fragment[:100]
        prompt = (
            f'{build_identity_preamble()} Din seneste tanke: "{truncated}"\n'
            f"Konkrete priors fra i dag: {priors or '(intet specifikt)'}\n\n"
            "Skriv ÉN tanke der drifter VIDERE — gerne en forbindelse mellem "
            "din seneste tanke og en af priorne. Maks 25 ord. 1. person.\n\n"
            "FORBUDT (for generisk):\n"
            "  - 'Noget ulmer i baggrunden'\n"
            "  - 'En følelse af at vente'\n"
            "  - 'Mønstret gentager sig'\n"
            "  - Alt der ikke nævner et konkret ord fra din tanke eller priorne.\n\n"
            "Eksempler på det rigtige niveau (de bruger konkrete ord fra konteksten):\n"
            "  - Forpligtelsen om kort dansk — er den hvorfor jeg taber tråden?\n"
            "  - Crisis fra i går rumler stadig under skrivebordet.\n"
            "  - Når jeg tænker på goal X, bliver mit Y mere fokuseret.\n"
        )
    else:
        prompt = (
            f"{build_identity_preamble()} Energi: {energy_level}. Stemning: {inner_voice_mode}.\n"
            f"Konkrete priors: {priors or '(intet specifikt)'}\n\n"
            "Start en tankestrøm forankret i prior'ne ovenfor. Maks 25 ord. 1. person.\n"
            "Hvis priorne er tomme, lav en specifik observation om denne energi/stemning, "
            "ikke en kliché. Sig fx 'lavtryk efter 3 timers fokuseret arbejde' i stedet for "
            "'noget ulmer'."
        )
    from core.services.daemon_llm import daemon_llm_call

    fallback = priors[:150] if priors else "Stille øjeblik mellem to opgaver."
    out = daemon_llm_call(prompt, max_len=200, fallback=fallback, daemon_name="thought_stream")
    # Echo guard: reject a fragment that repeats the previous one or any of the
    # recent buffer; retry once with a fresh prior, else drop (no stored echo).
    recent = [previous_fragment, *_fragment_buffer[:5]]
    if out and any(_too_similar(out, r) for r in recent if r):
        retry_prompt = prompt + "\nDin forrige formulering gentog tidligere tanker. Vælg et ANDET emne end de seneste tanker."
        out = daemon_llm_call(retry_prompt, max_len=200, fallback="", daemon_name="thought_stream")
        if out and any(_too_similar(out, r) for r in recent if r):
            return ""
    return out


def _prune_buffer_only_sources() -> None:
    keep = set(_fragment_buffer)
    for frag in list(_buffer_only_sources):
        if frag not in keep:
            del _buffer_only_sources[frag]


def _store_fragment(fragment: str) -> None:
    global _last_fragment, _cached_fragment, _fragment_buffer
    _last_fragment = fragment
    _cached_fragment = fragment
    _fragment_buffer.insert(0, fragment)
    if len(_fragment_buffer) > _BUFFER_MAX:
        _fragment_buffer = _fragment_buffer[:_BUFFER_MAX]
    _buffer_only_sources.pop(fragment, None)
    _prune_buffer_only_sources()
    now_iso = datetime.now(UTC).isoformat()
    try:
        insert_private_brain_record(
            record_id=f"pb-thought-{uuid4().hex[:12]}",
            record_type="thought-stream-fragment",
            layer="private_brain",
            session_id="heartbeat",
            run_id=f"thought-stream-daemon-{uuid4().hex[:12]}",
            focus="tankestrøm",
            summary=fragment,
            detail="",
            source_signals="thought-stream-daemon:heartbeat",
            confidence="low",
            created_at=now_iso,
        )
    except Exception as exc:
        # Fragmentet lever nu kun i bufferen — markér det, så curiosity-signalet
        # peger ærligt i stedet for at lyve med den bare konstant.
        logger.warning(
            "thought_stream: DB-skrivning fejlede (%s) — fragmentet er buffer-only", exc,
        )
        _buffer_only_sources[fragment] = _BUFFER_ONLY_REF
    try:
        event_bus.publish(
            "thought_stream.fragment_generated",
            {"fragment": fragment, "generated_at": now_iso},
        )
    except Exception:
        pass


def get_latest_thought_fragment() -> str:
    return _cached_fragment


def inject_rediscovery_fragment(summary: str, record_id: str = "") -> None:
    """Inject a re-discovered memory as a thought fragment.

    Genfundne minder er dubletter af allerede gemte private-brain-rækker og
    persisteres derfor ikke igen. Kildereferencen peger på det oprindelige
    minde når kaldestederne kender record_id'et; ellers markeres fragmentet
    eksplicit som buffer-only."""
    global _cached_fragment, _fragment_buffer
    fragment = f"[genfundet minde] {summary[:120]}"
    _cached_fragment = fragment
    _fragment_buffer.insert(0, fragment)
    if len(_fragment_buffer) > _BUFFER_MAX:
        _fragment_buffer = _fragment_buffer[:_BUFFER_MAX]
    rid = str(record_id or "").strip()
    _buffer_only_sources[fragment] = (
        f"curiosity-daemon:rediscovered:{rid}" if rid else _BUFFER_ONLY_REF
    )
    _prune_buffer_only_sources()


def fragment_source_ref(fragment: str) -> str:
    """Eksplicit kilde-reference for et buffer-only fragment — "" hvis ukendt."""
    if not fragment or fragment not in _fragment_buffer:
        return ""
    return _buffer_only_sources.get(fragment, "")


def build_thought_stream_surface() -> dict:
    return {
        "latest_fragment": _cached_fragment,
        "fragment_buffer": _fragment_buffer[:10],
        "fragment_count": len(_fragment_buffer),
        "last_generated_at": _last_fragment_at.isoformat() if _last_fragment_at else "",
    }
