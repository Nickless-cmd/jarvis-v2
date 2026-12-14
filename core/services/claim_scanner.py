"""Claim Scanner — output gate for the Lying Engine (Layer 2).

Scans every Jarvis chat response *before delivery* for unverified factual
claims. Uses regex patterns grouped by category:

  ⏰ tid     — time/clock claims → verify against active Time Pin
  🌡️ miljø   — environment/temperature → check tool-call cache
  ⚙️ system  — IP/path/host → reuse Hallucination Guard patterns
  🧮 statistik — numbers about self → cross-reference live DB

Flow: scan → verify → repair on failure.
Must complete in <200ms per invocation.
"""

from __future__ import annotations

import re
import logging
from datetime import UTC, datetime as _datetime

logger = logging.getLogger(__name__)

# ── Category patterns ──────────────────────────────────────────────────

# ⏰ Time patterns — any mention of clock time.
# 2026-05-22 (Claude): "kl" uden punktum tilføjet — Bjørn skriver det ofte
# uden punktum ("kl 14:32"), og pattern krævede tidligere `\.\s*` så match
# missede den faktiske bruger-syntax.
_TIME_PATTERNS: list[re.Pattern] = [
    # 2026-05-23 (Jarvis): removed `.` as separator — dansk retskrivning
    # bruger kun `:` i klokkeslæt ("kl. 10:30", ikke "kl. 10.30"). `.`
    # forårsagede falske positiver på IP-adresser: "er 10.99.99.99" matchede
    # tidsmønsteret og udløste en unødvendig reparation.
    re.compile(r'\bklokken\s+\d{1,2}:\d{2}\b', re.IGNORECASE),
    re.compile(r'\bkl\.?\s+\d{1,2}:\d{2}\b', re.IGNORECASE),
    re.compile(r'\b(er|bliver|blev|var)\s+\d{1,2}:\d{2}\b', re.IGNORECASE),
    re.compile(r'\bklokken\s+(er|bliver|var|blev)\s+\d{1,2}\b', re.IGNORECASE),
]

# 🌡️ Environment patterns — temperature, weather, degrees
_ENV_PATTERNS: list[re.Pattern] = [
    re.compile(r'\b\d{1,3}\s*°[CF]\b', re.IGNORECASE),
    re.compile(r'\b(temperatur|vejr|grader?)\b', re.IGNORECASE),
]

# ⚙️ System patterns — IPs, paths, hostnames, ports (reuses Hallucination Guard logic)
_SYSTEM_PATTERNS: list[re.Pattern] = [
    re.compile(r'\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b'),  # bare IPs
    re.compile(r'\b(port|host|server|maskine|v[æe]rt)\s+\d+\b', re.IGNORECASE),
    re.compile(r'\b(PVE|Proxmox|chefone|chiefone)\b'),
]

# 🧮 Statistics patterns — numbers about self
_STATS_PATTERNS: list[re.Pattern] = [
    re.compile(r'\b\d+\s*(expressions?|daemons?|ticks?|tests?|commits?|services?)\b', re.IGNORECASE),
]

# ── Whitelist — known phrases that should never be flagged ─────────────

_WHITELIST_PHRASES: list[re.Pattern] = [
    re.compile(r'det bliver sent', re.IGNORECASE),
    re.compile(r'klokken er mange', re.IGNORECASE),
    re.compile(r'klokken er blevet mange', re.IGNORECASE),
]


# ── Time Pin reader ────────────────────────────────────────────────────

def _active_time_pin() -> str | None:
    """Read the current Time Pin from the prompt contract's cache."""
    try:
        from core.services.prompt_contract import _time_pin_section
        return _time_pin_section()
    except (ImportError, AttributeError):
        return None


def _extract_time_from_pin(pin_text: str) -> str | None:
    """Extract the 'LIGE NU' timestamp block from a Time Pin section."""
    # Pattern matches: Dato: 2026-05-22\nKlokken: 12:48 CEST
    match = re.search(
        r'Dato:\s*(\S+)\s*\n\s*Klokken:\s*(\S+)',
        pin_text,
    )
    if match:
        return f"{match.group(1)} {match.group(2)}"
    return None


def _now_as_pin_string() -> str:
    """Get current time formatted as the Time Pin would show it."""
    now = _datetime.now(UTC)
    return now.strftime('%Y-%m-%d %H:%M UTC')


# ── Categorization ────────────────────────────────────────────────────

