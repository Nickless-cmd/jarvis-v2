"""Incremental content roles shared by every visible provider and persistence.

Declarations classify partial answers, never terminal runtime intent. Work defaults
are explicit commentary; the runtime's separate delivery call owns terminal text.
Only line-start declarations outside fenced code are protocol. No prose is buffered.
"""
from __future__ import annotations

import re
import secrets

from core.services.code_answer_boundary import LineQuoting
from core.services.flade_stream_gate import _DEGRADERET

_MARKERS = {'[[jarvis:answer]]': 'final_answer', '[[jarvis:commentary]]': 'commentary'}
#: Kald der afslutter en tur uden at være arbejde: et svar foran dem er stadig turens sidste svar.
CLOSING_TOOLS = frozenset({'suggest_next_task', 'pause_and_ask'})
_FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})(.*)$')


class ContentPhaseStream:
    """Hold only a possible declaration prefix; emit ordinary text immediately."""

    def __init__(self) -> None:
        self.phase = 'commentary'
        self.pending = ''
        self.line = ''
        self.line_start = True
        self.fence = ''
        self.quoting = LineQuoting()

    def feed(self, text: str) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        literal: list[str] = []
        def emit():
            if literal:
                out.append((self.phase, ''.join(literal)))
                literal.clear()
        for char in text:
            if self.pending or (not self.fence and char == '['
                                and (self.line_start or self.quoting.midline_marker_allowed())):
                self.pending += char
                if any(marker.startswith(self.pending) for marker in _MARKERS):
                    if self.pending in _MARKERS:
                        emit()
                        self.phase = _MARKERS[self.pending]
                        self.pending = ''
                        self.line_start = False
                    continue
                literal.append(self.pending)
                self.line = self.pending[:512]
                self.quoting.note('[')
                self.line_start = False
                self.pending = ''
            else:
                literal.append(char)
                self.quoting.note(char)
                if char != '\n' and len(self.line) < 512:
                    self.line += char
                self.line_start = False
            if char == '\n':
                match = _FENCE.match(self.line)
                if match:
                    run, suffix = match.groups()
                    if not self.fence:
                        self.fence = run
                    elif run[0] == self.fence[0] and len(run) >= len(self.fence) and not suffix.strip():
                        self.fence = ''
                self.line = ''
                self.line_start = True
                self.quoting.reset()
        emit()
        return out

    def flush(self) -> list[tuple[str, str]]:
        pending, self.pending = self.pending, ''
        return [(self.phase, pending)] if pending and not pending.startswith('[[jarvis:') else []


def project_work_blocks(blocks: list[dict]) -> list[dict]:
    """Persist explicit partials without inferring terminality from their position."""
    result: list[dict] = []
    for block in blocks:
        if block.get('type') != 'text':
            result.append(block)
            continue
        parser = ContentPhaseStream()
        for phase, text in parser.feed(str(block.get('text') or '')) + parser.flush():
            if text:
                result.append({**block, 'text': text, 'phase': phase})
    return result


