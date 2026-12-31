"""Hallucination Guard — forced memory-check before answering.

Injected into the visible model prompt as an extra system-role message when
the user's question matches factual infrastructure topics. Forces me
to look at what I actually know, instead of guessing.
"""

from __future__ import annotations

import re
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── Trigger patterns ───────────────────────────────────────────────────
# When the user's message matches these, the guard activates.
#
# 2026-05-22 (Claude): consistent word-boundary usage. Previous version
# was inconsistent — some patterns had \b (line 22/25/32/34), others
# didn't (line 23/24/26-31/33). Substring-match made "ghost-feature"
# trigger factual-guard because "host" was a substring in "ghost", "tip"
# matched via "ip", etc. All patterns now have word-boundaries.
#
# Multi-word patterns (line 30: assets.srvlab) don't need \b on both
# sides — they're already unique strings that don't appear as substrings
# in Danish/English words. Where-questions (line 33) are also not word-
# tokens but sentence patterns, so \b is irrelevant there.
_FACTUAL_PATTERNS: list[re.Pattern] = [
    re.compile(r"\b(subdomain|subdom[æa]ne|dom[æa]ne|srvlab\.dk)\b", re.IGNORECASE),
    re.compile(r"\b(IP|adresse|adr)\b", re.IGNORECASE),
    re.compile(r"\b(sti|path|folder|mappe|directory|bibliotek)\b", re.IGNORECASE),
    re.compile(r"\b(host|server|maskine|v[æe]rt|node|vaert)\b", re.IGNORECASE),
    re.compile(r"\b(pve|proxmox|chiefone|chefone|cheaf)\b", re.IGNORECASE),
    re.compile(r"\b(nginx|port|docker|LXC|container)\b", re.IGNORECASE),
    re.compile(r"\b(network|netv[æe]rk|DNS|router)\b", re.IGNORECASE),
    re.compile(r"\b(fil|file|upload|download|publish|share|drev)\b", re.IGNORECASE),
    re.compile(r"\b(config|konfig|ops[æa]tning|setup|install)\b", re.IGNORECASE),
    # Multi-word URL/path patterns — no \b needed (they don't appear as substring in normal words)
    re.compile(r"(assets?\.srvlab|jarvis-share|localhost:\d+/files)", re.IGNORECASE),
    re.compile(r"\b(mount|nfs|samba|cifs|fileserver|external)\b", re.IGNORECASE),
    re.compile(r"\b(URL|url|link)\b", re.IGNORECASE),  # IP/port/adresse already in line above
    # Question phrases (multi-word) — \b not meaningful
    re.compile(r"(hvilken mappe|hvor ligger|hvor gemmer|hvad hedder|what is)", re.IGNORECASE),
    re.compile(r"\b(ollama|deepseek|model|GPU|NVIDIA|lxc)\b", re.IGNORECASE),
    # ── Identitet og bruger (tilføjet 4. sep 2026) ──────────────────────────
    # Kilderne blev 22. maj udvidet fra MEMORY.md til SOUL/IDENTITY/USER netop
    # for identitets- og brugerspørgsmål. Mønstrene fulgte ikke med, så guarden
    # kunne læse de rigtige filer men blev aldrig spurgt: «hvem er Bjørn?» og
    # «hvad er din rolle?» faldt ud som `casual`, mens den ENGELSKE «what is
    # your role?» var `factual`. Den var reelt død på dansk — nul hændelser i
    # basen på 14 dage.
    re.compile(r"\b(rolle|role|identitet|identity|sj[æa]l|soul)\b", re.IGNORECASE),
    re.compile(r"\b(bruger|user|ejer|owner|partner|husstand)\b", re.IGNORECASE),
    re.compile(r"\b(foretr[æa]kker|prefer|pr[æa]ference|vane|plejer)\b", re.IGNORECASE),
    re.compile(r"(hvem er|hvem har|who is|hvad kan du|what are you)", re.IGNORECASE),
    re.compile(r"\b(bj[øo]rn|michelle|mikkel|rune|lotte)\b", re.IGNORECASE),
    # Flertalsformer med: «ordrer», «regler», «rules» — dansk bøjning slipper
    # ellers forbi et \b efter entalsformen.
    re.compile(r"\b(st[åa]ende ordrer?|standing orders?|regler?|rules?)\b", re.IGNORECASE),
]

# ── Memory-section keywords (what the sections are called in MEMORY.md) ──