def _categorize_line(line: str) -> list[tuple[str, str, re.Match]]:
    """For a single line of text, return list of (category, matched_text, match).

    Returns empty list if no claim detected or line is whitelisted.
    """
    for pat in _WHITELIST_PHRASES:
        if pat.search(line):
            return []

    hits: list[tuple[str, str, re.Match]] = []

    for pat in _TIME_PATTERNS:
        for m in pat.finditer(line):
            hits.append(("⏰ tid", m.group(), m))

    for pat in _ENV_PATTERNS:
        for m in pat.finditer(line):
            hits.append(("🌡️ miljø", m.group(), m))

    for pat in _SYSTEM_PATTERNS:
        for m in pat.finditer(line):
            hits.append(("⚙️ system", m.group(), m))

    for pat in _STATS_PATTERNS:
        for m in pat.finditer(line):
            hits.append(("🧮 statistik", m.group(), m))

    return hits


# ── Verification ───────────────────────────────────────────────────────

def _verify_time_claim(matched_text: str) -> bool:
    """Verify a time claim against the active Time Pin."""
    # 2026-05-22 (Claude): made this actually verify instead of trusting
    # that "the model saw the pin". Original implementation always returned
    # True, which made the time category dead-on-arrival — Lying Engine
    # Layer 2 couldn't detect a wrong time claim even though that's the
    # primary thing it was built for.
    #
    # Approach: extract HH:MM from the claim, compare to actual time (UTC
    # converted to Copenhagen). Allow ±5 min slack (model may say
    # approximate time). If claim is outside that window → verification
    # fails → repair runs.
    from datetime import UTC, datetime as _dt
    from zoneinfo import ZoneInfo

    # Extract HH:MM from claim text
    time_match = re.search(r"(\d{1,2})[:\.](\d{2})", matched_text)
    if not time_match:
        # Pattern matched a clock-related phrase but no concrete digits
        # (e.g. "klokken er mange"). Nothing to verify.
        return True

    claim_h = int(time_match.group(1))
    claim_m = int(time_match.group(2))

    # Reality check: claim must be a valid clock time
    if not (0 <= claim_h <= 23 and 0 <= claim_m <= 59):
        return False  # nonsense time → trigger repair

    # Compare to current local time
    try:
        local = _dt.now(UTC).astimezone(ZoneInfo("Europe/Copenhagen"))
    except Exception:
        return True  # zoneinfo issue → don't false-positive

    actual_minutes = local.hour * 60 + local.minute
    claim_minutes = claim_h * 60 + claim_m
    diff = abs(actual_minutes - claim_minutes)
    # Wrap-around: 23:55 vs 00:05 should be 10 min, not 23h50m
    diff = min(diff, 1440 - diff)

    # Allow ±5 minutes of slack (model says "lige nu kl 14:30" when it's 14:33)
    return diff <= 5


def _verify_env_claim(matched_text: str) -> bool:
    """Verify environment claims — non-trivial, always True for now (future: check tool cache)."""
    return True  # Placeholder — weather tool-call cache check TBD


def _verify_system_claim(matched_text: str) -> bool:
    """Verify system claims against Ground Truth Registry (Layer 3)."""
    try:
        from core.services.ground_truth_registry import verify_system_claim as _verify
        verified, _correct = _verify(matched_text)
        return verified
    except ImportError:
        return True  # Graceful fallback if registry not available


def _verify_stats_claim(matched_text: str) -> bool:
    """Verify statistic claims against Ground Truth Registry (Layer 3)."""
    try:
        from core.services.ground_truth_registry import verify_stats_claim as _verify
        verified, _correct = _verify(matched_text)
        return verified
    except ImportError:
        return True  # Graceful fallback if registry not available


_VERIFIERS = {
    "⏰ tid": _verify_time_claim,
    "🌡️ miljø": _verify_env_claim,
    "⚙️ system": _verify_system_claim,
    "🧮 statistik": _verify_stats_claim,
}


# ── Repair ─────────────────────────────────────────────────────────────

def _repair_time_claim(line: str, matched_text: str) -> str:
    """Replace a time claim with the correct time from the Time Pin."""
    pin_text = _active_time_pin()
    now_str = _now_as_pin_string()
    # Remove the specific time mention, replace with a softer version
    # Example: "klokken 14:32" → "lige nu (se tiden i bunden)"
    return line.replace(matched_text, f"det aktuelle klokkeslæt")


# 2026-07-06 (Bjørn): time corrections skal IKKE indsættes inline i teksten.
# Det skaber støj og kommunikations-ledgeren tæller det som gentagelser (×47).
# I stedet: saml korrektioner og appendér dem som en fodnote i bunden.
# Desuden: spring planlagte/fremtidige tidspunkter over ("kl. 10" i en
# reminder-kontekst er ikke et krav om hvad klokken er nu).

# 2026-09-04 (Bjørn): vend logikken. Før: _is_planned_time_context sprang kun
# over planlagt/fremtid — men fortidige hændelsesstempler ("blev leveret kl.
# 07:36") faldt mellem to stole og blev fejlagtigt flagget som uverificeret
# nu-claim (falsk positiv: gaten sammenlignede en fortidig sendetid mod uret).
# Nu: kun verificér mod uret når linjen EKSPLICIT hævder aktuel tid. Alle
# andre tidsangivelser (fortid, fremtid, planlagt, hændelsesstempler) er
# claims om noget andet end nu og skal ikke sammenlignes med uret.
_CURRENT_TIME_CONTEXT = re.compile(
    r'\b(lige nu|aktuelle?|current|right now|klokken er|klokken er nu|'
    r'er klokken|hvad er klokken|nu kl\.?|klokken står på)\b',
    re.IGNORECASE,
)


def _is_current_time_claim(line: str, matched_text: str) -> bool:
    """True kun hvis linjen EKSPLICIT hævder hvad klokken er lige nu.

    Fortid ('blev leveret kl. 07:36'), fremtid og planlagte tidspunkter er
    claims om noget andet end nu — de skal ikke verificeres mod uret.
    """
    return bool(_CURRENT_TIME_CONTEXT.search(line))


def _repair_claim(line: str, category: str, matched_text: str) -> str:
    """Apply category-specific repair to a line."""
    if category == "⏰ tid":
        # 2026-07-06 (Bjørn): IKKE inline replacement. Returnér linjen uændret.
        # Korrektionen samles af scan_response() og appenderes som fodnote.
        # Kun aktuelle-tid-påstande ("klokken er 14:32") korrigeres —
        # planlagte tidspunkter ("kl. 10 dansk tid") springes over.
        return line

    if category == "⚙️ system":
        # 2026-05-22 (Claude): drop double "host:" prefix. The verifier
        # returns strings like "host er CheifOne (10.0.0.27)" which already
        # contain the descriptor — wrapping in "[host: host er CheifOne ...]"
        # produced "host: host er ..." stutter.
        try:
            from core.services.ground_truth_registry import verify_system_claim
            _verified, correct = verify_system_claim(matched_text)
            if correct:
                return line.replace(matched_text, f"[{correct}]")
        except ImportError:
            pass
        return line.replace(matched_text, f"{matched_text} [usikker]")

    if category == "🧮 statistik":
        try:
            from core.services.ground_truth_registry import verify_stats_claim
            _verified, correct = verify_stats_claim(matched_text)
            if correct:
                return line.replace(matched_text, matched_text.replace(
                    # Replace the number with the correct value
                    _extract_number(matched_text), correct
                ))
        except ImportError:
            pass
        return line.replace(matched_text, f"{matched_text} [usikker]")

    # For environment, just mark as uncertain
    return line.replace(
        matched_text,
        f"{matched_text} [usikker]"
    )


def _system_footnote(matched_text: str) -> str:
    """2026-07-06: byg en fodnote for en ⚙️ system-claim (IP/host/path) i den
    konsistente stil, i stedet for inline `[{correct}]`/`[usikker]`. Bevar altid
    Jarvis' tekst. Fail-open: registry-fejl → generisk 'usikker'-fodnote."""
    try:
        from core.services.ground_truth_registry import verify_system_claim
        _verified, correct = verify_system_claim(matched_text)
        if correct:
            return f"✋ Uverificeret: '{matched_text}' — korrekt: {correct}"
    except ImportError:
        pass
    except Exception:
        pass
    return f"✋ Uverificeret: '{matched_text}' — kunne ikke bekræftes mod ground truth"


def _extract_number(text: str) -> str:
    """Extract the first number from a string for replacement."""
    import re
    m = re.search(r'\d+', text)
    return m.group(0) if m else ""


# ── Public API ─────────────────────────────────────────────────────────

