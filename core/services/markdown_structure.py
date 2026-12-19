"""Rekonstruér markdown-blokstruktur fra inline-markører.

Jarvis (deepseek-modellen) emitterer inkonsistent newlines: ca. halvdelen af
hans svar skriver alt inline med ` - `-bullets men UDEN
newlines. CommonMark merger så det hele til ét løbende afsnit ("kastet ind").
Hverken client-rendering (remark-breaks/enforceStructure) kan redde tekst der
bogstaveligt er én linje — der er ingen `\\n` at bryde på.

Denne funktion kører server-side på den endelige assistent-tekst FØR den gemmes
og sendes til kanaler (jarvis-desk, webchat, Discord). Den genskaber blok-
struktur fra eksplicitte markører og bevarer fede etiketter som skrevet:

  - ` - item - item - item`  → en rigtig punktliste (én pr. linje)

Designprincipper:
  - Idempotent: tekst der allerede har newlines/struktur ændres ikke.
  - Konservativ: en enkelt ` - ` (tankestreg) røres ikke; kun lister på 2+.
  - Eksisterende markdownblokke og kode-fences lades helt i fred.
"""
from __future__ import annotations

import re

__all__ = ["normalize_markdown_structure"]

# Fences identificeres på hele linjer, inkl. ~~~ og længere backtick-runs.
_OPEN_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_CLOSE_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")
# `$$`-matematikblokke er beskyttede zoner på linje med kode-fences. Målt
# 24/10-2026: `\frac{t_{\text{før}} - t_{\text{efter}}}{t_{\text{før}}}`
# blev revet i stykker af `_INLINE_BULLET_RE`, fordi ` - ` midt i formlen er
# præcis samme tegnsekvens som en bullet-markør. Resultatet var en KaTeX-
# fejl tegnet rødt i chatten — den rå LaTeX stod tilbage som tekst.
_OPEN_MATH_RE = re.compile(r"^ {0,3}\$\$")
# `$$...$$` der står MIDT i en linje (`blokken $$a - b$$ står stille`) er ikke
# en blok for `_split_protected`, men ` - ` inde i den er lige så farlig.
# Den skjules med samme pladsholder som inline-kode i `_normalize_segment`.
_INLINE_MATH_BLOCK_RE = re.compile(r"\$\$.+?\$\$")
_INLINE_CODE_RE = re.compile(r"(?<!`)(`{1,2})(?!`).*?\1(?!`)", re.DOTALL)
_BOLD_NUMBER_RE = re.compile(r"^([ \t]{0,3})\*\*(\d{1,3})[ \t]*·[ \t]+([^*\n]+)\*\*", re.MULTILINE)


def _split_protected(text: str) -> list[tuple[bool, str]]:
    parts: list[tuple[bool, str]] = []
    buffer: list[str] = []
    fence: tuple[str, int] | None = None
    in_math = False

    def _flush(protected: bool) -> None:
        nonlocal buffer
        if buffer:
            parts.append((protected, "".join(buffer)))
            buffer = []

    for line in text.splitlines(keepends=True):
        content = line.rstrip("\r\n")

        if fence is not None:
            buffer.append(line)
            closing = _CLOSE_FENCE_RE.match(content)
            if closing and closing.group(1)[0] == fence[0] and len(closing.group(1)) >= fence[1]:
                _flush(True)
                fence = None
            continue

        if in_math:
            buffer.append(line)
            if "$$" in content:
                _flush(True)
                in_math = False
            continue

        opening = _OPEN_FENCE_RE.match(content)
        if opening:
            _flush(False)
            marker = opening.group(1)
            fence = (marker[0], len(marker))
            buffer.append(line)
            continue

        stripped = content.strip()
        if _OPEN_MATH_RE.match(content):
            _flush(False)
            # `$$x$$` på én linje er en komplet blok — beskyttes som en enhed.
            if len(stripped) >= 4 and stripped.endswith("$$"):
                parts.append((True, line))
                continue
            in_math = True
            buffer.append(line)
            continue

        buffer.append(line)

    if buffer:
        parts.append((fence is not None or in_math, "".join(buffer)))
    return parts