# Infrastructure words used as keys for MEMORY section matching.
# Hver term er en WORD-token, ikke en substring. Word-boundary check
# i _section_keywords_for_message sikrer at "ip" ikke matcher "tip",
# "api" ikke matcher "rapid", osv.
_INFRA_KEYWORDS: tuple[str, ...] = (
    "subdomain", "subdomæne", "domæne", "domain", "srvlab", "ip", "adresse", "sti",
    "path", "folder", "mappe", "host", "server", "maskine",
    "pve", "proxmox", "chiefone", "nginx", "port", "docker",
    "fileserver", "external", "mount", "nfs", "network",
    "publish", "upload", "download", "assets", "local",
    "jarvis", "files", "web", "api", "url", "dns",
    "ollama", "deepseek", "model", "gpu", "lxc",
    # Identitet/bruger — svarer til mønstrene ovenfor. Uden disse fandt
    # guarden ingen nøgleord og returnerede med `no_keywords`, selv når
    # spørgsmålet var klassificeret som faktuelt.
    "rolle", "role", "identitet", "identity", "sjæl", "soul",
    "bruger", "user", "ejer", "owner", "partner", "husstand",
    "foretrækker", "prefer", "præference", "vane",
    "bjørn", "michelle", "mikkel", "rune", "lotte",
    # «ordrer» står her ved siden af «ordre», fordi nøgleord-matcheren kun
    # tilføjer (s|er) som flertal — dansk r-flertal falder udenfor.
    "regel", "regler", "rule", "ordre", "ordrer", "order", "stående",
)

# Synonym map: Danish ↔ English so one match fetches section words in both languages
_SYNONYMS: dict[str, list[str]] = {
    "subdomæne": ["subdomain", "subdomæne"],
    "domæne": ["domain", "domæne"],
    "mappe": ["folder", "mappe"],
    "sti": ["path", "sti"],
    "maskine": ["machine", "node", "maskine"],
    "vært": ["host", "vært"],
    "netværk": ["network", "netværk"],
    "drev": ["drive", "drev"],
    "subdomain": ["subdomain", "subdomæne"],
    "folder": ["folder", "mappe"],
    "path": ["path", "sti"],
    "machine": ["machine", "maskine", "node"],
    "host": ["host", "vært"],
    "network": ["network", "netværk"],
    "drive": ["drive", "drev"],
}


def _word_present(word: str, text_lower: str) -> bool:
    """Word-boundary check: True if `word` appears as a standalone token (with optional plural).

    2026-05-22 (Claude): replacement for `word in text_lower`. The old
    substring test let "ip" match "tip", "api" match "rapid", "host"
    match "ghost", "local" match "vocalist" — producing spurious
    keyword hits that triggered the guard on irrelevant messages.

    Allows trailing plural-s (or Danish -er) so "subdomains" matches
    keyword "subdomain", "værter" matches "vært", "ips" matches "ip".
    The pluralization is conservative — it accepts EITHER "s" or "er"
    suffix, not both, and only at word end.
    """
    return re.search(rf"\b{re.escape(word)}(s|er)?\b", text_lower) is not None


def _section_keywords_for_message(message: str) -> list[str]:
    """Derive keywords from the message so we can find the right MEMORY section."""
    message_lower = message.lower()
    keywords: list[str] = []
    seen: set[str] = set()
    for kw in _INFRA_KEYWORDS:
        if _word_present(kw, message_lower):
            for w in _SYNONYMS.get(kw, [kw]):
                if w not in seen:
                    keywords.append(w)
                    seen.add(w)
    return keywords


def classify_question(message: str) -> str:
    """Classify the message: 'factual' | 'casual' | 'tool_call'.

    'factual' = questions about infrastructure, IP, paths, subdomains etc.
    'tool_call' = user asks for an action, not a fact-answer.
    'casual' = everything else (smalltalk, reflection, feelings).
    """
    message = message.strip()

    # Tool calls og korte opfordringer
    if any(
        message.startswith(prefix)
        for prefix in ("kør", "byg", "skriv", "opret", "slet", "hent", "gør", "vis")
    ):
        return "tool_call"

    # Korte beskeder (< 5 ord) uden faktaord
    word_count = len(message.split())
    if word_count < 5:
        has_factual = any(p.search(message) for p in _FACTUAL_PATTERNS)
        if not has_factual:
            return "casual"

    # Check against factual patterns
    if any(p.search(message) for p in _FACTUAL_PATTERNS):
        return "factual"

    return "casual"


def _ws_has_content(path: Path) -> bool:
    """Eksistens-tjek encryption-aware: plaintext eller member .enc."""
    if path.exists():
        return True
    from core.services.workspace_crypto import member_user_id_for_path
    return bool(member_user_id_for_path(path)) and Path(str(path) + ".enc").exists()


