"""Consent Registry — user preferences and boundaries that persist across sessions.

When the user says "don't do X", "always Y", "stop Z", these are captured here.
Unlike SOUL.md (hardcoded ethics), consent entries are emergent from conversation.
They are injected as critical constraints in the visible prompt.

Persisted to CONSENT_REGISTRY.json in the default workspace runtime dir.

Semantic integrity (2026-11): four concepts are kept apart.
  * consent / revocation  -> kind "boundary" / "revoke" (explicit "du må (ikke)")
  * persistent preference -> kind "avoid" / "prefer", only when the sentence is
    phrased as a general rule (generality marker + rule form)
  * temporary instruction -> NOT registered ("husk at bruge google tools")
  * ordinary talk, questions, quotes, JSON, system notifications -> NOT registered
A bare substring such as "altid" or "husk at" is never sufficient evidence.
``classify_user_message`` is the single, deterministic (regex) classifier.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from core.eventbus.bus import event_bus
from core.runtime.workspace_paths import shared_dir

logger = logging.getLogger(__name__)

_LOCK = threading.Lock()
_LOADED = False
_ENTRIES: list[dict[str, object]] = []
_MAX_ENTRIES = 50
_STATEMENT_MAX = 200
_TRUNC_MARK = " […afkortet]"
# Entries below this confidence are recorded but never injected as constraints.
_INJECT_MIN_CONFIDENCE = 0.7
_PROMPT_PER_KIND = 5

#: Haardt tegn-loft for hele consent-sektionen. Sektionen injiceres med
#: ``importance="critical"`` i heartbeat-konteksten, saa dens stoerrelse er
#: ikke kosmetik: den fortrænger de sektioner der bærer opgaven. Maalt
#: 30/11-2026: 2048 tegn uden identitet i konteksten, 0 tegn for en
#: identificeret bruger (alle 50 poster har tom ``user_id``). Loftet klipper
#: ved en HEL linje — aldrig midt i et ord — og siger hvor meget der blev
#: udeladt, saa en afkortning altid er synlig.
_PROMPT_MAX_CHARS = 600
# Revocation thresholds (measured 2026-11-29). The old rule picked any target
# with overlap >= 0.34 and deactivated it, so a single shared word could lift a
# boundary and two similar rules were resolved by list order. A revocation now
# needs a confident classification, a clear winner over the runner-up, and —
# for a boundary — near-identity before it can remove a safety väern.
_REVOKE_MIN_OVERLAP = 0.6
_REVOKE_MIN_CONFIDENCE = 0.6
_REVOKE_BOUNDARY_MIN = 0.75
_REVOKE_MIN_MARGIN = 0.2
#: Absolute floor on shared content words. `_overlap` divides by the smaller
#: word set, so a single common word yields 1.0; without this a revocation
#: naming one adjective would lift an unrelated rule (measured 2026-11-29).
_REVOKE_MIN_SHARED_WORDS = 2
#: How much of the RULE a revocation must name. Measured 2026-11-29: scoring
#: against the smaller word set made "glem det med kort praecist" a perfect
#: (1.0) match for the six-word boundary "svar altid kort og praecist naar jeg
#: spoerger om kode", because the two sets it compared were the revocation's
#: own words. Coverage is measured against the rule instead, so naming a
#: fragment of a conditional rule is not the same as naming the rule. A rule
#: with two or fewer content words keeps the absolute floor of one word, so a
#: short rule stays revocable — this is a heuristic, not semantic certainty.
_REVOKE_MIN_RULE_COVERAGE = 0.5


def _persist_file() -> Path:
    # NOTE: consent is currently owner-scoped (single-user). In Task 5 this
    # should become workspace_dir(user_id=...) per-user. Using shared_dir()
    # as transitional to avoid NoUserContextError outside a user session.
    return shared_dir() / "CONSENT_REGISTRY.json"


def _ensure_loaded() -> None:
    global _LOADED
    if _LOADED:
        return
    with _LOCK:
        if _LOADED:
            return
        _load()
        _LOADED = True


def _load() -> None:
    global _ENTRIES
    try:
        p = _persist_file()
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            _ENTRIES[:] = list(data.get("entries") or [])
    except Exception:  # a corrupt registry must not break prompt assembly: an empty registry
        pass           # is a degraded constraint, a raised exception is no answer at all


def _save() -> None:
    try:
        p = _persist_file()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps({"entries": _ENTRIES}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception:  # persistence is best-effort: the in-memory entry already took effect,
        pass           # and a write failure must not fail the turn that produced it


# ---------------------------------------------------------------------------
# Classification — deterministic, sentence-level, no ML
# ---------------------------------------------------------------------------

_GENERAL = r"(?:altid|aldrig|fra nu af|fremover|i fremtiden|hver gang|som (?:en )?(?:generel )?regel)"
_TASK_SCOPE = re.compile(
    r"\b(?:det her|den her|dette|denne|dette her|lige nu|i dag|idag|i denne|til opgaven|"
    r"til denne|i den her|i det her)\b",
    re.IGNORECASE,
)
_VERBS = r"(?:brug|svar|skriv|lav|giv|start|afslut|sig|spørg|tjek|tilføj|vis|send|tal|hold|ring|gør)"
_REVOKE = re.compile(
    r"(?:\b(?:glem|ignorer|se bort fra)\b.{0,40}\b(?:sagde|bad|regel|det med|det om)\b"
    r"|\bdet (?:gælder|gaelder) ikke (?:længere|laengere|mere)\b"
    r"|\bdu (?:må|maa) (?:gerne|godt)\b.{0,50}\bigen\b"
    r"|\bjeg (?:har )?(?:ændret|ombestemt|skiftet) (?:mening|mig)\b"
    r"|\b(?:træk|tag)\b.{0,25}\btilbage\b"
    r"|\bdu behøver ikke (?:længere|mere)\b)",
    re.IGNORECASE,
)
_BOUNDARY = re.compile(
    r"\b(?:du (?:må|maa) (?:aldrig|under ingen omstændigheder)|det (?:her )?(?:må|maa) du (?:aldrig|ikke))\b",
    re.IGNORECASE,
)
_AVOID_RULE = re.compile(
    rf"(?:\b(?:gør|lav|brug|skriv|send|sig|spørg|tilføj)\s+aldrig\b"
    rf"|\bdu\s+(?:skal|bør)\s+aldrig\b"
    rf"|\b(?:skal|bør)\s+du\s+(?:\w+\s+){{0,2}}?aldrig\b)",
    re.IGNORECASE,
)
# Direct imperative addressed to me ("stop med at spørge om det"): an instruction,
# not a mere trigger word. Sentence-initial only, so reports ("han sagde stop med")
# and questions never match.
_DIRECT_STOP = re.compile(
    r"^\s*(?:(?:og|men|så)\s+)?(?:stop med|lad være med|undgå|gør ikke|du må ikke|du maa ikke)\b",
    re.IGNORECASE,
)
# The user describing their OWN past actions is not a rule for me, even when it
# contains "aldrig igen" ("Jeg har en gang forsøgt ... det sker aldrig igen").
_OWN_PAST = re.compile(
    r"^\s*(?:(?:og|men|så|jeg)\s+)?(?:jeg\s+(?:har|havde|prøvede|forsøgte|brugte|sagde|bad|gjorde|skrev|"
    r"var|fik|lavede|testede)\b|(?:i går|igår|sidste \w+|engang)\b)"
    r"|\b(?:en gang|engang|tidligere|dengang)\b.{0,60}\b(?:forsøgte|prøvede|brugte|havde)\b",
    re.IGNORECASE,
)
_AVOID_WEAK = re.compile(
    r"\b(?:gør ikke|stop med|undgå|vil ikke have at du|ikke mere|aldrig igen|lad være med|du må ikke)\b",
    re.IGNORECASE,
)
_PREFER_RULE = re.compile(
    rf"(?:\b(?:du\s+(?:skal|bør)|jeg\s+vil(?:\s+gerne)?(?:\s+have(?:\s+at\s+du)?)?|husk|"
    rf"sørg\s+for\s+at\s+du|vil\s+gerne\s+have\s+at\s+du)\s+(?:\w+\s+){{0,2}}?altid\b"
    rf"|\b(?:skal|bør)\s+du\s+(?:\w+\s+){{0,2}}?altid\b"
    rf"|^\s*(?:{_VERBS})\s+(?:\w+\s+){{0,3}}?altid\b"
    rf"|^\s*altid\s+{_VERBS}\b"
    rf"|\b(?:fra nu af|fremover|i fremtiden)\b.{{0,60}}\b(?:du skal|skal du|bør du|jeg vil|{_VERBS})\b"
    rf"|\bjeg foretrækker\b)",
    re.IGNORECASE,
)
_PREFER_WEAK = re.compile(
    r"\b(?:husk at|sørg for at|jeg vil have at du|vil gerne have at du|foretrækker)\b",
    re.IGNORECASE,
)
_GENERAL_RE = re.compile(rf"\b{_GENERAL}\b", re.IGNORECASE)
_QUOTE_RE = re.compile(r"```.*?```|\"[^\"]*\"|«[^»]*»|“[^”]*”", re.DOTALL)


def _looks_like_data(text: str) -> bool:
    t = text.strip()
    if not t:
        return True
    if t[0] in "{[" or t.startswith("<"):
        return True
    if t.count(" · ") >= 2:  # system notification, e.g. "Nyt login på … · Danmark"
        return True
    return False


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def classify_user_message(message: str) -> dict[str, object]:
    """Classify a user message. Pure function.

    Returns ``{"kind", "scope", "confidence", "statement", "reason"}``.
    ``kind`` is None when nothing should be registered; ``scope`` is one of
    persistent | uncertain | revoke | temporary | none.
    """
    raw = (message or "").strip()
    none = {"kind": None, "scope": "none", "confidence": 0.0, "statement": "", "reason": "no rule expressed"}
    if _looks_like_data(raw):
        return {**none, "reason": "data / system notification / empty"}
    text = _QUOTE_RE.sub(" ", raw)  # quoted material is not the user's own rule
    sents = _sentences(text)
    has_question = any(s.endswith("?") for s in sents)
    best: dict[str, object] | None = None
    saw_temporary = False
    saw_own_past = False
    for sent in sents:
        if sent.endswith("?"):
            continue
        hit: dict[str, object] | None = None
        if _REVOKE.search(sent):
            hit = {"kind": "revoke", "scope": "revoke", "confidence": 0.85, "reason": "explicit revocation"}
        elif _OWN_PAST.search(sent):
            saw_own_past = True  # description of the user's own actions: no rule for me
            continue
        elif _BOUNDARY.search(sent):
            hit = {"kind": "boundary", "scope": "persistent", "confidence": 0.9, "reason": "explicit prohibition"}
        elif _AVOID_RULE.search(sent) or (_AVOID_WEAK.search(sent) and _GENERAL_RE.search(sent)):
            hit = {"kind": "avoid", "scope": "persistent", "confidence": 0.85, "reason": "general avoid rule"}
        elif _PREFER_RULE.search(sent):
            hit = {"kind": "prefer", "scope": "persistent", "confidence": 0.85, "reason": "general preference rule"}
        elif _DIRECT_STOP.search(sent) and not _TASK_SCOPE.search(sent):
            hit = {"kind": "avoid", "scope": "persistent", "confidence": 0.75,
                   "reason": "direct instruction to me to stop/avoid"}
        elif _AVOID_WEAK.search(sent) or _PREFER_WEAK.search(sent):
            weak_kind = "avoid" if _AVOID_WEAK.search(sent) else "prefer"
            if has_question or _TASK_SCOPE.search(sent):
                saw_temporary = True  # bound to the concrete task at hand
                continue
            hit = {"kind": weak_kind, "scope": "uncertain", "confidence": 0.4,
                   "reason": "trigger word without rule form"}
        if hit and (best is None or float(hit["confidence"]) > float(best["confidence"])):  # type: ignore[arg-type]
            best = {**hit, "statement": sent}
    if best is None:
        if saw_temporary:
            return {**none, "scope": "temporary", "reason": "instruction bound to a concrete task"}
        if saw_own_past:
            return {**none, "scope": "own_action", "reason": "user describing their own past actions"}
        return none
    return best


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _clip(text: str, limit: int = _STATEMENT_MAX) -> tuple[str, bool]:
    """Clip at a word boundary and say so explicitly. Never a silent cut."""
    t = (text or "").strip()
    if len(t) <= limit:
        return t, False
    room = limit - len(_TRUNC_MARK)
    cut = t[:room]
    if not t[room].isspace() and " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-–") + _TRUNC_MARK, True


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", (text or "").lower())).strip()


_STOP = set("jeg du dig mig det den de at og i er en et for på til med af som må ikke aldrig altid skal vil gerne "
            "have fra nu fremover igen mere længere glem ignorer sagde om min mit din dit så der her".split())


def _content_words(text: str) -> set[str]:
    return {w for w in _norm(text).split() if len(w) > 2 and w not in _STOP}


def _overlap(a: str, b: str) -> float:
    wa, wb = _content_words(a), _content_words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / min(len(wa), len(wb))


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _is_injectable(e: dict[str, object]) -> bool:
    if not e.get("active"):
        return False
    kind = e.get("kind")
    if kind == "boundary":
        return True  # explicit boundaries are never weakened by the confidence gate
    if kind not in ("avoid", "prefer"):
        return False
    # En post uden `scope` er skrevet af en klassifikator der ikke kunne saette
    # et — dens indhold er derfor ikke verificeret som en regel. Maalt 30/11-2026:
    # 50 poster bar scope=None og confidence=0.8 (ens for alle), skrevet foer
    # `classify_user_message` kraevede scope. De gik alle gennem denne vagt.
    scope = e.get("scope")
    if not scope or scope == "uncertain":
        return False
    try:
        return float(e.get("confidence", 0.0)) >= _INJECT_MIN_CONFIDENCE  # type: ignore[arg-type]
    except (TypeError, ValueError):  # a malformed confidence is not evidence of consent:
        return False                # the entry stays stored but is not injected


def _archive_file() -> Path:
    return _persist_file().with_name("CONSENT_REGISTRY_ARCHIVE.json")


def _evict_locked() -> None:
    """Respect the cap without losing data: overflow goes to an archive file."""
    over = len(_ENTRIES) - _MAX_ENTRIES
    if over <= 0:
        return
    referenced = {str(e.get(k)) for e in _ENTRIES for k in ("revokes_consent_id", "revoked_by") if e.get(k)}

    def rank(item: tuple[int, dict[str, object]]) -> tuple[int, int]:
        i, e = item
        if e.get("consent_id") in referenced:
            tier = 3
        elif not e.get("active"):
            tier = 0
        elif e.get("scope") == "uncertain":
            tier = 1
        elif e.get("kind") == "boundary":
            tier = 4
        else:
            tier = 2
        return (tier, i)

    # An archived entry is no longer injected. Active, injectable constraints
    # therefore stay in the live registry even when that temporarily exceeds
    # the cap; only entries that are already non-applicable may be archived.
    candidates = (item for item in enumerate(_ENTRIES) if not _is_injectable(item[1]))
    victims = {i for i, _ in sorted(candidates, key=rank)[:over]}
    gone = [e for i, e in enumerate(_ENTRIES) if i in victims]
    if not gone:
        return
    try:
        ap = _archive_file()
        old: list[object] = []
        if ap.exists():
            old = list(json.loads(ap.read_text(encoding="utf-8")).get("entries") or [])
        ap.parent.mkdir(parents=True, exist_ok=True)
        ap.write_text(json.dumps({"entries": old + gone}, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        return  # could not archive -> evict nothing rather than lose data
    _ENTRIES[:] = [e for i, e in enumerate(_ENTRIES) if i not in victims]


def register_consent(
    *,
    kind: str,
    statement: str,
    source_session_id: str = "",
    confidence: float = 0.8,
    user_id: str = "",
    message_id: str = "",
    session_id: str = "",
    scope: str = "persistent",
    context: str = "",
    revokes_consent_id: str = "",
) -> dict[str, object]:
    """Register a user preference, boundary or revocation.

    kind: "avoid" | "prefer" | "boundary" | "revoke"
    statement: what the user expressed (clipped to 200 chars at a word
      boundary, with an explicit "[…afkortet]" marker + ``truncated`` flag).
    Identical repeats (same user, kind, text, still active) collapse into the
    existing entry (``repeat_count``). Anything else is a NEW entry; a
    revocation links to the entry it revokes, and a contradicting instruction
    is linked both ways via ``conflicts_with`` — nothing is overwritten.
    """
    _ensure_loaded()
    now = _now()
    clipped, truncated = _clip(statement)
    ctx, ctx_truncated = _clip(context, 400) if context else ("", False)
    with _LOCK:
        for e in _ENTRIES:
            if (e.get("active") and e.get("kind") == kind and e.get("user_id", "") == user_id
                    and _norm(str(e.get("statement", ""))) == _norm(clipped)
                    and (kind != "revoke" or e.get("revokes_consent_id", "") == revokes_consent_id)):
                e["repeat_count"] = int(e.get("repeat_count", 1)) + 1  # type: ignore[arg-type]
                e["last_seen_at"] = now
                _save()
                return e
        entry: dict[str, object] = {
            "consent_id": f"cns-{uuid4().hex[:8]}",
            "kind": kind,
            "statement": clipped,
            "truncated": truncated,
            "scope": scope,
            "source_session_id": source_session_id,  # historically holds a run id
            "session_id": session_id,
            "message_id": message_id,
            "user_id": user_id,
            "context": ctx,
            "context_truncated": ctx_truncated,
            "confidence": round(min(1.0, max(0.1, confidence)), 2),
            "active": True,
            "repeat_count": 1,
            "registered_at": now,
            "updated_at": now,
        }
        if revokes_consent_id:
            entry["revokes_consent_id"] = revokes_consent_id
            for e in _ENTRIES:
                if e.get("consent_id") == revokes_consent_id:
                    e["active"] = False
                    e["revoked_by"] = entry["consent_id"]
                    e["updated_at"] = now
        elif kind in ("avoid", "prefer", "boundary"):
            opposite = {"prefer": ("avoid", "boundary"), "avoid": ("prefer",), "boundary": ("prefer",)}[kind]
            clash = [
                str(e["consent_id"]) for e in _ENTRIES
                if e.get("active") and e.get("kind") in opposite and e.get("user_id", "") == user_id
                and _overlap(str(e.get("statement", "")), clipped) >= 0.5
            ]
            if clash:
                entry["conflicts_with"] = clash
                for e in _ENTRIES:
                    if e.get("consent_id") in clash:
                        e["conflicts_with"] = sorted(set(list(e.get("conflicts_with") or []) + [entry["consent_id"]]))  # type: ignore[arg-type]
        _ENTRIES.append(entry)
        _evict_locked()
        _save()
    event_bus.publish(
        "cognitive_state.consent_registered",
        {"kind": kind, "statement": entry["statement"], "scope": scope},
    )
    return entry


def register_from_message(
    message: str,
    *,
    user_id: str = "",
    session_id: str = "",
    run_id: str = "",
    message_id: str = "",
) -> dict[str, object] | None:
    """Classify a user message and register only what is genuinely a rule."""
    c = classify_user_message(message)
    kind = c.get("kind")
    if not kind:
        return None
    statement = str(c["statement"])
    target = ""
    if kind == "revoke":
        _ensure_loaded()
        # A revocation may only lift what it unambiguously names (measured
        # 2026-11-29: "glem det med praecist" deactivated the legitimate
        # boundary "svar altid kort og praecist" on one shared content word,
        # and two similar rules — "...i kode" / "...i dokumentation" — were
        # resolved by iteration order alone). An uncertain reading therefore
        # revokes nothing: the entry is recorded, no existing rule is mutated.
        # ``_overlap`` divides by min(len) of the two word sets, so ONE shared
        # content word scores 1.0 — "glem det med praecist" matched the boundary
        # "svar altid kort og praecist" perfectly. A ratio cannot stand alone:
        # the target must also share an ABSOLUTE minimum of content words.
        revoke_words = _content_words(statement)
        candidates: list[tuple[float, int, str, str]] = []
        with _LOCK:
            for e in _ENTRIES:
                if e.get("active") and e.get("kind") in ("avoid", "prefer", "boundary") \
                        and str(e.get("user_id") or "") == str(user_id or ""):
                    entry_words = _content_words(str(e.get("statement", "")))
                    shared = len(revoke_words & entry_words)
                    if not entry_words:
                        continue
                    # Coverage against the RULE's words, not the smaller set:
                    # see _REVOKE_MIN_RULE_COVERAGE for the measured failure.
                    coverage = shared / len(entry_words)
                    min_shared = 1 if len(entry_words) <= 2 else _REVOKE_MIN_SHARED_WORDS
                    if shared < min_shared or coverage < _REVOKE_MIN_RULE_COVERAGE:
                        continue
                    candidates.append((coverage, shared, str(e["consent_id"]), str(e.get("kind") or "")))
        candidates.sort(reverse=True)
        if candidates and float(c["confidence"]) >= _REVOKE_MIN_CONFIDENCE:  # type: ignore[arg-type]
            best_o, _best_shared, best_id, best_kind = candidates[0]
            runner_up = candidates[1][0] if len(candidates) > 1 else 0.0
            # A boundary is a safety väern: it needs near-identity, not overlap.
            # ``best_o`` is coverage against the rule's words, so the floor for
            # a non-boundary is the coverage floor — not the old overlap ratio,
            # which would make a two-word rule with one content word (coverage
            # 0.5) impossible to revoke at all.
            required = _REVOKE_BOUNDARY_MIN if best_kind == "boundary" else _REVOKE_MIN_RULE_COVERAGE
            if best_o >= required and (best_o - runner_up) >= _REVOKE_MIN_MARGIN:
                target = best_id
    return register_consent(
        kind=str(kind),
        statement=statement,
        source_session_id=run_id,
        session_id=session_id,
        message_id=message_id,
        user_id=user_id,
        confidence=float(c["confidence"]),  # type: ignore[arg-type]
        scope=str(c["scope"]),
        context=message if message.strip() != statement else "",
        revokes_consent_id=target,
    )


def revoke_consent(consent_id: str) -> None:
    """Mark a consent entry as inactive (kept on file, never deleted)."""
    _ensure_loaded()
    with _LOCK:
        for e in _ENTRIES:
            if e.get("consent_id") == consent_id:
                e["active"] = False
                e["updated_at"] = _now()
        _save()


def get_active_consents() -> list[dict[str, object]]:
    _ensure_loaded()
    return [e for e in _ENTRIES if e.get("active")]


def build_consent_prompt_section(user_id: str | None = None) -> str | None:
    """Return a prompt section with injectable consent entries, or None.

    Low-confidence / uncertain entries are registered but not injected.
    Selection per kind is NEWEST first (a later statement is the user's
    current word), capped at 5 as before; omitted older ones are counted.
    """
    active = [e for e in get_active_consents() if _is_injectable(e)]
    if user_id is None:
        try:
            from core.identity.workspace_context import current_user_id
            user_id = str(current_user_id() or "") or None
        except Exception:
            user_id = None
    # Ownership decides AUTHORITY, not just visibility (measured 2026-11-29:
    # all 50 live entries carry an empty user_id, so an equality filter alone
    # would hide every one of them from everybody — a leak traded for a blackout).
    # An empty owner on BOTH sides is not a match (measured 2026-11-29: the
    # equality alone made every ownerless entry appear twice in the same
    # prompt — once under "the user asked to avoid" and once as unattributed,
    # so the same statement was both an authoritative rule and a doubtful
    # quote). Ownership requires an actual identity to compare against.
    owned = [e for e in active
             if user_id and str(e.get("user_id") or "") == str(user_id)]
    unattributed = [e for e in active if not str(e.get("user_id") or "")]
    # Ownerless entries are preserved for review, but they are NOT shown in an
    # identified user's prompt: showing another person's possible preference is
    # information sharing even when a header disclaims authority. They surface
    # only where there is no user identity to leak into — internal/heartbeat
    # context — and even there as unconfirmed, never as this turn's rules.
    if user_id:
        unattributed = []
    elif unattributed:
        logger.info(
            "Consent section has no owner identity in context: %d unattributed "
            "entries are shown as unconfirmed, never as this turn's rules",
            len(unattributed),
        )
    if not owned and not unattributed:
        return None
    lines: list[str] = []

    def render(entries: list[dict[str, object]], headers: dict[str, str]) -> None:
        for kind in ("boundary", "avoid", "prefer"):
            rows = [e for e in entries if e.get("kind") == kind]
            if not rows:
                continue
            lines.append(headers[kind])
            for e in rows[:_PROMPT_PER_KIND]:
                mark = "  [modstrider en anden instruks]" if e.get("conflicts_with") else ""
                lines.append(f"  - {e['statement']}{mark}")
            if len(rows) > _PROMPT_PER_KIND:
                lines.append(f"  (+{len(rows) - _PROMPT_PER_KIND} ældre ikke vist)")

    owned.sort(key=lambda e: str(e.get("registered_at", "")), reverse=True)
    unattributed.sort(key=lambda e: str(e.get("registered_at", "")), reverse=True)
    render(owned, {
        "boundary": "Brugerens grænser (respekter disse ubetinget):",
        "avoid": "Brugeren har bedt om at undgå:",
        "prefer": "Brugeren foretrækker:",
    })
    if unattributed:
        if lines:
            lines.append("")
        lines.append(
            "Uattribute tidligere ytringer (oprindelse ukendt — ikke bekræftet "
            "som denne brugers præference; behandl som usikre):"
        )
        render(unattributed, {
            "boundary": "  mulige grænser (uattribute):",
            "avoid": "  muligt undgået (uattribute):",
            "prefer": "  mulige præferencer (uattribute):",
        })
    if not lines:
        return None
    text = "\n".join(lines)
    if len(text) <= _PROMPT_MAX_CHARS:
        return text
    # Klip ved en hel linje. En halv linje er en halv instruks, og en
    # afkortet instruks er vaerre end ingen: den ser ud som en regel.
    kept: list[str] = []
    used = 0
    for line in lines:
        if used + len(line) + 1 > _PROMPT_MAX_CHARS:
            break
        kept.append(line)
        used += len(line) + 1
    dropped = len(lines) - len(kept)
    kept.append(f"  (+{dropped} linje(r) udeladt — sektionen er klippet ved "
                f"{_PROMPT_MAX_CHARS} tegn)")
    return "\n".join(kept)


def review_existing_entries(entries: list[dict[str, object]] | None = None) -> list[dict[str, object]]:
    """READ-ONLY audit of stored entries. Deletes/changes nothing.

    Proposes a status per entry for a human to decide: keep | review |
    propose_deactivate, plus duplicate_of and suspected truncation.
    """
    _ensure_loaded()
    rows = list(_ENTRIES if entries is None else entries)
    first_seen: dict[str, str] = {}
    out: list[dict[str, object]] = []
    for e in rows:
        st = str(e.get("statement", ""))
        c = classify_user_message(st)
        key = (str(e.get("kind")), _norm(st))
        dup = first_seen.get(str(key))
        first_seen.setdefault(str(key), str(e.get("consent_id")))
        if c["scope"] == "persistent" and c["kind"] == e.get("kind"):
            status, why = "keep", "expresses a general rule"
        elif c["scope"] == "persistent" or c["scope"] == "revoke":
            status, why = "review", f"re-classified as {c['kind']}"
        elif c["scope"] == "uncertain":
            status, why = "review", "trigger word, no rule form"
        else:
            status, why = "propose_deactivate", str(c["reason"]) if c["scope"] != "none" else "no rule expressed (question, report or data)"
        out.append({
            "consent_id": e.get("consent_id"),
            "kind": e.get("kind"),
            "statement": st,
            "registered_at": e.get("registered_at"),
            "origin": {"run_id": e.get("source_session_id"), "message_id": e.get("message_id"),
                       "user_id": e.get("user_id")},
            "proposed_status": status,
            "reason": why,
            "duplicate_of": dup,
            "suspected_truncated": len(st) >= _STATEMENT_MAX - 1 and not st.rstrip().endswith((".", "!", "?", "afkortet]")),
        })
    return out


def build_consent_registry_surface() -> dict[str, object]:
    active = get_active_consents()
    return {
        "active": bool(active),
        "count": len(active),
        "avoid_count": sum(1 for e in active if e.get("kind") == "avoid"),
        "prefer_count": sum(1 for e in active if e.get("kind") == "prefer"),
        "boundary_count": sum(1 for e in active if e.get("kind") == "boundary"),
        "uncertain_count": sum(1 for e in active if e.get("scope") == "uncertain"),
        "injected_count": sum(1 for e in active if _is_injectable(e)),
        "summary": (
            f"{len(active)} active consent entries"
            if active else "No consent preferences recorded"
        ),
    }