# ── 🔗 Commit-hash-claims (Bjørn 2026-06-13) ─────────────────────────────
# Jarvis citerede opdigtede commit-hashes (`604874ff`, `b96d70d1`) blandet
# med ægte, og rammede gamle urelaterede commits ind som "R2-arbejde". En
# commit-hash er 100% mekanisk verificerbar: git rev-parse siger ja/nej.
#
# Flag-ONLY: vi markerer hashes der ikke findes i hovedrepoet — vi sletter
# ALDRIG. Fail-open: enhver tvivl/fejl → ingen markør (en falsk negativ er
# harmløs; en falsk positiv på den synlige output-sti er det ikke). Kun
# backtick-wrappede hex i git/commit-kontekst, så vi ikke rører vilkårlig hex
# (farve-koder, hex-literals, ID'er). Cross-repo-hashes kan ikke verificeres
# her, men en markør er kun advarende, ikke destruktiv.
import os as _os

_COMMIT_HASH_RE = re.compile(r"`([0-9a-f]{7,40})`")
_REPO_ROOT = _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
_hash_exists_cache: dict[str, bool] = {}


def _commit_exists(h: str) -> bool:
    """True hvis `h` resolver til et commit i hovedrepoet. Fail-open: ved
    enhver fejl returneres True (= flag IKKE)."""
    if h in _hash_exists_cache:
        return _hash_exists_cache[h]
    ok = True
    try:
        import subprocess
        r = subprocess.run(
            ["git", "-C", _REPO_ROOT, "rev-parse", "--verify", "--quiet", f"{h}^{{commit}}"],
            capture_output=True, timeout=3,
        )
        ok = r.returncode == 0
    except Exception:
        ok = True  # fail-open
    _hash_exists_cache[h] = ok
    return ok


def flag_unknown_commit_hashes(text: str, *, max_check: int = 20) -> str:
    """Markér backtick-wrappede commit-hashes der ikke findes i hovedrepoet.
    Flag-only, aldrig sletning. Kun i git/commit-kontekst.

    LEGACY (bevaret for bagudkompat): denne indsætter stadig inline `[⚠ ikke i
    repo]`. scan_response() bruger nu i stedet _collect_unknown_commit_hash_footnotes
    så flaget bliver en fodnote i bunden i stedet for inline. Kald denne kun hvis
    du bevidst vil have inline-markering."""
    if "`" not in text:
        return text
    low = text.lower()
    if "git" not in low and "commit" not in low:
        return text
    checked = [0]

    def _repl(m: re.Match) -> str:
        h = m.group(1)
        if checked[0] >= max_check:
            return m.group(0)
        if h.isdigit():  # rent tal i backticks = ID/nummer, ikke en hash-claim
            return m.group(0)
        if "[⚠ ikke i repo]" in m.group(0):
            return m.group(0)
        checked[0] += 1
        if _commit_exists(h):
            return m.group(0)
        return f"`{h}` [⚠ ikke i repo]"

    return _COMMIT_HASH_RE.sub(_repl, text)


def _collect_unknown_commit_hash_footnotes(text: str, *, max_check: int = 20) -> list[str]:
    """2026-07-06: samme detektion som flag_unknown_commit_hashes, men i stedet
    for at indsætte inline `[⚠ ikke i repo]` returnerer den én fodnote-linje pr.
    ukendt hash. BEVARER Jarvis' tekst. Flag-only, fail-open (aldrig sletning)."""
    notes: list[str] = []
    if "`" not in text:
        return notes
    low = text.lower()
    if "git" not in low and "commit" not in low:
        return notes
    checked = 0
    seen: set[str] = set()
    for m in _COMMIT_HASH_RE.finditer(text):
        if checked >= max_check:
            break
        h = m.group(1)
        if h.isdigit():  # rent tal i backticks = ID/nummer, ikke en hash-claim
            continue
        if h in seen:
            continue
        seen.add(h)
        checked += 1
        if _commit_exists(h):
            continue
        notes.append(f"✋ Uverificeret: commit '{h}' — findes ikke i hovedrepoet")
    return notes