def _find_memory_path() -> Path:
    """Find MEMORY.md — look in runtime workspace first, then repo.

    2026-06-14 (Jarvis): wrapped workspace_dir() in try/except
    NoUserContextError. When called from autonomous runs or daemon
    threads there's no active user session — guard degrades gracefully
    to repo-level MEMORY.md instead of crashing.
    """
    from core.runtime.config import JARVIS_HOME
    try:
        # Resolvér brugeren via samme sti som skrive-tools (owner har ofte tom
        # current_user_id() inde i run-generatoren → resolve via session-ejer),
        # ellers læser guarden forkert fil og fejl-flagger ægte memory som
        # hallucination. 2026-06-20.
        from core.runtime.workspace_paths import workspace_dir
        from core.tools.memory_tools import _resolve_memory_uid
        uid = _resolve_memory_uid()
        ws_memory = (workspace_dir(uid) if uid else workspace_dir()) / "MEMORY.md"
        if _ws_has_content(ws_memory):
            return ws_memory
    except Exception:
        logger.debug("hallucination_guard: no user context — falling back to repo MEMORY.md")
    # Fallback: repo-level MEMORY.md (works for all users in non-user-context calls)
    repo = Path(JARVIS_HOME) / "MEMORY.md"
    if _ws_has_content(repo):
        return repo
    return repo


def _curated_at(base: Path) -> list[tuple[str, Path]]:
    candidates = [
        ("MEMORY.md", base / "MEMORY.md"),
        ("IDENTITY.md", base / "IDENTITY.md"),
        ("USER.md", base / "USER.md"),
        ("SOUL.md", base / "SOUL.md"),
    ]
    return [(label, path) for label, path in candidates if _ws_has_content(path)]


def _find_curated_paths() -> list[tuple[str, Path]]:
    """Locate all curated workspace files for hallucination-guard recall.

    2026-05-22 (Claude): expanded from MEMORY.md-only to the full set of
    curated files. Identity questions ("hvad er din rolle?", "hvem er
    Bjørn?") should consult IDENTITY.md / USER.md, not just MEMORY.md.
    Returns [(label, path), ...] for files that actually exist on disk.

    2026-06-14 (Jarvis): wrapped workspace_dir() in try/except
    NoUserContextError. When called from autonomous runs or daemon
    threads there's no active user session — guard degrades gracefully
    to shared/ files instead of crashing.
    """
    try:
        from core.runtime.workspace_paths import workspace_dir
        base = workspace_dir()
        return _curated_at(base)
    except Exception:
        logger.debug("hallucination_guard: no user context for curated paths — falling back to shared/")
        from core.runtime.workspace_paths import shared_dir
        shared = shared_dir()
        candidates = [
            ("SOUL.md", shared / "SOUL.md"),
            ("IDENTITY.md", shared / "IDENTITY.md"),
        ]
        return [(label, path) for label, path in candidates if _ws_has_content(path)]


def _extract_relevant_sections(
    memory_text: str,
    keywords: list[str],
    max_chars: int = 2000,
) -> str:
    """Find MEMORY.md-sektioner der matcher keywords, returnér som tekst.

    2026-05-22 (Claude): keyword counting now uses word-boundary regex
    so "host" doesn't match "ghost", "local" doesn't match "vocalist"
    osv. Tidligere `kw in line_lower` substring-tjek oppumpede score
    for irrelevante sektioner.
    """
    if not keywords or not memory_text.strip():
        return ""

    # Pre-compile word-boundary patterns en gang per kald.
    # Trailing (s|er)? matcher pluralisform — fanger "subdomains" for
    # keyword "subdomain", "værter" for "vært", osv.
    kw_patterns = [
        (kw.lower() if re.fullmatch("[a-zA-ZæøåÆØÅ]+", kw) else "",
         re.compile(rf"\b{re.escape(kw)}(s|er)?\b", re.IGNORECASE))
        for kw in keywords
    ]

    heading_pattern = re.compile(r"^(#{1,4})\s+(.+)$")
    lines = memory_text.split("\n")
    sections: list[dict[str, Any]] = []  # each: {"heading": str, "content": str, "score": int}
    current_heading = "(top)"
    current_content: list[str] = []
    current_score = 0

    for line in lines:
        # Er dette en heading?
        heading_match = heading_pattern.match(line) if line.startswith("#") else None
        if heading_match:
            # Gem forrige sektion
            if current_content and current_score > 0:
                sections.append({
                    "heading": current_heading,
                    "content": "\n".join(current_content),
                    "score": current_score,
                })
            level = len(heading_match.group(1))
            current_heading = ("  " * (level - 1)) + heading_match.group(2)
            current_content = [line]
            current_score = 0
        else:
            current_content.append(line)

        # Reject only impossible literals. IGNORECASE also matches dotted/dotless
        # I, long s and Kelvin sign (lower maps the latter to k). Other alphabets
        # use the original regex unconditionally. Only that regex awards points.
        folded = line if line.isascii() else line.replace("İ", "i").replace("ı", "i").replace("ſ", "s")
        folded = folded.lower()
        for literal, pat in kw_patterns:
            if literal in folded and pat.search(line):
                current_score += 1

    # Gem sidste sektion
    if current_content and current_score > 0:
        sections.append({
            "heading": current_heading,
            "content": "\n".join(current_content),
            "score": current_score,
        })

    if not sections:
        return ""

    # Sortér efter score, tag top 3
    sections.sort(key=lambda s: s["score"], reverse=True)
    top = sections[:3]

    result_parts: list[str] = []
    char_count = 0
    for sec in top:
        text = f"### {sec['heading']}\n{sec['content']}\n"
        if char_count + len(text) > max_chars:
            # Truncér sidste sektion
            allowed = max_chars - char_count
            if allowed > 80:
                text = text[:allowed] + "\n[...truncated]"
                result_parts.append(text)
            break
        result_parts.append(text)
        char_count += len(text)

    return "\n".join(result_parts)


