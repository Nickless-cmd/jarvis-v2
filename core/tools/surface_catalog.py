"""On-demand schemas from the existing tool's authoritative field documentation."""
from __future__ import annotations
import re

_LAYOUT = {
    'box': 'box {title?, retning?: kolonne|raekke|grid, children: [typed surface], layout?: {columns: 1|2|3, spans?: [integer]}}. Compose requires 2-8 children; layout requires grid, spans match children and are 1..columns. Optional shared:{bindings:[{bind,owner:directChildIndex}],derived:[{bind,expr}],projections:[{child,path,expr}]}; bindings own existing control/scene sliders; numeric expressions use prior bindings only. Projection paths: stats items/index/value, chart series/index/values/index, scene elements/index/x|y|w|h|r|rotation|scale|opacity. Max 8 bindings,16 derived,40 projections; local hypothetical values only, no actions or network. Maximum container depth 3; 40 nodes; 20000 characters.',
    'tabs': 'tabs {title?, tabs: [{label, children: [typed surface]}]}. Compose requires 2-5 tabs, each with a nonempty label of at most 60 characters and 1-8 children. Maximum container depth 3; 40 nodes; 20000 characters.',
}

def discover_surface(surface_type=None):
    from core.tools.surface_tools import VALGBARE_FLADER, _INDHOLD_BESKRIVELSE
    available = sorted((set(VALGBARE_FLADER) | set(_LAYOUT)) - {'html', 'tool'})
    if surface_type is None or surface_type == '':
        return {'status': 'ok', 'types': available,
                'text': 'Available native types: ' + ', '.join(available) + '. Use catalog + fladetype for fields. Use compose for box/tabs. Plain conversation needs no surface. Capabilities are not permission to execute actions.'}
    if not isinstance(surface_type, str) or surface_type not in available:
        return {'status': 'unavailable', 'text': 'This type is unavailable through vaelg_flade. Use a supported type or plain text.'}
    if surface_type in _LAYOUT:
        description = _LAYOUT[surface_type]
    else:
        # Segment the existing documentation at known type headers, never model input.
        names = '|'.join(re.escape(t) for t in sorted(VALGBARE_FLADER))
        pattern = rf'\b({names}) \{{'
        matches = list(re.finditer(pattern, _INDHOLD_BESKRIVELSE))
        description = next((_INDHOLD_BESKRIVELSE[m.start():matches[i+1].start() if i+1<len(matches) else len(_INDHOLD_BESKRIVELSE)].strip()
                            for i,m in enumerate(matches) if m.group(1)==surface_type), '')
    return {'status': 'ok', 'type': surface_type, 'text': description}
