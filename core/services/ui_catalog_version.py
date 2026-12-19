"""Klient-/katalogversion-handshake for UI-protokollen (acceptscenarie 90).

Klienten annoncerer hvilken UI-katalogversion den kan rendere i headeren
``X-Jarvis-UI-Catalog``. Serveren kender ``SUPPORTED``. Regler:

* header mangler (ældre klient uden handshake) → ``cards`` (uændret adfærd);
* annonceret version er kendt → ``cards``;
* annonceret version er ukendt eller ulæselig → ``text``: registrerede
  værktøjskort leveres som ren tekst (kortets verificerede ``text``), aldrig
  som et kort klienten ikke kan tolke.
"""
from __future__ import annotations

import re
from typing import Literal

HEADER = "X-Jarvis-UI-Catalog"
CATALOG_VERSION = 1
SUPPORTED: frozenset[int] = frozenset({1})

Mode = Literal["cards", "text"]


def mode_for(raw: object) -> Mode:
    """Afgør leveringsform ud fra den annoncerede klientversion."""
    if raw is None:
        return "cards"
    value = str(raw).strip()
    if not value:
        return "cards"
    if not re.fullmatch(r"[0-9]{1,6}", value):
        return "text"
    return "cards" if int(value) in SUPPORTED else "text"


def raw_header_for_request(request: object) -> str | None:
    """Læs rå ``X-Jarvis-UI-Catalog``-værdi fra et request-lignende objekt."""
    headers = getattr(request, "headers", None)
    getter = getattr(headers, "get", None)
    if not callable(getter):
        return None
    try:
        value = getter(HEADER)
    except Exception:  # defekt header-mapping behandles som manglende handshake
        return None
    return None if value is None else str(value)


def mode_for_request(request: object) -> Mode:
    return mode_for(raw_header_for_request(request))


MODE_HEADER = "X-Jarvis-UI-Catalog-Mode"
SUPPORTED_HEADER = "X-Jarvis-UI-Catalog-Supported"


def response_headers(request: object) -> dict[str, str]:
    """Server -> klient-halvdelen af handshaken.

    ``X-Jarvis-UI-Catalog-Mode``: ``cards`` (klientversionen er understøttet)
    eller ``text`` (fallback: kort leveres som ren tekst).
    ``X-Jarvis-UI-Catalog-Supported``: de versioner serveren kan levere.
    """
    return {
        MODE_HEADER: mode_for_request(request),
        SUPPORTED_HEADER: ",".join(str(v) for v in sorted(SUPPORTED)),
    }
