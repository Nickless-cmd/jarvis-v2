"""Adaptive attention economy — bounded context budgeting for prompt assembly.

Provides budget profiles for different prompt paths (visible compact, visible
full, heartbeat) and a budget-aware section selector that chooses what context
to include within char/item constraints.

Design constraints:
- Deterministic selection, no randomness
- All omissions are traced and observable
- No external action, no fake claims
- Compact output suitable for lean prompt paths
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace


# ---------------------------------------------------------------------------
# Budget profiles
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class SectionBudget:
    """Budget for a single prompt section."""
    max_chars: int = 300
    max_items: int = 3
    must_include: bool = False  # always include even if empty
    priority: int = 5  # 1 = highest priority, 10 = lowest


@dataclass(frozen=True, slots=True)
class AttentionBudget:
    """Complete attention budget for a prompt assembly path."""
    profile: str
    total_char_target: int
    cognitive_frame: SectionBudget
    private_brain: SectionBudget
    self_knowledge: SectionBudget
    self_report: SectionBudget
    support_signals: SectionBudget
    inner_visible_bridge: SectionBudget
    continuity: SectionBudget
    liveness: SectionBudget
    capability_truth: SectionBudget
    cognitive_state: SectionBudget = SectionBudget(max_chars=0, max_items=0, must_include=False, priority=9)
    #: Hvilket rum prompten bygges i (chat vs code). Default = slukket, så
    #: heartbeat- og øvrige profiler er urørte; kun de to visible-profiler
    #: tænder den. Se `_visible_mode_orientation_instruction`.
    mode_orientation: SectionBudget = SectionBudget(max_chars=0, max_items=0, must_include=False, priority=9)
    #: Tonefaldet i chat mode. Default = slukket, så heartbeat- og øvrige
    #: profiler er urørte; kun de to visible-profiler tænder den. Indholdet
    #: er tomt uden for scope=chat, så code mode betaler intet for den.
    chat_tone: SectionBudget = SectionBudget(max_chars=0, max_items=0, must_include=False, priority=9)
    # Heartbeat-only safety lane. Critical runtime truths bypass the ordinary
    # self_knowledge cap without inflating that lower-priority budget.
    critical_self_knowledge: SectionBudget = SectionBudget(
        max_chars=0, max_items=0, must_include=False, priority=9
    )
    #: Output-disciplinen: svarlaner, værktøjsvalg og de æstetiske principper.
    #: Default = slukket, så heartbeat er urørt; de to visible-profiler tænder
    #: den i V2. Målt 9/12-2026: sektionen blev sendt ind i `raw_sections` men
    #: havde ingen post her — og løkken i `select_sections_under_budget`
    #: itererer kun over dens EGEN dict, så den blev droppet i stilhed. Den
    #: stod 0 gange i 1.186 prompt-manifester.
    output_discipline: SectionBudget = SectionBudget(
        max_chars=0, max_items=0, must_include=False, priority=9
    )


# Pre-defined budget profiles

BUDGET_VISIBLE_COMPACT = AttentionBudget(
    profile="visible_compact",
    total_char_target=1850,
    cognitive_frame=SectionBudget(max_chars=180, max_items=2, must_include=True, priority=1),
    private_brain=SectionBudget(max_chars=0, max_items=0, must_include=False, priority=9),
    self_knowledge=SectionBudget(max_chars=0, max_items=0, must_include=False, priority=9),
    self_report=SectionBudget(max_chars=400, max_items=4, must_include=False, priority=3),
    # +76: forbeholdet «Use only as subordinate support…» hoistes til toppen af
    # blokken (prompt_contract). Uden den plads ville vaernet fortraenge data.
    support_signals=SectionBudget(max_chars=276, max_items=2, must_include=False, priority=6),
    inner_visible_bridge=SectionBudget(max_chars=120, max_items=1, must_include=False, priority=4),
    continuity=SectionBudget(max_chars=220, max_items=2, must_include=False, priority=5),
    liveness=SectionBudget(max_chars=0, max_items=0, must_include=False, priority=9),
    capability_truth=SectionBudget(max_chars=700, max_items=8, must_include=True, priority=2),
    cognitive_state=SectionBudget(max_chars=250, max_items=3, must_include=False, priority=3),
    # Orienteringen er billig (~400 tegn) og skal ikke kunne fortrænges: uden
    # den gætter modellen på hvilket rum den er i. Prioritet 0 = først i
    # budget-rækkefølgen. max_items=8 dækker de 4-6 linjer sektionen har.
    mode_orientation=SectionBudget(max_chars=700, max_items=8, must_include=True, priority=0),
    # Tonen er ~900 tegn og kun til stede i chat mode. must_include=False
    # med vilje: i code mode er indholdet tomt, og en must_include på tom
    # tekst ville bare fylde budgettet med ingenting.
    chat_tone=SectionBudget(max_chars=1400, max_items=12, must_include=False, priority=1),
)

BUDGET_VISIBLE_FULL = AttentionBudget(
    profile="visible_full",
    # 3500 → 4400 (22/10-2026). Målt i drift: `chat_tone` blev klippet fra 2270
    # til 1300 tegn, fordi loftet var dimensioneret til den gamle tone alene
    # (~900 tegn) og ikke til tone + samtale-regler (1141 tegn). `remaining`
    # kappede den også (2121 ved tonens tur), så et højere max_chars alene
    # havde ikke været nok. De 900 ekstra tegn er ~1 % af en ~90k prompt.
    # 4400 → 5000 (2/11-2026): de skærpede memory-værn tilføjede ca. 400
    # tegn til chat_tone. Mode + capability_truth kommer før/ved siden af tonen;
    # uden samlet headroom blev den sidste regel stadig kappet trods højere loft.
    # 5000 (7/12-2026): loftet blev IKKE hævet. Målt: en hævning til 7200
    # slap en ekstra sektion ind i CODE MODE, som er frossen (golden-testen
    # fejlede på sektionslisten). I stedet fik `chat_tone` prioritet 0, så
    # den ikke længere klippes af sektioner der behandles efter den.
    total_char_target=5000,
    cognitive_frame=SectionBudget(max_chars=500, max_items=4, must_include=True, priority=2),
    private_brain=SectionBudget(max_chars=0, max_items=0, must_include=False, priority=9),
    self_knowledge=SectionBudget(max_chars=0, max_items=0, must_include=False, priority=9),
    self_report=SectionBudget(max_chars=600, max_items=6, must_include=False, priority=3),
    # +76: se noten i visible_compact ovenfor.
    support_signals=SectionBudget(max_chars=476, max_items=4, must_include=False, priority=5),
    inner_visible_bridge=SectionBudget(max_chars=200, max_items=2, must_include=False, priority=4),
    continuity=SectionBudget(max_chars=420, max_items=4, must_include=False, priority=6),
    liveness=SectionBudget(max_chars=0, max_items=0, must_include=False, priority=9),
    # 900 → 1200 (6/12-2026). MÅLT: sektionen er 1.043 tegn efter at
    # chat-capabiliteten blev AFledt af det faktiske katalog (B+): to linjer
    # mere end den håndskrevne variant. Ved 900 klippede trimmen ved sidste
    # newline og fjernede præcis «Chat has no generic shell …» — altså den
    # linje der fortæller modellen at den ikke har shell i chat. Målt
    # konsekvens: modellen fik ikke sin egen grænse at vide, og varmerens
    # prefix matchede ikke turen (test_varmer_prefixet_er_den_besked_turen_faktisk_sender).
    # En must_include-sikkerhedssektion må ikke klippes midt i.
    capability_truth=SectionBudget(max_chars=1200, max_items=10, must_include=True, priority=1),
    cognitive_state=SectionBudget(max_chars=500, max_items=6, must_include=False, priority=3),
    # Se noten i visible_compact: must_include, prioritet 0, rigelig plads.
    mode_orientation=SectionBudget(max_chars=900, max_items=10, must_include=True, priority=0),
    # Se noten i visible_compact: kun chat mode har indhold her.
    # 3200 (2/11-2026) giver plads til de skærpede relevans-, sandheds- og
    # følsomhedsværn. Et loft under hele sektionen lover mere end kroppen
    # holder — værre end ingen sektion.
    # priority 1 → 0 (7/12-2026). MÅLT: tonen nåede prompten som 1385 af
    # 3124 tegn, fordi `remaining` var spist da den blev behandlet, og den
    # sidste regel («Brugerens aktuelle besked overtrumfer gemte antagelser»)
    # forsvandt — et memory-værn, ikke kosmetik. Prioritet 0 behandler den
    # sammen med orienteringen, før de øvrige sektioner tager pladsen.
    chat_tone=SectionBudget(max_chars=3200, max_items=20, must_include=False, priority=0),
)

BUDGET_HEARTBEAT = AttentionBudget(
    profile="heartbeat",
    total_char_target=2800,
    cognitive_frame=SectionBudget(max_chars=500, max_items=4, must_include=True, priority=2),
    private_brain=SectionBudget(max_chars=400, max_items=4, must_include=False, priority=3),
    self_knowledge=SectionBudget(max_chars=350, max_items=5, must_include=False, priority=4),
    self_report=SectionBudget(max_chars=0, max_items=0, must_include=False, priority=9),
    support_signals=SectionBudget(max_chars=0, max_items=0, must_include=False, priority=9),
    inner_visible_bridge=SectionBudget(max_chars=0, max_items=0, must_include=False, priority=9),
    continuity=SectionBudget(max_chars=300, max_items=3, must_include=False, priority=5),
    liveness=SectionBudget(max_chars=300, max_items=3, must_include=False, priority=5),
    capability_truth=SectionBudget(max_chars=300, max_items=4, must_include=True, priority=1),
    cognitive_state=SectionBudget(max_chars=400, max_items=5, must_include=False, priority=3),
    critical_self_knowledge=SectionBudget(
        max_chars=10_000, max_items=20, must_include=True, priority=0
    ),
)

# V2 enlarges only the selector envelope needed by the stable mode contract.
# The legacy constants remain byte/behavior compatible behind the kill switch.
# Lofterne er hævet efter MÅLTE størrelser (6/12-2026), ikke efter et skøn.
# Chat-orienteringen er vokset bevidst — `CHAT_MODE_HOW_I_TALK` alene er
# 24.497 tegn og blev redigeret i fem commits i december — så V2-loftet på
# 14.500/19.000 klippede 20.603/15.577 tegn af hver tur. Det var ikke kosmetik:
# trimmen skærer ved sidste newline, så det der forsvandt var HALEN af
# flade-reglerne (»4. Fladerne — formen følger tanken«) plus
# `_scope_stable_blocks()`. Samme fejlklasse som capability_truth ved 900:
# en `must_include`-sektion der lover mere end budgettet holder.
#
# Målt: chat er 31.423 tegn (fuld) og 29.904 (compact); code er ~2.400.
# Headroomet er det samme som før (3.000 fuld / 1.500 compact), så de øvrige
# sektioner ikke bliver fattigere af ændringen.
BUDGET_VISIBLE_COMPACT_V2 = replace(
    BUDGET_VISIBLE_COMPACT,
    # 34000 → 40000 (9/12-2026). Loftet er en CAP, ikke en fyldning: code mode
    # har kun ~20.3k i orientering og vokser derfor ikke af hævningen. Det er
    # chat mode (orientering ~32.0k) der skal have plads til output_discipline
    # (5.364 tegn), som hidtil blev droppet i stilhed i 100 % af prompterne.
    total_char_target=40000,
    mode_orientation=SectionBudget(
        max_chars=32500, max_items=40, must_include=True, priority=0,
    ),
    # Prioritet 2 = efter orientering (0) og capability_truth (1). Ikke
    # must_include: i code mode er sektionen kortere (dubletter fjernet), og
    # en tom sektion skal ikke tvinges ind.
    output_discipline=SectionBudget(
        max_chars=6000, max_items=80, must_include=False, priority=2,
    ),
)
BUDGET_VISIBLE_FULL_V2 = replace(
    BUDGET_VISIBLE_FULL,
    # Se noten i compact-V2 ovenfor.
    total_char_target=40500,
    mode_orientation=SectionBudget(
        max_chars=32500, max_items=60, must_include=True, priority=0,
    ),
    output_discipline=SectionBudget(
        max_chars=6000, max_items=80, must_include=False, priority=2,
    ),
)

_PROFILES: dict[str, AttentionBudget] = {
    "visible_compact": BUDGET_VISIBLE_COMPACT,
    "visible_full": BUDGET_VISIBLE_FULL,
    "heartbeat": BUDGET_HEARTBEAT,
}


def get_attention_budget(profile: str) -> AttentionBudget:
    """Get a named attention budget profile."""
    if profile in {"visible_compact", "visible_full"}:
        try:
            from core.services.prompt_mode_layout import mode_layout_v2_enabled
            if mode_layout_v2_enabled():
                return (BUDGET_VISIBLE_COMPACT_V2 if profile == "visible_compact"
                        else BUDGET_VISIBLE_FULL_V2)
        except Exception:  # A switch-read failure must not break prompt assembly; use legacy limits.
            pass
    return _PROFILES.get(profile, BUDGET_VISIBLE_FULL)


# ---------------------------------------------------------------------------
# Budget-aware section selection
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class SectionResult:
    """Result of attempting to include a section under budget."""
    name: str
    included: bool
    chars_used: int = 0
    items_used: int = 0
    trimmed: bool = False
    omission_reason: str = ""
    budgeted_chars: int | None = None


@dataclass(slots=True)
class AttentionTrace:
    """Observable trace of what was included/omitted and why."""
    profile: str = ""
    total_char_target: int = 0
    total_chars_used: int = 0
    sections: list[SectionResult] = field(default_factory=list)
    # Authority tracking
    authority_mode: str = "budgeted"  # "budgeted" or "fallback_passthrough"
    fallback_reason: str = ""  # machine-readable reason or empty
    # Overshoot tracking (must-include sections can exceed total budget)
    budget_overshoot: bool = False
    overshoot_chars: int = 0

    @property
    def included_sections(self) -> list[str]:
        return [s.name for s in self.sections if s.included]

    @property
    def omitted_sections(self) -> list[str]:
        return [s.name for s in self.sections if not s.included]

    @property
    def trimmed_sections(self) -> list[str]:
        return [s.name for s in self.sections if s.trimmed]

    def summary(self) -> dict[str, object]:
        return {
            "profile": self.profile,
            "authority_mode": self.authority_mode,
            "fallback_reason": self.fallback_reason or None,
            "total_char_target": self.total_char_target,
            "total_chars_used": self.total_chars_used,
            "char_utilization": round(self.total_chars_used / max(self.total_char_target, 1), 2),
            "budget_overshoot": self.budget_overshoot,
            "overshoot_chars": self.overshoot_chars,
            "included": self.included_sections,
            "omitted": self.omitted_sections,
            "trimmed": self.trimmed_sections,
            "section_details": [
                {
                    "name": s.name,
                    "included": s.included,
                    "chars": s.chars_used,
                    "items": s.items_used,
                    "trimmed": s.trimmed,
                    "reason": s.omission_reason,
                    **({"budgeted_chars": s.budgeted_chars, "restored": True}
                       if s.budgeted_chars is not None else {}),
                }
                for s in self.sections
            ],
        }


def apply_section_budget(
    *,
    name: str,
    content: str | None,
    budget: SectionBudget,
) -> tuple[str | None, SectionResult]:
    """Apply a section budget to content.

    Returns (possibly trimmed content or None, result trace).
    """
    if content is None or not content.strip():
        if budget.must_include:
            return None, SectionResult(
                name=name,
                included=False,
                omission_reason="no-content-available (must-include section)",
            )
        return None, SectionResult(
            name=name,
            included=False,
            omission_reason="no-content-available",
        )

    if budget.max_chars <= 0:
        return None, SectionResult(
            name=name,
            included=False,
            omission_reason=f"zero-budget (priority={budget.priority})",
        )

    content_stripped = content.strip()
    chars = len(content_stripped)

    if chars <= budget.max_chars:
        return content_stripped, SectionResult(
            name=name,
            included=True,
            chars_used=chars,
        )

    # Trim to budget
    trimmed = content_stripped[: budget.max_chars]
    # Try to cut at last newline to avoid mid-line truncation
    last_nl = trimmed.rfind("\n")
    if last_nl > budget.max_chars // 2:
        trimmed = trimmed[:last_nl]

    # EN NOEGEN OVERSKRIFT ER VAERRE END INGENTING (15/9-2026).
    #
    # Maalt: «Reflection support signal:» stod i prompten med NUL indhold efter
    # sig — blokken bygges korrekt, men budgettet klippede den til sin foerste
    # linje. Naeste sektion begyndte straks derefter.
    #
    # Det er stoej der ligner data: modellen ser en overskrift der lover et
    # signal og faar intet. En sektion skal vaere hel eller vaek.
    #
    # Det forklarede ogsaa en flaky test: der er to budget-profiler for
    # support-signaler (276/2 og 476/4), saa den fulde beholdt blokken mens den
    # kompakte skar den til overskriften — og testen kunne ikke vide hvilken
    # den fik.
    #
    # TO forbehold, begge fundet af test_run_budget_selection_trims_large_sections
    # da foerste udgave manglede dem:
    #   · en `must_include`-sektion maa ALDRIG droppes — den er paakraevet.
    #   · en sektion der i forvejen KUN er én linje har ingen krop at miste;
    #     den er hel som den er.
    if (
        not budget.must_include
        and "\n" in content_stripped
        and "\n" not in trimmed.strip()
    ):
        return None, SectionResult(
            name=name,
            included=False,
            omission_reason=(
                f"trimmed to header only ({chars} chars vs "
                f"{budget.max_chars} budget) — droppet frem for at efterlade "
                "en overskrift uden indhold"
            ),
        )

    return trimmed, SectionResult(
        name=name,
        included=True,
        chars_used=len(trimmed),
        trimmed=True,
        omission_reason=f"trimmed from {chars} to {len(trimmed)} chars",
    )


# ---------------------------------------------------------------------------
# Micro cognitive frame for compact paths
# ---------------------------------------------------------------------------

def build_micro_cognitive_frame() -> str | None:
    """Build a ~150 char micro cognitive frame for compact visible prompts.

    This ensures compact prompts still carry a minimal mental context:
    - current mode
    - top salient item
    - top constraint/gate if active
    """
    try:
        from core.services.runtime_cognitive_conductor import (
            build_cognitive_frame,
        )
        frame = build_cognitive_frame()
    except Exception:
        return None

    mode = frame.get("mode", {})
    mode_name = mode.get("mode", "watch")
    salient = frame.get("salient_items") or []
    continuity_pressure = str(frame.get("continuity_pressure") or "low")
    constraints = frame.get("active_constraints") or []

    parts: list[str] = []
    parts.append(f"[mind:{mode_name}]")

    if salient:
        top = salient[0]
        summary = str(top.get("summary") or "")[:60]
        parts.append(f"salient: {summary}")

    if continuity_pressure in {"medium", "high"}:
        parts.append(f"carry:{continuity_pressure}")

    if constraints:
        parts.append(f"constraint: {constraints[0][:40]}")

    result = " | ".join(parts)
    return result[:180] if result else None


# ---------------------------------------------------------------------------
# Budget-aware prompt section assembly
# ---------------------------------------------------------------------------

def select_sections_under_budget(
    *,
    budget: AttentionBudget,
    sections: dict[str, str | None],
) -> tuple[dict[str, str | None], AttentionTrace]:
    """Select and trim sections to fit within the attention budget.

    Args:
        budget: The attention budget profile to use.
        sections: Map of section_name -> content (None = not available).

    Returns:
        (selected_sections, attention_trace)
    """
    trace = AttentionTrace(
        profile=budget.profile,
        total_char_target=budget.total_char_target,
    )
    result: dict[str, str | None] = {}
    total_chars = 0

    # Map section names to their budgets
    section_budgets = {
        "cognitive_frame": budget.cognitive_frame,
        "private_brain": budget.private_brain,
        "self_knowledge": budget.self_knowledge,
        "self_report": budget.self_report,
        "support_signals": budget.support_signals,
        "inner_visible_bridge": budget.inner_visible_bridge,
        "continuity": budget.continuity,
        "liveness": budget.liveness,
        "capability_truth": budget.capability_truth,
        "cognitive_state": budget.cognitive_state,
        # Uden denne linje ville en sektion i `sections` blive DROPPET i
        # stilhed: løkken itererer kun over denne dict, ikke over input.
        "mode_orientation": budget.mode_orientation,
        # Uden denne linje ville sektionen blive DROPPET i stilhed — samme
        # fælde som mode_orientation blev fanget i 22/10-2026.
        "chat_tone": budget.chat_tone,
        "critical_self_knowledge": budget.critical_self_knowledge,
        # Samme fælde som mode_orientation (22/10-2026) og chat_tone: uden en
        # linje her droppes sektionen i stilhed. Målt 9/12-2026 stod
        # output_discipline 0 gange i 1.186 prompt-manifester.
        "output_discipline": budget.output_discipline,
    }

    # Sort by priority (lowest number = highest priority)
    sorted_names = sorted(
        section_budgets.keys(),
        key=lambda n: section_budgets[n].priority,
    )

    for name in sorted_names:
        sb = section_budgets[name]
        content = sections.get(name)

        # Check total budget
        if total_chars >= budget.total_char_target and not sb.must_include:
            trace.sections.append(SectionResult(
                name=name,
                included=False,
                omission_reason="total-budget-exhausted",
            ))
            result[name] = None
            continue

        remaining = budget.total_char_target - total_chars
        effective_max = min(sb.max_chars, remaining) if not sb.must_include else sb.max_chars

        effective_budget = SectionBudget(
            max_chars=effective_max,
            max_items=sb.max_items,
            must_include=sb.must_include,
            priority=sb.priority,
        )

        trimmed_content, section_result = apply_section_budget(
            name=name,
            content=content,
            budget=effective_budget,
        )

        trace.sections.append(section_result)
        result[name] = trimmed_content
        total_chars += section_result.chars_used

    trace.total_chars_used = total_chars
    # Accounting observes the existing decision, including unknown input keys;
    # it never changes selection or promotes an unknown section into the prompt.
    from core.services.prompt_section_accounting import note
    for name in sections.keys() - section_budgets.keys():
        note(name, "attention-budget", "unmapped", sections[name], reason="no budget entry")
    for item in trace.sections:
        before, after = sections.get(item.name), result.get(item.name)
        outcome = "included" if after else "excluded"
        if not before:
            outcome = "empty"
        elif after and before != after:
            outcome = "truncated"
        note(item.name, "attention-budget", outcome, after, reason=item.omission_reason or "")
    if total_chars > budget.total_char_target:
        trace.budget_overshoot = True
        trace.overshoot_chars = total_chars - budget.total_char_target
    return result, trace


def build_attention_budget_surface() -> dict[str, object]:
    """Mission Control surface — read-only meta-projection.

    Added during 2026-05-13 coverage push (system_cartographer dark-edge
    closure). Reports module presence so the cartographer registers it as
    observed. Specific state-readers added as the module evolves.
    """
    return {
        "active": True,
        "mode": "attention_budget",
        "summary": "Module loaded; entry points available.",
        "authority": "derived-read-only",
    }


