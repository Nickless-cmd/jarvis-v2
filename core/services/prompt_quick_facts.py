"""Read and budget the stable QUICK_FACTS prompt block.

This cohesive unit owns secret-redacted loading, visible size notices and
the optional Chat-only projection. The source file is never edited here.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Callable

logger = logging.getLogger(__name__)

QUICK_FACTS_WARN_RATIO = 0.90
_quick_facts_last_reported: dict[str, str] = {}


def _quick_facts_sections(text: str) -> list[tuple[str, int, int]]:
    """Return (title, start, length) for each Markdown heading section."""
    import re as _re
    starts = [(m.start(), m.group(0).strip()) for m in _re.finditer(r"(?m)^#{1,6}\s+.*$", text)]
    out: list[tuple[str, int, int]] = []
    if not starts or starts[0][0] > 0:
        first = starts[0][0] if starts else len(text)
        out.append(("(indledning)", 0, first))
    for i, (pos, title) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        out.append((title.lstrip("#").strip()[:60], pos, end - pos))
    return [s for s in out if s[2] > 0]


_DATED_MEASURE = re.compile(
    r"(?i)(?:\b20\d{2}[-/]\d{1,2}[-/]\d{1,2}\b|\b\d{1,2}[-/]\d{1,2}[-/]20\d{2}\b)"
    r".*(?:målt|måling|målinger|verificeret|observeret|audit|gennemgang|testet)"
    r"|(?:målt|måling|målinger|verificeret|observeret|audit|gennemgang|testet)"
    r".*(?:\b20\d{2}[-/]\d{1,2}[-/]\d{1,2}\b|\b\d{1,2}[-/]\d{1,2}[-/]20\d{2}\b)"
)
_EVIDENCE_NARRATIVE = re.compile(
    r"(?i)(?:\b(?:jeg|vi|agenten)\b|\b(?:opdagede|bemærkede|gennemførte|undersøgte|"
    r"viste|afslørede|bekræftede|konstaterede|målte)\b)"
)
_DATE = re.compile(r"\b(?:20\d{2}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]20\d{2})\b")


def compact_quick_facts_evidence(text: str) -> str:
    """Drop only dated, long evidence narratives; retain facts and structure.

    The source is not rewritten. Lines are removed only when they combine an
    explicit date, measurement/review language, narrative wording, and length.
    """
    kept = []
    for line in text.splitlines():
        if (len(line) > 180 and _DATED_MEASURE.search(line)
                and _EVIDENCE_NARRATIVE.search(line)):
            date = _DATE.search(line)
            if date:
                kept.append(f"Evidence date: {date.group(0)}")
            continue
        kept.append(line)
    return "\n".join(kept)


# Sektioner der kun beskriver code-lanens mekanik (kanaler, gates, værktøjsstier).
# Chat-kataloget indeholder ingen af de værktøjer de nævner, så teksten er dødt
# stof i en samtale. Kun Chat-projektionen skjuler dem; kilden og Code-stien er
# uændrede, og kill-switchen gendanner den fulde blok byte-for-byte.
_CHAT_CODE_ONLY_SECTIONS = frozenset((
    "værktøjskanaler — hvad er hvad",
    "værktøjer — hvor de bor",
    "cache-hit — hvor tallene faktisk står",
    "opfølgning — book den, gæt den ikke",
    "pfsense rest api",
    "hosts & endpoints (kort)",
))


def _is_chat_code_only(title: str) -> bool:
    """Match på præfiks — `_quick_facts_sections` trunkerer titler til 60 tegn."""
    folded = title.strip().casefold()
    return any(folded.startswith(key) for key in _CHAT_CODE_ONLY_SECTIONS)


def drop_code_only_sections_for_chat(text: str) -> str:
    """Drop whole QUICK_FACTS sections that only describe code-lane mechanics."""
    sections = _quick_facts_sections(text)
    if not sections:
        return text
    kept = [
        text[start:start + length]
        for title, start, length in sections
        if not _is_chat_code_only(title)
    ]
    return "".join(kept)


def _report_quick_facts_pressure(msg: str, severity: str) -> None:
    """Record a capacity incident on state changes only; never notify the owner."""
    key = f"{severity}|{msg}"
    if _quick_facts_last_reported.get("state") == key:
        return
    _quick_facts_last_reported["state"] = key
    try:
        from core.runtime.db_central_incidents import record_central_incident
        record_central_incident(
            cluster="memory", nerve="quick_facts_capacity", kind="capacity",
            severity=severity, message=msg, dedup=True,
        )
    except Exception:
        # Capacity reporting is best-effort; it must never break prompt assembly.
        pass


def _quick_facts_capacity_notice(
    text: str, *, max_chars: int, cut_at: int | None,
    reporter: Callable[[str, str], None] | None = None,
) -> str | None:
    """Return a deterministic capacity notice or None below the warning threshold."""
    n = len(text)
    threshold = int(max_chars * QUICK_FACTS_WARN_RATIO)
    if n < threshold:
        _quick_facts_last_reported.pop("state", None)
        return None
    sections = _quick_facts_sections(text)
    biggest = sorted(sections, key=lambda s: (-s[2], s[1]))[:3]
    big_txt = ", ".join(f"«{t}» {ln} tegn" for t, _s, ln in biggest)
    pct = round(100 * n / max_chars)
    if cut_at is None:
        left = max_chars - n
        msg = (
            f"⚠ QUICK_FACTS.md er næsten fuld: {n} af {max_chars} tegn ({pct} %), "
            f"{left} tegn til loftet. Største sektioner: {big_txt}. "
            f"Overskrides loftet, klippes SLUTNINGEN af filen tavst væk i prompten. "
            f"Handling: komprimér eller flyt historik/detaljer til MEMORY.md — "
            f"slet intet uden Bjørns ord."
        )
        severity = "info"
    else:
        lost = n - cut_at
        gone = [t for t, s, ln in sections if s >= cut_at]
        partial = [t for t, s, ln in sections if s < cut_at < s + ln]
        gone_txt = ", ".join(f"«{t}»" for t in gone[:8]) or "ingen hele sektioner"
        if len(gone) > 8:
            gone_txt += f" (+{len(gone) - 8} flere)"
        part_txt = ", ".join(f"«{t}»" for t in partial) or "ingen"
        msg = (
            f"⚠ QUICK_FACTS.md er KLIPPET: {n} tegn mod loft {max_chars} — "
            f"{lost} tegn ({round(100 * lost / n)} %) er IKKE synlige for dig. "
            f"Helt væk: {gone_txt}. Delvist væk: {part_txt}. "
            f"Største sektioner: {big_txt}. "
            f"Handling: komprimér eller flyt indhold så filen kommer under loftet — "
            f"slet intet uden Bjørns ord."
        )
        severity = "error"
    (reporter or _report_quick_facts_pressure)(msg, severity)
    return msg


def quick_facts_section(
    *, workspace_dir: Path, max_chars: int = 20000,
    reporter: Callable[[str, str], None] | None = None,
    mode: str | None = None,
) -> str | None:
    """Build the legacy secret-redacted QUICK_FACTS block byte-for-byte."""
    from core.services.secret_redaction import read_for_prompt
    path = workspace_dir / "QUICK_FACTS.md"
    try:
        raw = read_for_prompt(path)
    except Exception:  # unreadable facts fail open so an auxiliary file cannot block chat
        return None
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    full_len = len(text)
    cut = full_len > max_chars
    notice = _quick_facts_capacity_notice(
        text, max_chars=max_chars, cut_at=(max_chars - 1) if cut else None,
        reporter=reporter,
    )
    if cut:
        text = text[: max_chars - 1].rstrip() + "…"
    if mode is not None:
        from core.services.prompt_chat_slim import use_slim_block
        if use_slim_block("quick_facts", mode=mode):
            text = drop_code_only_sections_for_chat(text)
            text = compact_quick_facts_evidence(text)
    body = (
        "Quick Facts (altid gældende — tjek her FØR du leder lokalt eller på nettet):\n"
        f"{text}"
    )
    if notice:
        body += "\n\n" + notice
    return body
