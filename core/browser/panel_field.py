"""One selected text field per owner WebSocket. All calls run on the browser worker."""
from __future__ import annotations

from contextlib import suppress
from typing import Any

# Capture a DOM reference, never a selector, field contents or selection text.
# Chromium inserts and fires the site's normal input events in one JS task.
_CHECK = """el => el && el.isConnected && document.activeElement === el &&
    el.matches('input, textarea') &&
    ['text','search','url','email','tel','textarea'].includes(el.type) &&
    !el.readOnly && !el.matches(':disabled') && el.getClientRects().length > 0"""
_FOCUS = f"""() => {{
    const el = document.activeElement
    return ({_CHECK})(el) ? el : null
}}"""
_INSERT = f"""(el, text) => {{
    if (!({_CHECK})(el)) return false
    const selected = (el.selectionEnd ?? 0) - (el.selectionStart ?? 0)
    if (el.maxLength >= 0 && el.value.length + text.length - selected > el.maxLength) return false
    let changed = false
    const seen = () => {{ changed = true }}
    el.addEventListener('input', seen, true)
    try {{
        document.execCommand('insertText', false, text)
        return changed
    }} finally {{
        el.removeEventListener('input', seen, true)
    }}
}}"""


class PanelField:
    """Hold a single-use DOM handle for one owner and control generation."""

    def __init__(self) -> None:
        self._selected: tuple[Any, str, str, int, Any] | None = None

    def clear(self, _ctx: Any = None) -> None:
        """Release the selected field on cancellation or stream teardown."""
        selected, self._selected = self._selected, None
        if selected:
            with suppress(Exception):
                selected[-1].dispose()

    def apply(self, ctx: Any, message: dict, version: str) -> str:
        """Select, cancel or insert once. Only the result status leaves the worker."""
        action = message.get("action")
        rid = message.get("request")
        if type(rid) is not int or rid <= 0:
            return "invalid"
        if action == "select":
            self.clear()
            page = ctx.page
            url = page.url
            element = page.evaluate_handle(_FOCUS)
            if element.as_element() is None:
                element.dispose()
                return "invalid"
            self._selected = page, url, version, rid, element
            return "ready"
        if not self._selected or self._selected[2:4] != (version, rid):
            return "invalid"
        page, url, _, _, element = self._selected
        try:
            text = message.get("text")
            if (action != "insert" or ctx.page is not page or page.url != url
                    or not isinstance(text, str) or not 1 <= len(text) <= 2000
                    or any(ch in text for ch in "\r\n\0")):
                return "invalid"
            return "inserted" if element.evaluate(_INSERT, text) else "invalid"
        finally:
            self.clear()