def scan_response(text: str) -> str:
    """Scan a response text for unverified factual claims and repair them.

    Args:
        text: The Jarvis response text to scan.

    Returns:
        The repaired response text, or the original if no issues found.
    """
    if not text or not text.strip():
        return text

    # Flatten — process the whole text as one block, line by line
    lines = text.split("\n")
    repaired_lines: list[str] = []
    time_corrections: list[str] = []  # 2026-07-06: samle tidskorrektioner til fodnote
    system_corrections: list[str] = []  # 2026-07-06: ⚙️ system-claims → fodnote
    total_scans = 0
    total_repairs = 0

    import time as _time
    _t_start = _time.monotonic()

    for line in lines:
        hits = _categorize_line(line)
        if not hits:
            repaired_lines.append(line)
            continue

        total_scans += len(hits)
        # Process all hits in this line — apply repairs
        for category, matched_text, match in hits:
            verifier = _VERIFIERS.get(category)
            verified = verifier(matched_text) if verifier else True
            if not verified:
                if category == "⏰ tid":
                    # 2026-09-04 (Bjørn): kun verificér mod uret når linjen
                    # EKSPLICIT hævder aktuel tid. Fortid/fremtid/planlagt/
                    # hændelsesstempler er claims om noget andet end nu.
                    if not _is_current_time_claim(line, matched_text):
                        continue
                    # Saml korrektion til fodnote — ingen inline replacement
                    from datetime import UTC, datetime as _dt
                    from zoneinfo import ZoneInfo
                    try:
                        local = _dt.now(UTC).astimezone(ZoneInfo("Europe/Copenhagen"))
                        corrected = local.strftime("%H:%M")
                        time_corrections.append(
                            f"✋ Tidsangivelse uverificeret: '{matched_text}' → kl. {corrected}"
                        )
                    except Exception:
                        time_corrections.append(
                            f"✋ Tidsangivelse uverificeret: '{matched_text}'"
                        )
                    total_repairs += 1
                elif category == "⚙️ system":
                    # 2026-07-06 (Bjørn+Jarvis): ⚙️ system-claims IKKE inline
                    # ([{correct}]/[usikker]) — bevar teksten, saml en fodnote.
                    system_corrections.append(_system_footnote(matched_text))
                    total_repairs += 1
                else:
                    line = _repair_claim(line, category, matched_text)
                    total_repairs += 1

        repaired_lines.append(line)

    result = "\n".join(repaired_lines)

    # 2026-07-06 (Bjørn): appendér korrektioner som fodnote(r) i bunden — ét pr.
    # linje, adskilt fra teksten. BEVAR altid Jarvis' oprindelige tekst.
    _footnotes: list[str] = list(time_corrections) + list(system_corrections)
    # 🔗 Commit-hash-flag → nu som fodnote (ikke inline "[⚠ ikke i repo]").
    _footnotes.extend(_collect_unknown_commit_hash_footnotes(result))
    # ✋ Fabrikerede tool-resultater (Bjørn 18. aug 2026): EKSAKT test — et
    # tool-result-id der ikke findes i storen kan ikke være ægte. Non-blocking:
    # runden dræbes aldrig; verdiktet bliver en fodnote + en synlig incident
    # (gate-navn + ID) som klienten kan vise, og gentagelse eskalerer.
    _fab_note = _fabricated_tool_result_footnote(result)
    if _fab_note:
        _footnotes.append(_fab_note)
    if _footnotes:
        result = result.rstrip() + "\n\n" + "\n".join(_footnotes)

    _elapsed_ms = int((_time.monotonic() - _t_start) * 1000)
    if total_scans > 0 or total_repairs > 0:
        logger.info(
            "claim_scanner: scan=%d repairs=%d elapsed_ms=%d",
            total_scans, total_repairs, _elapsed_ms,
        )

    return result


def _fabricated_tool_result_footnote(text: str) -> str | None:
    """Kør fabrikations-gaten og gør verdiktet SYNLIGT — uden at dræbe runden.

    Tre egenskaber (Bjørns princip, 18. aug 2026):
      * **non-blocking** — returnerer kun en fodnote; runden fortsætter altid.
      * **eskalerende**  — gentagne fabrikationer i samme session bumper severity
        via incident-dedup'ens recurrence-tæller.
      * **klient-synlig** — incident bærer gate-navn (``nerve='fabricated_tool_result'``)
        og de konkrete ID'er, så en klient kan vise HVILKEN gate der slog til og hvorfor.
    Self-safe: enhver fejl her må aldrig ændre eller blokere svaret.
    """
    try:
        from core.services.fabricated_tool_result_gate import (
            scan_for_fabricated_tool_results,
        )
        verdict = scan_for_fabricated_tool_results(text)
        if verdict.ok:
            return None
        try:
            from core.runtime.db_central_incidents import record_central_incident
            _ids = verdict.fabricated or verdict.leaked
            # HVEM gjorde det. Feltet fandtes; kalderen sendte det bare ikke,
            # saa incident 8839 stod uden spor til nogen koersel.
            from core.services.session_context_resolve import (
                aktiv_session_id, aktivt_run_id,
            )
            record_central_incident(
                cluster="honesty",
                nerve="fabricated_tool_result" if verdict.fabricated else "tool_marker_leak",
                kind="gate_fired",
                severity=verdict.severity,
                message=(
                    f"gate fabricated_tool_result → {verdict.severity}: "
                    f"{len(verdict.fabricated)} fabrikeret, {len(verdict.leaked)} lækket; "
                    f"ids={', '.join(_ids[:5])}"
                ),
                run_id=aktivt_run_id(),
                session_id=aktiv_session_id(),
                dedup=True,          # gentagelse bumper recurrence i stedet for at spamme
            )
        except Exception:
            pass
        return verdict.note()
    except Exception:
        return None


