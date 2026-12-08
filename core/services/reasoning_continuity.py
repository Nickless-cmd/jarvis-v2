"""Reasoning-kontinuitet gennem et forloeb — ét sted, ikke tre kopier.

## Hvorfor modulet findes

DeepSeek thinking-mode afviser en request med HTTP 400 hvis en tidligere
assistant-tur mangler ``reasoning_content``. Tre steder i koden udfyldte
derfor feltet med en placeholder, hver med sin egen streng og hver uden at
sige til nogen at der var sket et tab.

MN-004 (Bjoern 8/12-2026) kraever at kontinuitet er en TILSTAND der kan
aflaeses, ikke en antagelse.

## Hvad den foerste version gjorde forkert (maalt 9/12-2026)

Den klassificerede ethvert ikke-tomt ``reasoning_content`` som ``preserved``.
Det gav to fejl der begge gjorde tilstanden vaerdiloes:

1. En placeholder indsat i ét gennemloeb blev i det naeste laest som aegte
   reasoning — tabet forsvandt ved replay.
2. ``mark_translated`` skrev ``reasoning_translated``, som
   ``ensure_continuity`` aldrig laeste. En oversat tur blev derfor
   ``preserved``.

## Tilstanden er PROVENANCE, ikke feltets indhold

Hver assistant-tur baerer ``reasoning_provenance`` — en vedvarende markering
af hvad der faktisk skete med dens reasoning:

``preserved``   turen havde sit eget reasoning — intet blev erstattet.
``lost``        turen manglede det og fik en placeholder. Baandet er brudt.
``translated``  turen kom fra en ANDEN provider eller et andet protokol-lag
                (fx failover til Ollama). Baandet findes, men det er oversat.

Markeringen vinder ALTID over feltets indhold. En tur der én gang er ``lost``
bliver ikke ``preserved`` fordi en placeholder nu staar i feltet — praecis
den fejl den foerste version gjorde. Er markeringen vaek (fx fordi en
mellemregning byggede beskeden forfra), klassificeres der ud fra indholdet,
og en kendt placeholder er da et TAB — aldrig en bevarelse.

## Tilstanden overlever en DB-tur

Naar beskeden gaar gennem ``chat_messages`` og tilbage, er det eneste der
overlever ``reasoning_content`` selv. Derfor baerer HVER tilstand sin EGEN
placeholder-streng: teksten er markeringen. En ``translated``-tur bliver ikke
laest som ``lost`` blot fordi provenance-feltet ikke blev gemt.

## De tre tilfaelde der skal kunne skelnes

``manglende reasoning``          intet felt, ingen markering     -> lost
``kompatibilitets-placeholder``  kendt streng i feltet            -> lost
``faktisk protokoloversaettelse`` egen streng / ``translated=True`` -> translated

## Hvad modulet IKKE goer

Det skriver ikke til disk, kalder ikke netvaerket og aendrer ikke beskedernes
reasoning, ``signature`` eller ``tool_calls``. En placeholder indsaettes kun
hvor feltet er tomt eller allerede er en placeholder — aldrig oven paa et
aegte spor.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

from core.services import harness_profile as _hp
from core.services.harness_profile import HarnessProfile

#: Placeholder for en tur fra foer reasoning blev gemt.
LEGACY_PLACEHOLDER = (
    "[legacy turn — reasoning trace not preserved before "
    "reasoning_content persistence shipped]"
)

#: Placeholder for en tur i dette forloeb hvor traaden ikke blev fanget.
MISSING_PLACEHOLDER = (
    "[reasoning trace not captured for this turn — preserving "
    "field so deepseek thinking-mode accepts the request]"
)

#: Placeholder for en tur der kom gennem en protokoloversaettelse. Bevidst
#: FORSKELLIG fra ``MISSING_PLACEHOLDER``: teksten er den vedvarende
#: markering, saa tilstanden overlever en DB-tur uden et ekstra felt.
TRANSLATED_PLACEHOLDER = (
    "[reasoning trace translated from another provider or protocol — "
    "continuity preserved as translation, not as this model's own trace]"
)

PRESERVED = "preserved"
LOST = "lost"
TRANSLATED = "translated"

#: Feltet der baerer tilstanden gennem replay, retry og formattering.
PROVENANCE_KEY = "reasoning_provenance"

#: Aeldre markering; laeses stadig saa kode uden det nye felt virker.
LEGACY_TRANSLATED_KEY = "reasoning_translated"

_STATES = frozenset({PRESERVED, LOST, TRANSLATED})

#: Kendte placeholder-strenge. De er kompatibilitet, ikke reasoning.
PLACEHOLDERS = frozenset(
    {LEGACY_PLACEHOLDER, MISSING_PLACEHOLDER, TRANSLATED_PLACEHOLDER}
)

#: Hvilken tilstand en given placeholder baerer. Teksten ER markeringen.
_PLACEHOLDER_STATE = {
    LEGACY_PLACEHOLDER: LOST,
    MISSING_PLACEHOLDER: LOST,
    TRANSLATED_PLACEHOLDER: TRANSLATED,
}


@dataclass(slots=True)
class ContinuityReport:
    """Hvad der faktisk skete med reasoning-feltet i denne beskedliste."""

    preserved: int = 0
    lost: int = 0
    translated: int = 0
    #: Indeks i den returnerede liste for de ture der mistede traaden.
    lost_turns: list[int] = field(default_factory=list)
    #: Ture hvor markeringen og feltets indhold var uenige. Markeringen vandt.
    conflicts: list[int] = field(default_factory=list)
    #: True hvis HarnessProfile ikke kunne afgoere ``requires_reasoning_replay``.
    capability_unknown: bool = False
    #: ID paa den HarnessProfile der styrede beslutningen.
    profile_id: str = ""

    @property
    def state(self) -> str:
        """Den samlede tilstand: det vaerste der skete vinder.

        Raekkefoelgen er med vilje: et tabt baand kan ikke opvejes af at
        andre ture blev bevaret, og en oversaettelse er ikke et tab — men
        den er heller ikke en bevarelse.
        """
        if self.lost:
            return LOST
        if self.translated:
            return TRANSLATED
        return PRESERVED

    @property
    def complete(self) -> bool:
        """Er hver eneste assistant-tur baaret af sin egen taenkning?"""
        return self.lost == 0 and self.translated == 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "preserved": self.preserved,
            "lost": self.lost,
            "translated": self.translated,
            "lost_turns": list(self.lost_turns),
            "conflicts": list(self.conflicts),
            "complete": self.complete,
            "capability_unknown": self.capability_unknown,
            "profile_id": self.profile_id,
        }


def _thinking_block_info(message: Mapping[str, Any]) -> tuple[str, bool]:
    """Læs native Messages ``thinking``-blokke i ``message["content"]``.

    Returnerer ``(samlet_thinking_tekst, har_signeret_thinking_blok)`` så
    ``ensure_continuity`` kender ægte native ``{"type": "thinking", ...}``
    blokke (også når modellen returnerede en signeret men tom thinking-blok
    på et simpelt tool-kald) uden at overskrive dem med en placeholder.
    """
    content = message.get("content")
    if not isinstance(content, list):
        return "", False
    parts: list[str] = []
    has_signed_block = False
    for block in content:
        if not isinstance(block, Mapping) or block.get("type") != "thinking":
            continue
        t = str(block.get("thinking") or "").strip()
        if t:
            parts.append(t)
        if str(block.get("signature") or "").strip():
            has_signed_block = True
    return "\n".join(parts), has_signed_block


def _reasoning_of(message: Mapping[str, Any], *, extra_field: str = "") -> str:
    """Turens eget reasoning — alle kendte feltnavne (og profilens eget felt).

    ``reasoning_content`` er DeepSeeks navn; ``thinking`` er Ollamas og
    Anthropic Messages-blokkenes felt. En exchange serialiseret til Ollama
    baerer sit spor i ``thinking``, mens en Messages-besked kan baere det som
    ``{"type": "thinking", "thinking": ...}`` i ``content``. Uden alle tre
    former ville et aegte spor blive laest som et tab og faa en placeholder
    oven paa — praecis den transformation MN-004 forbyder.
    """
    fields: list[str] = []
    if extra_field and extra_field not in ("unknown", "none"):
        fields.append(extra_field)
    for felt in ("reasoning_content", "thinking"):
        if felt not in fields:
            fields.append(felt)
    for felt in fields:
        text = str(message.get(felt) or "").strip()
        if text:
            return text
    block_text, _ = _thinking_block_info(message)
    if block_text:
        return block_text
    return ""


def is_placeholder(text: str) -> bool:
    """Er teksten en kompatibilitets-placeholder frem for reasoning?"""
    return text.strip() in PLACEHOLDERS


def provenance_of(message: Mapping[str, Any]) -> str | None:
    """Den vedvarende markering, hvis den findes og er gyldig."""
    value = str(message.get(PROVENANCE_KEY) or "").strip().lower()
    return value if value in _STATES else None


def classify(message: Mapping[str, Any]) -> str:
    """Tilstanden for én assistant-tur — markeringen foerst, indholdet bagefter.

    Raekkefoelgen er selve vaernet: en ``lost``-tur hvis felt nu indeholder en
    placeholder bliver ALDRIG ``preserved``. Uden en markering er en kendt
    placeholder et tab, ikke en bevarelse — og en ``translated``-placeholder
    siger stadig ``translated`` fordi teksten baerer tilstanden.
    """
    marked = provenance_of(message)
    if marked is not None:
        return marked
    if message.get(LEGACY_TRANSLATED_KEY):
        return TRANSLATED
    text = _reasoning_of(message)
    if not text:
        _, has_signed = _thinking_block_info(message)
        if has_signed:
            return PRESERVED
        return LOST
    if is_placeholder(text):
        return _PLACEHOLDER_STATE.get(text, LOST)
    return PRESERVED


def ensure_continuity(
    messages: Iterable[Mapping[str, Any]],
    *,
    model: str = "",
    provider: str = "deepseek",
    translated: bool = False,
    profile: HarnessProfile | None = None,
    strict_unknown: bool = False,
) -> tuple[list[dict[str, Any]], ContinuityReport]:
    """Udfyld manglende reasoning-felt ud fra :class:`HarnessProfile`, saet provenance og rapportér.

    Capability-opslaget kommer fra ``profile`` (eller ``harness_profile.resolve``),
    aldrig fra en hardkodet provider-streng:
    - ``requires_reasoning_replay == "required"`` → haandhaever feltet angivet i
      ``profile.reasoning_field`` (typisk ``reasoning_content``).
    - ``requires_reasoning_replay == "unknown"`` → ``report.capability_unknown = True``
      (og ved ``strict_unknown=True`` rejses :class:`CapabilityDecisionError` —
      ingen tavs antagelse).
    - ``optional`` / ``not_required`` → feltets fravaer er ikke et tab.

    ``translated=True`` bruges naar beskedlisten kommer fra en anden provider
    eller et andet protokol-lag end det der skal svare nu (failover). Ture
    UDEN eget reasoning taeller da som ``translated`` frem for ``lost``:
    baandet er ikke brudt, det er oversat — og det skal kunne ses.

    En tur der allerede baerer en gyldig markering beholder den: en eksplicit
    ``preserved`` nedgraderes ikke af en bred ``translated``, for dens eget
    spor er stadig dens eget.
    """
    resolved = profile if profile is not None else _hp.resolve(provider, model)
    out: list[dict[str, Any]] = []
    report = ContinuityReport(profile_id=resolved.id)

    req_replay = resolved.requires_reasoning_replay
    if req_replay == "unknown":
        report.capability_unknown = True
        if strict_unknown:
            from core.services.provider_adapter import CapabilityDecisionError

            raise CapabilityDecisionError(
                "kan ikke afgoere om route kraever reasoning-replay",
                provider=resolved.provider,
                model=resolved.resolved_model,
                missing_capabilities=("requires_reasoning_replay",),
            )
        for message in messages:
            out.append(dict(message))
        return out, report

    if req_replay != "required":
        for message in messages:
            out.append(dict(message))
        return out, report

    target_field = resolved.reasoning_field
    if target_field in ("unknown", "none", ""):
        report.capability_unknown = True
        if strict_unknown:
            from core.services.provider_adapter import CapabilityDecisionError

            raise CapabilityDecisionError(
                "profilen kraever reasoning-replay men mangler reasoning_field",
                provider=resolved.provider,
                model=resolved.resolved_model,
                missing_capabilities=("reasoning_field",),
            )
        target_field = "reasoning_content"

    for index, message in enumerate(messages):
        item = dict(message)
        if item.get("role") != "assistant":
            out.append(item)
            continue

        marked = provenance_of(item)
        state = classify(item)
        text = _reasoning_of(item, extra_field=target_field)

        # En liste der kommer gennem en protokoloversaettelse: ture uden egen
        # markering der ellers ville vaere tabt, er oversat i stedet.
        if translated and marked is None and state == LOST:
            state = TRANSLATED

        # Markering siger tabt/oversat, men feltet baerer et aegte spor.
        if state != PRESERVED and text and not is_placeholder(text):
            report.conflicts.append(index)

        if state == PRESERVED:
            report.preserved += 1
            item[PROVENANCE_KEY] = PRESERVED
            out.append(item)
            continue

        if state == TRANSLATED:
            report.translated += 1
        else:
            report.lost += 1
            report.lost_turns.append(index)

        # Placeholderen er kompatibilitet, ikke indhold: den maa kun ligge hvor
        # der ikke allerede staar et aegte spor. Oversat og tabt faar HVER sin
        # streng, saa tilstanden kan laeses tilbage fra beskeden alene.
        if not text or is_placeholder(text):
            item[target_field] = (
                TRANSLATED_PLACEHOLDER if state == TRANSLATED else MISSING_PLACEHOLDER
            )

        item[PROVENANCE_KEY] = state
        out.append(item)

    return out, report


def mark_translated(
    messages: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Markér en genbrugt beskedliste som oversat fra en anden provider.

    Failover genbruger exchanges uaendret. Uden en markering ser det ud som
    om modellen husker sin egen taenkning. Markeringen ligger i felter API'et
    ignorerer, saa den kan ikke aendre requesten — kun aflaeses.

    Baade det vedvarende ``reasoning_provenance`` og det aeldre
    ``reasoning_translated`` saettes: det foerste overlever replay, det andet
    laeses af kode der ikke kender det nye felt.
    """
    out: list[dict[str, Any]] = []
    for message in messages:
        item = dict(message)
        if item.get("role") == "assistant":
            item[LEGACY_TRANSLATED_KEY] = True
            # En tur der allerede ER bevaret maa ikke nedgraderes af en bred
            # markering: dens eget spor er stadig dens eget.
            if provenance_of(item) != PRESERVED:
                item[PROVENANCE_KEY] = TRANSLATED
        out.append(item)
    return out


