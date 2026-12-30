"""Navngivne prompt-sektioner der hverken må budgeteres eller slankes væk.

Prompten flades ud til én streng, så sektionsnavnene går tabt før
lean-transformen (agentiske runder ≥2) ser den. Byggeren registrerer derfor
indholdet af de beskyttede sektioner her under deres navn, og lean-transformen
bevarer præcis de tekststykker — uanset overskrift, placering og formulering.

Registeret er proces-lokalt og bounded. Det kan kun bevare tekst der allerede
står i prompten; det indsætter aldrig noget.
"""

from __future__ import annotations

import threading
from collections import OrderedDict

#: Eneste liste: bruges både af awareness-budgettet og af lean-transformen.
PROTECTED_SECTION_NAMES: tuple[str, ...] = (
    "mandat (Bjørn)",
    "indbakke",
    "pinned identity context",
    "decision adherence gate",
    "loop-compliance self-check",
    "ptc toolbox",
    "code turn instruction",
    "general response preferences",
    # 26/12-2026 (fase 0B/B0-split, Bjørn): stemme-/ADHD-sektionerne var
    # ubeskyttede, mens "general response preferences" var beskyttet.
    # Awareness-budgettet kunne klippe dem, og lean-transformen (runde >=2)
    # kunne trimme dem — stemmen forsvandt midt i turen. Kun navne på
    # listen; ingen prompttekst ændres.
    "output style preference",
    "personality drift signal",
    # 24/12-2026: batching-reglerne (COLLECT IN ROUNDS, PROGRAMMATIC BATCHING,
    # PARALLEL EXECUTION) bor i workflow-kontrakten. Den ligger i halen, og
    # lean-transformen på runde >=2 må ikke fjerne den.
    "workflow contract",
    # 24/12-2026: Contextual Resolution — chat-lanens kontrakt og relevansvalgte
    # spor (P3, L2 §5). Lean-transformen på runde >=2 må ikke fjerne relationerne.
    "chat mode context contract",
    # 24/12-2026: Contextual Resolution — code-lanens kontrakt og relevansvalgte
    # spor (P4, L3 §5). Samme beskyttelse; gaten er code-scope.
    "code mode context contract",
)

# Rigeligt til samtidige runs; ældste indhold ryger først.
_MAX_ENTRIES = 512

_lock = threading.Lock()
_contents: OrderedDict[str, str] = OrderedDict()  # indhold -> sektionsnavn


def register(name: str, content: str | None) -> None:
    """Husk ``content`` hvis ``name`` er en beskyttet sektion."""
    text = str(content or "").strip()
    # The canonical inbox block is self-contained. Keep it directly in the
    # current message even after registry rotation, never in the shared map.
    if name == "indbakke" or name not in PROTECTED_SECTION_NAMES or not text:
        return
    with _lock:
        _contents[text] = name
        _contents.move_to_end(text)
        while len(_contents) > _MAX_ENTRIES:
            _contents.popitem(last=False)


def find_spans(text: str) -> list[tuple[int, int]]:
    """Sorterede, ikke-overlappende ``(start, slut)`` for beskyttet indhold."""
    with _lock:
        known = list(_contents)
    found: list[tuple[int, int]] = []
    # Fold in complete inbox blocks BEFORE merging. A smaller registered
    # phrase inside a post must never split the post or its data boundary.
    from core.services.inbox_prompt_section import _INBOX_HEADING, is_inbox_block

    if _INBOX_HEADING in text:
        offset = 0
        for block in text.split("\n\n"):
            if is_inbox_block(block):
                found.append((offset, offset + len(block)))
            offset += len(block) + 2
    for content in known:
        start = text.find(content)
        while start != -1:
            found.append((start, start + len(content)))
            start = text.find(content, start + len(content))
    merged: list[tuple[int, int]] = []
    for start, end in sorted(found):
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged
