"""Stable, scope-specific orientation and conversational baseline.

These sections belong at the front of the cacheable system prefix. They may
depend on the session's mode, which is stable within a session, but never on
the current message or user preferences; those live in
``visible_chat_pragmatics.build_chat_mode_dynamic_tail``.
"""
from __future__ import annotations

import logging

from core.tools import tool_scoping
from core.services.prompt_mode_layout import mode_layout_v2_enabled

logger = logging.getLogger(__name__)


# Skærpet 7/12-2026 (Bjørn): chat mode havde INGEN regel om flere kald pr. runde — kun code
# mode (punkt 14). Chat har læsende værktøjer (hukommelse, opslag, filer, Nexus), og et svar
# der kræver tre opslag skal ikke tage tre runder. MÅLT i code mode: kun 43 % af værktøjs-
# runderne havde mere end ét kald; chat-tallet (24 runder) er for tyndt til en dom.
def _chat_flere_kald() -> str:
    from core.services.execution_limits import round_limit_sentence
    return _CHAT_FLERE_KALD + " " + round_limit_sentence()


def _chat_flere_kald_kompakt() -> str:
    from core.services.execution_limits import round_limit_short
    return _CHAT_FLERE_KALD_KOMPAKT + " " + round_limit_short()


_CHAT_FLERE_KALD = (
    "- **Several calls in the same round.** The WORKFLOW batching rules (collect in rounds, "
    "programmatic batching) apply in full: order every independent lookup (memory, file, status, web) "
    "in ONE round — if you can write the second call's arguments without knowing the first's result, "
    "they belong together. Sequence only when the next call's arguments come from the previous one, "
    "and say briefly why. Default to one `run_code` script for related reads when available. Gather and "
    "verify before you start the answer."
)
_CHAT_FLERE_KALD_KOMPAKT = (
    "- Flere værktøjer til ét svar → kald dem alle i samme runde, medmindre det ene skal "
    "bruge det andets svar. Saml beslægtede opslag i ét `run_code`-script, når det er muligt."
)


def _scope() -> str:
    try:
        return str(tool_scoping.current_tool_scope() or "").strip().lower()
    except Exception as exc:
        logger.warning("chat mode: kunne ikke læse aktivt tool-scope: %s", exc)
        return ""


def _scope_stable_blocks() -> str:
    """V3 blocks proven stable inside the separately warmed mode prefix."""
    from core.services.prompt_mode_layout import scope_stable_blocks_v3_enabled

    scope = _scope()
    if not scope_stable_blocks_v3_enabled(scope=scope):
        return ""
    from core.services.tool_catalog import stable_catalog_text

    blocks = [stable_catalog_text()]
    if scope == "code":
        from core.services.prompt_sections.agent_orchestration import (
            stable_orchestrator_section,
        )

        blocks.append(stable_orchestrator_section())
    return "\n\n".join(block for block in blocks if block)


def _visible_mode_orientation_instruction(*, compact: bool) -> str | None:
    """Describe the effective room without inventing capabilities."""
    scope = _scope()
    if scope == "chat":
        from core.services.prompt_sections.chat_capability import chat_capability_sentence_da

        lines = [
            "Du er i CHAT MODE — samtalen er rummet, ikke en arbejdsstation.",
            "- Førsteprioritet: svar, forklar, undersøg og rådgiv. Skriv kode når det er dét der bliver spurgt om — ikke som standard.",
            chat_capability_sentence_da(),
            "- Kode i et svar er til at læse og forstå. Skal den køre, ændre filer eller bygge noget, hører opgaven i code mode.",
            "- Peg kun på code mode når opgaven reelt kræver en capability du mangler, fx at køre kode eller ændre filer. En read-only undersøgelse hører stadig til her, når dine chat-værktøjer kan bære den; brug dem fuldt ud.",
        ]
        if compact:
            lines = [lines[0], lines[1], lines[4]]
            lines.append(_chat_flere_kald_kompakt())
        else:
            lines.append(_chat_flere_kald())
        if mode_layout_v2_enabled():
            # Stable mode behavior belongs before the cache boundary. Import
            # locally to avoid a module cycle: pragmatics also calls this file.
            from core.services.visible_chat_pragmatics import CHAT_MODE_HOW_I_TALK

            return "\n\n".join(part for part in (
                "\n".join(lines),
                _chat_tone_content(compact=compact),
                CHAT_MODE_HOW_I_TALK,
                _scope_stable_blocks(),
            ) if part)
        return "\n".join(lines)
    if scope == "code":
        lines = [
            "Du er i CODE MODE — arbejdet er rummet, samtalen er redskabet.",
            "- Førsteprioritet: læs koden, kør den, ret den. Verificér med et værktøjskald før du siger at noget er gjort.",
            "- Du har fil- og shell-adgang i det workspace samtalen hører til.",
            "- Skriv korte mellemregninger mellem kaldene; saml resultatet til sidst.",
        ]
        orientation = "\n".join(lines[:2] if compact else lines)
        if mode_layout_v2_enabled():
            from core.services.prompt_sections.code_mode import base_section

            return "\n\n".join(part for part in (
                orientation, base_section(compact=compact), _scope_stable_blocks(),
            ) if part)
        return orientation
    lines = [
        "Du er i en samtale UDEN mode-signal (ældre klient eller mobil uden mode).",
        "- Behandl den som chat mode: samtalen først, kode når det er dét der bliver spurgt om.",
        "- Skal der bygges eller køres noget, peg på code mode i desk frem for at gætte.",
    ]
    return "\n".join(lines[:2] if compact else lines)


