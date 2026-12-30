"""G3 provider-adapter — capability-styret kontinuitet og failover (MN-003 / MN-004).

Samler beslutninger om kontinuitet, request-tilpasning og kryds-provider
failover i ét lag der KUN læser :class:`core.services.harness_profile.HarnessProfile`.
Ingen hardkodede provider-strenge (``if provider == "deepseek"``) hører hjemme
her: slår en capability igennem i profilen, slår den igennem i adapteren.

To bærende regler:

1. **Ingen tavse fallbacks.** Kan profilen ikke afgøre en krævet capability
   (værdien er ``"unknown"``), må adapteren ikke gætte. Den fejler enten
   synligt med :class:`CapabilityDecisionError` (ved ``strict=True``) eller
   returnerer en eksplicit afvist/rapporteret beslutning med
   ``unresolved_capabilities`` udfyldt.
2. **Fremmed reasoning er aldrig bevaret.** Ved skift af provider eller
   ``api_family`` må uigennemsigtige fremmede reasoning-/signature-blokke aldrig
   indsættes som om de var mål-modellens egen tænkning, og præfiks-cache antages
   aldrig bevaret på tværs af providere (MN-003 / MN-004). Allerede eksekverede
   tool-resultater bevares som fakta og genkøres aldrig.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Any, Iterable, Mapping, Sequence

from core.services import harness_profile as _hp
from core.services.harness_profile import HarnessProfile
from core.services.reasoning_continuity import (
    LEGACY_TRANSLATED_KEY,
    LOST,
    PRESERVED,
    PROVENANCE_KEY,
    TRANSLATED,
    TRANSLATED_PLACEHOLDER,
    ContinuityReport,
    ensure_continuity,
)
from core.services.visible_followup_events import ToolExchange

#: Fremmede/uigennemsigtige felter der ALDRIG må kopieres over et
#: provider-/protokol-skifte.
_OPAQUE_REASONING_KEYS: tuple[str, ...] = (
    "signature",
    "thinking_signature",
    "reasoning_signature",
    "redacted_thinking",
)

#: Kendte wire-felter for reasoning på assistant-beskeder.
_ALL_REASONING_WIRE_KEYS: tuple[str, ...] = ("reasoning_content", "thinking")


class CapabilityDecisionError(ValueError):
    """Rejses når :class:`HarnessProfile` ikke kan afgøre en påkrævet capability.

    Ingen tavse fallbacks: kan profilen ikke afgøre om en provider kræver
    ``reasoning_content``, understøtter ``native_tools``, eller kan genoptage en
    stream, må adapteren fejle synligt i stedet for at gætte.
    """

    def __init__(
        self,
        reason: str,
        *,
        provider: str = "",
        model: str = "",
        missing_capabilities: Sequence[str] = (),
    ) -> None:
        self.reason = str(reason)
        self.provider = str(provider or "")
        self.model = str(model or "")
        self.missing_capabilities = tuple(missing_capabilities)
        detail = f"{self.reason} (route={self.provider}:{self.model}"
        if self.missing_capabilities:
            detail += f", unresolved={','.join(self.missing_capabilities)}"
        detail += ")"
        super().__init__(detail)


@dataclass(frozen=True, slots=True)
class ProviderRequestPlan:
    """Capability-styret plan for én model-request (første pas eller followup)."""

    profile: HarnessProfile
    requires_reasoning_replay: bool
    reasoning_field: str
    include_usage_in_stream: bool
    supports_prompt_cache: bool
    strip_tools_on_finalize: bool
    resume_strategy: str
    unresolved_capabilities: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile.id,
            "profile_version": self.profile.version,
            "api_family": self.profile.api_family,
            "requires_reasoning_replay": self.requires_reasoning_replay,
            "reasoning_field": self.reasoning_field,
            "include_usage_in_stream": self.include_usage_in_stream,
            "supports_prompt_cache": self.supports_prompt_cache,
            "strip_tools_on_finalize": self.strip_tools_on_finalize,
            "resume_strategy": self.resume_strategy,
            "unresolved_capabilities": list(self.unresolved_capabilities),
        }


@dataclass(frozen=True, slots=True)
class FailoverDecision:
    """Eksplicit, logbar beslutning om kryds-provider failover."""

    allowed: bool
    source_profile: HarnessProfile
    target_profile: HarnessProfile
    reason: str
    continuity_mode: str
    preserved_fields: tuple[str, ...] = ()
    translated_fields: tuple[str, ...] = ()
    dropped_fields: tuple[str, ...] = ()
    unresolved_capabilities: tuple[str, ...] = ()
    cache_invalidated: bool = False
    resume_strategy: str = "blocked"

    def as_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "from_profile": self.source_profile.id,
            "to_profile": self.target_profile.id,
            "from_api_family": self.source_profile.api_family,
            "to_api_family": self.target_profile.api_family,
            "reason": self.reason,
            "continuity_mode": self.continuity_mode,
            "preserved_fields": list(self.preserved_fields),
            "translated_fields": list(self.translated_fields),
            "dropped_fields": list(self.dropped_fields),
            "unresolved_capabilities": list(self.unresolved_capabilities),
            "cache_invalidated": self.cache_invalidated,
            "resume_strategy": self.resume_strategy,
        }


@dataclass(frozen=True, slots=True)
class AdaptedMessages:
    """Resultatet af capability-styret besked-tilpasning."""

    messages: list[dict[str, Any]]
    report: ContinuityReport
    decision: FailoverDecision | None
    unresolved_capabilities: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "message_count": len(self.messages),
            "continuity": self.report.as_dict(),
            "decision": self.decision.as_dict() if self.decision is not None else None,
            "unresolved_capabilities": list(self.unresolved_capabilities),
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True, slots=True)
class AdaptedExchanges:
    """Resultatet af capability-styret failover af :class:`ToolExchange`-liste."""

    exchanges: list[ToolExchange]
    decision: FailoverDecision


def resolve_profile(provider: str, model: str) -> HarnessProfile:
    """Slå :class:`HarnessProfile` op gennem det centrale capability-lag."""
    return _hp.resolve(provider, model)


def request_options_for_profile(
    profile: HarnessProfile,
    *,
    tool_choice: str | None = None,
    has_tools: bool = False,
    strict: bool = False,
) -> ProviderRequestPlan:
    """Udled request-optioner udelukkende fra ``profile``.

    Ingen tavse gæt: hvis ``requires_reasoning_replay`` eller ``api_family`` er
    ``unknown``, noteres det i ``unresolved_capabilities`` — og ved
    ``strict=True`` rejses :class:`CapabilityDecisionError`.
    """
    check_fields: list[str] = ["api_family", "requires_reasoning_replay", "stream_resume"]
    if has_tools:
        check_fields.append("native_tools")
    unresolved = list(profile.unresolved_for(*check_fields))

    if profile.requires_reasoning_replay == "required" and profile.reasoning_field in ("unknown", "none", ""):
        if "reasoning_field" not in unresolved:
            unresolved.append("reasoning_field")

    if strict and unresolved:
        raise CapabilityDecisionError(
            "kan ikke opbygge request-plan uden afklarede capabilities",
            provider=profile.provider,
            model=profile.resolved_model,
            missing_capabilities=unresolved,
        )

    strip_tools = False
    if tool_choice == "none" and has_tools:
        # Kun naar profilen eksplicit dokumenterer at tool_choice="none"
        # adlydes maa tools-arrayet blive staaende paa finalize-runden.
        # Ukendt eller unsupported => fjern tools fysisk og rapportér uafklaringen.
        if profile.tool_choice_none_honored == "supported":
            strip_tools = False
        else:
            strip_tools = True
            if profile.tool_choice_none_honored == "unknown" and "tool_choice_none_honored" not in unresolved:
                unresolved.append("tool_choice_none_honored")

    if profile.stream_resume == "supported":
        resume_strategy = "stream_resume"
    elif profile.stream_resume == "unsupported":
        resume_strategy = "boundary_resample"
    else:
        resume_strategy = "blocked"

    return ProviderRequestPlan(
        profile=profile,
        requires_reasoning_replay=(profile.requires_reasoning_replay == "required"),
        reasoning_field=profile.reasoning_field,
        include_usage_in_stream=(profile.usage_in_stream == "supported"),
        supports_prompt_cache=(profile.prompt_cache == "prefix"),
        strip_tools_on_finalize=strip_tools,
        resume_strategy=resume_strategy,
        unresolved_capabilities=tuple(unresolved),
    )


def _is_cross_provider_or_family(src: HarnessProfile, dst: HarnessProfile) -> bool:
    return (
        src.provider != dst.provider
        or src.api_family != dst.api_family
    )


def evaluate_failover(
    source_profile: HarnessProfile,
    target_profile: HarnessProfile,
    *,
    has_tools: bool = False,
    has_exchanges: bool = False,
    strict: bool = False,
) -> FailoverDecision:
    """Afgoer ud fra kilde- og maal-profil om en tur maa faile over, og hvordan.

    Styrer:
    - hvornår en tur må gå videre til mål-provideren (blokeret ved ukendte
      kritiske capabilities eller manglende ``native_tools`` for en aktiv
      tool-tur),
    - hvilke felter der skal bevares,
    - hvad der skal oversættes, og
    - hvad der skal droppes (fremmed reasoning, opaque signatures, kilde-cache).
    """
    required_target_fields: list[str] = [
        "api_family",
        "requires_reasoning_replay",
        "stream_resume",
    ]
    if has_tools or has_exchanges:
        required_target_fields.append("native_tools")

    unresolved = list(target_profile.unresolved_for(*required_target_fields))
    if (
        target_profile.requires_reasoning_replay == "required"
        and target_profile.reasoning_field in ("unknown", "none", "")
    ):
        unresolved.append("reasoning_field")

    if unresolved:
        decision = FailoverDecision(
            allowed=False,
            source_profile=source_profile,
            target_profile=target_profile,
            reason=(
                "mål-profilen mangler afklarede capabilities: "
                + ", ".join(unresolved)
            ),
            continuity_mode="blocked",
            unresolved_capabilities=tuple(unresolved),
            cache_invalidated=_is_cross_provider_or_family(source_profile, target_profile),
            resume_strategy="blocked",
        )
        if strict:
            raise CapabilityDecisionError(
                decision.reason,
                provider=target_profile.provider,
                model=target_profile.resolved_model,
                missing_capabilities=decision.unresolved_capabilities,
            )
        return decision

    if (has_tools or has_exchanges) and target_profile.native_tools != "supported":
        decision = FailoverDecision(
            allowed=False,
            source_profile=source_profile,
            target_profile=target_profile,
            reason=(
                f"mål-profilen ({target_profile.id}) understøtter ikke native_tools "
                f"(native_tools={target_profile.native_tools!r}) for en aktiv tool-tur"
            ),
            continuity_mode="blocked",
            cache_invalidated=_is_cross_provider_or_family(source_profile, target_profile),
            resume_strategy=(
                "stream_resume"
                if target_profile.stream_resume == "supported"
                else "boundary_resample"
            ),
        )
        if strict:
            raise CapabilityDecisionError(
                decision.reason,
                provider=target_profile.provider,
                model=target_profile.resolved_model,
                missing_capabilities=("native_tools",),
            )
        return decision

    cross = _is_cross_provider_or_family(source_profile, target_profile)
    preserved: list[str] = ["role", "content"]
    translated: list[str] = []
    dropped: list[str] = []

    if has_tools or has_exchanges:
        if target_profile.api_family == "responses":
            preserved.extend(["call_id", "tool_name", "tool_output"])
            if source_profile.api_family != "responses":
                translated.append("tool_calls->function_call")
                translated.append("tool_messages->function_call_output")
        elif target_profile.api_family == "messages":
            preserved.extend(["tool_use_id", "tool_name", "tool_input", "tool_result"])
            if source_profile.api_family != "messages":
                translated.append("tool_calls->tool_use")
                translated.append("tool_messages->tool_result")
        else:
            preserved.extend(["tool_calls", "tool_call_id", "tool_name"])
            if source_profile.api_family == "responses":
                translated.append("function_call->tool_calls")
                translated.append("function_call_output->tool_messages")
            elif source_profile.api_family == "messages":
                translated.append("tool_use->tool_calls")
                translated.append("tool_result->tool_messages")

    # Reasoning- og provenance-regler styret af target_profile (ikke providernavn).
    degraded = False
    if target_profile.requires_reasoning_replay == "required":
        preserved.append(target_profile.reasoning_field)
        if cross or source_profile.resolved_model != target_profile.resolved_model:
            translated.append(f"reasoning->{target_profile.reasoning_field}:translated")
            dropped.extend(_OPAQUE_REASONING_KEYS)
            if (
                source_profile.reasoning_field not in ("unknown", "none", "")
                and source_profile.reasoning_field != target_profile.reasoning_field
            ):
                dropped.append(source_profile.reasoning_field)
    elif target_profile.requires_reasoning_replay == "optional":
        if target_profile.reasoning_field not in ("unknown", "none", ""):
            if cross:
                translated.append(f"reasoning->{target_profile.reasoning_field}:translated")
                dropped.extend(_OPAQUE_REASONING_KEYS)
                if (
                    source_profile.reasoning_field not in ("unknown", "none", "")
                    and source_profile.reasoning_field != target_profile.reasoning_field
                ):
                    dropped.append(source_profile.reasoning_field)
            else:
                preserved.append(target_profile.reasoning_field)
        if source_profile.requires_reasoning_replay == "required":
            degraded = True
    else:  # "not_required"
        if cross or source_profile.requires_reasoning_replay in ("required", "optional"):
            dropped.extend(_ALL_REASONING_WIRE_KEYS)
            dropped.extend(_OPAQUE_REASONING_KEYS)
        if source_profile.requires_reasoning_replay == "required":
            degraded = True

    # Prompt-cache overlever aldrig et provider- eller protokol-skifte (MN-003).
    cache_invalidated = cross and source_profile.prompt_cache != "unsupported"
    if source_profile.prompt_cache == "prefix" and target_profile.prompt_cache != "prefix":
        dropped.append("prompt_cache_prefix")
        degraded = True
    elif cache_invalidated:
        dropped.append("prompt_cache_prefix")

    if cross:
        continuity_mode = "degraded" if degraded else "translated"
    elif source_profile.resolved_model != target_profile.resolved_model:
        continuity_mode = "degraded" if degraded else "translated"
    else:
        continuity_mode = "preserved"

    resume_strategy = (
        "stream_resume"
        if target_profile.stream_resume == "supported"
        else "boundary_resample"
    )

    reason = (
        f"failover tilladt ({continuity_mode}): "
        f"{source_profile.id} -> {target_profile.id} "
        f"[resume={resume_strategy}, cache_invalidated={cache_invalidated}]"
    )
    return FailoverDecision(
        allowed=True,
        source_profile=source_profile,
        target_profile=target_profile,
        reason=reason,
        continuity_mode=continuity_mode,
        preserved_fields=tuple(dict.fromkeys(preserved)),
        translated_fields=tuple(dict.fromkeys(translated)),
        dropped_fields=tuple(dict.fromkeys(dropped)),
        unresolved_capabilities=(),
        cache_invalidated=cache_invalidated,
        resume_strategy=resume_strategy,
    )


def adapt_messages_for_profile(
    messages: Iterable[Mapping[str, Any]],
    *,
    target_profile: HarnessProfile,
    source_profile: HarnessProfile | None = None,
    has_tools: bool = False,
    strict: bool = True,
) -> AdaptedMessages:
    """Tilpas en beskedliste til ``target_profile`` (med eller uden failover).

    - Samme provider/profil: bevarer felter og håndhæver ``requires_reasoning_replay``
      via :func:`ensure_continuity` med ``target_profile.reasoning_field``.
    - Kryds-provider failover (``source_profile`` angivet og forskellig):
      evaluerer først :func:`evaluate_failover`, fjerner altid uigennemsigtige
      fremmede reasoning-/signature-felter, bevarer alle kerne- og tool-felter
      målet kræver, og oversætter reasoning efter ``target_profile``:
        * ``required`` → sætter ``target_profile.reasoning_field`` til
          ``TRANSLATED_PLACEHOLDER`` + ``reasoning_provenance="translated"``.
        * ``optional`` → fjerner fremmed wire-felt (fx ``reasoning_content``
          hvis målet bruger ``thinking``), bevarer kernefelter og markerer
          ``reasoning_provenance="translated"``.
        * ``not_required`` → stripper alle reasoning-wire-felter så en
          svagere provider ikke får fremmede/uunderstøttede nøgler, mens
          ``role``, ``content``, ``tool_calls``, ``tool_call_id``, ``name``
          bevares ubeskadiget.
    - Ukendt ``requires_reasoning_replay`` på ``target_profile``: fejler synligt
      med :class:`CapabilityDecisionError` når ``strict=True``, eller rapporterer
      ``unresolved_capabilities`` når ``strict=False``.
    """
    from core.services.post_tool_history import for_target
    raw_list = [for_target(m, target_profile) if source_profile is None else dict(m) for m in messages]
    has_exchanges = any(
        m.get("role") == "tool"
        or bool(m.get("tool_calls"))
        or (
            isinstance(m.get("content"), list)
            and any(
                isinstance(b, Mapping) and b.get("type") in ("tool_use", "tool_result")
                for b in m["content"]
            )
        )
        for m in raw_list
    )

    decision: FailoverDecision | None = None
    warnings: list[str] = []

    if source_profile is not None and (
        _is_cross_provider_or_family(source_profile, target_profile)
        or source_profile.resolved_model != target_profile.resolved_model
    ):
        decision = evaluate_failover(
            source_profile,
            target_profile,
            has_tools=has_tools,
            has_exchanges=has_exchanges,
            strict=strict,
        )
        if not decision.allowed:
            report = ContinuityReport(
                capability_unknown=bool(decision.unresolved_capabilities),
                profile_id=target_profile.id,
            )
            return AdaptedMessages(
                messages=raw_list,
                report=report,
                decision=decision,
                unresolved_capabilities=decision.unresolved_capabilities,
                warnings=(decision.reason,),
            )

        # Kryds-provider oversættelse: rens fremmede/opaque reasoning-felter
        # før ensure_continuity eller svagere-provider-output bygges.
        translated_list: list[dict[str, Any]] = []
        target_field = target_profile.reasoning_field
        for msg in raw_list:
            item = dict(msg)
            if item.get("role") == "assistant":
                for opaque in _OPAQUE_REASONING_KEYS:
                    item.pop(opaque, None)
                # Rens evt. native Messages thinking-blokke inde i content-listen
                # ved kryds-provider/modelskift saa fremmede signaturer eller
                # tanketekst ikke slipper igennem som maalets egen taenkning.
                extracted_block_thinking = ""
                if isinstance(item.get("content"), list):
                    cleaned_blocks: list[Any] = []
                    for blk in item["content"]:
                        if isinstance(blk, Mapping) and blk.get("type") == "thinking":
                            bt = str(blk.get("thinking") or "").strip()
                            if bt and not extracted_block_thinking:
                                extracted_block_thinking = bt
                            continue
                        cleaned_blocks.append(dict(blk) if isinstance(blk, Mapping) else blk)
                    item["content"] = cleaned_blocks
                if target_profile.requires_reasoning_replay == "required":
                    # Fremmed reasoning maa aldrig udgives for maalets egen
                    # taenkning (MN-003/MN-004). Fjern kilde-felter saa
                    # ensure_continuity indsaetter TRANSLATED_PLACEHOLDER i
                    # target_profile.reasoning_field med provenance=translated.
                    for key in _ALL_REASONING_WIRE_KEYS:
                        item.pop(key, None)
                    item[PROVENANCE_KEY] = TRANSLATED
                    item[LEGACY_TRANSLATED_KEY] = True
                elif target_profile.requires_reasoning_replay == "optional":
                    # Hvis kilden havde tekst i et andet wire-felt (fx
                    # reasoning_content -> thinking), flyt til maalets felt
                    # men markér eksplicit som oversat (aldrig preserved).
                    foreign_text = extracted_block_thinking
                    for key in _ALL_REASONING_WIRE_KEYS:
                        val = str(item.pop(key, "") or "").strip()
                        if val and not foreign_text:
                            foreign_text = val
                    if foreign_text and target_field not in ("unknown", "none", ""):
                        item[target_field] = foreign_text
                    item[PROVENANCE_KEY] = TRANSLATED
                    item[LEGACY_TRANSLATED_KEY] = True
                else:  # not_required (svagere provider)
                    for key in _ALL_REASONING_WIRE_KEYS:
                        item.pop(key, None)
                    item[PROVENANCE_KEY] = TRANSLATED
                    item[LEGACY_TRANSLATED_KEY] = True
            translated_list.append(item)

        if target_profile.requires_reasoning_replay == "required":
            out_msgs, report = ensure_continuity(
                translated_list,
                profile=target_profile,
                translated=True,
                strict_unknown=strict,
            )
        else:
            translated_count = sum(
                1 for m in translated_list if m.get("role") == "assistant"
            )
            report = ContinuityReport(
                translated=translated_count,
                profile_id=target_profile.id,
            )
            out_msgs = translated_list

        return AdaptedMessages(
            messages=out_msgs,
            report=report,
            decision=decision,
            unresolved_capabilities=(),
            warnings=tuple(warnings),
        )

    # Samme provider/profil (ingen failover)
    plan = request_options_for_profile(
        target_profile,
        has_tools=(has_tools or has_exchanges),
        strict=strict,
    )
    if plan.unresolved_capabilities:
        warnings.append(
            f"uafklarede capabilities for {target_profile.id}: "
            + ", ".join(plan.unresolved_capabilities)
        )

    if target_profile.requires_reasoning_replay == "required":
        out_msgs, report = ensure_continuity(
            raw_list,
            profile=target_profile,
            strict_unknown=strict,
        )
    elif target_profile.requires_reasoning_replay == "not_required":
        # Kendt non-thinking route: fjern fremmede reasoning-felter paa allerede
        # oversatte ture saa en svagere provider ikke modtager dem.
        out_msgs = []
        translated_count = 0
        for msg in raw_list:
            item = dict(msg)
            if item.get("role") == "assistant" and (
                item.get(PROVENANCE_KEY) == TRANSLATED
                or bool(item.get(LEGACY_TRANSLATED_KEY))
            ):
                for key in _ALL_REASONING_WIRE_KEYS + _OPAQUE_REASONING_KEYS:
                    item.pop(key, None)
                translated_count += 1
            out_msgs.append(item)
        report = ContinuityReport(
            translated=translated_count,
            profile_id=target_profile.id,
        )
    else:
        out_msgs, report = ensure_continuity(
            raw_list,
            profile=target_profile,
            strict_unknown=strict,
        )

    return AdaptedMessages(
        messages=out_msgs,
        report=report,
        decision=decision,
        unresolved_capabilities=plan.unresolved_capabilities,
        warnings=tuple(warnings),
    )


def adapt_exchanges_for_failover(
    exchanges: Sequence[ToolExchange],
    *,
    source_profile: HarnessProfile,
    target_profile: HarnessProfile,
    has_tools: bool = True,
    strict: bool = False,
) -> AdaptedExchanges:
    """Oversæt ``ToolExchange``-historik ved failover ud fra kilde- og mål-profil.

    Allerede eksekverede tool-resultater bevares urørte (genkøres aldrig).
    Reasoning-feltet tilpasses mål-profilens ``requires_reasoning_replay``:
    - ``required`` → fremmed reasoning erstattes med ``TRANSLATED_PLACEHOLDER``
      og ``reasoning_translated=True``.
    - ``optional`` → bevarer tekst hvis mål har et reasoning-felt, markeret
      ``reasoning_translated=True``.
    - ``not_required`` → tømmer ``reasoning_content=""`` (svagere provider skal
      ikke modtage fremmed reasoning), markeret ``reasoning_translated=True``.
    """
    decision = evaluate_failover(
        source_profile,
        target_profile,
        has_tools=has_tools,
        has_exchanges=bool(exchanges),
        strict=strict,
    )
    if not decision.allowed:
        return AdaptedExchanges(exchanges=list(exchanges), decision=decision)

    adapted: list[ToolExchange] = []
    for exch in exchanges:
        if target_profile.requires_reasoning_replay == "required":
            new_rc = TRANSLATED_PLACEHOLDER
        elif target_profile.requires_reasoning_replay == "optional":
            new_rc = (
                exch.reasoning_content
                if target_profile.reasoning_field not in ("unknown", "none", "")
                else ""
            )
        else:  # not_required
            new_rc = ""
        adapted.append(
            replace(
                exch,
                reasoning_content=new_rc,
                reasoning_signature="",
                reasoning_translated=True,
            )
        )
    return AdaptedExchanges(exchanges=adapted, decision=decision)


def select_failover_plan(
    source_profile: HarnessProfile,
    candidates: Sequence[HarnessProfile],
    *,
    has_tools: bool = False,
    has_exchanges: bool = False,
) -> tuple[FailoverDecision | None, list[FailoverDecision]]:
    """Vælg første tilladte failover-kandidat ud fra :class:`HarnessProfile`.

    Returnerer ``(valgt_beslutning_eller_None, alle_evaluerede_beslutninger)``
    så enhver afvisning (fx ukendte capabilities eller manglende tool-support)
    kan rapporteres synligt i stedet for at forsvinde i stilhed.
    """
    evaluated: list[FailoverDecision] = []
    for cand in candidates:
        if cand.provider == source_profile.provider and cand.resolved_model == source_profile.resolved_model:
            continue
        decision = evaluate_failover(
            source_profile,
            cand,
            has_tools=has_tools,
            has_exchanges=has_exchanges,
            strict=False,
        )
        evaluated.append(decision)
        if decision.allowed:
            return decision, evaluated
    return None, evaluated