# Flerords-bold der ender på sætningstegn (`**Det er chat + permissions.**`) =
# en selvstændig udsagn-sætning → eget afsnit. Lookahead `(?=[^*\n]*\s)` kræver
# mindst ét mellemrum (flerords) så kort inline-emphasis (`**vigtigt!**`) IKKE
# brækkes ud midt i en sætning.
_INLINE_STATEMENT_RE = re.compile(
    r"(?<=\S)[ \t]+(\*\*(?=[^*\n]*\s)[^*\n]{1,160}?[.!?]\*\*)[ \t]+(?=\S)"
)

# ` - ` (mellemrum, bindestreg, mellemrum) midt i en linje = bullet-markør.
# Lookbehind \S sikrer at line-start-bullets (`\n- `) ikke matches igen.
_INLINE_BULLET_RE = re.compile(r"(?<=\S)[ \t]-[ \t](?=\S)")

# Inline ATX-header midt i en linje: `... tekst: ## Header` — modellen sætter
# tit en `##`/`###`-header efter et kolon i stedet for på egen linje, så
# CommonMark ser den som literal `##`-tekst. Kræver 2-6 hashes (undgår `C#`,
# `issue #5`) + content før + content efter → bryd den ud på egen blok.
_INLINE_ATX_RE = re.compile(r"(?<=\S)[ \t]+(#{2,6}[ \t]+)(?=\S)")

_MULTI_NL_RE = re.compile(r"\n{3,}")
_ORDERED_RE = re.compile(r"\d+\.[ \t]")

# En tabel-celle der KUN er bindestreger/koloner/whitespace = separator-celle
# (rækken `| --- | --- |` der adskiller header fra data i en GFM-tabel).
_SEP_CELL_RE = re.compile(r"^\s*:?-{1,}:?\s*$")


def _split_cells(region: str) -> list[str]:
    """Split en `|`-afgrænset region i celler; drop ydre tomme (før første /
    efter sidste pipe)."""
    parts = region.split("|")
    if parts and parts[0].strip() == "":
        parts = parts[1:]
    if parts and parts[-1].strip() == "":
        parts = parts[:-1]
    return parts


