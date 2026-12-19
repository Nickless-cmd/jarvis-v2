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
import re
import secrets
from dataclasses import dataclass, replace

from core.services.jarvis_ui_guard import (
    _BAR_START_KUN_NAVN,
    _BAR_START_SAMME_LINJE,
    _ligner_json_fortsaettelse,
    _opdater_json_dybde,
)

logger = logging.getLogger(__name__)

#: Markøren der åbner en flade. Samme form som guardens ``_FENCE_OPEN``.
_FENCE_OPEN = "```jarvis-ui"
_CONTAINER_PREFIX = re.compile(r'(?:(?:>[ \t]?|[-+*][ \t]+|\d{1,9}[.)][ \t]+)[ \t]{0,3})+')

#: Bare flade-markør ved linjestart uden fence.
_BAR_NAVN = "jarvis-ui"

#: Hvad en blok degraderes til. SKAL være identisk med
#: ``jarvis_ui_guard._DEGRADERET`` — pariteten er vogtet af en test.
_DEGRADERET = "*(en flade kunne ikke vises — dataene passede ikke sammen)*"

#: Loft for hvor meget der må holdes tilbage. Samme størrelse som guardens
#: ``KONTROL_MAX_TEGN``: en fence der ikke lukker inden for dette kan ikke blive
#: en gyldig flade, og et runaway må ikke kunne hænge streamen.
_MAKS_HOLD = 20000
_MAX_IDENTITY_SURFACES = 32


@dataclass(frozen=True, slots=True)
class FladeFejl:
    """Én udsendt markør: den rå blok og validatorens fejl. Kun i hukommelsen.

    ``blok`` er tom når der ikke findes en komplet blok at reparere (afbrudt
    eller for stor). Posten skal stadig med, så nummereringen af markører holder.
    """

    blok: str
    fejl: str
    surface_id: str = ""
    revision: int = 0
    start: int = -1
    end: int = -1


@dataclass(frozen=True, slots=True)
class SurfaceOccurrence:
    """Identity and Python-character span in one released text result."""

    surface_id: str
    revision: int
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class GateResult:
    text: str
    surfaces: tuple[SurfaceOccurrence, ...] = ()
    identity_overflow: bool = False
    degradations: tuple[SurfaceOccurrence, ...] = ()


class _Fragments(list[str]):
    """List with the length of emitted text maintained in constant time."""

    def __init__(self) -> None:
        super().__init__()
        self.length = 0

    def append(self, text: str) -> None:
        self.length += len(text)
        super().append(text)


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


def _scan_fence_end(text: str, pos: int, in_string: bool, escaped: bool, marker: str = '```'):
    """Find a fence outside JSON strings, retaining at most two pending ticks."""
    while pos < len(text):
        char = text[pos]
        if in_string:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char == marker[0]:
            if len(text) - pos < len(marker):
                break
            if text[pos:pos + len(marker)] == marker:
                return pos, pos, in_string, escaped
        pos += 1
    return None, pos, in_string, escaped


