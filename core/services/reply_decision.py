"""Reply decision — Jarvis må vælge IKKE at svare.

Bjørn 2026-12-09: Muse kan vælge at lade være med at svare — fx på et
plain "Modtaget" — i stedet for at svare bare for at svare. Jarvis
manglede den evne: hver indkommende besked startede altid et run.

Reglen er deterministisk og fail-closed. Der er ingen LLM-kald, ingen
DB-adgang og ingen nye rettigheder i dette modul — kun en lukket
whitelist af rene kvitteringer. Alt andet svarer som før.

SVAR (default — alt der ikke er nedenfor):
- spørgsmål (indeholder "?"), opgaver, beslutninger, ny information
- bare "ja"/"nej"/"ok"/"forstået" — det kan være et svar på et
  spørgsmål ("skal jeg sende det?") og dermed en instruks, ikke en
  kvittering. V1 kigger IKKE i historikken, så bekræftelsesord er
  bevidst udeladt; en historik-baseret tier 2 ("ok" efter et udsagn
  er kvittering, "ok" efter et spørgsmål er et go-ahead) er noteret
  som opfølgning i PR-beskrivelsen.
- beskeder med vedhæftninger, links eller mere end en kort kvittering
- alt andet, ved enhver tvivl eller fejl

TIE STILLE (kun når ALLE betingelser holder):
- beskeden er en ren kvittering: "modtaget", "tak", "noteret" eller
  en evaluering af noget allerede leveret ("godt", "fedt", "perfekt")
  — eller kun emoji
- ingen "?", ingen vedhæftning, max 3 ord og max 40 tegn
- reply_skip_enabled er slået til (settings-flag, default True)

Ved stilhed kan kalderen kvittere med én emoji via den eksisterende
`registrer_jarvis_reaktion` i message_feedback — ingen ny lagring,
ingen ny klient-sti. Stilhed må ALDRIG sluge en opgave eller en
beslutning: derfor er skip-mængden lukket, og enhver fejl i
beslutningen falder tilbage til at svare.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Rens kvittering, ikke indhold: "tak for det" er en kvittering, "tak
# fordi du sendte rapporten" er ikke — længde- og ord-grænsen nedenfor
# fanger det, ikke en ordbog over alt dansk.
#
# Bevidst snæver v1: kun ord der ALDRIG kan være et go-ahead.
# Bekræftelsesord ("ok", "forstået", "ja", "klart", "enig") er udeladt:
# efter Jarvis' spørgsmål ("skal jeg sende det?") er de en instruks,
# og v1 kigger ikke i historikken. Se PR-beskrivelsen for tier 2.
_ANERKENDELSER: frozenset[str] = frozenset({
    "modtaget",
    "modtaget tak",
    "tak",
    "tak for det",
    "tak skal du have",
    "tak for hjælpen",
    "noteret",
    "godt",
    "fedt",
    "super",
    "perfekt",
    "fint",
    "det er fint",
    "det er godt",
    "skønt",
    "dejligt",
    "godt at vide",
})

# Blast-radius: en kvittering er kort. En lang besked er aldrig en ren
# kvittering, uanset hvad den starter med.
_MAKS_TEGN = 40
_MAKS_ORD = 3

_TAK_MØNSTER = re.compile(r"^tak\b")
_TEGNSÆTNING_SLUT = ".,!…"


@dataclass(slots=True, frozen=True)
class ReplyDecision:
    """Udfaldet af svar-beslutningen for én indkommende besked."""

    reply: bool          # True = kør turen som normalt; False = tie stille
    reason: str          # kort, logbar begrundelse
    reaction: str | None = None  # emoji at kvittere med ved stilhed


def reply_skip_enabled() -> bool:
    """Settings-flag for skip-reply. Ved enhver fejl: slået fra (svar)."""
    try:
        from core.runtime.settings import load_settings
        return bool(load_settings().reply_skip_enabled)
    except Exception:  # Missing/broken settings must disable skipping, so the owner still gets a reply.
        return False


def decide_reply(
    text: str, *, has_attachments: bool = False, enabled: bool | None = None
) -> ReplyDecision:
    """Afgør om en indkommende besked kræver et svar.

    `enabled=None` læser settings-flaget; tests kan sende det eksplicit.
    Funktionen fejler ALDRIG med exception — ved fejl svares der.
    """
    try:
        if enabled is None:
            enabled = reply_skip_enabled()
        if not enabled:
            return ReplyDecision(True, "reply-skip slået fra")
        if has_attachments:
            return ReplyDecision(True, "besked med vedhæftning")
        if not text or not str(text).strip():
            return ReplyDecision(True, "tom besked")
        raw = str(text).strip()
        if "?" in raw:
            return ReplyDecision(True, "besked med spørgsmål")
        normaliseret = _normalisér(raw)
        if not normaliseret:
            return ReplyDecision(True, "ingen tekst efter normalisering")
        if len(normaliseret) > _MAKS_TEGN or len(normaliseret.split()) > _MAKS_ORD:
            return ReplyDecision(True, "for lang til ren kvittering")
        # Kun emoji: samme emoji tilbage, hvis den er understøttet.
        emoji = _kun_emoji(normaliseret)
        if emoji is not None:
            return ReplyDecision(False, "kun emoji", reaction=emoji)
        if normaliseret in _ANERKENDELSER:
            reaktion = "🙏" if _TAK_MØNSTER.match(normaliseret) else "🙂"
            return ReplyDecision(False, f"ren kvittering: {normaliseret!r}", reaction=reaktion)
        return ReplyDecision(True, "ikke en ren kvittering")
    except Exception as exc:  # fail-closed: ved tvivl svares der
        logger.debug("reply_decision: fejlede, svarer (%s)", exc)
        return ReplyDecision(True, "beslutning fejlede")


def _normalisér(text: str) -> str:
    """Små bogstaver, samlet whitespace, tegnsætning i slutningen væk."""
    samlet = " ".join(text.lower().split())
    return samlet.rstrip(_TEGNSÆTNING_SLUT).strip()


def _kun_emoji(text: str) -> str | None:
    """Returnér emojien hvis teksten kun er ét understøttet emoji, ellers None.

    Genbruger det kuraterede repertoire fra message_feedback — ingen
    anden emoji-liste. Flere emoji i træk uden mellemrum er ét token og
    matcher ikke repertoiret: så svares der (fail-closed).
    """
    try:
        from core.services.message_feedback import SUPPORTED_REACTIONS
    except Exception:  # Without the curated repertoire no emoji can safely authorize silence.
        return None
    tokens = text.split()
    if len(tokens) != 1:
        return None
    token = tokens[0]
    return token if token in SUPPORTED_REACTIONS else None
