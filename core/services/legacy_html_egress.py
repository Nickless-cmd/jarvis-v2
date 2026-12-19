"""Fail-closed handling of historical executable jarvis-ui HTML fences."""
from __future__ import annotations

import json
import re

_MARKS = ('```jarvis-ui', '~~~jarvis-ui', 'jarvis-ui')
_FALLBACK = '[HTML-fladen er midlertidigt utilgængelig.]'
_LIMIT = 32 * 1024


class TextFilter:
    def __init__(self):
        self.pending = ''
        self.in_fence = False
        self.discard = False
        self.mark = ''

    def feed(self, text: str, *, final: bool = False) -> str:
        self.pending += text
        out = ''
        while self.pending:
            if self.in_fence:
                if self.discard:
                    self.pending = ''
                    break
                if len(self.pending) > _LIMIT:
                    self.discard = True
                    self.pending = ''
                    break
                body = self.pending.lstrip()
                if self.mark == 'jarvis-ui' and body and not body.startswith('{'):
                    out += self.mark
                    self.in_fence = False
                    continue
                try:
                    value, end = json.JSONDecoder().raw_decode(body)
                except ValueError:
                    break
                except RecursionError:
                    self.discard = True
                    self.pending = ''
                    break
                rest = body[end:]
                if self.mark == 'jarvis-ui':
                    if not rest and not final:
                        break
                    if rest and not rest[0].isspace():
                        self.discard = True
                        self.pending = ''
                        break
                    complete = self.pending[:len(self.pending) - len(rest)]
                    self.pending = rest
                else:
                    suffix = rest.lstrip()
                    delimiter = self.mark[:3]
                    if len(suffix) < len(delimiter) and delimiter.startswith(suffix):
                        break
                    if not suffix.startswith(delimiter):
                        self.discard = True
                        self.pending = ''
                        break
                    complete = self.pending[:len(self.pending) - len(suffix) + len(delimiter)]
                    self.pending = suffix[len(delimiter):]
                from core.services.flade_html_authority import contains_html_or_dynamic_type
                safe = isinstance(value, dict) and not contains_html_or_dynamic_type(value)
                out += self.mark + complete if safe else _FALLBACK
                self.in_fence = self.discard = False
            else:
                found = [(self.pending.find(mark), mark) for mark in _MARKS if mark in self.pending]
                if found:
                    pos, self.mark = min(found)
                    out += self.pending[:pos]
                    self.pending = self.pending[pos + len(self.mark):]
                    self.in_fence = True
                    continue
                keep = max((i for mark in _MARKS for i in range(1, min(len(self.pending), len(mark) - 1) + 1)
                            if self.pending.endswith(mark[:i])), default=0)
                out += self.pending[:-keep] if keep else self.pending
                self.pending = self.pending[-keep:] if keep else ''
                break
        if final and (self.pending or self.in_fence):
            out += _FALLBACK if self.in_fence else self.pending
            self.pending = ''
            self.in_fence = self.discard = False
        return out


def redact_text(text: str) -> str:
    return TextFilter().feed(text, final=True)


def redact_tree(value):
    if isinstance(value, str):
        text = redact_text(value)
        if 'jarvis-ui' in text or '\"type\"' in text:
            try:
                parsed = json.loads(text)
                redacted = redact_tree(parsed)
                if redacted != parsed:
                    return json.dumps(redacted, ensure_ascii=False)
            except (ValueError, TypeError, RecursionError):
                pass
        return text
    if isinstance(value, list):
        indices = [i for i, item in enumerate(value) if isinstance(item, dict)
                   and item.get('type') == 'text' and isinstance(item.get('text'), str)]
        combined = ''.join(value[i]['text'] for i in indices)
        safe = redact_text(combined) if indices else combined
        output = [redact_tree(item) for item in value]
        if indices and safe != combined:
            output[indices[0]] = {**output[indices[0]], 'text': safe}
            for i in indices[1:]:
                output[i] = {**output[i], 'text': ''}
        return output
    if isinstance(value, dict):
        kind = value.get('type')
        if isinstance(kind, str) and (kind.strip() == 'html' or '{' in kind or '}' in kind):
            return {'type': 'text', 'text': _FALLBACK}
        return {key: redact_tree(item) for key, item in value.items()}
    return value


