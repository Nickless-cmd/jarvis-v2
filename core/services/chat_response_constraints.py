"""Bounded local response checks. No history, model calls, logging or authority changes.

Only unambiguous decorative excess is removed. Lexical profanity and heading
syntax are observations, not proof of semantic compliance or safe substitutions.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from collections.abc import Mapping

from core.services.chat_response_policy import (
    CHAT_CONSTRAINT_VERSION, CHAT_OBJECTIVE_LIMITS, CHAT_SEMANTIC_MEASURES,
)

_BASE = r'[\U0001F300-\U0001FAFF\u2600-\u27BF]'
_PART = _BASE + r'[\ufe0e\ufe0f]?[\U0001F3FB-\U0001F3FF]?'
_EMOJI = re.compile(_PART + r'(?:\u200d' + _PART + r')*|[\U0001F1E6-\U0001F1FF]{2}|[0-9#*]\ufe0f?\u20e3')
_PROFANITY = re.compile(r'\b(?:fuck|fucking|shit|damn|helvede|fanden|fanme|sgu)\b', re.I)
_HR = re.compile(r'^ {0,3}(?:(?:\* *){3,}|(?:- *){3,}|(?:_ *){3,})\s*$')
_FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})')
_HEADING = re.compile(r'^ {0,3}#{1,6}\s+(.+)')

@dataclass(frozen=True)
class ConstraintResult:
    text: str
    report: dict


def _spans(line: str):
    """Split inline code; preserve uncertain source/quote/math lines wholesale."""
    if any(mark in line for mark in ('$', '\\(', '\\[', '“', '”', '«', '»', '"', "'", '](', 'https://', 'http://')):
        yield line, False
        return
    start = 0
    while start < len(line):
        at = line.find('`', start)
        if at < 0:
            yield line[start:], True
            return
        yield line[start:at], True
        end = at
        while end < len(line) and line[end] == '`':
            end += 1
        delimiter = line[at:end]
        close = line.find(delimiter, end)
        if close < 0:
            yield line[at:], False
            return
        stop = close + len(delimiter)
        yield line[at:stop], False
        start = stop


def constrain_response(text: str, profile: Mapping[str, str]) -> ConstraintResult:
    """Stateless; settings are explicit and no conversation-history length affects rules."""
    report = {'version': CHAT_CONSTRAINT_VERSION, 'status': 'measured', 'objective': {},
              'semantic': {name: 'unmeasured' for name in CHAT_SEMANTIC_MEASURES}}
    if len(text) > CHAT_OBJECTIVE_LIMITS['max_characters']:
        report['status'] = 'unmeasured_size_limit'
        return ConstraintResult(text, report)
    rare = profile.get('emoji') == 'rare'
    count = kept = rules = kept_rules = profanity = headings = missing = 0
    protected = 0
    output = []
    fence = ''
    math_close = ''
    quote_close = ''
    previous = ''
    for line in text.splitlines(keepends=True):
        marker = _FENCE.match(line)
        if quote_close:
            output.append(line); protected += len(line)
            if quote_close in line:
                quote_close = ''
            previous = line
            continue
        if not fence:
            for opening, closing in (('“', '”'), ('«', '»'), ('\"', '\"')):
                if opening in line and (line.count(opening) % 2 if opening == closing else closing not in line.split(opening, 1)[1]):
                    quote_close = closing
                    break
            if quote_close:
                output.append(line); protected += len(line); previous = line
                continue
        if math_close:
            output.append(line); protected += len(line)
            if math_close in line:
                math_close = ''
            previous = line
            continue
        if not fence and (line.count('$$') % 2 or (r'\[' in line and r'\]' not in line)):
            math_close = '$$' if '$$' in line else r'\]'
            output.append(line); protected += len(line); previous = line
            continue
        if fence:
            output.append(line); protected += len(line)
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not line[marker.end():].strip():
                fence = ''
            previous = line
            continue
        if marker:
            fence = marker[1]
        if fence or line.startswith(('    ', '\t')) or line.lstrip().startswith(('>', '[', '|')):
            output.append(line); protected += len(line); previous = line
            continue
        # A dash underline after text is a Setext heading, not a thematic break.
        is_setext = bool(previous.strip()) and line.strip() and set(line.strip()) == {'-'}
        if _HR.fullmatch(line) and not is_setext:
            rules += 1
            if rules > CHAT_OBJECTIVE_LIMITS['horizontal_rules']:
                output.append('\n' if line.endswith('\n') else '')
            else:
                output.append(line); kept_rules += 1
            previous = line
            continue
        heading = _HEADING.match(line)
        if heading:
            headings += 1
            if not _EMOJI.match(heading[1]):
                missing += 1
        parts = []
        for chunk, prose in _spans(line):
            if not prose:
                protected += len(chunk); parts.append(chunk); continue
            profanity += len(_PROFANITY.findall(chunk))
            def emoji(match):
                nonlocal count, kept
                count += 1
                if rare and kept >= CHAT_OBJECTIVE_LIMITS['emoji_rare']:
                    return ''
                kept += 1
                return match[0]
            parts.append(_EMOJI.sub(emoji, chunk))
        output.append(''.join(parts)); previous = line
    report['status'] = 'partial_protected_content' if protected else 'measured_unprotected_prose'
    report['coverage'] = {
        'scope': 'unprotected_prose_only', 'input_characters': len(text),
        'inspected_characters': len(text) - protected, 'excluded_characters': protected,
    }
    report['objective'] = {
        'emoji_rare': {'scope': 'unprotected_prose_only', 'active': rare, 'before': count, 'after': kept},
        'horizontal_rules': {'scope': 'unprotected_markdown_only', 'before': rules, 'after': kept_rules},
        'profanity_lexicon': {'scope': 'bounded_lexicon_in_unprotected_prose', 'active': profile.get('profanity') == 'avoid', 'matches': profanity, 'enforced': False},
        'heading_emoji': {'scope': 'atx_heading_syntax_only', 'active': profile.get('emoji') == 'expressive', 'headings': headings, 'missing': missing, 'enforced': False},
        'protected_characters': protected,
    }
    return ConstraintResult(''.join(output), report)


def constrain_current_response(text: str, *, session_id: str | None = None) -> ConstraintResult:
    """Resolve existing session-owned workspace preferences afresh on each invocation.

    This is presentation, not authorization. The caller must already own the run.
    No user/session/profile cache or separate settings store is introduced.
    """
    from core.tools.tool_scoping import current_tool_scope
    if current_tool_scope() != 'chat':
        return ConstraintResult(text, {'version': CHAT_CONSTRAINT_VERSION, 'status': 'inactive_scope'})
    from core.identity.workspace_context import current_session_id
    from core.context.output_style import hent_chat_style, rum_for_tur
    profile = hent_chat_style(rum_for_tur(current_session_id() if session_id is None else session_id))
    return constrain_response(text, profile)
