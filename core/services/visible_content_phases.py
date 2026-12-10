"""Incremental content roles shared by every visible provider and persistence.

Declarations classify partial answers, never terminal runtime intent. Work defaults
are explicit commentary; the runtime's separate delivery call owns terminal text.
Only line-start declarations outside fenced code are protocol. No prose is buffered.
"""
from __future__ import annotations

import re

from core.services.code_answer_boundary import LineQuoting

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

    def _stamp(self, block: dict) -> dict:
        if self.round_key:
            block['round_key'] = self.round_key
        return block

    def _append(self, parts: list[tuple[str, str]]) -> None:
        for phase, text in parts:
            if not text:
                continue
            block = self.blocks[self.text_index] if self.text_index is not None else None
            if block is not None and block.get('phase') == phase:
                block['text'] += text
            else:
                if phase == 'final_answer':
                    self._degrader_tidligere_svar()
                self.text_index = len(self.blocks)
                self.blocks.append(self._stamp({'type':'text', 'text':text, 'phase':phase}))

    def _degrader_tidligere_svar(self) -> None:
        """Kun den nyeste deklarerede blok er turens svar; ældre bliver arbejde.

        Grænsen skal være unik fra det øjeblik den flyttes — ikke først ved levering.
        ``stamp_closing_boundary`` rydder op efter bekræftelsen, men under streamet findes
        ``delivery: 'terminal'`` endnu ikke, så klienten faldt tilbage på ``phase`` og viste
        to slutbeskeder midt i turen (målt 10/12-2026).
        """
        for block in self.blocks:
            if block.get('type') == 'text' and block.get('phase') == 'final_answer':
                block['phase'] = 'commentary'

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
        self.start_round()
        if not call or not call.get('id'):
            return
        import json
        function = call.get('function') or {}
        arguments = function.get('arguments', call.get('input', {}))
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except (ValueError, TypeError):
                arguments = {}
        tid = str(call['id'])
        if not any(block.get('type') == 'tool_use' and block.get('id') == tid for block in self.blocks):
            self.blocks.append(self._stamp({'type':'tool_use', 'id':tid,
                'name':str(function.get('name') or call.get('name') or 'tool'),
                'input':arguments if isinstance(arguments, dict) else {}}))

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
        """Modellens egen deklarerede besvarelse i halen af arbejdet, ellers ''.

        Kun eksplicit ``[[jarvis:answer]]``-tekst efter det sidste RIGTIGE værktøjskald
        tæller. Et svar foran videre arbejde er en påbegyndt besvarelse, ikke en påstand
        om at arbejdet er slut; afsluttende kald (``CLOSING_TOOLS``) er ikke arbejde.
        Ingen heuristik om længde eller position: kun markørens egen fase.
        """
        self.flush_pending()
        gulv = max((i for i, b in enumerate(self.blocks)
                    if b.get('type') == 'tool_use' and b.get('name') not in CLOSING_TOOLS), default=-1)
        if self.hollow_floor is not None:
            # Tekst før det tvungne mærke er det løfte værnet afviste — aldrig turens svar.
            gulv = max(gulv, self.hollow_floor - 1)
        svar = [i for i in range(gulv + 1, len(self.blocks))
                if self.blocks[i].get('type') == 'text' and self.blocks[i].get('phase') == 'final_answer']
        if not svar:
            self.closing_first = None
            return ''
        # Kun den SIDSTE deklarerede blok er turens svar. Hver runde hvor modellen
        # skrev markøren fik sin egen final_answer-blok; blev de alle stående, viste
        # klienten dem som separate slutbeskeder, og leveringsteksten blev deres
        # sammensmeltning (målt 10/12-2026: fire blokke i én tur).
        for i in svar[:-1]:
            self.blocks[i]['phase'] = 'commentary'
        self.closing_first = svar[-1]
        return str(self.blocks[svar[-1]].get('text', '')).strip()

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
        # Kun den valgte blok er turens svar. Tidligere runder kan have deres egen
        # final_answer (fx en tvungen runde der deklarerede sit eget svar); blev de
        # stående, viste klienten dem som separate slutbeskeder, og leveringsteksten
        # blev deres sammensmeltning (målt 10/12-2026: fire blokke i én tur).
        for i, block in enumerate(self.blocks):
            if i != index and block.get('type') == 'text' and block.get('phase') == 'final_answer':
                block['phase'] = 'commentary'
        self.blocks[index]['delivery'] = 'terminal'
        self.blocks[index]['delivery_status'] = 'completed'

    def snapshot(self) -> list[dict]:
        self.flush_pending()
        # Persisteringspunktet er det ene sted alle veje mødes — også
        # `project_work_blocks`, som `_append` ikke ser. Vagten måler kun.
        self._notér_dublet()
        return [dict(block) for block in self.blocks]
