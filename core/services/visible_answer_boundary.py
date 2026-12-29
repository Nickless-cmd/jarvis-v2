"""What an answer declaration may and may not decide about the turn.

The marker is presentation: it places the fold. It is written while the model is
still streaming, before anyone knows whether tool calls follow, so it can never
veto a call proposed by the model (29/12-2026: «lad mig hive dagens log frem»
was marked, and the next call was refused). Three narrow decisions remain:

* a proposed call wins over the boundary and is executed;
* unless the turn demonstrably repeats itself (same declared answer again, or
  only calls that already ran) — the 22/12 loop with three identical answers;
* a declared text that still ends on an unfulfilled promise is not a finished
  answer, so the hollow-promise guard must get to see it.
"""
from __future__ import annotations

import json
import re

#: Calls that close a turn: run them, but ask the model for no further prose.
CLOSING_TOOLS = frozenset({'suggest_next_task'})


def declares_answer_safe(text: str) -> bool:
    """Keep the loop's existing fallback when the optional scanner is unavailable."""
    if not text:
        return False
    try:
        from core.services.answer_declaration import declares_answer
        return declares_answer(text)
    except Exception:  # As before, a scanner failure must not end a turn prematurely.
        return False


def _declaration_parts(text: str) -> list:
    """Run the answer-marker scanner once; kept separate so the try has one call."""
    from core.services.answer_declaration import AnswerDeclarationStream
    scanner = AnswerDeclarationStream()
    return scanner.feed(text) + scanner.flush()


def declared_answer_text(text: str) -> str:
    """The normalized prose after an accepted marker, or '' when none."""
    if not text:
        return ''
    try:
        parts = _declaration_parts(text)
    except Exception:  # a scanner failure must not block the turn; read no answer
        return ''
    after, seen = [], False
    for kind, value in parts:
        if kind == 'answer_start':
            seen = True
        elif seen:
            after.append(value)
    return re.sub(r'\s+', ' ', ''.join(after)).strip().casefold()


def _fingerprint(call: dict) -> tuple[str, str]:
    function = call.get('function') or {}
    arguments = function.get('arguments', call.get('input'))
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except ValueError:  # not JSON — the raw string is the fingerprint
            pass
    return (str(function.get('name') or call.get('name') or ''),
            json.dumps(arguments, sort_keys=True, default=str))


class DeclaredAnswers:
    """Per-turn memory of declared answers and the calls already honoured."""

    def __init__(self, first_text: str = '', first_calls: list | None = None) -> None:
        self.answers: set[str] = set()
        self.calls: set[tuple[str, str]] = set()
        self.note(first_text, first_calls)

    def note(self, text: str, calls: list | None) -> None:
        answer = declared_answer_text(text)
        if answer:
            self.answers.add(answer)
        self.calls.update(_fingerprint(c) for c in calls or [])

    def repeats(self, text: str, calls: list) -> bool:
        """Is this round a rerun of an answer the user has already been shown?"""
        if not self.answers or not calls:
            return False
        if declared_answer_text(text) in self.answers:
            return True
        return all(_fingerprint(c) in self.calls for c in calls)


def closes_the_turn(text: str, calls: list) -> bool:
    """A real answer followed only by closing calls needs no further model round."""
    return bool(calls) and bool(declared_answer_text(text)) and not ends_on_promise(text) and all(
        _fingerprint(c)[0] in CLOSING_TOOLS for c in calls)


def _promise_tail(text: str) -> bool:
    """The last sentence judged by the hollow-promise guard, if it is available."""
    from core.services.hollow_promise_guard import _last_sentence, is_promise_of_action
    body = (text or '').replace('[[jarvis:answer]]', ' ').strip()
    return bool(body) and is_promise_of_action(_last_sentence(body))


def ends_on_promise(text: str) -> bool:
    """Judge only the last sentence: an answer may mention work it has done."""
    try:
        return _promise_tail(text)
    except Exception:  # the guard is optional; without it nothing is judged a promise
        return False


#: One-round note after a declared round that also ran tools.
NO_REPEAT_NOTE = (
    "Det du allerede har skrevet til brugeren står der endnu: gentag det ikke. "
    "Brug værktøjsresultaterne, og skriv kun det der er nyt."
)


def without_rejected_calls(blocks: list[dict], rejected: set[tuple[str | None, str]]) -> list[dict]:
    """Filter only unexecuted proposals in the rejected round, preserving settled calls."""
    if not rejected:
        return blocks
    settled = {(b.get("round_key"), b.get("tool_use_id")) for b in blocks if b.get("type") == "tool_result"}
    hidden = rejected - settled
    return [b for b in blocks if b.get("type") != "tool_use" or (b.get("round_key"), b.get("id")) not in hidden]
