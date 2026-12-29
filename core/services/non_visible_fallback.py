"""Non-visible (autonomous) LLM fallback chain.

Autonome (ikke-synlige) runs skal forsøge lokal ollama først, og hvis den
fejler (quota/timeout/5xx) falde igennem til den GRATIS cheap-lane pool, og
til sidst til et floor — så den autonome loop aldrig knækker.

Den BETALTE deepseek-API må ALDRIG bruges her (den er kun til den synlige lane).
Synlige / bruger-tilstedeværende runs må ALDRIG bruge denne helper.
"""

from __future__ import annotations

import re
from typing import Any, Callable

from core.runtime.db_core import get_runtime_state_bool
from core.services import non_visible_rate_cap
from core.services.cheap_lane_floor import attempt_floor
from core.services.cheap_provider_runtime_selection import execute_cheap_lane_via_pool
from core.services.provider_error_guard import looks_like_protocol_leak

_FALLBACK_FLAG = "non_visible_ollama_fallback_enabled"
_RATE_CAP_FLAG = "non_visible_rate_cap_enabled"


def _ubrugeligt_svar(result: Any) -> bool:
    """True hvis poolen svarede med noget der ikke er et svar.

    Poolen validerer HTTP-status, ikke indhold. Målt 3/11-2026: en gratis
    coding-model skrev sine værktøjskald som rå protokol-tokens, og teksten gik
    videre som et fuldført svar. Et sådant svar er en FEJL — kæden skal videre,
    ikke stoppe med skraldet.
    """
    if not isinstance(result, dict):
        return False
    return looks_like_protocol_leak(str(result.get("text") or ""))


def _fallback_enabled() -> bool:
    """Læs feature-flag; default False. Monkeypatchbar i tests."""
    return get_runtime_state_bool(_FALLBACK_FLAG, False)


def _rate_cap_enabled() -> bool:
    """Læs rate-cap feature-flag; default False. Monkeypatchbar i tests."""
    return get_runtime_state_bool(_RATE_CAP_FLAG, False)


def _observe_central(payload: dict) -> None:
    """Task 15: let observabilitet på ON-stien → Centralens system/cheap_pool.
    Self-safe — må ALDRIG bryde den autonome fallback-routing."""
    try:
        from core.services.central_core import central
        central().observe({"cluster": "system", "nerve": "cheap_pool", **payload})
    except Exception:
        pass


def run_non_visible_with_fallback(
    *,
    message: str,
    primary_call: Callable[[], dict[str, Any]],
    run_is_autonomous: bool,
    task_kind: str = "default",
) -> dict[str, Any]:
    """Prøv primary_call() (ollama). Ved fejl: fald til den gratis cheap-lane
    pool, derefter floor. ALDRIG betalt deepseek. ALDRIG for synlige runs.

    max_depth=1: helper kalder ALDRIG sig selv rekursivt.
    """
    # 1) Hard leak-guard: må aldrig ramme den synlige lane.
    assert run_is_autonomous, "non_visible fallback må ALDRIG ramme visible lane"

    # 2) Prøv primær (ollama).
    try:
        return primary_call()
    except Exception:
        # 3) Uden flag: uændret adfærd — re-raise original exception.
        if not _fallback_enabled():
            raise

        # A heartbeat in a system session has no human recipient. Its
        # reserve providers get one plain text request, no tools or history.
        from core.services.run_autonomy_context import current_origin, user_present

        unattended = task_kind == "autonomous" and current_origin() == "heartbeat" and not user_present()
        if unattended:
            message = (
                "Automatisk runtime-opgave fra heartbeat. Der er ingen bruger til stede. "
                "Du har ingen værktøjer eller samtalehistorik her. Bed aldrig nogen om input. "
                "Hvis opgaven kræver opslag, filer, handling eller manglende oplysninger, "
                "svar kun BLOKERET. Ellers skriv RESULTAT alene på første linje, "
                "derefter dit svar ud fra de medfølgende data.\n\nOpgave\n" + message
            )

        def finish(reply):
            if not unattended:
                return reply
            raw = reply.get("text") if isinstance(reply, dict) else None
            tag, _, body = raw.strip().partition("\n") if isinstance(raw, str) else ("", "", "")
            body = body.strip()
            # A request can end in a second sentence ("Send det gerne!").
            # Allow question marks inside a quoted title and URL parameters.
            unresolved = re.search(r"^BLOKERET\b|[?？](?=\s|$)", body, re.IGNORECASE)
            if tag.strip() != "RESULTAT" or not body or unresolved:
                _observe_central({"event": "heartbeat_fallback_unresolved", "lane": "autonomous"})
                # The caller treats an exception as no usable fallback and
                # records the primary failure instead of successful delivery.
                raise RuntimeError("heartbeat_fallback_unresolved")
            return {**reply, "text": body}

        def floor(reason):
            return finish(attempt_floor(message=message, lane="autonomous", reason=reason))

        # 3a) Hårdt globalt loft FORAN poolen. Uafhængigt af slot-health, så
        #     en runaway ikke kan forstærkes gennem multi-profile + fallback.
        if _rate_cap_enabled() and not non_visible_rate_cap.allow():
            _observe_central({"event": "rate_capped", "lane": "autonomous"})
            return floor("rate-capped")

        # 3b) Med flag: fald til den gratis pool. Håndtér BEGGE exit-shapes.
        _observe_central({"event": "non_visible_fallback_fired", "lane": "autonomous"})
        try:
            result = execute_cheap_lane_via_pool(
                message=message,
                task_kind=task_kind,
                lane="autonomous",
            )
        except Exception:
            # Pool rejste (RuntimeError m.fl.) — sidste udvej: floor.
            return floor("pool-exhausted")

        # 5) Betalt-deepseek-guard (defense in depth). Poolen ekskluderer
        #    allerede betalt, men vi asserter det her.
        if isinstance(result, dict) and result.get("provider") == "deepseek":
            return floor("paid-blocked")

        # 6) Indholds-gate. Poolen validerer HTTP-status, ikke om svaret ER et
        #    svar. Målt 3/11-2026: en gratis coding-model uden værktøjsstøtte
        #    skrev sine værktøjskald som rå protokol-tokens, og 536 tegn
        #    token-skov gik i chatten som et «fuldført» svar.
        #    Et ubrugeligt svar er en fejl — så prøv kæden ÉN gang mere uden den
        #    udbyder der leverede skraldet, og fald ellers til floor. Uden dette
        #    stop er én dårlig model i puljen nok til at dræbe hele turen.
        if _ubrugeligt_svar(result):
            daarlig = str(result.get("provider") or "")
            _observe_central({
                "event": "fallback_bad_content",
                "lane": "autonomous",
                "provider": daarlig,
            })
            try:
                result = execute_cheap_lane_via_pool(
                    message=message,
                    task_kind=task_kind,
                    lane="autonomous",
                    skip_providers=frozenset({daarlig}) if daarlig else frozenset(),
                )
            except Exception:  # poolen kunne ikke svare uden den udbyder — bund er en gyldig udgang
                return floor("bad-content")
            if _ubrugeligt_svar(result):
                return floor("bad-content")

        return finish(result)
