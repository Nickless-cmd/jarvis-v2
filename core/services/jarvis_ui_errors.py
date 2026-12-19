"""User-facing diagnostics for jarvis-ui blocks."""
from __future__ import annotations

import json
import logging
from collections.abc import Mapping

logger = logging.getLogger("core.services.jarvis_ui_guard")


def fejl_i_flader(
    text: str,
    *,
    run_id: str = "",
    tool_results: Mapping[str, object] | None = None,
) -> list[str]:
    """Returnér de fejl der gør en ``jarvis-ui``-blok død eller ufuldstændig.

    Baggrund (målt 25/10-2026, Bjørn): «disse fejler stadig … kan vi ikke
    sørge for hvis formatet ikke er korrekt, afvises den inden den vises og du
    kan korrigere?» — og han har ret i at det er den rigtige rækkefølge.

    ``normalisér`` reparerer og degraderer, men den kaster diagnosen væk: den
    ved PRÆCIS hvad der er galt (``_diagnosticér`` returnerer feltniveau), og
    alligevel ender brugeren med en degraderet linje eller en tom flade. Denne
    funktion er den samme viden, givet videre — så kalderen kan spørge modellen
    ÉN gang i stedet for at lade runden slutte med en fejl.

    To former tjekkes, og den anden er den der reelt rammer brugeren:

    1. En korrekt fence med defekt indhold.
    2. En bar ``jarvis-ui {…}`` UDEN fence. Den renderes som rå tekst, og
       ``normalisér`` ser den slet ikke — den leder efter ```` ```jarvis-ui ````.
       Målt 25/10-2026: Bjørn pastede præcis denne form tilbage til mig.

    Returnerer en liste af læsbare fejl. Tom liste = intet at rette.
    """
    # Resolve the original facade at call time for existing integrations.
    from core.services.jarvis_ui_guard import (
        _FENCE_BLOK, _BAR_BLOK, _bind_indhold, _validér, _reparer_json,
        _ret_laengder, _diagnosticér, _tekst,
    )
    if not text or "jarvis-ui" not in text:
        return []
    if not run_id:
        try:
            from core.services.run_autonomy_context import current_run_id
        except ImportError:  # uden run-kontekst bindes kun via eksplicit tool_results
            current_run_id = None
        if current_run_id is not None:
            run_id = current_run_id()  # kaster aldrig (se run_autonomy_context)
    fejl: list[str] = []
    try:
        for match in _FENCE_BLOK.finditer(text):
            indhold = (match.group(1) or "").strip()
            if not indhold:
                fejl.append("en jarvis-ui-blok er tom")
                continue
            bundet, bind_fejl = _bind_indhold(
                indhold, tool_results=tool_results, run_id=run_id,
            )
            if bind_fejl:
                fejl.extend(bind_fejl)
                continue
            indhold = bundet
            gyldig, grund = _validér(indhold)
            if not gyldig:
                # Kan den repareres, er der intet at spørge om — normalisér klarer den.
                repareret = _reparer_json(indhold)
                json_repareret = repareret != indhold
                laengder_repareret = False
                repareret, bind_fejl = _bind_indhold(
                    repareret, tool_results=tool_results, run_id=run_id,
                )
                if bind_fejl:
                    fejl.extend(bind_fejl)
                    continue
                if not _validér(repareret)[0]:
                    justeret = _ret_laengder(repareret)
                    if justeret != repareret and _validér(justeret)[0]:
                        repareret = justeret
                        laengder_repareret = True
                if _validér(repareret)[0]:
                    slags = (
                        "json repareret"
                        if json_repareret
                        else "længder repareret"
                        if laengder_repareret
                        else "automatisk repareret"
                    )
                    fejl.append(
                        f"auto-reparation: nodePath=$; property=(blok); "
                        f"reference=(ingen); grund={slags}: {grund}"
                    )
                    continue
                fejl.append(f"blokken kan ikke parses: {grund}")
                continue
            try:
                data = json.loads(indhold)
            except Exception:  # allerede valideret ovenfor; dette er kun for at hente typen
                continue
            niveau, skema_fejl = _diagnosticér(data)
            if niveau != "ok" and skema_fejl:
                typ = _tekst(data.get("type")) or "ukendt"
                prefiks = "delvist tab i " if niveau == "delvis" else ""
                fejl.append(f"{prefiks}{typ}: {'; '.join(skema_fejl)[:300]}")

        # Form 2: bar ``jarvis-ui {…}`` uden fence. ``normalisér`` ser den ikke,
        # så den når chatten som rå tekst. Det er den fejl brugeren faktisk ser.
        for raa in _BAR_BLOK.finditer(text):
            indhold = (raa.group(1) or "").strip()
            if not indhold:
                continue
            gyldig, grund = _validér(indhold)
            if not gyldig:
                fejl.append(
                    "en jarvis-ui-blok står uden ```-hegn og kan ikke parses: "
                    + grund
                )
                continue
            fejl.append(
                "en jarvis-ui-blok står uden ```-hegn — den vises som rå tekst "
                "i stedet for en flade"
            )
    except Exception:  # fail-open: en fejl her må aldrig koste et svar
        logger.debug("jarvis_ui_guard: fejl_i_flader fejlede")
        return []
    return fejl
