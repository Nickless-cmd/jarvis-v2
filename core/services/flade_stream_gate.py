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

Hvad gaten dækker: både fencede ```` ```jarvis-ui ````-blokke og den bare form
``jarvis-ui {…}`` ved linjestart uden hegn. En uafsluttet blok holdes tilbage
indtil den er komplet (lukke-fence, afbalanceret/afsluttet bare JSON-blok, loft
eller ``flush``), så rå JSON ikke slipper ud gennem streamen mens persistensen
degraderer den.
"""

from __future__ import annotations

import logging

from core.services.jarvis_ui_guard import (
    _BAR_START_KUN_NAVN,
    _BAR_START_SAMME_LINJE,
    _ligner_json_fortsaettelse,
    _opdater_json_dybde,
)

logger = logging.getLogger(__name__)

#: Markøren der åbner en flade. Samme form som guardens ``_FENCE_OPEN``.
_FENCE_OPEN = "```jarvis-ui"

#: Bare flade-markør ved linjestart uden fence.
_BAR_NAVN = "jarvis-ui"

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


def _uafsluttet_bar_markor(
    tekst: str,
    *,
    linjestart: bool,
    i_andet_hegn: bool,
) -> int:
    """Længden af en hale ved linjestart der kan blive en bar ``jarvis-ui``-blok."""
    if not tekst or i_andet_hegn:
        return 0
    last_nl = tekst.rfind("\n")
    if last_nl != -1:
        efter_nl = tekst[last_nl + 1 :]
        if efter_nl.strip(" \t") == "":
            prev_nl = tekst.rfind("\n", 0, last_nl)
            prev_start = prev_nl + 1 if prev_nl != -1 else 0
            if prev_nl != -1 or linjestart:
                if _BAR_START_KUN_NAVN.match(tekst[prev_start:last_nl]):
                    return len(tekst) - prev_start
    cur_start = last_nl + 1 if last_nl != -1 else 0
    if last_nl != -1 or linjestart:
        cur_line = tekst[cur_start:]
        rest = cur_line.lstrip(" \t")
        if rest:
            if _BAR_NAVN.startswith(rest):
                return len(tekst) - cur_start
            if rest.startswith(_BAR_NAVN) and rest[len(_BAR_NAVN) :].strip(" \t") == "":
                return len(tekst) - cur_start
    return 0


def _kan_blive_json_fortsaettelse(del_linje: str) -> bool:
    """True hvis en ufærdig linje stadig kan udvikle sig til JSON-fortsættelse."""
    s = del_linje.lstrip(" \t")
    if not s:
        return True
    if s.startswith(("```", "~~~")):
        return False
    return s[0] in '"{}[],:-0123456789tfn'


def _find_bar_blok_slut_i_hold(hold: str) -> int | None:
    """Returnér slut-indeks (ekskl. afsluttende ``\\n``) hvis bar blok er færdig.

    Returnerer ``None`` når der stadig ventes på mere input.
    """
    nl0 = hold.find("\n")
    if nl0 == -1:
        return None
    linje0 = hold[:nl0]
    m0 = _BAR_START_SAMME_LINJE.match(linje0)
    if m0:
        dybde, i_streng = _opdater_json_dybde(m0.group(1), 0, False)
        if dybde <= 0:
            return nl0
        pos = nl0 + 1
    else:
        # Form 2: ``jarvis-ui\n{...``
        nl1 = hold.find("\n", nl0 + 1)
        if nl1 == -1:
            return None
        linje1 = hold[nl0 + 1 : nl1]
        dybde, i_streng = _opdater_json_dybde(linje1.lstrip(" \t"), 0, False)
        if dybde <= 0:
            return nl1
        pos = nl1 + 1

    while dybde > 0:
        next_nl = hold.find("\n", pos)
        if next_nl == -1:
            rest = hold[pos:]
            if rest and not _kan_blive_json_fortsaettelse(rest):
                return pos - 1
            return None
        next_line = hold[pos:next_nl]
        if not _ligner_json_fortsaettelse(next_line):
            return pos - 1
        dybde, i_streng = _opdater_json_dybde(next_line, dybde, i_streng)
        if dybde <= 0:
            return next_nl
        pos = next_nl + 1
    return pos - 1