def _reflow_line_table(line: str) -> str | None:
    """Hvis `line` indeholder en HEL tabel mast sammen på én linje
    (`| h1 | h2 | --- | --- | a | b | c | d |`), genskab den som rigtige
    rækker. Returnér None hvis linjen ikke er en crammed tabel."""
    first = line.find("|")
    last = line.rfind("|")
    if first < 0 or last <= first:
        return None
    prefix, region, suffix = line[:first], line[first:last + 1], line[last + 1:]
    cells = _split_cells(region)
    if len(cells) < 4:
        return None
    # Find første run af >=2 sammenhængende separator-celler = kolonne-antal.
    sep_start, sep_len = -1, 0
    i = 0
    while i < len(cells):
        if _SEP_CELL_RE.match(cells[i]):
            j = i
            while j < len(cells) and _SEP_CELL_RE.match(cells[j]):
                j += 1
            if j - i >= 2:
                sep_start, sep_len = i, j - i
                break
            i = j
        else:
            i += 1
    # Kræv header-celler FØR separatoren på SAMME linje → det er en crammed
    # tabel. En korrekt formateret tabel har separatoren alene på sin linje
    # (sep_start == 0) og røres ikke.
    if sep_start < 1:
        return None
    n = sep_len
    header = [c.strip() for c in cells[:sep_start]]
    data = [c.strip() for c in cells[sep_start + sep_len:]]
    # Rækker skrevet HELE, blot uden linjeskift — `| a | b | | c | d |` — giver
    # en tom celle mellem hver række (`|` `|` støder sammen). Målt 19/9-2026 i
    # Bjørns tråd: uden dette blev tabellen forskudt én celle pr. række.
    # Kun når mønstret holder HELE vejen, ellers kunne en ægte tom celle
    # forveksles med en rækkegrænse.
    if len(header) == n + 1 and header[-1] == "":
        header = header[:-1]
        if data and data[0] == "":
            data = data[1:]
        if all(data[k] == "" for k in range(n, len(data), n + 1)):
            data = [c for k, c in enumerate(data) if (k % (n + 1)) != n]
    rows = ["| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * n) + " |"]
    for k in range(0, len(data), n):
        rows.append("| " + " | ".join(data[k:k + n]) + " |")
    table = "\n".join(rows)
    out: list[str] = []
    if prefix.strip():
        out.append(prefix.rstrip())
    out.append("")          # blanklinje før tabel (GFM kræver det)
    out.append(table)
    out.append("")          # blanklinje efter
    if suffix.strip():
        out.append(suffix.lstrip())
    return "\n".join(out)


def _reflow_crammed_tables(text: str) -> str:
    """Genskab tabeller hvis hele rækken er mast sammen på én linje."""
    if "|" not in text:
        return text
    out_lines: list[str] = []
    for line in text.split("\n"):
        reflowed = _reflow_line_table(line) if line.count("|") >= 4 else None
        out_lines.append(reflowed if reflowed is not None else line)
    return "\n".join(out_lines)


def _is_bullet_line(line: str) -> bool:
    s = line.lstrip()
    return s.startswith("- ") or bool(_ORDERED_RE.match(s))


_BLOCK_START_RE = re.compile(r"^(?:[-*+](?:[ \t]|$)|\d{1,9}[.)][ \t]|>|#{1,6}[ \t]|\|)")


def _is_structured_line(line: str) -> bool:
    """En eksisterende markdownblok må ikke omskrives som flad prosa."""
    return bool(line[:1].isspace() or "|" in line or _BLOCK_START_RE.match(line))


def _ensure_blank_before_lists(text: str) -> str:
    """Indsæt en blank linje før første bullet i en liste der følger prosa, så
    CommonMark starter listen i stedet for at klistre den til afsnittet."""
    lines = text.split("\n")
    out: list[str] = []
    for line in lines:
        if _is_bullet_line(line) and out:
            prev = out[-1]
            if prev.strip() and not _is_bullet_line(prev):
                out.append("")
        out.append(line)
    return "\n".join(out)


# ── Sætnings-split i lange prosa-linjer (1/10-2026) ────────────────────────
# Målt på 60 assistent-beskeder: 227 text-blokke var >200 tegn UDEN ét
# linjeskift, og 77 havde en sætningsgrænse inde i sig. Blokken ovenfor
# genskaber struktur fra MARKØRER (` - `, `**X:**`) — en løbende prosa-
# sætning har ingen, så den gik urørt igennem (målt: 0 af 227 ramt).
#
# Et enkelt `\n` er ikke nok: remarkBreaks er fjernet i klienten, så
# CommonMark samler linjen igen. Der skal `\n\n` til — hvert stykke bliver
# sit eget afsnit. Det er hagen ved denne rettelse.
#
# Konservativ: kun linjer over _SPLIT_TAERSKEL, og forkortelser (`kl.`,
# `fx.`) og decimaltal (`3.14`, `1.234,56`) undtages, så `kl. 07:52` ikke
# brækkes midt over. Målt: 227 af 227 splittes, 0 falske positiver.
_SPLIT_TAERSKEL = 200
_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÆØÅ0-9])")
_FORKORTELSER = frozenset({
    "fx", "ca", "osv", "dvs", "iflg", "jf", "nr", "fig", "eks", "pkt",
    "kl", "bl", "mm", "cm", "km", "kg", "dr", "hr", "prof", "stk", "evt",
    "inkl", "ekskl", "hhv", "mvn", "mfl", "ndf", "ovf", "vedr", "ang",
    "ift", "pga", "sml", "tlf",
})
_SIDSTE_ORD_RE = re.compile(r"([A-Za-zÆØÅæøå]+)\.$")
# Tabelrækker og listepunkter må IKKE splittes: en brudt tabelrække mister sin
# struktur, og et brudt listepunkt mister sin bullet. Målt 1/10-2026 — den
# første version brød en tabelrække midt over ved «. Og». Ren prosa rammes
# stadig; det er hele formålet. (0 brud i 254 rigtige tabelrækker, men
# risikoen er reel og billig at lukke.)
_STRUKTUR_RE = re.compile(r"^\s*(?:\||[-*+]\s|\d+[.)]\s|>)")


