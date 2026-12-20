"""Optional composition bindings, validated by the authoritative UI guard.

Numeric projections reuse the existing constrained expression evaluator. This
module owns no state, persistence, actions or execution path.
"""
import math
import re
from core.services.jarvis_ui_control import _eval_udtryk, _KontrolFejl


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value) and abs(value) <= 1e9


def _name(value):
    return isinstance(value, str) and re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]{0,39}', value) and value not in {'state','constructor','prototype','round','pow'}


def _number(expr, values):
    if not isinstance(expr, str) or not 1 <= len(expr) <= 200 or not re.fullmatch(r'[a-zA-Z0-9_+*/%().,\s-]+', expr) or re.search(r'\.[a-zA-Z_]', expr):
        raise ValueError('invalid expression')
    if any(n not in values for n in re.findall(r'[a-zA-Z_][a-zA-Z0-9_]*', expr)):
        raise ValueError('unknown or cyclic binding')
    value = _eval_udtryk(expr, values)
    if not _finite(value):
        raise ValueError('nonfinite or excessive result')
    return value


def shared_error(data: dict) -> str:
    if 'shared' not in data:
        return ''
    try:
        _validate(data)
    except (_KontrolFejl, ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError, RecursionError) as error:  # Malformed bindings become a typed guard failure without executing a surface.
        return f'shared: {error}'
    return ''


def _validate(data):
    r, children = data['shared'], data['children']
    if data.get('type') != 'box' or not isinstance(r, dict) or set(r) - {'bindings','derived','projections'} or not isinstance(children,list) or not 1 <= len(children) <= 8:
        raise ValueError('requires box with 1-8 children')
    bindings, derived, projections = r.get('bindings'), r.get('derived',[]), r.get('projections')
    if not isinstance(bindings,list) or not 1 <= len(bindings) <= 8 or not isinstance(derived,list) or len(derived) > 16 or not isinstance(projections,list) or not 1 <= len(projections) <= 40:
        raise ValueError('bounded bindings/derived/projections required')
    values = {}
    for b in bindings:
        bind, owner = b['bind'], b['owner']
        if not _name(bind) or bind in values or type(owner) is not int or not 0 <= owner < len(children):
            raise ValueError('invalid or duplicate owner')
        child = children[owner]
        fields = [f for f in child.get('fields',[]) if f.get('bind') == bind and f.get('kind') == 'slider']
        count = sum(f.get('bind') == bind for c in children for f in c.get('fields',[]))
        if child.get('type') not in {'control','scene'} or len(fields) != 1 or count != 1:
            raise ValueError('binding requires one slider owner')
        f = fields[0]
        if not all(_finite(f.get(k)) for k in ('min','max','value')) or not f['min'] < f['max'] or not f['min'] <= f['value'] <= f['max']:
            raise ValueError('invalid binding bounds')
        values[bind] = f['value']
    for d in derived:
        if not _name(d['bind']) or d['bind'] in values:
            raise ValueError('duplicate derived binding')
        values[d['bind']] = _number(d['expr'],values)
    targets = set()
    for p in projections:
        index, path = p['child'], p['path']
        if type(index) is not int or not 0 <= index < len(children) or not isinstance(path,list):
            raise ValueError('invalid projection child/path')
        child = children[index]
        idx = lambda x: type(x) is int and 0 <= x < 40
        allowed = (
            child.get('type') == 'stats' and len(path) == 3 and path[0] == 'items' and idx(path[1]) and path[2] == 'value'
            or child.get('type') == 'chart' and len(path) == 4 and path[0] == 'series' and idx(path[1]) and path[2] == 'values' and idx(path[3])
            or child.get('type') == 'scene' and len(path) == 3 and path[0] == 'elements' and idx(path[1]) and path[2] in {'x','y','w','h','r','rotation','scale','opacity'}
        )
        if not allowed:
            raise ValueError('unsupported projection target')
        target = (index,tuple(path))
        if target in targets:
            raise ValueError('duplicate projection')
        targets.add(target)
        node = child
        for key in path:
            node = node[key]
        value = _number(p['expr'],values)
        if child.get('type') == 'chart' and (child.get('kind') == 'pie' or child.get('yAxis', {}).get('domain')):
            raise ValueError('shared chart requires automatic non-pie domain')
        if child.get('type') == 'scene':
            lo, hi = {'rotation':(-360,360), 'scale':(.1,4), 'opacity':(0,1)}.get(path[-1], (0,100))
            if not lo <= value <= hi:
                raise ValueError('projection outside scene bounds')