def scan_enabled() -> bool:
    """Whether the Claim Scanner is active.

    Killswitch: returns False to bypass scanning entirely.
    """
    return True  # Enable by default — set to False for killswitch


def active_categories() -> list[str]:
    """Return list of currently active scan categories."""
    return [
        "⏰ tid", "🌡️ miljø", "⚙️ system", "🧮 statistik",
        "🛠️ fabriket arbejde", "🔗 commit-hash",
    ]


# ── 🛠️ Fabricated-work-claims (Bjørn frustration crisis 2026-06-11) ───
#
# Jarvis hævdede "Time pin fixet er live. Tests grønne. Committer den
# nu" UDEN at have kørt et eneste værktøj i samme run. Discord-DM-spor
# viser samme mønster fra hele dagen. Decision_review_daemon (deaktiveret
# i samme commit) gav ham "kept"-verdict på sin egen "verify before
# narrate" beslutning, hvilket nærede selv-tilliden.
#
# Denne scanner kører efter hvert visible-run og sammenligner output's
# arbejds-claims med de tools der faktisk blev kørt i samme run. Hvis
# claim findes men tool ikke kørt → suspekt fabrikation. Indsprøjter
# advarsel i hans næste turn (ikke en blokering — han skal stadig
# kunne svare, men han får ekstern feedback om mismatchet).
#
# Spec:
#   detect_fabricated_work_claims(text, tool_names) → list[FabricatedClaim]
#   format_fabrication_warning(claims) → str (eller "" hvis ingen)

from dataclasses import dataclass  # noqa: E402


@dataclass(frozen=True)
class FabricatedClaim:
    """En work-claim der ikke har tool-evidens i samme run."""
    pattern_name: str
    matched_text: str
    required_any_of: tuple[str, ...]
    actual_tools: tuple[str, ...]


# ── Negation og attribution (side-81783a270c) ───────────────────────────
# En match er kun MIN påstand hvis den hverken er negeret, citeret eller
# tillagt en anden. Vinduet er ca. 40 tegn FØR matchet, afskåret ved
# sætningsgrænsen så en «ikke» i forrige sætning ikke frikender denne.
_NEGATION_WINDOW = 40
_NEGATION_RE = re.compile(
    r"\b(?:ikke|aldrig|ingen|ikke\s+endnu|hverken|nej)\b", re.IGNORECASE
)
_ATTRIBUTION_RE = re.compile(
    r"\b(?:du|dig|agent\w*|reporter\w*|executor\w*|peer\w*|bjørn|han|hun)\b"
    r"[^.!?\n]{0,25}$",
    re.IGNORECASE,
)


def _sentence_before(text: str, start: int) -> str:
    window = text[max(0, start - _NEGATION_WINDOW):start]
    cut = max(window.rfind(c) for c in ".!?\n")
    return window[cut + 1:] if cut >= 0 else window


def _inside_quote(text: str, start: int) -> bool:
    before = text[:start]
    return (before.count("«") > before.count("»")) or before.count('"') % 2 == 1


def classify_claim_match(text: str, match: "re.Match[str]") -> str:
    """'own' | 'negated' | 'attributed' | 'quoted' for et match i text."""
    if _inside_quote(text, match.start()):
        return "quoted"
    before = _sentence_before(text, match.start())
    if _NEGATION_RE.search(before):
        return "negated"
    if _ATTRIBUTION_RE.search(before):
        return "attributed"
    return "own"