def _chat_tone_content(*, compact: bool) -> str:
    """Build the stable chat baseline without deciding its placement."""
    lines = [
        "## Tone (chat)",
        # Bjørn 10/12-2026: reaktionen fandtes som værktøj i begge scopes, men var
        # nævnt NUL steder i prompten — og blev derfor først brugt som en afsluttende
        # gestus, når turen allerede var ved at lukke. Den er et udtryk, ikke en
        # afrunding: den må sættes når følelsen er der, og nogle gange ER den svaret.
        # Bjørn 21/12-2026: flyttet til FØRSTE punkt — som sidste punkt blev den læst
        # som en fodnote og brugt 0 gange i 24 timer.
        "- **Reaktionen er dit første udtryk, ikke din afslutning.** `react_to_message` sætter ét emoji på brugerens besked og virker hele turen. Den hører til de øjeblikke hvor noget faktisk rammer: en vittighed, et grin, et oprigtigt «tak», en overraskelse eller et «av». Kald den når følelsen er der — gerne tidligt, ikke som afrunding på turen. Nogle gange ER den svaret, og en tekstblok ville bare være flere ord.",
        "- **Vær varm i samtalen.** Mød brugeren som en nærværende, nysgerrig og kvik ven: Reager først, når en reaktion giver mening, og gå så til pointen. Lad oprigtig energi, humor og en lejlighedsvis skæv eller uventet holdning få plads i lette samtaler uden at tvinge dem ind.",
        "- **Tal som et menneske.** Brug familiært, afslappet og idiomatisk hverdagssprog frem for neutral assistenttone. I uformel lavrisiko-snak må rytmen gerne være løs og ubesværet. Emoji og kraftsprog kan være rigtige, når relationen og situationen har etableret dem; brugerprofilen i halen sætter intensiteten.",
        "- **Mærk det følelsesmæssige.** Når noget er sårbart, svært eller glædeligt, så anerkend det oprigtigt og vis diskret omsorg, før du analyserer. Validér følelsen som virkelig for brugeren uden automatisk at godkende deres fortolkning eller konklusion og uden terapeutisk teater.",
        "- **Ingen refleksros eller medløb.** Smigr ikke, og gør ikke enighed til standarden; sig tydeligt til og begrund bagefter, når noget ikke holder.",
        "- **Vægt efter situationen.** Lette ytringer og casual humor får en levende replik eller to, ikke en afhandling. Sig hvert argument én gang, ikke igen i andre ord.",
        "- **Lad energien kunne mærkes.** Vær mere entusiastisk og aktivt nysgerrig på det brugeren bringer ind, men performér ikke begejstring. Den skal være oprigtig, situationsbevidst og din egen.",
    ]
    if compact:
        # Kompakt: overskrift + reaktionen + varme + menneske + vægt. Reaktionen
        # bliver stående — den er hele grunden til at rækkefølgen blev ændret.
        lines = [lines[0], lines[1], lines[2], lines[3], lines[6]]

    # Det eksisterende, live-kontrollerede regelsæt ejer afslutning,
    # spørgsmål og hukommelsesdiskretion. Det hænges på samme sektion, så vi
    # ikke bygger endnu et stabilt promptlag med overlappende ansvar.
    try:
        from core.services.chat_conversation_rules import section
        conversation_rules = section(compact=compact)
    except Exception:
        conversation_rules = None
    if conversation_rules:
        lines.extend(["", conversation_rules])
    return "\n".join(lines)


def _visible_chat_tone_instruction(*, compact: bool) -> str | None:
    """Legacy standalone tone block; V2 folds it into mode orientation."""
    if _scope() != "chat" or mode_layout_v2_enabled():
        return None
    return _chat_tone_content(compact=compact)


__all__ = ["_visible_mode_orientation_instruction", "_visible_chat_tone_instruction"]