class WorkContentProjection:
    """Canonical source-order work blocks, using the same incremental content parser.

    Invocation boundaries reset only content role. Tool announcements fix ownership
    before results, and settlement fills the same identities instead of moving text.
    This projection supplies content_json; the old reconstruction is compatibility only.
    """

    def __init__(self) -> None:
        from core.services.visible_tool_echo import ToolEchoFilter
        self.echo = ToolEchoFilter()
        self.blocks: list[dict] = []
        self.parser = ContentPhaseStream()
        self.text_index: int | None = None
        self.thinking_index: int | None = None
        #: Autoritativ rundeidentitet (sættes af `TurnAccumulator.begin_round`); stemples på nye blokke.
        self.round_key: str | None = None
        #: Blokindeks hvor et værn tvang endnu en runde. Tekst FØR mærket var det løfte
        #: værnet afviste, og den må ikke blive turens svargrænse (10/12-2026).
        self.hollow_floor: int | None = None
        #: Én post pr. markør i den tekst der er på vej ind, i strømorden: fladens
        #: identitet, eller None for en markør uden. Bindes til blokken den lander i.
        self.flade_koe: list[dict | None] = []
        self._markoerer: dict[int, int] = {}
        #: Identitet reserveret til den tekstblok der FØDES næste gang (se ``tekst_blok_id``).
        self._naeste_blok_id: str | None = None

    def tekst_blok_id(self) -> str:
        """Identiteten på den tekstblok næste tekst lander i.

        Er en tekstblok åben, er det dens id. Ellers reserveres et id som den
        blok der fødes næste gang får — også når ekko-filteret holder teksten
        tilbage, så streamen kan stemple det på sin wire-blok FØR blokken findes.
        """
        if self.text_index is not None and self.text_index < len(self.blocks):
            aaben = self.blocks[self.text_index].get('blok_id')
            if aaben:
                return str(aaben)
        if self._naeste_blok_id is None:
            self._naeste_blok_id = f"blk_{secrets.token_urlsafe(12)}"
        return self._naeste_blok_id

    def _bind_flader(self, index: int) -> None:
        """Bind nyankomne markører til netop denne blok (``nr`` = plads I blokken).

        Tælles på blokkens samlede tekst, så en markør delt over to stykker
        (ekko-filteret holder linjer tilbage) stadig bindes præcis én gang.
        """
        block = self.blocks[index]
        antal = block['text'].count(_DEGRADERET)
        for nr in range(self._markoerer.get(index, 0), antal):
            flade = self.flade_koe.pop(0) if self.flade_koe else None
            if flade:
                # Bindingen bærer sin bloks identitet: reparationen finder blokken
                # på den, ikke på hvilken liste den tilfældigvis står i.
                block.setdefault('flade_bindinger', []).append(
                    {**flade, 'nr': nr, **({'blok_id': block['blok_id']} if block.get('blok_id') else {})})
        self._markoerer[index] = antal

    def _stamp(self, block: dict) -> dict:
        if self.round_key:
            block['round_key'] = self.round_key
        return block

    def _append(self, parts: list[tuple[str, str]]) -> None:
        # Grænsen må kun nedgradere tekst der kommer EFTER den er sat — ikke
        # resten af det svar der satte den. Uden dette snapshot blev del 2 af
        # samme kald (markøren) til grænsen, og del 3 (resten af svaret)
        # nedgraderet til commentary: svaret blev klippet midt i ordet
        # («Arbe» + «jdsfladen»). Målt 14/12-2026 på persisterede beskeder.
        # `block`-tjekket bevarer samtidig fortsættelsen af en allerede åbnet
        # besvarelse på tværs af kald, hvor snapshotet alene ville klippe den.
        graense_foer = self._graense_sat()
        for phase, text in parts:
            if not text:
                continue
            block = self.blocks[self.text_index] if self.text_index is not None else None
            if phase == 'final_answer' and graense_foer and (
                block is None or block.get('phase') != 'final_answer'
            ):
                # Grænsen er uforanderlig. En senere markør åbner ikke en ny
                # besvarelse; teksten bliver syntese. Den læses alligevel uden
                # for hovedfoldet, fordi klienten finder den FØRSTE grænse
                # (`answerBoundaryIndex` er et `findIndex`) — semantisk rolle
                # og visuel placering er to forskellige egenskaber.
                #
                # Nedgraderingen SKAL stå før fase-sammenligningen nedenfor.
                # Stod den i else-grenen, blev hvert efterfølgende delta
                # sammenlignet som `final_answer` mod den `commentary`-blok det
                # selv havde åbnet, faldt i else-grenen og åbnede ENDNU en blok:
                # én blok per delta, klippet midt i ord. Målt 14/12-2026 på
                # persisterede beskeder: 775 tekstblokke i én besked, median
                # 3 tegn, ord delt som «ber» + «ø» + «ring».
                phase = 'commentary'
            block = self.blocks[self.text_index] if self.text_index is not None else None
            if block is not None and block.get('phase') == phase:
                block['text'] += text
            else:
                self.text_index = len(self.blocks)
                blok_id, self._naeste_blok_id = self._naeste_blok_id or f"blk_{secrets.token_urlsafe(12)}", None
                self.blocks.append(self._stamp({'type':'text', 'text':text, 'phase':phase, 'blok_id':blok_id}))
            self._bind_flader(self.text_index)

    def _graense_sat(self) -> bool:
        """Er turens svargrænse allerede etableret? Den første markør vinder."""
        return any(b.get('type') == 'text' and b.get('phase') == 'final_answer'
                   for b in self.blocks)

    def _notér_dublet(self) -> None:
        """Mål om beskeden nu bærer gentaget tekst. Rører intet.

        Kun importen er beskyttet: `noter` er selv fail-open internt, så den
        kan ikke kaste videre. Beskyttelsen findes fordi en observatør aldrig
        må kunne ødelægge det svar den måler på.
        """
        try:
            from core.services.visible_svar_dublet_taeller import noter
        except Exception:  # observatøren må ikke kunne blokere persisteringen
            return
        noter(round_key=self.round_key, blokke=self.blocks)

    def add_text(self, text: str) -> None:
        self.thinking_index = None
        self._append(self.parser.feed(self.echo.feed(text)))

    def start_round(self) -> None:
        from core.services.visible_tool_echo import ToolEchoFilter
        self._append(self.parser.feed(self.echo.flush()))
        self.echo = ToolEchoFilter()
        self._append(self.parser.flush())
        self.parser = ContentPhaseStream()
        self.text_index = None
        self.thinking_index = None

    def announce_tool(self, call: dict | None) -> None:
        # En hændelse UDEN et kald er ikke en runde. `start_round()` nulstiller
        # `text_index`, så næste delta åbner en ny blok — og en tom tool-liste
        # blev derfor til hundredvis af tekstblokke i samme runde (målt
        # 10/12-2026: 886 blokke, nul `tool_use` imellem). Runden hører til
        # kaldet, ikke til hændelsen.
        if not call or not call.get('id'):
            return
        tid = str(call['id'])
        # Et kald der ALLEREDE er annonceret er ikke en ny runde. `start_round()`
        # nulstiller `text_index`, så næste delta åbner en ny blok — og fordi
        # streamen leverer tekst- og tool-deltaer i skift, blev ét svar delt i
        # hundredvis af tekstblokke (målt 11/12-2026: 633 blokke for 208 tegn,
        # 618 af dem tekst). Dedupe-tjekket stod her allerede, men EFTER
        # `start_round()`, så det reddede kun tool_use-blokken — ikke teksten.
        if any(block.get('type') == 'tool_use' and block.get('id') == tid for block in self.blocks):
            return
        self.start_round()
        import json
        function = call.get('function') or {}
        arguments = function.get('arguments', call.get('input', {}))
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except (ValueError, TypeError):
                arguments = {}
        from core.services.tool_client_projection import project_tool_arguments
        self.blocks.append(self._stamp({'type':'tool_use', 'id':tid,
            'name':str(function.get('name') or call.get('name') or 'tool'),
            'input':project_tool_arguments(arguments if isinstance(arguments, dict) else {})}))

    def add_thinking(self, text: str) -> None:
        if self.thinking_index is None:
            self.thinking_index = len(self.blocks)
            self.blocks.append(self._stamp({'type':'thinking', 'thinking':''}))
        self.blocks[self.thinking_index]['thinking'] += text

    def settle_tools(self, calls: list[dict], results: list[dict]) -> None:
        for call in calls:
            tid = str(call.get('id') or '')
            block = next((b for b in self.blocks if b.get('type') == 'tool_use' and b.get('id') == tid), None)
            if block is None:
                self.announce_tool(call)
                block = self.blocks[-1] if tid else None
            if block is not None:
                block.update({'input':call.get('input') or {}, **({'round_id':call['round_id']} if call.get('round_id') else {})})
        for result in results:
            tid = result.get('tool_use_id')
            block = next((b for b in self.blocks if b.get('type') == 'tool_result' and b.get('tool_use_id') == tid), None)
            if block is None:
                self.blocks.append(self._stamp({'type':'tool_result', **result}))
            else:
                block.update(result)

    def mark(self) -> tuple[int, int | None]:
        """Hvor projektionen står FØR et forsøg på en runde (til C11-kassering ved retry)."""
        return len(self.blocks), self.text_index

    def discard_since(self, mark: tuple[int, int | None]) -> None:
        """Kassér alt et fejlet forsøg har streamet siden ``mark`` — tekst, tænkning og parserstate.

        Samme kontrakt som ``del _all_followup_parts[snapshot:]``: et retry gensampler KUN modellen,
        så intet værktøjskald hører til det kasserede. Uden dette blev den partielle tekst stående
        i blokkene (og, efter bekræftet levering, i den kanoniske tekst) sammen med recover-svaret.
        """
        from core.services.visible_tool_echo import ToolEchoFilter
        count, text_index = mark
        del self.blocks[count:]
        self.flade_koe.clear()
        self._markoerer = {i: n for i, n in self._markoerer.items() if i < count}
        self.text_index = text_index if text_index is not None and text_index < len(self.blocks) else None
        self.thinking_index = None
        self.parser = ContentPhaseStream()
        self.echo = ToolEchoFilter()

    def mark_forced_round(self) -> None:
        """Markér at et værn tvang endnu en runde: tekst indtil her var et afvist løfte.

        Værnet kører EFTER teksten er streamet og svargrænsen sendt, så det kan ikke
        fortryde sit eget svar. Det kan til gengæld nægte at lade løftet være turens
        svar: kun tekst fra runden værnene selv fremtvang kan blive grænsen.
        """
        self.flush_pending()
        self.hollow_floor = len(self.blocks)

    def flush_pending(self) -> None:
        """Læg det parseren og ekko-filteret endnu holder ind i blokkene. Idempotent."""
        self._append(self.parser.feed(self.echo.flush()))
        self._append(self.parser.flush())

    def declared_closing_answer(self) -> str:
        """Modellens egen deklarerede besvarelse, ellers ''.

        Den FØRSTE gyldige ``[[jarvis:answer]]`` er turens svargrænse, og den er
        uforanderlig: hverken en senere markør, et værktøjskald, et værn, recovery
        eller terminal delivery må flytte den. ``_append`` giver alt senere
        svarindhold ``commentary`` fra fødslen, så der findes aldrig to svarblokke
        at vælge imellem (målt 10/12-2026: fire slutbeskeder i én tur, fordi hver
        runde med en markør fik sin egen ``final_answer``).

        Grænsen låser præsentationen, ikke indholdet: arbejdet fortsætter, og
        syntesen efter grænsen læses uden for hovedfoldet som samme besvarelse.
        """
        self.flush_pending()
        svar = [i for i, b in enumerate(self.blocks)
                if b.get('type') == 'text' and b.get('phase') == 'final_answer']
        if not svar:
            self.closing_first = None
            return ''
        self.closing_first = svar[0]
        return str(self.blocks[svar[0]].get('text', '')).strip()

    def toolless_closing_answer(self, reject=None) -> str:
        """Svaret når modellen lukkede arbejdet med en tekstrunde uden værktøjskald og UDEN markør.

        Målt på CT105 (26/11-10/12): 86 af 678 ture med terminal delivery havde et komplet
        slutsvar (median 1.428 tegn) uden markør, og runtime genererede et nyt oven på. Strukturen
        er ikke en længde-heuristik: runden efter det sidste rigtige kald har ingen værktøjskald,
        det er turens sidste tekst, og alle continuation-gates har allerede ladet arbejdet lukke.
        ``reject`` fanger hule svar («Færdig.») så de fortsat får en rigtig levering. Blokken
        stemples ``final_answer`` så live, persisteret og SSE peger samme vej.
        """
        self.flush_pending()
        gulv = max((i for i, b in enumerate(self.blocks)
                    if b.get('type') == 'tool_use' and b.get('name') not in CLOSING_TOOLS), default=-1)
        if self.hollow_floor is not None:
            # Tekst før det tvungne mærke er det løfte værnet afviste — aldrig turens svar.
            gulv = max(gulv, self.hollow_floor - 1)
        for i in range(len(self.blocks) - 1, gulv, -1):
            block = self.blocks[i]
            if block.get('type') != 'text' or not str(block.get('text') or '').strip():
                continue
            key = block.get('round_key')
            if block.get('phase') == 'final_answer' or block.get('delivery') == 'terminal':
                return ''
            if any(b.get('type') == 'tool_use' and b.get('round_key') == key and key
                   for b in self.blocks):
                return ''
            text = str(block['text']).strip()
            if reject is not None and reject(text):
                return ''
            block['phase'] = 'final_answer'
            self.closing_first = i
            return text
        return ''

    def stamp_closing_boundary(self) -> None:
        """Stempl det bekræftede svar som runtime'ens terminale svargrænse.

        Klienten finder svargrænsen via ``code_answer_start`` eller ``delivery: 'terminal'`` når
        blokkene bærer rundeidentitet; ``phase`` alene tæller ikke. Før bekræftelsen kom grænsen af
        den ekstra terminal-blok runtime selv genererede. Uden den stempling blev hele turen læst som
        arbejde og foldet ind i hovedet — kun hovedet stod tilbage (målt 10/12-2026 efter udrulning).
        """
        index = getattr(self, 'closing_first', None)
        if index is None or index >= len(self.blocks):
            return
        self.blocks[index]['delivery'] = 'terminal'
        self.blocks[index]['delivery_status'] = 'completed'

    def snapshot(self) -> list[dict]:
        self.flush_pending()
        # Persisteringspunktet er det ene sted alle veje mødes — også
        # `project_work_blocks`, som `_append` ikke ser. Vagten måler kun.
        self._notér_dublet()
        return [dict(block) for block in self.blocks]
