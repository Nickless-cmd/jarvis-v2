"""Conservative, bounded textual projection of selected native surfaces.

Only known display fields are projected. Unknown fields, markdown markup and
ambiguous values are not interpreted or exposed through this fallback.
"""
from __future__ import annotations

import json
import re
import unicodedata


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate field')
        result[key] = value
    return result


def _text(value: object, *, optional: bool = False, limit: int = 200) -> str:
    if optional and value is None:
        return ''
    if (not isinstance(value, str) or not value or len(value.encode('utf-16-le', 'surrogatepass')) // 2 > limit
            or value != value.strip()):
        raise ValueError('ambiguous text')
    if (value.startswith(('-', '+')) or re.match(r'^\d+[.)]\s', value)
            or any(unicodedata.category(ch).startswith('C') or unicodedata.category(ch) in {'Zl', 'Zp'}
                   or ch in r'\\`*_~#[]<>|!;:$&' for ch in value)):
        raise ValueError('markup or control character')
    return value


def semantic_fallback(fence: str, *, _depth: int = 1) -> str:
    """Return exact facts from a small recognized surface, else an empty string."""
    if not isinstance(fence, str) or len(fence) > 20_000:
        return ''
    if not fence.startswith('```jarvis-ui\n') or not fence.endswith('\n```'):
        return ''
    try:
        data = json.loads(fence[len('```jarvis-ui\n'):-len('\n```')], object_pairs_hook=_unique_object)
        if not isinstance(data, dict):
            return ''
        kind = data.get('type')
        if kind == 'box' and set(data) <= {'type', 'title', 'children', 'retning'}:
            if _depth > 3 or data.get('retning', 'kolonne') not in ('kolonne', 'raekke', 'grid'):
                return ''
            title = _text(data.get('title'), optional=True, limit=120)
            children = data.get('children')
            if not isinstance(children, list) or not 1 <= len(children) <= 8:
                return ''
            # Only children rendered as static, visible facts in both modes;
            # never expose inactive tabs or interactive/control state here.
            allowed = {'box', 'callout', 'stats', 'timeline', 'comparison', 'keyvalue',
                       'progress', 'quote', 'table', 'chart', 'tree', 'leverance-status'}
            lines = []
            for child in children:
                if not isinstance(child, dict) or child.get('type') not in allowed:
                    return ''
                child_fence = '```jarvis-ui\n' + json.dumps(child, ensure_ascii=False) + '\n```'
                projected = semantic_fallback(child_fence, _depth=_depth + 1)
                if not projected:
                    return ''
                lines.append(projected)
            result = '\n'.join(([title] if title else []) + lines)
            return result if len(result) <= 4096 else ''
        if kind == 'maaling-over-tid' and set(data) <= {'type', 'title', 'xLabels', 'series'}:
            data = {**data, 'type': 'chart', 'kind': 'line'}
            kind = 'chart'
        if kind == 'callout' and set(data) <= {'type', 'title', 'body', 'tone'}:
            tone = data.get('tone', 'info')
            labels = {'info': 'Information', 'success': 'Succes', 'warning': 'Advarsel', 'danger': 'Fare'}
            if not isinstance(tone, str) or tone not in labels:
                return ''
            title = _text(data.get('title'), optional=True, limit=120)
            body = _text(data.get('body'), optional=True, limit=200)
            if not title and not body:
                return ''
            result = '\n'.join(part for part in (labels[tone], title, body) if part)
            return result if len(result) <= 4096 else ''
        if kind == 'location' and set(data) <= {'type', 'title', 'address', 'latitude', 'longitude'}:
            title = _text(data.get('title'), optional=True, limit=120)
            if 'latitude' in data or 'longitude' in data:
                lat, lon = data.get('latitude'), data.get('longitude')
                if (type(lat) not in (int, float) or type(lon) not in (int, float)
                        or not -90 <= lat <= 90 or not -180 <= lon <= 180):
                    return ''
            lines = [_text(data.get('address'), limit=300), 'Kortet kan ikke åbnes her.']
        elif kind == 'tool' and set(data) <= {'type', 'title', 'tool', 'label', 'arguments'}:
            title = _text(data.get('title'), optional=True, limit=120)
            tool = data.get('tool')
            if not isinstance(tool, str) or not tool.strip() or len(tool.encode('utf-16-le', 'surrogatepass')) // 2 > 120 or not isinstance(data.get('arguments'), dict):
                return ''
            lines = [_text(data.get('label'), limit=120), 'Handlingen kan ikke udføres her.']
        elif kind in {'choices', 'beslutningsvalg'} and set(data) <= {'type', 'title', 'options'}:
            alias = kind == 'beslutningsvalg'
            title = _text(data.get('title'), optional=True, limit=200 if alias else 120)
            options = data.get('options')
            if not isinstance(options, list) or not 1 <= len(options) <= 6:
                return ''
            lines = []
            for option in options:
                if (not isinstance(option, dict) or not set(option) <= {'label', 'prompt'}
                        or 'label' not in option or (not alias and 'prompt' not in option)):
                    return ''
                prompt = option.get('prompt', '')
                if (not isinstance(prompt, str) or (not alias and not prompt.strip())
                        or len(prompt.encode('utf-16-le', 'surrogatepass')) // 2 > (500 if alias else 1000)):
                    return ''
                lines.append('- ' + _text(option['label'], limit=120 if alias else 100))
            lines.append('Valgene kan ikke udføres her.')
        elif kind == 'quote' and set(data) <= {'type', 'title', 'text', 'source', 'href'}:
            title = _text(data.get('title'), optional=True, limit=120)
            body = _text(data.get('text'), limit=2000)
            source = _text(data.get('source'), optional=True, limit=200)
            href = data.get('href', '')
            if not isinstance(href, str) or len(href.encode('utf-16-le', 'surrogatepass')) // 2 > 500:
                return ''
            lines = [body] + ([f'Kilde: {source}'] if source else [])
            if source and href.strip():
                # The link is an action, not visible source text. Do not copy
                # a URL (which may contain private parameters) into recovery.
                lines.append('Kildelinket kan ikke åbnes her.')
        elif kind == 'leverance-status' and set(data) <= {'type', 'title', 'items'}:
            title = _text(data.get('title'), optional=True, limit=120)
            items = data.get('items')
            if not isinstance(items, list) or not 1 <= len(items) <= 12:
                return ''
            labels = {'leveret':'Leveret', 'igang':'I gang', 'blokeret':'Blokeret', 'naeste':'Næste'}
            lines = []
            for item in items:
                if not isinstance(item, dict) or not set(item) <= {'label', 'status', 'bevis'}:
                    return ''
                label = _text(item.get('label'), limit=120)
                status = item.get('status', 'naeste')
                if not isinstance(status, str) or status not in labels:
                    return ''
                evidence = _text(item.get('bevis'), optional=True, limit=300)
                lines.append(f'- {label}: {labels[status]}' + (f' ({evidence})' if evidence else ''))
        elif kind == 'tree' and set(data) <= {'type', 'title', 'items'}:
            title = _text(data.get('title'), optional=True, limit=120)
            items = data.get('items')
            if not isinstance(items, list) or not 1 <= len(items) <= 60:
                return ''
            lines = []
            for item in items:
                if not isinstance(item, dict) or not set(item) <= {'name', 'depth', 'kind', 'note'}:
                    return ''
                name = _text(item.get('name'), limit=200)
                note = _text(item.get('note'), optional=True, limit=160)
                depth, node_kind = item.get('depth', 0), item.get('kind', 'file')
                if type(depth) is not int or not 0 <= depth <= 8 or node_kind not in ('file', 'dir'):
                    return ''
                lines.append('  ' * depth + f'- {"Mappe" if node_kind == "dir" else "Fil"}: {name}'
                             + (f' ({note})' if note else ''))
        elif kind == 'keyvalue' and set(data) <= {'type', 'title', 'items'}:
            title = _text(data.get('title'), optional=True, limit=120)
            items = data.get('items')
            if not isinstance(items, list) or not 1 <= len(items) <= 12:
                return ''
            lines = []
            for item in items:
                if (not isinstance(item, dict) or not set(item) <= {'key', 'label', 'value', 'detail'}
                        or ('key' in item and 'label' in item)):
                    return ''
                label = _text(item.get('key', item.get('label')), limit=80)
                value = _text(item.get('value'))
                detail = _text(item.get('detail'), optional=True)
                lines.append(f'- {label}: {value}' + (f' ({detail})' if detail else ''))
        elif kind == 'stats' and set(data) <= {'type', 'title', 'items'}:
            title = _text(data.get('title'), optional=True, limit=120)
            items = data.get('items')
            if not isinstance(items, list) or not 1 <= len(items) <= 8:
                return ''
            lines = []
            for item in items:
                if not isinstance(item, dict) or not set(item) <= {'label', 'value', 'detail'}:
                    return ''
                label, value = _text(item.get('label'), limit=80), _text(item.get('value'), limit=120)
                detail = _text(item.get('detail'), optional=True)
                lines.append(f'- {label}: {value}' + (f' ({detail})' if detail else ''))
        elif kind == 'progress' and set(data) <= {'type', 'title', 'items'}:
            title = _text(data.get('title'), optional=True, limit=120)
            items = data.get('items')
            if not isinstance(items, list) or not 1 <= len(items) <= 8:
                return ''
            lines = []
            for item in items:
                if not isinstance(item, dict) or not set(item) <= {'label', 'value', 'max', 'detail'}:
                    return ''
                label = _text(item.get('label'), limit=120)
                value, maximum = item.get('value'), item.get('max', 100)
                if (type(value) is not int or type(maximum) is not int or maximum <= 0
                        or abs(value) > 2**53 - 1 or maximum > 2**53 - 1):
                    return ''
                detail = _text(item.get('detail'), optional=True)
                lines.append(f'- {label}: {value} / {maximum}' + (f' ({detail})' if detail else ''))
        elif kind == 'table' and set(data) <= {'type', 'title', 'columns', 'rows'}:
            title = _text(data.get('title'), optional=True, limit=120)
            columns, rows = data.get('columns'), data.get('rows')
            if not isinstance(columns, list) or not 1 <= len(columns) <= 12 or not isinstance(rows, list) or not 1 <= len(rows) <= 100:
                return ''
            columns = [_text(column, limit=80) for column in columns]
            lines = []
            for row in rows:
                if not isinstance(row, list) or len(row) != len(columns):
                    return ''
                lines.append('- ' + '; '.join(f'{column}: {_text(value, limit=300)}' for column, value in zip(columns, row)))
        elif kind == 'comparison' and set(data) <= {'type', 'title', 'columns', 'rows'}:
            title = _text(data.get('title'), optional=True, limit=120)
            columns, rows = data.get('columns'), data.get('rows')
            if not isinstance(columns, list) or not 2 <= len(columns) <= 4 or not isinstance(rows, list) or not 1 <= len(rows) <= 12:
                return ''
            columns = [_text(col, limit=80) for col in columns]
            lines = []
            for row in rows:
                if not isinstance(row, dict) or set(row) != {'label', 'values'}:
                    return ''
                values = row['values']
                if not isinstance(values, list) or len(values) != len(columns):
                    return ''
                facts = '; '.join(f'{col}: {_text(value)}' for col, value in zip(columns, values))
                lines.append(f'- {_text(row["label"], limit=100)}: {facts}')
        elif kind == 'timeline' and set(data) <= {'type', 'title', 'items'}:
            title = _text(data.get('title'), optional=True, limit=120)
            items = data.get('items')
            if not isinstance(items, list) or not 1 <= len(items) <= 12:
                return ''
            labels = {'done': 'Færdig', 'current': 'I gang', 'next': 'Næste'}
            lines = []
            for item in items:
                if not isinstance(item, dict) or not set(item) <= {'time', 'title', 'detail', 'status'}:
                    return ''
                status = item.get('status', 'next')
                if not isinstance(status, str) or status not in labels:
                    return ''
                when = _text(item.get('time'), optional=True, limit=60)
                name = _text(item.get('title'), limit=120)
                detail = _text(item.get('detail'), optional=True)
                lines.append(f'- {when + ": " if when else ""}{name}'
                             + (f' ({detail})' if detail else '') + f' — {labels[status]}')
        elif kind == 'form' and set(data) <= {'type', 'title', 'fields'}:
            title = _text(data.get('title'), optional=True, limit=120)
            fields = data.get('fields')
            if not isinstance(fields, list) or not 1 <= len(fields) <= 10:
                return ''
            lines, binds = ['Startværdier:'], set()
            for field in fields:
                if not isinstance(field, dict):
                    return ''
                field_kind = field.get('kind')
                if field_kind == 'text' and set(field) == {'kind', 'text'}:
                    text = _text(field['text'], limit=600)
                    if '{' in text or '}' in text:
                        return ''
                    lines.append(text)
                    continue
                bind = field.get('bind')
                if (not isinstance(bind, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,39}', bind)
                        or bind in binds):
                    return ''
                binds.add(bind)
                label = _text(field.get('label'), limit=120)
                if '{' in label or '}' in label:
                    return ''
                if field_kind == 'slider' and set(field) <= {'kind', 'bind', 'label', 'min', 'max', 'step', 'value'}:
                    low, high, step = field.get('min'), field.get('max'), field.get('step', 1)
                    value = field.get('value', low)
                    if (any(type(n) is not int or abs(n) > 2**53 - 1 for n in (low, high, step, value))
                            or low >= high or step <= 0 or not low <= value <= high):
                        return ''
                    lines.append(f'- {label}: {value} ({low}–{high}, trin {step})')
                elif field_kind == 'select' and set(field) <= {'kind', 'bind', 'label', 'options', 'value'}:
                    options = field.get('options')
                    if not isinstance(options, list) or not 2 <= len(options) <= 12:
                        return ''
                    options = [_text(option, limit=80) for option in options]
                    if any('{' in option or '}' in option for option in options) or len(set(options)) != len(options):
                        return ''
                    value = field.get('value', options[0])
                    if not isinstance(value, str) or value not in options:
                        return ''
                    lines.append(f'- {label}: {value} (muligheder: {", ".join(options)})')
                elif field_kind == 'toggle' and set(field) <= {'kind', 'bind', 'label', 'value'}:
                    value = field.get('value', False)
                    if type(value) is not bool:
                        return ''
                    lines.append(f'- {label}: {"Til" if value else "Fra"}')
                else:
                    return ''
            if not binds:
                return ''
        elif kind == 'chart' and set(data) <= {'type', 'title', 'kind', 'xLabels', 'labels', 'series'}:
            if 'xLabels' in data and 'labels' in data:
                return ''
            title = _text(data.get('title'), optional=True, limit=120)
            chart_kind = data.get('kind', 'line')
            if chart_kind not in ('line', 'bar'):
                return ''
            labels = data.get('xLabels', data.get('labels'))
            series = data.get('series')
            if not isinstance(labels, list) or not 2 <= len(labels) <= 8 or not isinstance(series, list) or not 1 <= len(series) <= 4:
                return ''
            labels = [_text(label, limit=40) for label in labels]
            lines = ['Søjlediagram' if chart_kind == 'bar' else 'Linjediagram']
            for serie in series:
                if (not isinstance(serie, dict) or not set(serie) <= {'name', 'values', 'points'}
                        or ('values' in serie and 'points' in serie)):
                    return ''
                name = _text(serie.get('name'), limit=60)
                values = serie.get('values', serie.get('points'))
                if (not isinstance(values, list) or len(values) != len(labels)
                        or any(type(value) is not int or abs(value) > 2**53 - 1 for value in values)):
                    return ''
                lines.append(f'- {name}: ' + '; '.join(f'{label}: {value}' for label, value in zip(labels, values)))
        else:
            return ''
        result = '\n'.join(([title] if title else []) + lines)
        return result if len(result) <= 4096 else ''
    except (ValueError, TypeError, RecursionError, json.JSONDecodeError):
        return ''


def fence_meta(fence: str) -> dict[str, str]:
    """Fladens type og (hvis sikker) titel til metadata — aldrig til visning af indhold. Tom dict ved enhver tvivl (samme parser som ``semantic_fallback``)."""
    if not isinstance(fence, str) or len(fence) > 20_000 or not fence.startswith('```jarvis-ui\n') or not fence.endswith('\n```'):
        return {}
    try:
        data = json.loads(fence[len('```jarvis-ui\n'):-len('\n```')], object_pairs_hook=_unique_object)
    except ValueError:  # ugyldig JSON eller dublerede felter: ingen metadata (aldrig et gæt)
        return {}
    if not isinstance(data, dict):
        return {}
    kind = data.get('type')
    if not isinstance(kind, str) or not re.fullmatch(r'[a-z][a-z0-9_-]{0,39}', kind):
        return {}
    meta = {'type': kind}
    try:
        title = _text(data.get('title'), optional=True, limit=120)
    except ValueError:  # titel med markup/kontroltegn udelades; typen er stadig sikker
        title = ''
    if title:
        meta['title'] = title
    return meta