def carry_provenance(
    source: Iterable[Mapping[str, Any]],
    rebuilt: Iterable[dict[str, Any]],
    *,
    key: str = "created_at",
) -> list[dict[str, Any]]:
    """Baer provenance fra en kilde-liste over i en genopbygget liste.

    Naar en mellemregning bygger beskedlisten forfra (transcript, replay,
    formattering) forsvinder ``reasoning_provenance``, fordi det nye dict kun
    faar de felter byggeren kender. Uden dette trin ville en ``lost``-tur
    blive klassificeret som ``preserved`` igen — praecis fejlen MN-004 skal
    forhindre.

    Sammenkoblingen er ``key`` (normalt ``created_at``), fordi det er den ene
    vaerdi der overlever en genopbygning. Kan en post ikke parres, roeres den
    ikke: en manglende markering er aerligere end en gaettet.
    """
    index: dict[str, Mapping[str, Any]] = {}
    for message in source:
        marker = str(message.get(key) or "").strip()
        if marker and marker not in index:
            index[marker] = message

    out: list[dict[str, Any]] = []
    for message in rebuilt:
        item = dict(message)
        marker = str(item.get(key) or "").strip()
        original = index.get(marker) if marker else None
        if original is not None and item.get("role") == "assistant":
            for felt in (PROVENANCE_KEY, LEGACY_TRANSLATED_KEY):
                if felt not in item and felt in original:
                    item[felt] = original[felt]
        out.append(item)
    return out