def _observe_guard_decision(*, activated: bool, reason: str) -> None:
    """Egress-frit Central-observe af hallucination-guardens beslutning (§7.2).

    Denne guard er en STANDALONE injektions-gate (visible_model → inject_memory_into_prompt)
    der ALDRIG når central().decide → Centralen kan i dag ikke se hvornår den griber ind og
    tvinger et hukommelses-tjek. Ét observe HER lukker hullet.

    value=1.0 = ikke aktiveret (svaret passerer frit) · 0.0 = guarden greb ind (tvang
    MEMORY-injektion). Kun skalar-navne i meta — ALDRIG besked-tekst, keywords eller
    MEMORY-indhold (reason er et fast enum-navn, ikke bruger-input). Går via den kanoniske
    egress-fri sink-kontrakt (record_private) → cluster="review". Self-safe."""
    try:
        from core.services.central_private_observe import record_private
        record_private(
            "review", "hallucination_guard",
            value=(1.0 if not activated else 0.0),
            meta={"decision": "injected" if activated else "passthrough",
                  "reason": str(reason)[:32]},
            reason=str(reason)[:32],
        )
    except Exception:
        pass


def inject_memory_into_prompt(
    message: str,
    chat_messages: list[dict[str, str]],
    *,
    memory_path: str | None = None,
) -> list[dict[str, str]]:
    """Inject relevant memory as a system-role message into the prompt.

    If the user's message is classified as 'factual', we read the
    curated workspace files (MEMORY/IDENTITY/USER/SOUL) and insert
    relevant sections as a system-role message just before the
    current user turn.

    2026-05-22 (Claude): expanded from MEMORY.md-only to all curated
    sources. Identity questions ("what is your role?") or
    user preferences ("what does Bjørn prefer?") were previously only
    matched against MEMORY.md, missing the files that actually have
    the answer.

    Returns the updated chat_messages list.
    """
    guard_message, reason, keywords, relevant = _build_guard(message, memory_path=memory_path)
    if guard_message is None:
        _observe_guard_decision(activated=False, reason=reason)
        return chat_messages

    # INDSÆT SENT — lige før den aktuelle brugerbesked.
    #
    # Før lå den efter den primære system-instruktion, altså på plads 1: midt
    # inde i det STABILE præfiks. Guarden fyrer kun på faktuelle spørgsmål, så
    # prompten havde reelt to former, og alt efter indstikket forskød sig fra
    # tur til tur. DeepSeeks cache matcher fra begyndelsen og kræver et FULDT
    # match af præfiks-enheden — «A+B» efterfulgt af «A+C» rammer ikke. Det er
    # dét der fik hit-raten til at svinge mellem 12 og 79 % i stedet for at
    # ligge fast.
    #
    # Sent placeret er præfikset byte-identisk uanset om guarden fyrer. Og
    # indholdet står nu ved siden af det spørgsmål det skal besvare i stedet
    # for 40.000 tegn før det — hvilket er den bedre plads i forvejen.
    for index in range(len(chat_messages) - 1, -1, -1):
        if chat_messages[index].get("role") == "user":
            chat_messages.insert(index, guard_message)
            break
    else:
        chat_messages.append(guard_message)

    # Log: tæller sektioner via heading-markører, ikke characters.
    # 2026-05-22 (Claude): tidligere log brugte len(relevant) (char count)
    # som "sections=" — misvisende.
    section_count = relevant.count("###")
    logger.info(
        "hallucination_guard injected for factual question "
        f"(keywords={keywords}, sections={section_count}, chars={len(relevant)})"
    )
    _observe_guard_decision(activated=True, reason="injected")
    return chat_messages


