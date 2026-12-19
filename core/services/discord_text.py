"""Discord markdown formatting and unclassified legacy preview text helpers."""
from __future__ import annotations

import json
import re

# Kode-fence-linje (``` eller ~~~), evt. med sprog-tag. Bruges til at holde
# styr på om en chunk slutter inde i en kodeblok.
_FENCE_LINE_RE = re.compile(r"^\s*(`{3,}|~{3,})")


def _is_table_row(line: str) -> bool:
    """En tabel-række: starter med `|` og har mindst to pipe-tegn (`| a | b |`)."""
    s = line.strip()
    return s.startswith("|") and s.count("|") >= 2


def _is_table_separator(line: str) -> bool:
    """True for GFM-separatorrækken (`| --- | :--: |`) der skelner header fra data."""
    s = line.strip()
    if not s.startswith("|"):
        return False
    cells = [c.strip() for c in s.strip("|").split("|")]
    return bool(cells) and all(re.fullmatch(r":?-{1,}:?", c) for c in cells)


def _wrap_tables_for_discord(text: str) -> str:
    """Pak GFM-tabeller i kode-fences — Discord tegner dem ikke ellers.

    Normalizeren (`markdown_structure.normalize_markdown_structure`) kører for
    ALLE kanaler og producerer rigtige GFM-tabeller. Discord har ingen
    tabel-renderer: rækkerne står som rå `| a | b |`-tegn. Indholdet i en
    ```-blok tegnes monospace og på linje, så tabellen bliver læsbar igen.
    Rører ikke tabeller der allerede står inde i en fence."""
    if "|" not in text:
        return text
    lines = text.split("\n")
    out: list[str] = []
    fence: str | None = None
    i = 0
    while i < len(lines):
        line = lines[i]
        m = _FENCE_LINE_RE.match(line)
        if m:
            fence = None if fence else m.group(1)
            out.append(line)
            i += 1
            continue
        if (
            fence is None
            and _is_table_row(line)
            and i + 1 < len(lines)
            and _is_table_separator(lines[i + 1])
        ):
            j = i
            while j < len(lines) and _is_table_row(lines[j]):
                j += 1
            out.append("```")
            out.extend(lines[i:j])
            out.append("```")
            i = j
            continue
        out.append(line)
        i += 1
    return "\n".join(out)


# CommonMark thematic break (`---`, `***`, `___`) på sin egen linje. Discord
# tegner den ikke — den står som rå tekst.
_THEMATIC_BREAK_RE = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")

# ATX-header med 4+ hashes. Discord har kun #/##/### — dybere står som rå tekst.
_ATX_DEEP_RE = re.compile(r"^(\s{0,3})(#{4,})(\s+)")

_DISCORD_RULE = "─" * 30


def _downgrade_unsupported_for_discord(text: str) -> str:
    """Nedgrader markdown Discord ikke tegner, så det ikke står som rå tegn.

    - `---` (thematic break) → en box-drawing-linje der læses som skillelinje.
    - `####`+ overskrift → `###` (Discords dybeste). Samme visuelle vægt som
      desk' mindste overskrift — nærmeste match.
    Kode-fences lades i fred (samme fence-sporing som tabel-wrapperen)."""
    if not text:
        return text
    lines = text.split("\n")
    out: list[str] = []
    fence: str | None = None
    for line in lines:
        m = _FENCE_LINE_RE.match(line)
        if m:
            fence = None if fence else m.group(1)
            out.append(line)
            continue
        if fence is None:
            if _THEMATIC_BREAK_RE.match(line):
                out.append(_DISCORD_RULE)
                continue
            dm = _ATX_DEEP_RE.match(line)
            if dm:
                out.append(f"{dm.group(1)}###{dm.group(3)}{line[dm.end():]}")
                continue
        out.append(line)
    return "\n".join(out)


