"""A conservative veto for answer markers attached to work announcements.

This never discovers an answer from prose. A marker is still required; a
small grammar only rejects contradictory first-person work openings. «Lad mig
<verbum> <noget>» is rejected by its construction, not by the verb, because an
enumerated verb list missed «hive» and «se» (29/12-2026). The veto is about
presentation only: whether the turn continues is decided by the runtime from
the calls the model actually proposes (``visible_answer_boundary``).
"""
from __future__ import annotations

import re

from core.services.code_answer_boundary import AnswerMarkerStream

_DA_ACTIONS = ('måle', 'tjekke', 'undersøge', 'læse', 'verificere', 'teste',
               'kontrollere', 'kigge', 'bygge', 'rette', 'inspicere', 'hente', 'søge')
_EN_ACTIONS = ('check', 'inspect', 'verify', 'test', 'measure', 'read', 'investigate', 'build', 'fix')
_WORK_OPENINGS = ('jeg tjekker', 'jeg henter', 'jeg søger', 'jeg undersøger', 'henter',
                  'nu henter jeg', 'nu tjekker jeg', 'nu læser jeg', 'nu kigger jeg') + tuple(
    lead + action
    for leads, actions in (
        (('nu skal jeg ', 'nu vil jeg ', 'jeg skal ', 'jeg vil ',
          'først skal jeg ', 'først vil jeg '), _DA_ACTIONS),
        (("i'll ", 'i will ', 'i need to ', "first i'll ", "first, i'll "), _EN_ACTIONS),
    )
    for lead in leads for action in actions
)


# «Lad mig …» / «let me …» announce work by construction. The exceptions are
# speech acts, which are fulfilled by the message itself.
_LET_ME = ('lad mig ', 'lad me ', 'let me ')
_FILLERS = ('lige ', 'først ', 'just ', 'first ')
_SPEECH_ACTS = frozenset((
    'forklare', 'uddybe', 'opsummere', 'sige', 'svare', 'være', 'vaere', 'fortælle',
    'nævne', 'pointere', 'understrege', 'indrømme', 'gætte', 'tro', 'mene', 'antage',
    'give', 'gi', 'præcisere', 'slå', 'starte', 'begynde', 'vide', 'høre',
    'explain', 'say', 'be', 'summarize', 'summarise', 'clarify', 'answer', 'know',
    'tell', 'give', 'start', 'add', 'rephrase',
))


def _let_me_intent(prefix: str, final: bool) -> str | None:
    """Judge a «lad mig/let me» opening; None when the text is something else.

    A bare «Lad mig se.» followed by more prose is a filler before the answer.
    With an object («Lad mig se resten af dagbogen») it announces work.
    """
    lead = next((x for x in _LET_ME if prefix.startswith(x)), None)
    if lead is None:
        if not final and prefix and any(x.startswith(prefix) for x in _LET_ME):
            return 'pending'
        return None
    rest = prefix[len(lead):]
    while True:
        filler = next((x for x in _FILLERS if rest.startswith(x)), None)
        if filler is None:
            break
        rest = rest[len(filler):]
    match = re.match(r'([^\W\d_]+)(.*)', rest)
    if match is None:
        return 'answer' if rest else ('work' if final else 'pending')
    verb, tail = match.groups()
    if not tail and not final:
        return 'pending'
    if verb in _SPEECH_ACTS:
        return 'answer'
    bare = re.match(r' ?(?:[.!…]+|:(?= ))(.*)', tail)
    if bare:
        if bare.group(1).strip():
            return 'answer'
        return 'work' if final else 'pending'
    if not tail.strip():
        return 'work' if final else 'pending'
    return 'work'


def declaration_intent(text: str, *, final: bool = False) -> str:
    """Return work/answer/pending; only explicit work openings are vetoed."""
    prefix = re.sub(r'\s+', ' ', text.lstrip().lstrip('*_').lstrip()).casefold()
    intent = _let_me_intent(prefix, final)
    if intent is not None:
        return intent
    for opening in _WORK_OPENINGS:
        if prefix.startswith(opening) and (len(prefix) > len(opening)
                and not prefix[len(opening)].isalpha() or final and prefix == opening):
            return 'work'
    if not final and (not prefix or any(opening.startswith(prefix) or prefix == opening
                                        for opening in _WORK_OPENINGS)):
        return 'pending'
    return 'answer'


class AnswerDeclarationStream:
    """Validate before emitting a boundary, independently of delta chunking."""

    def __init__(self) -> None:
        self.marker = AnswerMarkerStream(deduplicate=False)
        self.accepted = False
        self.candidate: str | None = None
        self.rejected = 0

    def _resolve(self, *, final: bool = False) -> list[tuple[str, str]]:
        if self.candidate is None:
            return []
        intent = declaration_intent(self.candidate, final=final)
        if intent == 'pending':
            return []
        text, self.candidate = self.candidate, None
        if intent == 'work':
            self.rejected += 1
            return [('text', text)]
        if not text.strip():
            return [('text', text)]
        self.accepted = True
        return [('answer_start', ''), ('text', text)]

    def _consume(self, parts: list[tuple[str, str]]) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        for kind, value in parts:
            if kind == 'answer_start':
                if not self.accepted:
                    out.extend(self._resolve(final=True))
                    if not self.accepted:
                        self.candidate = ''
            elif self.candidate is not None:
                self.candidate += value
                out.extend(self._resolve())
            else:
                out.append((kind, value))
        return out

    def feed(self, text: str) -> list[tuple[str, str]]:
        """Pass ordinary text through; inspect only the opening after a marker."""
        return self._consume(self.marker.feed(text))

    def flush(self) -> list[tuple[str, str]]:
        """Release an incomplete candidate at a round or stream boundary."""
        return self._consume(self.marker.flush()) + self._resolve(final=True)

    def reset_round(self) -> None:
        """Reset lexical line/fence state, retaining the accepted turn boundary."""
        self.marker.line_start = True
        self.marker.line_prefix = ''
        self.marker.fence = ''


def declares_answer(text: str) -> bool:
    """True når teksten bærer en accepteret svardeklaration.

    Samme scanner som wire'en og persisteringen bruger, så vagten og grænsen
    er enige om hvad der tæller: en citeret eller indhegnet markør er ikke en
    grænse, og en forkastet arbejdsåbning er det heller ikke.
    """
    scanner = AnswerDeclarationStream()
    scanner.feed(text)
    scanner.flush()
    return scanner.accepted
