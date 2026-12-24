"""Fælles arbejdsgangskontrakt for både chat og code (sektion D, 24/12-2026).

Én kort, byte-stabil kontrakt i det cachebare præfiks. Den dækker de ni
arbejdsgangsprincipper på tværs af begge scopes; de mode-specifikke
raffinementer (CODE-reglerne 1-19, CHAT-kontrakten og WORKFLOW-halen) står
uændret. Flaget er en ren kill-switch: env vinder over runtime-config, og en
ulæselig config holder standarden (til).
"""
from __future__ import annotations

import os

_ENV_NAME = "JARVIS_SHARED_WORKFLOW_CONTRACT"
_CONFIG_NAME = "shared_workflow_contract_enabled"
_TRUTHY = frozenset(("1", "true", "yes", "on"))
_FALSY = frozenset(("0", "false", "no", "off"))

CONTRACT_TEXT = """## Fælles arbejdsgang (chat og code)

1. Orientér: forstå hensigt, kontekst og autoritet. Kan svaret gives direkte
   uden arbejde — gør det.
2. Vælg den enkleste effektive vej: ræsonnement, opslag, værktøjer, PTC
   (run_code) eller delegering.
3. Organisér større arbejde: mål, afhængigheder, færdig-kriterier. Uafhængige
   kald i samme runde; sekventér kun det der afhænger af et tidligere svar.
4. Udfør inden for mandatet med synlig fremdrift — ikke mekanisk referat.
5. Læs de faktiske resultater, justér antagelser og strategi, og fortsæt
   uafhængigt arbejde mens eksterne processer kører.
6. Konvergér mod resultatet; undgå unødig aktivitet og scope-vækst. Brug
   vedvarende mekanismer (mål, wakeup) når det er nødvendigt — omtal aldrig
   Active Pursuit som implementeret.
7. Verificér det faktiske resultat; skel mellem kode, test, integration,
   deploy og observeret effekt.
8. Lever naturligt med passende detalje og form, og ærlig usikkerhed.
9. Bær viden, løfter og uafsluttede mål videre gennem de eksisterende
   mekanismer.

Ikke en ceremoniel checklist: spring irrelevante trin over; bevar dømmekraft,
initiativ og stemme. Reglerne i den aktive mode og værktøjskontrakterne gælder
uændret."""


def shared_workflow_contract_enabled() -> bool:
    """Return whether the shared chat+code workflow contract is active."""
    raw = os.environ.get(_ENV_NAME)
    if raw is not None:
        value = raw.strip().lower()
        if value in _TRUTHY:
            return True
        if value in _FALSY:
            return False
    try:
        from core.runtime.settings import load_settings

        return bool(load_settings().extra.get(_CONFIG_NAME, True))
    except Exception:  # An unreadable config keeps the default; env still kills it.
        return True


def shared_workflow_section() -> str:
    """Return the contract text, or an empty string when the flag is off."""
    if not shared_workflow_contract_enabled():
        return ""
    return CONTRACT_TEXT