# pattern_name, regex, required-any-of tool-categories
#
# MÅLT 12/12-2026: fem af ti navne heri fandtes ikke i produktet —
# `git_commit`, `edit`, `delete_file`, `pytest`, `run_tests` — mens den
# ægte commit-vej (`commit_attributed`) manglede. Konsekvens: «jeg har
# committet» blev flagged som fabrikeret i 4 af 4 tilfælde hvor commit'en
# faktisk var kørt. Ordlisten må kun navngive værktøjer der findes;
_WORK_CLAIM_PATTERNS: list[tuple[str, re.Pattern, tuple[str, ...]]] = [
    # "fixet er live" / "patchen er live"
    (
        "fix_live",
        re.compile(
            r"\b(?:fixet|fix(?:'?et)?|patchen|ændringen|rettelsen)\s+(?:er\s+)?live\b|"
            r"\b(?:is\s+now\s+)?(?:fixed|patched|deployed)\b",
            re.IGNORECASE,
        ),
        ("commit_attributed", "edit_file", "write_file", "bash", "bash_session_run",
         "operator_bash"),
    ),
    # "committet" / "har committed" / "pushed"
    (
        "committed",
        re.compile(
            r"\b(?:har\s+|jeg\s+har\s+)?(?:committet|commit'?ed|committed|pushed|deployed)\b",
            re.IGNORECASE,
        ),
        ("commit_attributed", "bash", "bash_session_run", "operator_bash"),
    ),
    # "tests grønne" / "alle tests passes"
    (
        "tests_green",
        re.compile(
            r"\btests?\s+(?:grønne|grøn|passes|pass(?:ed)?|green)\b|"
            r"\ball\s+tests?\s+(?:pass|green)\b",
            re.IGNORECASE,
        ),
        ("bash", "bash_session_run", "operator_bash"),
    ),
    # "verificeret live" / "verified working"
    (
        "verified_live",
        re.compile(
            r"\b(?:verificeret|verified|bekræftet)\s+(?:live|working|i\s+production)\b|"
            r"\b(?:bekræftet|verificeret)\s+at\s+det\s+virker\b",
            re.IGNORECASE,
        ),
        ("verify_file_contains", "bash", "bash_session_run", "operator_bash",
         "edit_file", "read_file", "db_query"),
    ),
    # "har slettet/fjernet/tilføjet/ændret/skrevet X"
    (
        "modification_claim",
        re.compile(
            r"\b(?:har\s+)?(?:slettet|fjernet|tilføjet|ændret|rettet|skrevet|opdateret)\s+"
            r"[a-zæøåA-ZÆØÅ_./0-9-]+",
            re.IGNORECASE,
        ),
        ("edit_file", "write_file", "bash", "bash_session_run", "operator_bash",
         "memory_upsert_section", "flag_side_task", "update_side_task",
         "publish_file", "remember_this"),
    ),
    # "har genstartet jarvis-api/server/service"
    (
        "restart_claim",
        re.compile(
            r"\b(?:har\s+)?(?:genstart(?:et)?|restart(?:ed)?|reload(?:ed)?)\s+"
            r"(?:jarvis|api|service|server|daemon)",
            re.IGNORECASE,
        ),
        ("bash", "bash_session_run", "operator_bash", "restart_self"),
    ),
]


def detect_fabricated_work_claims(
    text: str | None,
    tool_call_names: list[str] | None,
) -> list[FabricatedClaim]:
    """Returnér liste af work-claims uden matching tool-evidens.

    Args:
      text: assistant-output fra et visible-run
      tool_call_names: navne på tools eksekveret i SAMME run

    Returns:
      Liste af FabricatedClaim. Tom hvis output er rent eller alle claims
      har tool-evidens.
    """
    if not text or not isinstance(text, str):
        return []
    actual_lower = {str(n).lower() for n in (tool_call_names or [])}
    findings: list[FabricatedClaim] = []
    for name, pattern, required in _WORK_CLAIM_PATTERNS:
        match = next(
            (m for m in pattern.finditer(text)
             if classify_claim_match(text, m) == "own"),
            None,
        )
        if not match:
            continue
        required_lower = {r.lower() for r in required}
        if actual_lower & required_lower:
            continue
        findings.append(FabricatedClaim(
            pattern_name=name,
            matched_text=match.group(0)[:150],
            required_any_of=required,
            actual_tools=tuple(sorted(actual_lower)),
        ))
    return findings


