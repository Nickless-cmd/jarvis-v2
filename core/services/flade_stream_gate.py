"""Flade-frigivelsesgate — én autoritativ præsentationskontrakt på udgangen.

Live-visning, persistens og historisk genindlæsning skal være projektioner af
SAMME validerede tekst. Denne gate er det ene sted hvor en ``jarvis-ui``-fence
passerer fra model til bruger: en blok der ikke kan parses når aldrig skærmen
som rå JSON, og det der gemmes er præcis det skærmen viste.

Baggrund (målt 2/12-2026): en brudt ``comparison``-blok — ``values``-arrayet
manglede sin lukkende ``]`` — blev streamet rå til skærmen, mens persistensen
degraderede den. To projektioner af samme svar viste to forskellige ting indtil
en genindlæsning. Lappen var en efterfølgende korrektionsmekanisme; årsagen var
at der ikke fandtes et fælles frigivelsespunkt.

Hvorfor hold frem for korrektion: en flade kan alligevel ikke rendres før den er
komplet, så at holde den tilbage koster ingen visningstid. Den omkringliggende
prosa frigives straks — gaten blokerer aldrig tekst, kun uafsluttede fences.

Hvad gaten IKKE dækker: den bare form ``jarvis-ui {…}`` uden hegn. Den kræver
en afsluttet linje for at kunne genkendes (``$`` i guardens regex), og en
streamende model kan ikke afgøre om linjen er færdig. Den form valideres
fortsat ved finalize.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

#: Markøren der åbner en flade. Samme form som guardens ``_FENCE_OPEN``.
_FENCE_OPEN = "```jarvis-ui"

#: Hvad en blok degraderes til. SKAL være identisk med
#: ``jarvis_ui_guard._DEGRADERET`` — pariteten er vogtet af en test.
_DEGRADERET = "*(en flade kunne ikke vises — dataene passede ikke sammen)*"

#: Loft for hvor meget der må holdes tilbage. Samme størrelse som guardens
#: ``KONTROL_MAX_TEGN``: en fence der ikke lukker inden for dette kan ikke blive
#: en gyldig flade, og et runaway må ikke kunne hænge streamen.
_MAKS_HOLD = 20000


def _uafsluttet_markor(tekst: str) -> int:
    """Længden af den længste hale der er et ufuldstændigt fence-prefix.

    En delta kan slutte midt i markøren (``…```jar``). Den hale må ikke frigives
    som prosa, for så ville det næste delta gøre den til en flade midt i teksten.
    """
    if not tekst:
        return 0
    for n in range(min(len(_FENCE_OPEN) - 1, len(tekst)), 0, -1):
        if tekst[-n:] == _FENCE_OPEN[:n]:
            return n
    return 0


class FladeReleaseGate:
    """Holder uafsluttede ``jarvis-ui``-fences tilbage og validerer dem ved luk.

    ``feed`` returnerer den tekst der må frigives nu. Almindelig prosa kommer
    uændret og straks igennem; kun en flade holdes, og kun indtil den er komplet.
    """

    def __init__(self, *, run_id: str = "", maks_hold: int = _MAKS_HOLD) -> None:
        self._run_id = str(run_id or "")
        self._maks = int(maks_hold)
        self._hold = ""
        self._i_fence = False
        self._degraderet = 0

    @property
    def degraderet(self) -> int:
        """Antal blokke denne gate har degraderet. Til telemetri og tests."""
        return self._degraderet

    @property
    def holder(self) -> bool:
        """True når der lige nu ligger en uafsluttet fence tilbage."""
        return self._i_fence

    def feed(self, text: str) -> str:
        """Tilføj tekst og returnér den del der må frigives nu."""
        piece = str(text or "")
        if piece:
            self._hold += piece
        if not self._hold:
            return ""
        ud: list[str] = []
        while self._hold:
            if self._i_fence:
                slut = self._hold.find("```", len(_FENCE_OPEN))
                if slut == -1:
                    if len(self._hold) > self._maks:
                        logger.warning(
                            "flade-gate: fence lukkede ikke inden for %d tegn "
                            "(run=%s) — degraderet", self._maks, self._run_id)
                        ud.append(self._degrader())
                        self._hold = ""
                        self._i_fence = False
                    break
                blok = self._hold[: slut + 3]
                self._hold = self._hold[slut + 3 :]
                ud.append(self._frigiv(blok))
                self._i_fence = False
                continue
            start = self._hold.find(_FENCE_OPEN)
            if start == -1:
                hale = _uafsluttet_markor(self._hold)
                if hale:
                    ud.append(self._hold[: len(self._hold) - hale])
                    self._hold = self._hold[len(self._hold) - hale :]
                else:
                    ud.append(self._hold)
                    self._hold = ""
                break
            if start:
                ud.append(self._hold[:start])
            self._hold = self._hold[start:]
            self._i_fence = True
        return "".join(ud)

    def flush(self) -> str:
        """Frigiv det sidste. En fence der aldrig lukkede degraderes."""
        if not self._hold:
            return ""
        rest = self._hold
        self._hold = ""
        if self._i_fence:
            self._i_fence = False
            logger.warning(
                "flade-gate: uafsluttet fence ved stream-slut (run=%s) — "
                "degraderet", self._run_id)
            return self._degrader()
        return rest

    def _frigiv(self, blok: str) -> str:
        """Validér en komplet blok med den autoritative kontrakt."""
        try:
            from core.services.jarvis_ui_guard import normalisér

            renset = normalisér(blok, run_id=self._run_id)
        except Exception:  # guarden er fail-open — en fejl må ikke tage svaret med
            logger.debug("flade-gate: kunne ikke validere blokken", exc_info=True)
            return self._degrader()
        if renset.startswith(_FENCE_OPEN):
            return renset
        self._degraderet += 1
        return renset or _DEGRADERET

    def _degrader(self) -> str:
        self._degraderet += 1
        return _DEGRADERET