class FrameFilter:
    def __init__(self):
        self.filters = {}
        self.templates = {}
        self.poisoned = False

    def apply(self, frame: str) -> list[str]:
        lines = frame.splitlines()
        event = next((x[6:].strip() for x in lines if x.startswith('event:')), '')
        data = '\n'.join(x[5:].lstrip() for x in lines if x.startswith('data:'))
        try:
            value = json.loads(data)
        except (ValueError, TypeError, RecursionError):
            # SSE comments and the conventional end marker carry no data.
            return [frame] if not data or data == '[DONE]' else []
        if not isinstance(value, dict):
            return []
        wire_type = value.get('type')
        if wire_type in {'delta', 'reasoning_delta', 'content_block_start', 'content_block_delta', 'content_block_stop', 'message_stop', 'done'} and event != wire_type:
            return []
        index = value.get('index')
        key = ('v2', index) if event in ('content_block_start', 'content_block_delta') else ('v1', event)
        target = value.get('delta')
        if self.poisoned and event in ('content_block_start', 'content_block_delta', 'delta', 'reasoning_delta'):
            return []
        if event == 'content_block_start' and isinstance(value.get('content_block'), dict) and value['content_block'].get('type') == 'text' and isinstance(value['content_block'].get('text'), str) and value['content_block']['text']:
            text = value['content_block']['text']
            start = {**value, 'content_block': {**value['content_block'], 'text': ''}}
            delta = {'type': 'content_block_delta', 'index': index, 'delta': {'type': 'text_delta', 'text': text}}
            return [f'event: {event}\ndata: {json.dumps(start, ensure_ascii=False)}\n\n',
                    *self.apply(f'event: content_block_delta\ndata: {json.dumps(delta, ensure_ascii=False)}\n\n')]
        if event == 'content_block_delta' and isinstance(target, dict) and target.get('type') in ('text_delta', 'thinking_delta') and isinstance(target.get('text' if target.get('type') == 'text_delta' else 'thinking'), str):
            field = 'text' if target['type'] == 'text_delta' else 'thinking'
        elif event in ('delta', 'reasoning_delta') and isinstance(target, str):
            target, field = value, 'delta'
        else:
            output = []
            if event in ('content_block_stop', 'message_stop', 'done'):
                keys = [('v2', index)] if event == 'content_block_stop' else list(self.filters)
                for pending_key in keys:
                    filt = self.filters.pop(pending_key, None)
                    template = self.templates.pop(pending_key, None)
                    if filt and template:
                        if event == 'content_block_stop' and (filt.pending or filt.in_fence):
                            self.poisoned = True
                            filt.in_fence = True
                        text = filt.feed('', final=True)
                        if text:
                            output.append(self._build(template, text))
            if event in ('message_stop', 'done'):
                self.poisoned = False
            try:
                safe_value = redact_tree(value)
            except RecursionError:
                return []
            if safe_value != value:
                frame = f'event: {event}\ndata: {json.dumps(safe_value, ensure_ascii=False)}\n\n'
            output.append(frame)
            return output
        filt = self.filters.setdefault(key, TextFilter())
        self.templates[key] = (event, value, field)
        original = target[field]
        if not original:
            return [frame]
        result = filt.feed(original)
        if not result:
            return []
        if result == original:
            return [frame]
        return [self._build(self.templates[key], result)]

    @staticmethod
    def _build(template, text):
        event, value, field = template
        value = dict(value)
        if event == 'content_block_start':
            value['content_block'] = {**value['content_block'], field: text}
        elif event == 'content_block_delta':
            value['delta'] = {**value['delta'], field: text}
        else:
            value[field] = text
        return f'event: {event}\ndata: {json.dumps(value, ensure_ascii=False)}\n\n'
