"""Kontrol af fladetyper og dokumenter til klientens sandkasse."""


def contains_dynamic_type(value: object) -> bool:
    """Kun type-udtryk med skabelon-placeholdere (`{kind}`) — ikke `html`.

    `html`-fladen blev åbnet igen 22/12-2026: den netværksbarriere typen ventede
    på (værtens `frame-src`-CSP + Electron `will-frame-navigate`) er målt på
    plads. Dynamiske type-udtryk afvises fortsat — klienten udfolder dem først
    ved rendering, så guarden kan ikke se hvad typen bliver.
    """
    pending = [value]
    visited = 0
    while pending:
        item = pending.pop()
        visited += 1
        if visited > 10000:
            return True
        if isinstance(item, dict):
            kind = item.get('type')
            if isinstance(kind, str):
                kind = kind.strip()[:30]
                if '{' in kind or '}' in kind:
                    return True
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
    return False


def contains_html_or_dynamic_type(value: object) -> bool:
    pending = [value]
    visited = 0
    while pending:
        item = pending.pop()
        visited += 1
        if visited > 10000:
            return True
        if isinstance(item, dict):
            kind = item.get('type')
            if isinstance(kind, str):
                kind = kind.strip()[:30]
                if kind == 'html' or '{' in kind or '}' in kind:
                    return True
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
    return False


def pack_surface_documents(root: dict, *, max_chars: int) -> bool:
    """Pak HTML på en nyparset flade og dens renderbare børn. Rør ikke vilkårlige datafelter."""
    from core.services.widget_dokument import er_vores_pakning, pak

    pending = [root]
    changed = False
    remaining = max_chars
    while pending:
        node = pending.pop()
        if not isinstance(node, dict):
            continue
        kind = node.get("type")
        kind = kind.strip() if isinstance(kind, str) else ""
        if kind == "html":
            raw = node.get("html")
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError("Tom HTML-flade")
            if not er_vores_pakning(raw):
                title = node.get("title")
                node["html"] = pak(raw, titel=title.strip() if isinstance(title, str) else "", luft=False)
                changed = True
            remaining -= len(node["html"])
            if remaining < 0:
                raise ValueError("HTML-fladerne overskrider blokkens størrelsesgrænse")
        elif kind in ("box", "tabs"):
            groups = [node] if kind == "box" else node.get("tabs")
            if isinstance(groups, list):
                for group in groups:
                    if isinstance(group, dict) and isinstance(group.get("children"), list):
                        pending.extend(group["children"])
    return changed