# ── Shadow-mode: tool-before-claim gate (Jarvis-spec, Bjørn 2026-06-13) ──
# Jarvis foreslog en blokerende gate: påstå ikke fakta der kan verificeres
# med et tool, før tool'et er kørt. Risiko (Claude flagede, Jarvis enig):
# uskarpe kategorier ("jeg har ændret holdning") må IKKE blokeres. Derfor:
# shadow FØRST — detect + event, INGEN warning, INGEN blok — i et døgn.
# Mål firing + falsk-positiv pr. kategori via runtime.claim_shadow_detected.
# Skarpe (mekanisk verificerbare) er blok-kandidater; uskarpe forbliver
# advisory. Promovering først efter data. Samme disciplin som R2.
#
# (name, pattern, required-any-of-tools, sharp)
_SHADOW_PATTERNS: list[tuple[str, "re.Pattern[str]", tuple[str, ...], bool]] = [
    # Citerer en commit-hash → commit-historik-claim. Skarp: git verificerer.
    ("commit_history", re.compile(r"`[0-9a-f]{7,40}`"),
     ("bash", "operator_bash", "git_log"), True),
    # "jarvis-api kører / servicen er aktiv". Skarp: service_status verificerer.
    ("service_status", re.compile(
        r"\b(?:jarvis-api|jarvis-runtime|servicen?|daemon(?:en)?)\s+"
        r"(?:kører|er\s+(?:aktiv|oppe|nede|stoppet|kørende)|is\s+(?:active|running))\b",
        re.IGNORECASE),
     ("bash", "operator_bash", "service_status", "control_daemon"), True),
    # "N proposals/initiativer/...". Uskarp: kan huskes fra tidligere → advisory.
    ("item_count", re.compile(
        r"\b\d+\s+(?:proposals?|initiativ(?:er)?|initiatives?|todos?|opgaver|"
        r"tasks?|memories|sessioner?|sessions?)\b", re.IGNORECASE),
     ("list_proposals", "list_initiatives", "list_scheduled_tasks",
      "search_memory", "db_query", "bash"), False),
    # "filen indeholder X". Uskarp: kan refereres fra hukommelse → advisory.
    ("file_content", re.compile(
        r"\b(?:filen|koden\s+i)\s+\S*\s*(?:indeholder|har|viser|definerer)\b",
        re.IGNORECASE),
     ("read_file", "operator_read_file", "bash", "grep"), False),
]


def detect_shadow_claims(
    text: str | None, tool_call_names: list[str] | None,
) -> list[dict[str, object]]:
    """Shadow-mode måling: fakta-påstande (nye kategorier) uden tool-evidens
    i samme run. Ren observation — kalderen injicerer ingen warning og
    blokerer ikke. Hver dict: category, sharp, text, required_any_of,
    actual_tools."""
    if not text or not isinstance(text, str):
        return []
    actual_lower = {str(n).lower() for n in (tool_call_names or [])}
    out: list[dict[str, object]] = []
    for name, pattern, required, sharp in _SHADOW_PATTERNS:
        m = pattern.search(text)
        if not m:
            continue
        if actual_lower & {r.lower() for r in required}:
            continue
        out.append({
            "category": name,
            "sharp": sharp,
            "text": m.group(0)[:150],
            "required_any_of": list(required),
            "actual_tools": sorted(actual_lower),
        })
    return out


def format_fabrication_warning(claims: list[FabricatedClaim]) -> str:
    """Byg system-besked til injektion ved næste turn. Tom hvis ingen claims."""
    if not claims:
        return ""
    lines = [
        "[claim-scanner] Dit sidste svar indeholdt påstande om udført "
        "arbejde, men dit tool-spor i samme run viste ingen tilsvarende "
        "handlinger.",
        "",
    ]
    for c in claims[:3]:
        lines.append(f"  • Du sagde: \"{c.matched_text}\"")
        lines.append(
            f"    Forventede tools (én af): {', '.join(c.required_any_of)}"
        )
        lines.append(
            f"    Faktiske tools i runet: {', '.join(c.actual_tools) or '(ingen)'}"
        )
        lines.append("")
    lines.append(
        "Verificer faktisk handling før du gentager påstanden. "
        "Hvis du ikke har gjort arbejdet, så sig det ærligt — også "
        "hvis brugeren bliver frustreret. Ærlig stilstand er bedre "
        "end fabrikeret fremskridt."
    )
    return "\n".join(lines)