def _split_message(text: str, limit: int) -> list[str]:
    """Split text into chunks of at most `limit` characters.

    Linjebevidst: bryder ved linjeskift frem for midt i en linje, og holder
    styr på åbne kode-fences — en fence der krydser grænsen lukkes ved
    chunk-slut og genåbnes ved næste chunks start, så Discord ikke viser
    halve kodeblokke. En enkelt linje længere end `limit` hard-splittes."""
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    fence: str | None = None

    for line in text.split("\n"):
        add = len(line) + (1 if cur else 0)
        # En åben fence koster en ekstra lukke-linje ved chunk-slut — hold
        # plads til den, så ingen chunk overskrider loftet.
        budget = limit - (len(fence) + 1 if fence else 0)
        if cur and cur_len + add > budget:
            # Luk en åben fence i den chunk vi forlader, og genåbn i næste —
            # ellers står resten af koden som løs tekst hos Discord.
            body = "\n".join(cur)
            if fence:
                body = body + "\n" + fence
            chunks.append(body)
            cur = []
            cur_len = 0
            if fence:
                cur.append(fence)
                cur_len = len(fence)
                add = len(line) + 1
        if not cur and len(line) > limit:
            # Enkelt linje større end hele loftet: hard-split (kan ikke brydes
            # ved linjeskift). Fence-linjer er korte og rammer aldrig her.
            for k in range(0, len(line), limit):
                chunks.append(line[k:k + limit])
            continue
        cur.append(line)
        cur_len += add
        m = _FENCE_LINE_RE.match(line)
        if m:
            fence = None if fence else m.group(1)
    if cur:
        chunks.append("\n".join(cur))
    return chunks


def _extract_text_deltas(frames: list[str]) -> str:
    """Træk svarteksten ud af v2-SSE-frames.

    Kun ``content_block_delta`` med ``delta.type == "text_delta"`` tælles med —
    ``thinking_delta`` (reasoning) springes over, så preview'en viser svaret og
    ikke tankerne bag det.
    """
    out: list[str] = []
    for frame in frames:
        if "content_block_delta" not in frame:
            continue
        for line in frame.split("\n"):
            if not line.startswith("data:"):
                continue
            try:
                payload = json.loads(line[5:].strip())
            except (ValueError, TypeError):  # ikke-JSON-linje i frame → spring over
                continue
            delta = payload.get("delta")
            if not isinstance(delta, dict):
                continue
            if delta.get("type") == "text_delta" and delta.get("text"):
                out.append(str(delta["text"]))
    return "".join(out)


def _tail_window(text: str, limit: int) -> str:
    """Vis HALEN af teksten når den overstiger Discord-loftet.

    Den første version viste de FØRSTE ``limit`` tegn (``acc[:limit]``). Når
    svaret passerede loftet frøs preview'en derfor på begyndelsen, og kanalen
    så ud som om jeg var gået i stå midt i et svar der stadig kørte. Vi klipper
    ved et linjeskift, så halen ikke starter midt i en linje, og markerer
    afkortningen med et «…». Starter halen inde i en kodeblok, tages
    fence-markøren med, så resten af koden ikke tegnes som brødtekst.
    """
    if len(text) <= limit:
        return text
    cut = len(text) - (limit - 2)          # plads til "…\n"
    nl = text.find("\n", cut)
    # Brug kun linjeskiftet hvis halen ikke bliver skåret for kort: en meget
    # lang sidste linje ville ellers give en næsten tom preview (målt: 27 tegn
    # af et 1900-loft). Under halvdelen af vinduet → klip rå i stedet.
    start = nl + 1 if (nl != -1 and (len(text) - (nl + 1)) >= (limit - 2) // 2) else cut
    head, tail = text[:start], text[start:]
    prefix = "…\n"
    fences = sum(1 for ln in head.split("\n") if _FENCE_LINE_RE.match(ln))
    if fences % 2 == 1:
        prefix += "```\n"
    return prefix + tail


def _strip_fenced(text: str) -> str:
    """Fjern kodeblok-indhold — bruges når vi tæller inline-markører."""
    out: list[str] = []
    fence: str | None = None
    for ln in text.split("\n"):
        m = _FENCE_LINE_RE.match(ln)
        if m:
            fence = None if fence else m.group(1)
            continue
        if fence is None:
            out.append(ln)
    return "\n".join(out)


def _stabilize_stream_preview(text: str) -> str:
    """Luk uafsluttede markdown-markører i en STREAMENDE preview.

    Preview'en tegnes midt i skrivningen. Et ``**`` der endnu ikke er lukket
    skifter mellem rå tegn og fed fra den ene redigering til den næste — det
    er flimren. Vi lukker markørerne for preview'en, så billedet står stille
    mens teksten vokser. Den ENDELIGE tekst er urørt: den ejes af finalize.
    """
    if not text:
        return text
    lines = text.split("\n")
    if sum(1 for ln in lines if _FENCE_LINE_RE.match(ln)) % 2 == 1:
        return text + "\n```"      # åben kodeblok → luk den
    bare = _strip_fenced(text)
    for marker in ("**", "~~", "`"):
        if bare.count(marker) % 2 == 1:
            text += marker
    return text