def _uafsluttet_kodehegn(tekst: str, *, linjestart: bool) -> int:
    """Hold an unfinished fence line until its complete delimiter is known."""
    nl = tekst.rfind('\n')
    if nl < 0 and not linjestart:
        return 0
    start = nl + 1
    line = tekst[start:]
    stripped = line.lstrip(' \t')
    container = _CONTAINER_PREFIX.match(stripped)
    if container:
        stripped = stripped[container.end():]
        if not stripped:
            return len(line)
    elif stripped in ('-', '+', '*') or re.fullmatch(r'\d{1,9}[.)]?', stripped):
        return len(line)
    if stripped and stripped[0] in '`~':
        count = len(stripped) - len(stripped.lstrip(stripped[0]))
        if count and (count < 3 or stripped[0] == '~' or '`' not in stripped[count:]):
            return len(line)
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

    def __init__(self, *, run_id: str = "", maks_hold: int = _MAKS_HOLD,
                 identity_enabled: bool = False, fail_closed: bool = False,
                 fejlsink: list[FladeFejl] | None = None) -> None:
        #: Modtager én ``FladeFejl`` pr. markør en fail-closed gate udsender.
        self.fejlsink = fejlsink
        self._run_id = str(run_id or "")
        self._maks = int(maks_hold)
        self._hold = ""
        self._i_fence = False
        self._i_bar = False
        self._i_andet_hegn = False
        self._andet_hegn_tegn = ""
        self._linjestart = True
        self._linje_indryk = 0
        self._inline_ticks = 0
        self._inline_backslashes = 0
        self._degraderet = 0
        self._identity_enabled = identity_enabled is True
        self._identity_count = 0
        self._identity_overflow = False
        self._emitted_chars = 0
        self._fail_closed = fail_closed is True
        self._discard_kind = ''
        self._discard_tail = ''
        self._discard_stack: list[str] = []
        self._discard_started = False
        self._discard_string = False
        self._discard_escape = False
        self._discard_finished = False
        self._discard_unsafe = False
        self._fence_cursor = len(_FENCE_OPEN)
        self._fence_string = False
        self._fence_escape = False
        self._fence_marker = '```'
        self._fence_open_len = len(_FENCE_OPEN)

    @property
    def degraderet(self) -> int:
        """Antal blokke denne gate har degraderet. Til telemetri og tests."""
        return self._degraderet

    @property
    def holder(self) -> bool:
        """True når der lige nu ligger en uafsluttet flade tilbage."""
        return self._i_fence or self._i_bar

    @property
    def pending(self) -> bool:
        """Whether text is buffered or being discarded across a boundary."""
        return bool(self._hold or self._discard_kind)

    def _discard_overflow(self) -> bool:
        """Discard without buffering until a provable close; preserve following prose."""
        if self._discard_kind == 'ambiguous_header':
            self._hold = ''
            return False
        if self._discard_kind == 'fence':
            data = self._discard_tail + self._hold
            end, pos, self._discard_string, self._discard_escape = _scan_fence_end(
                data, 0, self._discard_string, self._discard_escape, self._fence_marker)
            if end is None:
                self._discard_tail = data[pos:]
                self._hold = ''
                return False
            self._hold = data[end + len(self._fence_marker):]
            self._discard_tail = ''
            self._discard_kind = ''
            self._fence_marker = '```'
            self._fence_open_len = len(_FENCE_OPEN)
            return True
        for i, char in enumerate(self._hold):
            if self._discard_unsafe:
                break
            if self._discard_finished:
                if char == '\n':
                    self._hold = self._hold[i:]
                    self._discard_kind = ''
                    return True
                if char not in ' \t\r':
                    self._discard_unsafe = True
                continue
            if self._discard_string:
                if self._discard_escape:
                    self._discard_escape = False
                elif char == '\\':
                    self._discard_escape = True
                elif char == '"':
                    self._discard_string = False
                continue
            if not self._discard_started and char not in ' \t\r\n{[':
                self._discard_unsafe = True
            elif char == '"' and self._discard_started:
                self._discard_string = True
            elif char in '{[':
                self._discard_started = True
                self._discard_stack.append(char)
                if len(self._discard_stack) > 128:
                    self._discard_unsafe = True
            elif char in '}]' and self._discard_started:
                if not self._discard_stack or self._discard_stack[-1] != ('{' if char == '}' else '['):
                    self._discard_unsafe = True
                else:
                    self._discard_stack.pop()
                    self._discard_finished = not self._discard_stack
        self._hold = ''
        return False

    def _avancer_tilstand(self, tekst: str) -> None:
        """Opdatér linjestart og evt. omgivende ikke-jarvis-ui kodehegn."""
        pos = 0
        n = len(tekst)
        while pos < n:
            nl = tekst.find("\n", pos)
            linje = tekst[pos:nl] if nl != -1 else tekst[pos:]
            if self._linjestart:
                for char in linje:
                    if char == ' ':
                        self._linje_indryk += 1
                    elif char == '\t':
                        self._linje_indryk += 4 - self._linje_indryk % 4
                    else:
                        break
            # Inline spans belong to a paragraph: a blank line ends it even
            # when its opening delimiter was never matched.
            if nl != -1 and self._linjestart and not linje.strip(" \t"):
                self._inline_ticks = 0
            var_i_hegn = self._i_andet_hegn
            if self._linjestart and self._linje_indryk < 4 and not self._inline_ticks:
                strippet = linje.lstrip()
                if not self._i_andet_hegn:
                    if (
                        strippet.startswith("```")
                        and not strippet.startswith(_FENCE_OPEN)
                        and "`" not in strippet.lstrip("`")
                    ):
                        self._i_andet_hegn = True
                        self._andet_hegn_tegn = "`" * (len(strippet) - len(strippet.lstrip('`')))
                    elif strippet.startswith("~~~"):
                        self._i_andet_hegn = True
                        self._andet_hegn_tegn = "~" * (len(strippet) - len(strippet.lstrip('~')))
                else:
                    if (
                        strippet.startswith(self._andet_hegn_tegn)
                        and strippet.strip(self._andet_hegn_tegn[0]).strip() == ""
                    ):
                        self._i_andet_hegn = False
                        self._andet_hegn_tegn = ""
            if not var_i_hegn and not self._i_andet_hegn and self._linje_indryk < 4:
                i = 0
                while i < len(linje):
                    char = linje[i]
                    if char == '\\':
                        self._inline_backslashes += 1
                        i += 1
                        continue
                    if char == '`':
                        end = i + 1
                        while end < len(linje) and linje[end] == '`':
                            end += 1
                        length = end - i
                        if self._inline_ticks == length:
                            self._inline_ticks = 0
                        elif not self._inline_ticks and self._inline_backslashes % 2 == 0:
                            self._inline_ticks = length
                        i = end
                    else:
                        i += 1
                    self._inline_backslashes = 0
            if nl == -1:
                if linje.strip(" \t"):
                    self._linjestart = False
                break
            pos = nl + 1
            self._linjestart = True
            self._linje_indryk = 0
            self._inline_backslashes = 0

    def _find_foerste_bar_start(self, tekst: str) -> tuple[int, bool]:
        """Find indeks for første bare ``jarvis-ui``-blok i ``tekst``.

        Returnerer ``(indeks_eller_minus_1, i_andet_hegn_ved_slut)``.
        """
        pos = 0
        n = len(tekst)
        at_start = self._linjestart
        in_other = self._i_andet_hegn
        hegn = self._andet_hegn_tegn
        indent = self._linje_indryk
        while pos < n:
            nl = tekst.find("\n", pos)
            linje = tekst[pos:nl] if nl != -1 else tekst[pos:]
            line_indent = indent
            for char in linje:
                if char == ' ':
                    line_indent += 1
                elif char == '\t':
                    line_indent += 4 - line_indent % 4
                else:
                    break
            if at_start and (in_other or line_indent < 4):
                strippet = linje.lstrip()
                if not in_other:
                    if (
                        strippet.startswith("```")
                        and not strippet.startswith(_FENCE_OPEN)
                        and "`" not in strippet.lstrip("`")
                    ):
                        if nl != -1 or not _FENCE_OPEN.startswith(strippet):
                            in_other = True
                            hegn = "`" * (len(strippet) - len(strippet.lstrip('`')))
                    elif strippet.startswith("~~~"):
                        in_other = True
                        hegn = "~" * (len(strippet) - len(strippet.lstrip('~')))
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
            indent = 0
        return -1, in_other

    def _find_alternative_surface(self, text: str):
        """Find a complete top-level Markdown header, skipping outer code."""
        pos, at_start, in_other = 0, self._linjestart, self._i_andet_hegn
        other, indent = self._andet_hegn_tegn, self._linje_indryk
        while pos < len(text):
            nl = text.find('\n', pos)
            if nl < 0:
                break  # incomplete header is retained by _uafsluttet_kodehegn
            line = text[pos:nl]
            stripped = line.lstrip(' \t')
            column = indent
            for char in line[:len(line) - len(stripped)]:
                column += 4 - column % 4 if char == '\t' else 1
            if at_start and column < 4:
                if in_other:
                    if stripped.startswith(other) and not stripped.strip(other[0]).strip():
                        in_other, other = False, ''
                else:
                    container = _CONTAINER_PREFIX.match(stripped)
                    header = stripped[container.end():] if container else stripped
                    marker_pattern = r'(`{3,}|~{3,})' if container else r'(`{4,}|~{3,})'
                    match = re.match('^' + marker_pattern + r'jarvis-ui(?:[ \t].*)?\r?$', header)
                    if match:
                        return pos, nl + 1 - pos, match.group(1)
                    opening = re.match(r'^(`{3,}|~{3,})', stripped)
                    if opening:
                        in_other, other = True, opening.group(1)
            pos, at_start, indent = nl + 1, True, 0
        return None

    def feed(self, text: str) -> str:
        """Tilføj tekst og returnér den del der må frigives nu."""
        return self._feed(text, structured=False)

    def feed_structured(self, text: str) -> GateResult:
        """Return released text and optional identities relative to that text."""
        return self._feed(text, structured=True)

    def _feed(self, text: str, *, structured: bool) -> str | GateResult:
        piece = str(text or "")
        # Never copy an unbounded provider delta into the pending buffer.
        if len(piece) <= 8192:
            return self._feed_piece(piece, structured=structured)
        parts: list[str] = []
        surfaces: list[SurfaceOccurrence] = []
        degradations: list[SurfaceOccurrence] = []
        offset = 0
        for pos in range(0, len(piece), 8192):
            result = self._feed_piece(piece[pos:pos + 8192], structured=structured)
            if structured:
                assert isinstance(result, GateResult)
                parts.append(result.text)
                surfaces.extend(SurfaceOccurrence(item.surface_id, item.revision,
                                                  item.start + offset, item.end + offset)
                                for item in result.surfaces)
                degradations.extend(SurfaceOccurrence(item.surface_id, item.revision,
                                                      item.start + offset, item.end + offset)
                                    for item in result.degradations)
                offset += len(result.text)
            else:
                assert isinstance(result, str)
                parts.append(result)
        output = "".join(parts)
        return GateResult(output, tuple(surfaces) if not self._identity_overflow else (),
                          self._identity_overflow,
                          tuple(degradations) if not self._identity_overflow else ()) if structured else output

    def _feed_piece(self, piece: str, *, structured: bool) -> str | GateResult:
        if piece:
            self._hold += piece
        if not self._hold:
            return GateResult("") if structured else ""
        surfaces: list[SurfaceOccurrence] | None = [] if structured and self._identity_enabled else None
        degradations: list[SurfaceOccurrence] | None = (
            [] if structured and (self._identity_enabled or self._kan_repareres) else None)
        ud: list[str] = _Fragments() if surfaces is not None else []
        while self._hold:
            if self._discard_kind:
                if self._discard_overflow():
                    self._linjestart = False
                    continue
                break
            if self._i_fence:
                slut, self._fence_cursor, self._fence_string, self._fence_escape = _scan_fence_end(
                    self._hold, self._fence_cursor, self._fence_string, self._fence_escape, self._fence_marker)
                if len(self._hold) > self._maks and (slut is None or slut + len(self._fence_marker) > self._maks):
                    ud.append(self._degrader(rapportér=True))
                    self._hold = self._hold[self._fence_open_len:]
                    self._i_fence = False
                    self._discard_kind = 'fence'
                    self._discard_string = self._discard_escape = False
                    self._fence_cursor = len(_FENCE_OPEN)
                    self._fence_string = self._fence_escape = False
                    continue
                if slut is None:
                    break
                end = slut + len(self._fence_marker)
                if self._fence_marker == '```' and self._fence_open_len == len(_FENCE_OPEN):
                    blok = self._hold[:end]
                else:
                    body = self._hold[self._fence_open_len:slut].rstrip('\r\n')
                    blok = _FENCE_OPEN + '\n' + body + '\n```'
                self._hold = self._hold[end:]
                self._append_surface(ud, surfaces, degradations, blok)
                self._i_fence = False
                self._fence_cursor = len(_FENCE_OPEN)
                self._fence_string = self._fence_escape = False
                self._fence_marker = '```'
                self._fence_open_len = len(_FENCE_OPEN)
                self._linjestart = False
                continue
            if self._i_bar:
                bar_slut = _find_bar_blok_slut_i_hold(self._hold)
                if len(self._hold) > self._maks and (bar_slut is None or bar_slut > self._maks):
                    ud.append(self._degrader(rapportér=True))
                    marker = self._hold.find(_BAR_NAVN)
                    self._hold = self._hold[marker + len(_BAR_NAVN):]
                    self._i_bar = False
                    self._discard_stack.clear()
                    self._discard_started = self._discard_string = self._discard_escape = False
                    self._discard_finished = self._discard_unsafe = False
                    self._discard_kind = 'bar'
                    continue
                if bar_slut is None:
                    break
                blok = self._hold[:bar_slut]
                self._hold = self._hold[bar_slut:]
                self._append_surface(ud, surfaces, degradations, blok)
                self._i_bar = False
                self._linjestart = False
                continue

            start_fence = self._hold.find(_FENCE_OPEN)
            start_bar, i_andet_ved_slut = self._find_foerste_bar_start(self._hold)
            alternative = self._find_alternative_surface(self._hold)
            if start_fence > 0 and self._hold[start_fence - 1] == '`':
                line_start = self._hold.rfind('\n', 0, start_fence) + 1
                before = self._hold[line_start:start_fence].lstrip(' \t')
                container = _CONTAINER_PREFIX.match(before)
                if container:
                    before = before[container.end():]
                if '\n' not in self._hold[start_fence:] and not before.strip(' `\t'):
                    prefix = self._hold[:line_start]
                    if prefix:
                        self._avancer_tilstand(prefix)
                        ud.append(prefix)
                        self._hold = self._hold[line_start:]
                    break
            if alternative and (start_fence < 0 or alternative[0] <= start_fence) and (start_bar < 0 or alternative[0] <= start_bar):
                start, opening_len, marker = alternative
                if start:
                    prefix = self._hold[:start]
                    self._avancer_tilstand(prefix)
                    ud.append(prefix)
                self._hold = self._hold[start:]
                self._inline_ticks = 0
                self._fence_marker = marker
                self._fence_open_len = opening_len
                self._fence_cursor = opening_len
                self._fence_string = self._fence_escape = False
                self._i_fence = True
                continue
            if start_fence == -1 and start_bar == -1:
                hale_fence = _uafsluttet_markor(self._hold)
                hale_bar = _uafsluttet_bar_markor(
                    self._hold,
                    linjestart=self._linjestart,
                    i_andet_hegn=i_andet_ved_slut,
                )
                hale_code = _uafsluttet_kodehegn(self._hold, linjestart=self._linjestart)
                hale_ticks = len(self._hold) - len(self._hold.rstrip('`'))
                hale = max(hale_fence, hale_bar, hale_code, hale_ticks)
                if max(hale_code, hale_ticks) > self._maks:
                    line = (self._hold[-hale_code:] if hale_code else self._hold).lstrip(' \t')
                    container = _CONTAINER_PREFIX.match(line)
                    if container:
                        line = line[container.end():]
                    if line and line[0] in '`~':
                        marker_len = len(line) - len(line.lstrip(line[0]))
                        remainder = line[marker_len:]
                        if marker_len >= 3 and (not remainder or 'jarvis-ui'.startswith(remainder)
                                                or remainder.startswith('jarvis-ui')):
                            prefix = self._hold[:-hale_code] if hale_code else ''
                            if prefix:
                                self._avancer_tilstand(prefix)
                                ud.append(prefix)
                            ud.append(self._degrader(rapportér=True))
                            self._hold = ''
                            self._discard_kind = 'ambiguous_header'
                            break
                    # Preserve the text but never infer a later surface from an
                    # unbounded, unresolved Markdown fence header.
                    self._avancer_tilstand(self._hold)
                    ud.append(self._hold)
                    self._hold = ''
                    self._i_andet_hegn = True
                    self._andet_hegn_tegn = '\0'
                    break
                if hale:
                    frigivet = self._hold[: len(self._hold) - hale]
                    if frigivet:
                        self._avancer_tilstand(frigivet)
                        ud.append(frigivet)
                    self._hold = self._hold[len(self._hold) - hale :]
                    # A bare marker followed by endless whitespace is ambiguous until
                    # JSON arrives. Bound that pending prefix and discard safely.
                    if hale_bar > self._maks:
                        ud.append(self._degrader(rapportér=True))
                        marker = self._hold.find(_BAR_NAVN)
                        self._hold = self._hold[marker + len(_BAR_NAVN):]
                        self._discard_stack.clear()
                        self._discard_started = self._discard_string = self._discard_escape = False
                        self._discard_finished = self._discard_unsafe = False
                        self._discard_kind = 'bar'
                        continue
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
                indrykket_kode = self._linjestart and self._linje_indryk >= 4
                if self._linjestart and not self._i_andet_hegn and not indrykket_kode:
                    # A fenced block interrupts a paragraph, including an
                    # unmatched inline delimiter on the preceding line.
                    self._inline_ticks = 0
                if self._i_andet_hegn or self._inline_ticks or indrykket_kode:
                    # Preserve examples inside another code fence as ordinary text.
                    ud.append(_FENCE_OPEN)
                    self._avancer_tilstand(_FENCE_OPEN)
                    self._hold = self._hold[len(_FENCE_OPEN):]
                    continue
                self._i_fence = True
                continue
            if start_bar:
                frigivet = self._hold[:start_bar]
                self._avancer_tilstand(frigivet)
                ud.append(frigivet)
            self._hold = self._hold[start_bar:]
            self._i_bar = True
        text = "".join(ud)
        self._emitted_chars += len(text)
        return GateResult(text, tuple(surfaces or ()) if not self._identity_overflow else (),
                          self._identity_overflow,
                          tuple(degradations or ()) if not self._identity_overflow else ()) if structured else text

    def _append_surface(self, ud: list[str], surfaces: list[SurfaceOccurrence] | None,
                        degradations: list[SurfaceOccurrence] | None, blok: str) -> None:
        fejl_foer = len(self.fejlsink) if self.fejlsink is not None else 0
        released, certified = self._release_block(blok, certify=surfaces is not None)
        if surfaces is not None and certified:
            start = ud.length
            occurrence = self._identity(start, start + len(released))
            if occurrence is not None:
                surfaces.append(occurrence)
        elif self.fejlsink is not None and len(self.fejlsink) == fejl_foer + 1:
            start = ud.length if isinstance(ud, _Fragments) else sum(len(del_) for del_ in ud)
            occurrence = self._identity(start, start + len(released))
            if occurrence is not None:
                if degradations is not None:
                    degradations.append(occurrence)
                self.fejlsink[-1] = replace(
                    self.fejlsink[-1], surface_id=occurrence.surface_id,
                    revision=occurrence.revision,
                    start=self._emitted_chars + occurrence.start,
                    end=self._emitted_chars + occurrence.end,
                )
        ud.append(released)

    def _identity(self, start: int, end: int) -> SurfaceOccurrence | None:
        if self._identity_count >= _MAX_IDENTITY_SURFACES:
            self._identity_overflow = True
            return None
        self._identity_count += 1
        return SurfaceOccurrence(secrets.token_urlsafe(24), 1, start, end)

    def flush(self) -> str:
        """Frigiv det sidste. En uafsluttet fence degraderes; en bar blok valideres."""
        return self._flush(structured=False)

    def flush_structured(self) -> GateResult:
        """Flush with identities for complete bare blocks, if enabled."""
        return self._flush(structured=True)

    def _flush(self, *, structured: bool) -> str | GateResult:
        if self._discard_kind:
            self._hold = ''
            self._discard_kind = ''
            return GateResult('') if structured else ''
        if not self._hold:
            return GateResult("") if structured else ""
        rest = self._hold
        self._hold = ""
        if self._i_fence:
            self._i_fence = False
            logger.warning(
                "flade-gate: uafsluttet fence ved stream-slut (run=%s) — "
                "degraderet", self._run_id)
            text = self._degrader(rapportér=True)
            return GateResult(text) if structured else text
        if self._i_bar:
            self._i_bar = False
            if structured and (self._identity_enabled or self._kan_repareres):
                ud = _Fragments()
                surfaces: list[SurfaceOccurrence] | None = [] if self._identity_enabled else None
                degradations: list[SurfaceOccurrence] = []
                self._append_surface(ud, surfaces, degradations, rest)
                released = "".join(ud)
                self._emitted_chars += len(released)
                return GateResult(released, tuple(surfaces or ()), self._identity_overflow,
                                  tuple(degradations))
            released, _ = self._release_block(rest, certify=False)
            self._emitted_chars += len(released)
            return GateResult(released) if structured else released
        self._emitted_chars += len(rest)
        return GateResult(rest) if structured else rest

    @property
    def _kan_repareres(self) -> bool:
        """En degraderet blok skal have identitet når den kan repareres, også uden pilot."""
        return self._fail_closed and self.fejlsink is not None

    def _frigiv(self, blok: str) -> str:
        """Validér en komplet blok med den autoritative kontrakt."""
        try:
            from core.services.jarvis_ui_guard import normalisér

            renset = normalisér(blok, run_id=self._run_id)
        except Exception:  # guarden er fail-open — en fejl må ikke tage svaret med
            logger.debug("flade-gate: kunne ikke validere blokken")
            self._noter_gate_fejl()
            return self._degrader()
        if renset.startswith(_FENCE_OPEN):
            return renset
        self._degraderet += 1
        return renset or _DEGRADERET

    def _release_block(self, blok: str, *, certify: bool) -> tuple[str, bool]:
        if not (certify or self._fail_closed):
            return self._frigiv(blok), False
        before = self._degraderet
        released, certified = self._frigiv_certified(blok)
        if self._fail_closed and not certified:
            if self._degraderet == before:
                # Tidlig fail-closed-afvisning uden at guarden degraderede (og
                # dermed tællede) blokken: tæl den her, ellers er den usynlig.
                self._degraderet += 1
                self._noter_gate_fejl()
            self._noter_fejl(blok)
            return _DEGRADERET, False
        return released, certified

    def _noter_fejl(self, blok: str) -> None:
        if self.fejlsink is None or not self._fail_closed:
            return
        fejl = "ufuldstændig eller for stor streamblok"
        if blok:
            try:
                from core.services.jarvis_ui_guard import fejl_i_flader
                fejl = "; ".join(fejl_i_flader(blok, run_id=self._run_id))[:600]
            except Exception:
                logger.debug("flade-gate: kunne ikke hente validatorfejlen")
            fejl = fejl or "blokken kunne ikke certificeres"
        self.fejlsink.append(FladeFejl(blok, fejl))

    def _frigiv_certified(self, blok: str) -> tuple[str, bool]:
        """Preserve legacy output while failing closed on uncertain validation."""
        try:
            from core.services.jarvis_ui_guard import _FENCE_BLOK, _normalisér_indre, _validér

            run_id = self._run_id
            if not run_id:
                try:
                    from core.services.run_autonomy_context import current_run_id
                except ImportError:
                    current_run_id = None
                if current_run_id is not None:
                    run_id = current_run_id()
            try:
                renset = _normalisér_indre(blok, run_id=run_id, tool_results=None)
                normaliseret = True
            except Exception:
                renset, normaliseret = blok, False
            if not renset.startswith(_FENCE_OPEN):
                self._degraderet += 1
                return renset or _DEGRADERET, False
            match = _FENCE_BLOK.fullmatch(renset)
            if normaliseret and match:
                try:
                    return renset, bool(_validér(match.group(1).strip())[0])
                except Exception:
                    logger.debug("flade-gate: validering fejlede")
            return renset, False
        except Exception:
            logger.debug("flade-gate: kunne ikke certificere blokken")
            self._noter_gate_fejl()
            return self._degrader(), False

    def _noter_gate_fejl(self) -> None:
        """Tæl en gate-fejl (guarden kastede) uden at røre fejlsinken eller leveringen."""
        try:
            from core.services.flade_server_taeller import noter
            noter('degraderet', fejl='gate-fejl', run_id=self._run_id)
        except Exception:
            pass  # observability never changes delivery

    def _degrader(self, *, rapportér: bool = False) -> str:
        self._degraderet += 1
        if rapportér:
            self._noter_fejl("")
            try:
                from core.services.flade_server_taeller import noter
                noter('degraderet', fejl='ufuldstændig eller for stor streamblok', run_id=self._run_id)
            except Exception:
                pass  # observability never changes delivery
        return _DEGRADERET