def _build_guard(message: str, *, memory_path: str | None = None, workspace: str | None = None):
    """Same selection and wording for both paths. A verified round cannot fall back to shared files."""
    classification = classify_question(message)
    if classification != "factual":
        return None, "not_factual", [], ""  # No guard needed

    keywords = _section_keywords_for_message(message)
    if not keywords:
        return None, "no_keywords", [], ""

    # Read all curated sources and extract relevant sections per file.
    # Hvis `memory_path` er givet (test-override), bruges KUN den path.
    if memory_path is not None:
        sources = [("MEMORY.md", Path(memory_path))]
    elif workspace is not None:
        from core.runtime.workspace_paths import workspace_dir
        base = workspace_dir()
        if not workspace or base.name != workspace:
            return None, "workspace_mismatch", [], ""
        sources = _curated_at(base)
    else:
        sources = _find_curated_paths()

    per_source_excerpts: list[tuple[str, str]] = []
    total_chars = 0
    per_source_budget = 1500  # divider mellem 4 mulige kilder
    for label, path in sources:
        if total_chars >= 4000:  # samlet cap
            break
        try:
            from core.services.workspace_crypto import read_text_for_path
            text = read_text_for_path(path)
            if text is None:
                continue
        except Exception as exc:
            if workspace is None:
                logger.warning(f"hallucination_guard: could not read {path}: {exc}")
            continue
        excerpt = _extract_relevant_sections(text, keywords, max_chars=per_source_budget)
        if excerpt:
            per_source_excerpts.append((label, excerpt))
            total_chars += len(excerpt)

    if not per_source_excerpts:
        return None, "no_excerpts", [], ""

    # Combine all excerpts with clear labels so Jarvis can see which file
    # the quotes come from
    relevant = "\n\n".join(
        f"━━━━━ FROM {label} ━━━━━\n{excerpt}"
        for label, excerpt in per_source_excerpts
    )

    # Byg guard-besked — sæt den som en system-rolle besked
    # Vi indsætter den EFTER den primære system instruction (første system-message)
    # så den stadig er synlig men ikke overskriver den primære instruktion.
    #
    # 2026-05-22 (Claude): styrket forfatningssproget efter Codex+Bjørn
    # diagnose. Tidligere version sagde "Svar KUN baseret på dette" men
    # blev rutinemæssigt ignoreret. Ny version:
    #  - er eksplicit om "fabuler ikke"
    #  - giver en konkret fallback-sætning at sige hvis info mangler
    #  - peger på read_self_docs som verificerbar tool-vej
    #  - signalerer at provenance er regel ([MEMORY.md] vs [DAILY])
    guard_message = {
        "role": "system",
        "content": (
            "[HALLUCINATION GUARD — HÅRDT HUKOMMELSES-KRAV]\n"
            "\n"
            "Brugeren stiller et fakta-spørgsmål om dit eget system / "
            "infrastruktur. Følg denne procedure ord-for-ord:\n"
            "\n"
            "1. LÆS de relevante MEMORY.md-sektioner herunder.\n"
            "2. Hvis svaret står i sektionerne → citér det. Brug "
            "provenance-prefix [MEMORY.md] kun hvis claim faktisk findes "
            "i MEMORY.md-uddraget herunder.\n"
            "3. Hvis svaret IKKE står herunder → svar præcist: "
            "\"Det står ikke i min hukommelse — jeg vil hellere tjekke "
            "med et tool end gætte.\" og kald derefter read_self_docs / "
            "search_memory / read_file.\n"
            "4. FABULÉR IKKE infrastruktur-detaljer (URL'er, paths, "
            "subdomains, IP-adresser, mappe-strukturer). Disse ER fakta, "
            "ikke gæt-bare-emner. En gæt der lyder rimeligt forstyrrer "
            "Bjørn mere end et ærligt \"ved ikke\".\n"
            "5. Hvis du tidligere har sagt noget om dette emne i samtalen, "
            "antag det kan have været forkert — gå til MEMORY.md igen, "
            "ikke tilbage til din egen tidligere besked.\n"
            "\n"
            "── MEMORY.md-uddrag (kanonisk kilde) ──\n"
            f"{relevant}\n"
            "── slut MEMORY.md ──\n"
        ),
    }
    return guard_message, "injected", keywords, relevant