class FladeReleaseGate:
    """Holder uafsluttede ``jarvis-ui``-blokke tilbage og validerer dem ved luk.

    ``feed`` returnerer den tekst der må frigives nu. Almindelig prosa kommer
    uændret og straks igennem; kun en flade (fenced eller bar) holdes, og kun
    indtil den er komplet.
    """

    def __init__(self, *, run_id: str = "", maks_hold: int = _MAKS_HOLD) -> None:
        self._run_id = str(run_id or "")
        self._maks = int(maks_hold)
        self._hold = ""
        self._i_fence = False
        self._i_bar = False
        self._i_andet_hegn = False
        self._andet_hegn_tegn = ""
        self._linjestart = True
        self._degraderet = 0

    @property
    def degraderet(self) -> int:
        """Antal blokke denne gate har degraderet. Til telemetri og tests."""
        return self._degraderet

    @property
    def holder(self) -> bool:
        """True når der lige nu ligger en uafsluttet flade tilbage."""
        return self._i_fence or self._i_bar

    def _avancer_tilstand(self, tekst: str) -> None:
        """Opdatér linjestart og evt. omgivende ikke-jarvis-ui kodehegn."""
        pos = 0
        n = len(tekst)
        while pos < n:
            nl = tekst.find("\n", pos)
            linje = tekst[pos:nl] if nl != -1 else tekst[pos:]
            if self._linjestart:
                strippet = linje.lstrip()
                if not self._i_andet_hegn:
                    if (
                        strippet.startswith("```")
                        and not strippet.startswith(_FENCE_OPEN)
                        and "`" not in strippet.lstrip("`")
                    ):
                        self._i_andet_hegn = True
                        self._andet_hegn_tegn = "```"
                    elif strippet.startswith("~~~") and "~" not in strippet.lstrip("~"):
                        self._i_andet_hegn = True
                        self._andet_hegn_tegn = "~~~"
                else:
                    if (
                        strippet.startswith(self._andet_hegn_tegn)
                        and strippet.strip(self._andet_hegn_tegn[0]).strip() == ""
                    ):
                        self._i_andet_hegn = False
                        self._andet_hegn_tegn = ""
            if nl == -1:
                if linje.strip(" \t"):
                    self._linjestart = False
                break
            pos = nl + 1
            self._linjestart = True

    def _find_foerste_bar_start(self, tekst: str) -> tuple[int, bool]:
        """Find indeks for første bare ``jarvis-ui``-blok i ``tekst``.

        Returnerer ``(indeks_eller_minus_1, i_andet_hegn_ved_slut)``.
        """
        pos = 0
        n = len(tekst)
        at_start = self._linjestart
        in_other = self._i_andet_hegn
        hegn = self._andet_hegn_tegn
        while pos < n:
            nl = tekst.find("\n", pos)
            linje = tekst[pos:nl] if nl != -1 else tekst[pos:]
            if at_start:
                strippet = linje.lstrip()
                if not in_other:
                    if (
                        strippet.startswith("```")
                        and not strippet.startswith(_FENCE_OPEN)
                        and "`" not in strippet.lstrip("`")
                    ):
                        if nl != -1 or not _FENCE_OPEN.startswith(strippet):
                            in_other = True
                            hegn = "```"
                    elif strippet.startswith("~~~") and "~" not in strippet.lstrip("~"):
                        in_other = True
                        hegn = "~~~"
                    else:
                        if _BAR_START_SAMME_LINJE.match(linje):
                            return pos, in_other
                        if nl != -1 and _BAR_START_KUN_NAVN.match(linje):
                            next_pos = nl + 1
                            if next_pos < n:
                                next_nl = tekst.find("\n", next_pos)
                                next_line = (
                                    tekst[next_pos:next_nl]
                                    if next_nl != -1
                                    else tekst[next_pos:]
                                )
                                if next_line.lstrip(" \t").startswith("{"):
                                    return pos, in_other
                else:
                    if strippet.startswith(hegn) and strippet.strip(hegn[0]).strip() == "":
                        if nl != -1 or len(strippet) >= 3:
                            in_other = False
                            hegn = ""
            if nl == -1:
                break
            pos = nl + 1
            at_start = True
        return -1, in_other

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
                        self._linjestart = False
                    break
                blok = self._hold[: slut + 3]
                self._hold = self._hold[slut + 3 :]
                ud.append(self._frigiv(blok))
                self._i_fence = False
                self._linjestart = False
                continue
            if self._i_bar:
                bar_slut = _find_bar_blok_slut_i_hold(self._hold)
                if bar_slut is None:
                    if len(self._hold) > self._maks:
                        logger.warning(
                            "flade-gate: bar jarvis-ui lukkede ikke inden for %d tegn "
                            "(run=%s) — degraderet", self._maks, self._run_id)
                        ud.append(self._degrader())
                        self._hold = ""
                        self._i_bar = False
                        self._linjestart = False
                    break
                blok = self._hold[:bar_slut]
                self._hold = self._hold[bar_slut:]
                ud.append(self._frigiv(blok))
                self._i_bar = False
                self._linjestart = False
                continue

            start_fence = self._hold.find(_FENCE_OPEN)
            start_bar, i_andet_ved_slut = self._find_foerste_bar_start(self._hold)
            if start_fence == -1 and start_bar == -1:
                hale_fence = _uafsluttet_markor(self._hold)
                hale_bar = _uafsluttet_bar_markor(
                    self._hold,
                    linjestart=self._linjestart,
                    i_andet_hegn=i_andet_ved_slut,
                )
                hale = max(hale_fence, hale_bar)
                if hale:
                    frigivet = self._hold[: len(self._hold) - hale]
                    if frigivet:
                        self._avancer_tilstand(frigivet)
                        ud.append(frigivet)
                    self._hold = self._hold[len(self._hold) - hale :]
                else:
                    self._avancer_tilstand(self._hold)
                    ud.append(self._hold)
                    self._hold = ""
                break
            if start_fence != -1 and (start_bar == -1 or start_fence <= start_bar):
                if start_fence:
                    frigivet = self._hold[:start_fence]
                    self._avancer_tilstand(frigivet)
                    ud.append(frigivet)
                self._hold = self._hold[start_fence:]
                self._i_fence = True
                continue
            if start_bar:
                frigivet = self._hold[:start_bar]
                self._avancer_tilstand(frigivet)
                ud.append(frigivet)
            self._hold = self._hold[start_bar:]
            self._i_bar = True
        return "".join(ud)

    def flush(self) -> str:
        """Frigiv det sidste. En uafsluttet fence degraderes; en bar blok valideres."""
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
        if self._i_bar:
            self._i_bar = False
            return self._frigiv(rest)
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
