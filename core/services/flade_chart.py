"""Bounded chart validation, called by the existing surface guard."""
from datetime import datetime
import math
import re


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) <= 1e100 and math.isfinite(v)


def validate_chart(data: dict) -> tuple[str, list[str]]:
    """Validate the renderer's chart contract; do not rewrite or invent data."""
    def fail(message):
        return 'død', [f'chart {message}']

    kind = data.get('kind', 'line')
    if kind not in ('line', 'bar', 'scatter', 'pie'):
        return fail('har ukendt kind')
    if 'mode' in data and (kind != 'bar' or data['mode'] not in ('grouped', 'stacked')):
        return fail('mode kræver bar og grouped/stacked')
    series = data.get('series')
    if not isinstance(series, list) or not series:
        return fail('mangler series')
    errors = []
    if len(series) > 4:
        errors.append('chart har flere end 4 serier; kun 4 vises')
    parsed = []
    for s in series[:4]:
        if not isinstance(s, dict):
            return fail('serie er ikke et objekt')
        values = s.get('values') if isinstance(s.get('values'), list) else s.get('points')
        if not isinstance(values, list) or not values:
            return fail('serie mangler values')
        if len(values) > 40:
            errors.append('chart har flere end 40 punkter; kun 40 vises')
        values = values[:40]
        if any(v is not None and not _number(v) for v in values) or not any(_number(v) for v in values):
            return fail('values skal være endelige tal eller null, med mindst ét tal')
        if kind in ('line', 'bar') and sum(_number(v) for v in values) < 2:
            return fail('line/bar kræver mindst to gyldige tal pr. serie')
        parsed.append(values)
    n = max(map(len, parsed))
    labels = data.get('xLabels', data.get('labels', []))
    if not isinstance(labels, list):
        return fail('xLabels skal være en liste')
    if 'xAxis' in data:
        axis = data['xAxis']
        if not isinstance(axis, dict) or axis.get('type', 'category') not in ('category', 'number', 'date'):
            return fail('ugyldig xAxis')
        typ = axis.get('type', 'category')
        values = axis.get('values', labels)
        if not isinstance(values, list) or len(values) < n:
            return fail('xAxis mangler positioner')
        for v in values[:40]:
            if typ == 'number' and not _number(v):
                return fail('xAxis kræver tal')
            if typ == 'category' and not isinstance(v, str) and not _number(v):
                return fail('xAxis kræver kategorier')
            if typ == 'date':
                if not isinstance(v, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}:\d{2}(\.\d{1,3})?(Z|[+-]\d{2}:\d{2}))?', v):
                    return fail('xAxis kræver ISO-datoer')
                try:
                    datetime.fromisoformat(v.replace('Z', '+00:00'))
                except ValueError:  # Impossible dates are validation failures, never normalized into another day.
                    return fail('xAxis kræver ISO-datoer')
    axis = data.get('yAxis', {})
    if not isinstance(axis, dict) or ('count' in axis and not isinstance(axis['count'], bool)):
        return fail('ugyldig yAxis')
    bands = data.get('referenceBands', [])
    if not isinstance(bands, list) or len(bands) > 8:
        return fail('højst 8 referenceBands')
    all_values = []
    for b in bands:
        if not isinstance(b, dict) or not _number(b.get('from')) or not _number(b.get('to')) or b['from'] >= b['to']:
            return fail('ugyldigt referenceområde')
        all_values.extend([b['from'], b['to']])
    if kind == 'pie' and (len(parsed) != 1 or any(v is None or v < 0 for v in parsed[0]) or sum(parsed[0]) <= 0):
        return fail('pie kræver én komplet ikke-negativ serie med positiv sum')
    if kind == 'bar' and data.get('mode') == 'stacked':
        for i in range(n):
            vals = [s[i] for s in parsed if i < len(s) and s[i] is not None]
            all_values.extend([sum(v for v in vals if v < 0), sum(v for v in vals if v >= 0)])
    else:
        all_values.extend(v for s in parsed for v in s if v is not None)
        if kind == 'bar':
            all_values.append(0)
    lo, hi = min(all_values), max(all_values)
    if lo == hi:
        pad = max(.5, abs(lo) * .01)
        lo, hi = lo - pad, hi + pad
    if 'domain' in axis:
        domain = axis['domain']
        if not isinstance(domain, list) or len(domain) != 2 or not all(_number(v) for v in domain) or domain[0] >= domain[1] or domain[0] > lo or domain[1] < hi:
            return fail('domain skal være stigende og rumme data/referenceområder')
    return ('delvis' if errors else 'ok'), errors