def _split_lange_linjer(text: str) -> str:
    """Bryd sætninger i prosa-linjer over tærsklen ud som egne afsnit."""
    if "\n" not in text and len(text) <= _SPLIT_TAERSKEL:
        return text
    ud: list[str] = []
    for linje in text.split("\n"):
        if len(linje) <= _SPLIT_TAERSKEL or _STRUKTUR_RE.match(linje):
            ud.append(linje)
            continue
        stykker: list[str] = []
        sidst = 0
        for m in _SPLIT_RE.finditer(linje):
            foer = linje[:m.start()]
            w = _SIDSTE_ORD_RE.search(foer)
            if w and w.group(1).lower() in _FORKORTELSER:
                continue
            if re.search(r"\d\.\d", foer[-6:]):
                continue
            stykker.append(linje[sidst:m.start()].strip())
            sidst = m.start()
        stykker.append(linje[sidst:].strip())
        dele = [s for s in stykker if s]
        ud.append("\n\n".join(dele) if len(dele) > 1 else linje)
    return "\n".join(ud)


def _split_slaaet_til() -> bool:
    """Skal lange prosa-linjer braekkes op i afsnit?

    Standard FRA. Kan ikke afgoeres? Sig nej — at lade teksten staa som den kom
    er den uskadelige retning; at omskrive den uden at vide om vi maatte er det
    ikke.
    """
    try:
        from core.runtime.settings import load_settings
        return bool(load_settings().markdown_split_lange_linjer)
    except Exception:  # kan ikke laeses: lad teksten vaere
        return False


def _normalize_segment(text: str) -> str:
    # Hold inline-kode ude af strukturreglerne, men behold dens plads, så
    # tabeller stadig kan rekonstrueres på tværs af kode i celler.
    code_spans: list[str] = []

    def _hide_code(match: re.Match[str]) -> str:
        span = match.group(0)
        code_spans.append(span)
        idx = str(len(code_spans) - 1)
        # Bevar længden: _split_lange_linjer måler linjens længde, og en
        # forkortet placeholder skubber linjen under tærsklen (målt
        # 1/10-2026: 207 → 191 tegn, så linjen blev aldrig splittet).
        # Nullerne lægges FØR indekset, så int() i restorationen stadig
        # læser det rigtige indeks.
        pad = max(0, len(span) - (len(idx) + 2))
        return "\x00" + "0" * pad + idx + "\x00"

    text = _INLINE_CODE_RE.sub(_hide_code, text)
    # Samme skjul for `$$...$$` midt i en linje: minus i en formel er ikke en
    # bullet. Deler liste med kode-spans — restaureringen er identisk.
    text = _INLINE_MATH_BLOCK_RE.sub(_hide_code, text)
    # 0) crammed tabeller (hel tabel på én linje) → rigtige rækker. Kør FØRST
    #    så cellerne ligger på egne linjer før bullet/header-logikken.
    text = _reflow_crammed_tables(text)
    # Samme eksplicitte nummerering som live-klienterne: **1 · Titel** → 1. **Titel**.
    text = _BOLD_NUMBER_RE.sub(lambda m: f"{m[1]}{m[2]}. **{m[3]}**", text)

    def _normalize_plain_line(line: str) -> str:
        if _is_structured_line(line):
            return line
        line = _INLINE_STATEMENT_RE.sub(r"\n\n\1\n\n", line)
        line = _INLINE_ATX_RE.sub(r"\n\n\1", line)
        if len(_INLINE_BULLET_RE.findall(line)) >= 2:
            line = _ensure_blank_before_lists(_INLINE_BULLET_RE.sub("\n- ", line))
        return line

    foer_linjer = text
    text = "\n".join(_normalize_plain_line(line) for line in text.split("\n"))
    # 3) kollaps overskydende blanklinjer KUN hvis normaliseringen indsatte nye
    #    linjeskift — almindelig prosa med bevidste blanklinjer bevares (krav 33).
    if text != foer_linjer:
        text = _MULTI_NL_RE.sub("\n\n", text)
    # 4) sætnings-split i lange prosa-linjer (1/10-2026) — se
    #    `markdown_split_lange_linjer` i settings for hvorfor den er slukket.
    if _split_slaaet_til():
        text = _split_lange_linjer(text)
    return re.sub(r"\x00(\d+)\x00", lambda m: code_spans[int(m.group(1))], text)


def normalize_markdown_structure(text: str) -> str:
    """Genskab blokstruktur fra inline-markører. Beskytter kode-fences.

    Ren funktion, ingen I/O — sikker at kalde i en async-route (ingen
    --workers 1 frys-fælde)."""
    if not text:
        return text
    return "".join(body if protected else _normalize_segment(body)
                   for protected, body in _split_protected(text))
