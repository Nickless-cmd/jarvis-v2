"""Contextual Resolution — relevansbaseret kontekst-resolver (P2).

Vægter fem akser for hver kandidat — semantik, relationer, aktualitet,
forpligtelser og proveniens — og returnerer kandidater med score, begrundelse
og usikkerhed, eller abstention. Den klassificerer ikke beskeden til ét spor:
en besked kan pege på flere, ingen, eller en usikker relation.

Ingen ekstra modelrunde: kilderne er tidligere brugerbeskeder, runtime-signaler,
erklærede tråde og `recall()` (FTS/embedding). Fejl → abstention uden kontekst,
aldrig et gæt. Flaget er default fra; uden det er sektionen tom.
"""
from __future__ import annotations

import heapq
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from core.runtime.db_core import get_runtime_state_value
from core.services.recall import _terms


def _now_utc() -> datetime:
    """Nu i UTC fra det fælles ur — simuleret kun i det hermetiske evalueringsmiljø."""
    from core.runtime.clock import now_utc

    return now_utc()


logger = logging.getLogger(__name__)

# Danske boejningsendelser. recall._terms normaliserer kun 's'-flertal, saa
# «maalingen» og «maaling», «vejret» og «vejr» deler ingen term — maalt paa
# det frosne corpus 24/12-2026: 3 af 6 miss i P5-maalingen. Stammen tilfoejes
# som en EKSTRA term; originalen beholdes, saa et uboejet ord stadig matcher.
_DANSK_SUFFIXER = ("en", "et", "er", "e", "s")

# Danske funktionsord som recall._STOP_TERMS ikke daekker. Maalt 29/12-2026:
# «hvad er 2+2?» efterlod kun «er» som term, og «er» staar i naesten enhver
# tekst — daekningen blev 1.0 mod en vilkaarlig milepael (holdout h27 scorede
# 0.506 og abstainede ikke). Kun rene funktionsord; indholdsord som «god» og
# «mener» er ikke fjernet.
_FUNKTIONSORD = frozenset({
    "er", "at", "en", "et", "ikke", "på", "af", "i", "kan", "skal", "vil",
    "må", "nu", "lige", "så", "men", "eller", "når", "nå", "ja", "nej",
    "os", "vi", "han", "hun", "de", "dem", "sig", "sin", "sit", "sine",
    "være", "bliver", "har", "havde", "var",
})


def _dansk_terms(text: str) -> set[str]:
    terms = set(_terms(text)) - _FUNKTIONSORD
    for t in list(terms):
        for suf in _DANSK_SUFFIXER:
            if t.endswith(suf) and len(t) - len(suf) >= 3:
                terms.add(t[: -len(suf)])
                break
    return terms


def _coverage(query: str, text: str) -> float:
    q = _dansk_terms(query)
    if not q:
        return 0.0
    overlap = len(q & _dansk_terms(text))
    return min(1.0, overlap / max(1, min(len(q), 5)))

RESOLUTION_FLAG = "contextual_resolution_enabled"

# Vægtene er et udgangspunkt, ikke en målt kalibrering — L4-målingen fastlægger
# de endelige. Forpligtelser og proveniens vejer tungt, fordi en åben forpligtelse
# eller et strukturelt anker er stærkere signal end ren ordoverlap.
AXIS_WEIGHTS: dict[str, float] = {
    "semantics": 0.35,
    "relations": 0.20,
    "recency": 0.10,
    "obligation": 0.20,
    "provenance": 0.15,
}

DEFAULT_TOKEN_BUDGET = 800
MAX_CANDIDATES = 6
ABSTAIN_THRESHOLD = 0.22
UNCERTAIN_MARGIN = 0.08

# Recency og provenance er BETINGEDE støttesignaler, ikke et konstant gulv.
# Maalt 25/12-2026 paa begge corpora: ved lav semantik (<0.25) har falske
# kandidater HOEJERE recency (0.71) end korrekte (0.51); ved hoej semantik
# (>=0.5) er forskellen vaek (0.86 vs 0.82), og provenance er konstant 1.0 for
# alle 1365 kandidater. De maa derfor kun baere naar semantikken selv baerer.
SEMANTIC_SUPPORT_FLOOR = 0.25

# Kontinuitet: forrige turs valgte relationer er USIKKER evidens, ikke en
# automatisk korrekt relation. Den bærer derfor kun proportionalt med den
# aktuelle semantiske støtte — samme bløde gate som recency/provenance.
# Ved emneskift (sem=0) giver den 0, og den kan aldrig løfte en kandidat over
# tærsklen uden semantisk overlap. Kun autoritative runtime-thread-id'er
# (``thr-…``) kan bære trådkontinuitet.
CONTINUITY_WEIGHT = 0.12
CONTINUITY_INJECTED = 1.0
CONTINUITY_SELECTED = 0.6


@dataclass(frozen=True)
class PriorResolution:
    """Forrige turs resolution som EKSPLICIT input til ``resolve_context``.

    Resolveren forbliver tilstandsløs: den læser aldrig selv tidligere valg.
    ``injected_thread_ids`` er stærkere evidens end ``selected_thread_ids``
    (faktisk nået prompten vs. blot valgt af resolveren).

    ``run_binding`` er den FORRIGE TURS persisterede run-bindingstilstand
    (``verified``/``unverified``/``absent`` eller ``""`` for historiske rækker).
    Kontinuiteten er SESSIONSKONTINUITET: samme session, ejer og workspace,
    blød og betinget af aktuel semantisk støtte. Den er IKKE autoritativ
    run-baseret relationel evidens og må aldrig opgraderes til det — kun en
    række med ``verified`` run-binding kan bære det (``run_binding_verified``).
    """

    injected_thread_ids: tuple[str, ...] = ()
    selected_thread_ids: tuple[str, ...] = ()
    message_id: str = ""
    revision: int = 0
    abstained: bool = False
    run_binding: str = ""

    @property
    def run_binding_verified(self) -> bool:
        """Kun en verificeret run-binding er autoritativ relationel evidens."""
        return self.run_binding == "verified"


def _continuity_score(axes: dict[str, float], strength: float) -> float:
    """Betinget kontinuitetsstøtte: 0 uden semantik, ellers sem/(sem+FLOOR)."""
    sem = max(0.0, min(1.0, float(axes.get("semantics", 0.0))))
    if sem <= 0.0 or strength <= 0.0:
        return 0.0
    support = sem / (sem + SEMANTIC_SUPPORT_FLOOR)
    return CONTINUITY_WEIGHT * max(0.0, min(1.0, float(strength))) * support


@dataclass
class Candidate:
    kind: str
    ref: str
    title: str
    text: str
    axes: dict[str, float]
    reason: str = ""
    uncertain: bool = False
    score: float = 0.0
    token_estimate: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "ref": self.ref,
            "title": self.title,
            "score": round(self.score, 4),
            "axes": {k: round(v, 3) for k, v in self.axes.items()},
            "reason": self.reason,
            "uncertain": self.uncertain,
            "token_estimate": self.token_estimate,
        }


@dataclass
class Resolution:
    candidates: list[Candidate] = field(default_factory=list)
    abstain: bool = True
    uncertain: bool = False
    reason: str = ""
    tokens_used: int = 0
    budget: int = DEFAULT_TOKEN_BUDGET
    consulted: list[str] = field(default_factory=list)
    #: Interne målepunkter i ms (scope, source:*, scoring, identitet,
    #: filtrering, formatering, total) — fyldes af resolve_context og chat-kontrakten.
    timings: dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "abstain": self.abstain,
            "uncertain": self.uncertain,
            "reason": self.reason,
            "tokens_used": self.tokens_used,
            "budget": self.budget,
            "consulted": list(self.consulted),
            "candidates": [c.as_dict() for c in self.candidates],
        }


def contextual_resolution_enabled() -> bool:
    return get_runtime_state_value(RESOLUTION_FLAG, False) is True


def set_contextual_resolution_enabled(enabled: bool) -> None:
    from core.runtime.db_core import set_runtime_state_value

    set_runtime_state_value(RESOLUTION_FLAG, enabled is True)


def _weighted(axes: dict[str, float]) -> float:
    total = sum(AXIS_WEIGHTS.values()) or 1.0
    sem = max(0.0, min(1.0, float(axes.get("semantics", 0.0))))
    # Blød betinget støtte: recency og provenance bærer proportionalt med
    # semantikken — sem/(sem+FLOOR) — i stedet for en binær gate ved 0.25.
    # Målt 25/12-2026: gaten gav et spring på 0.25 point for 0.05 i semantik,
    # og alle 14 tabte korrekte relationer efter 54ca1855a havde sem=0.2 —
    # lige under gaten. Ved sem=0 er bidraget stadig 0 (intet konstant gulv).
    support = sem / (sem + SEMANTIC_SUPPORT_FLOOR) if sem > 0.0 else 0.0
    return sum(
        AXIS_WEIGHTS.get(k, 0.0)
        * max(0.0, min(1.0, float(v)))
        * (support if k in ("recency", "provenance") else 1.0)
        for k, v in axes.items()
    ) / total


_THINK_BLOCK_RE = re.compile(
    r"<\s*think(?:ing)?\s*>.*?<\s*/\s*think(?:ing)?\s*>",
    re.IGNORECASE | re.DOTALL,
)

#: Åbne løkker ældre end dette udløber som kontekst-kandidat. Valgt ud fra
#: fordelingen af 139 åbne løkker 30/12-2026: median 2,3 døgn, p90 4,4, max 5,1.
#: 3 døgn udløser 37 af 139; 1 døgn ville fjerne 105 (inkl. dagens arbejde).
_OPEN_LOOP_MAX_AGE_DAYS = 3.0


def _older_than_days(ts: str, now: datetime, days: float) -> bool:
    """True hvis `ts` ligger mere end `days` før `now`. Ukendt format → False."""
    raw = str(ts or "").strip()
    if not raw:
        return False
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:  # ukendt tidsformat: behold kandidaten frem for at gætte
        return False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (now - dt).total_seconds() / 86400.0 > days


#: Domæne-præfikser for Jarvis' EGNE kørsler. En åben løkke fra et run er en
#: meta-note om kørslen («Har bekræftet at fixet bider…»), ikke en forpligtelse
#: Bjørn har givet — den bærer ingen relation til samtalen. Målt 30/12-2026:
#: 141 af 141 åbne løkker havde run-domæne (122 visible-, 19 autonomous-), og
#: alle 6 valgte forpligtelser i turen kl. 20:34 var run-meta. Samme tre
#: præfikser som open_loop_signal_tracking.py:457 bruger til samme skelnen.
_RUN_DOMAIN_PREFIXES = ("visible-", "autonomous-", "run_")


def _is_run_domain_loop(item: dict[str, Any]) -> bool:
    """True hvis løkkens canonical_key peger på et run-domæne."""
    key = str(item.get("canonical_key") or "")
    domain = key.rsplit(":", 1)[-1] if ":" in key else key
    return domain.startswith(_RUN_DOMAIN_PREFIXES)


def _strip_think_blocks(text: str) -> str:
    """Fjern <think>-blokke fra rå recall-tekst.

    session_summary-kilden (FTS5) returnerer opsummerings-modellens egen
    <think>-monolog ordret. Målt 30/12-2026: fem af seks spor i prompten var
    sådan en monolog («The user wants me to summarize…») fra juli–november.
    Blokken fjernes helt; står der ingenting tilbage, droppes kandidaten.
    """
    if not text:
        return ""
    return _THINK_BLOCK_RE.sub("", text)


def _recency_from_ts(ts: str, now: datetime) -> float:
    raw = str(ts or "").strip()
    if not raw:
        return 0.3
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:  # ukendt tidsformat er et svagt signal, ikke en fejl
        return 0.3
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    age_days = max(0.0, (now - dt).total_seconds() / 86400.0)
    return max(0.0, 1.0 - age_days / 30.0)


def _provenance(ref: str) -> float:
    """Strukturelt anker (server-skrevet id) — rå tekstmønstre tæller ikke."""
    return 1.0 if str(ref or "").strip() else 0.0


# Funktionelle ord, modalverber og generiske opfordringer er ikke selvstændige
# emner. Fjern også deres afledte former ("efter" → "eft", "ikke" → "ikk").
_WEAK_HISTORY_TERMS = _dansk_terms(
    "er nu ikke ingen inden efter før uden ved at skal må kan vil også igen husk kræver gælder vi"
)


_SOURCE_PREFIX = re.compile(r"^([A-ZÆØÅ][a-zæøå]{2,})(?:\s*:\s+|\s+(siger|skriver|melder|sagde|skrev)\b)")
_FIELD = re.compile(r"\b[^\W\d_][^\W_]*(?:_[^\W_]+)+\b")
_QUALIFIED = re.compile(r"\b[A-ZÆØÅ]{2,}-(\w+)\b")
_DEFINITION = re.compile(r"^\w+\s*=\s*(\w+)\b")
_CURRENT_TIME = re.compile(r"\b(?:i dag|lige nu)\b", re.I)
_PLANNING = re.compile(r"\bhvornår (?:er|bliver) (\w+) (?:bedst|billigst|dyrest|værst)\b", re.I)
# _terms taber enkeltbogstaver. Skeln kun ved en udtrykkelig betegnelse
# ("kør Q", "Q-målingen"), ikke fx et fritstående pronomen som "I".
_TASK_LABEL = re.compile(
    r"\b(?:(?i:kør)\s+([A-HJ-ZÆØÅ])\b(?:-[^\W\d_]{3,}\b)?|([A-HJ-ZÆØÅ])-[^\W\d_]{3,}\b)"
)
_TASK_FILLER = _WEAK_HISTORY_TERMS | _dansk_terms("status på")
_SHORT_SCHEDULE = re.compile(
    r"([A-HJ-ZÆØÅ]) (?:før|efter) (?:[a-zæøå]{3,}(?:en|et)|(?:kl\. )?(?:[01]?\d|2[0-3]):[0-5]\d)"
    r"(?: [—–-] aftalt)?[.?!]?"
)


def _task_letters(text: str) -> set[str]:
    return {match[1] or match[2] for match in _TASK_LABEL.finditer(text)}


def _schedule_anchor(label: str, turns: list[dict[str, str]]) -> str:
    """Kræv entydigt langt navn, tilsvarende kort formulering og en selvstændig overskrift."""
    expanded = re.compile(rf"\b{re.escape(label)}-[a-zæøåA-ZÆØÅ]{{3,}}\b")
    titles = {row["title"] for row in turns}
    names = {name for title in titles for name in expanded.findall(title)}
    if len(names) != 1:
        return ""
    name = names.pop()
    if not any(
        name in title and title.replace(name, label) in titles
        and not title.startswith(name) for title in titles
    ):
        return ""
    return next((row["anchor_id"] for row in reversed(turns) if row["title"].startswith(name + ":")), "")


def _milestone_candidates(query: str, session_id: str, *, before: str = "") -> list[Candidate]:
    """Rangér originale ture før afgrænsning, med aktualitet fra hele tidslinjen."""
    try:
        from core.services.conversation_history import get_context_turns

        ms = get_context_turns(session_id, before=before)
    except Exception as exc:
        logger.debug("contextual_resolution: historik fejlede (%s)", exc)
        return []

    # Har sessionen erklærede tråde, er tråden enheden: en løsrevet tidligere
    # besked er da ikke et spor. Målt 29/12-2026 på holdout: tre
    # abstention-fejl (h36/h43/h44) var alle en tidligere LØSREVET besked
    # valgt på spørge-frase-ord («kan du anbefale», «hvad er klokken»).
    # Uden erklærede tråde i sessionen står milepælene alene, som før.
    traad_tekster: list[str] = []
    try:
        from core.services.cross_session_threads import list_threads

        for t in list_threads(status=("active", "paused")):
            # Kun tråde der er erklæret for DENNE session. Uden filteret kan en
            # fremmed sessions tråd fjerne lokale milepæle eller gøre et løst
            # spor relevant (målt 29/12-2026: tre syntetiske modprøver).
            if str(t.get("opened_in_session") or "") != session_id:
                continue
            tekst = f"{t.get('topic') or ''} {t.get('synopsis') or ''}".strip()
            if tekst:
                traad_tekster.append(tekst)
    except Exception as exc:  # trådkilden er valgfri evidens — ogsa her
        logger.debug("contextual_resolution: tråde til milepæls-binding fejlede (%s)", exc)

    terms = _dansk_terms(query)
    denominator = max(1, min(len(terms), 5))
    n = max(1, len(ms) - 1)
    source = _SOURCE_PREFIX.match(query)
    fields = set(_FIELD.findall(query)) if "_" in query else set()
    raw_query = _terms(query)
    labels = _task_letters(query)
    other_terms = _dansk_terms(_TASK_LABEL.sub(" ", query)) - _TASK_FILLER if labels else set()
    schedule = _SHORT_SCHEDULE.fullmatch(query.strip())
    anchor = _schedule_anchor(schedule[1], ms) if schedule else ""
    explicit = re.compile(rf"\b{schedule[1]}\b") if schedule else None
    definition = _DEFINITION.match(query)
    current = _CURRENT_TIME.search(query)

    def semantic_score(ref: str, title: str) -> float:
        if explicit:
            # Tidspunktet alene identificerer ikke opgaven. Lad øvrige kilder
            # (fx forpligtelser) konkurrere som før. Et alias er højst usikkert.
            if ref == anchor:
                return 0.4
            if not explicit.search(title):
                return 0.0
        overlap = terms & _dansk_terms(title)
        evidence = overlap - _WEAK_HISTORY_TERMS
        if not evidence:
            return 0.0
        # Et selvstændigt emneord kan understøttes af et andet ord i et sammensat navn.
        shared = _terms(title) - _WEAK_HISTORY_TERMS
        support = any(
            len(short) >= 4 and len(word) >= len(short) + 4 and word.endswith(short)
            for short in shared - terms
            for word in raw_query - overlap
        )
        score = min(1.0, (len(overlap) + int(support)) / denominator)
        if labels:
            previous_labels = _task_letters(title)
            if previous_labels and labels.isdisjoint(previous_labels):
                # Vurdér resten separat. En anden fælles sag må overleve,
                # men konflikten må aldrig øge den oprindelige score.
                evidence = other_terms & _dansk_terms(_TASK_LABEL.sub(" ", title))
                if not evidence:
                    return 0.0
                score = min(score, len(evidence) / min(5, len(other_terms)))
        # Ét delt navn kan have forskellig betydning. Kræv et ekstra
        # holdepunkt, hvis det kun optræder i en anden afgrænsning.
        if definition and "-" in title and evidence <= _dansk_terms(definition[1]):
            if evidence.isdisjoint(_dansk_terms(_QUALIFIED.sub("", title))) and any(
                evidence <= _dansk_terms(word) for word in _QUALIFIED.findall(title)
            ):
                return 0.0
        if current:
            plan = _PLANNING.search(title)
            if plan and evidence <= _dansk_terms(plan[1]):
                return 0.0
        if source:
            other = _SOURCE_PREFIX.match(title)
            if (other and other[1] == source[1] and (other[2] or source[2])
                    and evidence <= _dansk_terms(source[1])):
                return 0.0
        if fields and "_" in title:
            previous = set(_FIELD.findall(title))
            if (previous and previous.isdisjoint(fields)
                    and evidence <= _dansk_terms(" ".join(previous))
                    and evidence.isdisjoint(_dansk_terms(_FIELD.sub("", title)))):
                return 0.0
        return score

    def matches():
        for i, row in enumerate(ms):
            title = str(row.get("title") or "").strip()
            ref = str(row.get("anchor_id") or "").strip()
            if not title or not ref or (before and ref == before):
                continue
            if traad_tekster and not any(_coverage(title, tx) > 0.0 for tx in traad_tekster):
                continue
            yield semantic_score(ref, title), i, ref, title

    # Forvælg på styrke og derefter aktualitet før den fælles vægtning.
    # Plads til alternativer fra flere emner, uanset hvor de lå i samtalen.
    pool = heapq.nlargest(4 * MAX_CANDIDATES, matches())
    out: list[Candidate] = []
    for semantics, i, ref, title in sorted(pool, key=lambda row: row[1]):
        axes = {
            "semantics": semantics,
            # Relations-aksen må ikke genbruge samme tekstoverlap som semantik:
            # milepælstitlen er udledt af beskeden selv (``anchor_id`` = dens
            # message_id), så overlap med titlen er SAMME observation som
            # ``semantics`` — at tælle den i to akser er cirkulær dobbeltvægtning.
            # Der findes intet autoritativt besked→tråd-link i runtime, så der
            # er ingen uafhængig relation at bære her (målt 26/12-2026).
            "relations": 0.0,
            "recency": i / n,
            "obligation": 0.0,
            "provenance": _provenance(ref),
        }
        out.append(
            Candidate(
                kind="samtalespor",
                ref=ref,
                title=title,
                text="",
                axes=axes,
                reason="milepæl i sessionen",
            )
        )
    return out


def _open_loop_candidates(query: str, now: datetime) -> list[Candidate]:
    try:
        from core.services.open_loop_signal_tracking import (
            build_runtime_open_loop_signal_surface,
        )

        surface = build_runtime_open_loop_signal_surface(limit=8)
    except Exception as exc:  # runtime-signaler er valgfri evidens, ikke en hård afhængighed
        logger.debug("contextual_resolution: open loops fejlede (%s)", exc)
        return []
    out: list[Candidate] = []
    for item in list(surface.get("items") or []):
        status = str(item.get("status") or "")
        if status not in ("open", "softening"):
            continue
        title = str(item.get("title") or "").strip()
        summary = str(item.get("summary") or "").strip()
        ref = str(item.get("signal_id") or "").strip()
        if _is_run_domain_loop(item):
            # Run-meta: løkken beskriver en af MINE kørsler, ikke en forpligtelse
            # fra samtalen. Den bliver i runtime_open_loop_signals — andre flader
            # læser den — men den er ikke kontekst for brugerens besked.
            continue
        if not (title or summary):
            continue
        # Udløb måles på created_at, ikke updated_at: refresh-loopen rører
        # updated_at på ALLE åbne løkker ved hver genvurdering (målt 30/12-2026:
        # 16 af 16 stod på samme tidsstempel), så alderen dér er altid ~0.
        # Grænsen er 3 døgn: fordelingen af 139 åbne løkker havde median 2,3
        # døgn og max 5,1 — 3 døgn udløser 37 af 139, mens 1 døgn ville fjerne
        # 105 (inkl. dagens arbejde) og 5 døgn kun 4.
        if _older_than_days(str(item.get("created_at") or ""), now, _OPEN_LOOP_MAX_AGE_DAYS):
            continue
        axes = {
            "semantics": _coverage(query, f"{title} {summary}"),
            "relations": _coverage(query, title),
            "recency": _recency_from_ts(str(item.get("updated_at") or ""), now),
            "obligation": 1.0 if status == "open" else 0.6,
            "provenance": _provenance(ref),
        }
        out.append(
            Candidate(
                kind="forpligtelse",
                ref=ref,
                title=title or summary[:60],
                text=summary,
                axes=axes,
                reason=f"åben forpligtelse ({status})",
            )
        )
    return out


def _thread_candidates(query: str, now: datetime) -> list[Candidate]:
    try:
        from core.services.cross_session_threads import list_threads

        items = list_threads(status=("active", "paused"))
    except Exception as exc:  # erklærede tråde er valgfri evidens
        logger.debug("contextual_resolution: tråde fejlede (%s)", exc)
        return []
    out: list[Candidate] = []
    for t in items:
        topic = str(t.get("topic") or "").strip()
        synopsis = str(t.get("synopsis") or "").strip()
        ref = str(t.get("thread_id") or "").strip()
        if not (topic or synopsis):
            continue
        semantics = _coverage(query, f"{topic} {synopsis}")
        axes = {
            "semantics": semantics,
            "relations": _coverage(query, f"{topic} {ref}"),
            "recency": _recency_from_ts(
                str(t.get("last_pickup_at") or t.get("created_at") or ""), now
            ),
            # Obligation er adskilt fra relevans: en erklaeret traad er
            # relevans, ikke en forpligtelse. Ét faelles ord maa ikke i sig
            # selv etablere en forpligtelse — den slags signal hoerer til de
            # aabne forpligtelser (kind «forpligtelse»), ikke til traaden.
            "obligation": 0.0,
            "provenance": _provenance(ref),
        }
        out.append(
            Candidate(
                kind="runtime-tråd",
                ref=ref,
                title=topic or synopsis[:60],
                text=synopsis,
                axes=axes,
                reason="erklæret tråd",
            )
        )
    return out


def _recall_candidates(query: str, session_id: str, now: datetime) -> list[Candidate]:
    try:
        from core.services.prompt_sections.central_prompt_recall import lookup as recall

        res = recall(query, limit=5, session_id=session_id or None)
    except Exception as exc:  # recall er én kilde blandt fem — fejl giver ingen kandidater herfra
        logger.debug("contextual_resolution: recall fejlede (%s)", exc)
        return []
    if not isinstance(res, dict) or res.get("status") != "ok":
        return []
    out: list[Candidate] = []
    for r in list(res.get("results") or []):
        text = _strip_think_blocks(str(r.get("text") or "")).strip()
        ref = str(r.get("ref") or "").strip()
        if not text:
            continue
        source = str(r.get("source") or "")
        axes = {
            "semantics": float(r.get("lexical") or _coverage(query, text)),
            "relations": _coverage(query, ref),
            "recency": _recency_from_ts(
                str(r.get("source_at") or r.get("created_at") or ""), now
            ),
            "obligation": 0.0,
            "provenance": _provenance(ref),
        }
        out.append(
            Candidate(
                kind="informationsrelation",
                ref=ref,
                title=source or "hukommelse",
                text=text[:240],
                axes=axes,
                reason=f"recall-kilde: {source}",
            )
        )
    return out


def _timing_result(res: Resolution, timings: dict[str, float], started: float) -> Resolution:
    timings["total"] = round((time.monotonic() - started) * 1000.0, 2)
    res.timings = dict(timings)
    return res


def _er_aktuelt_besked(
    c: Candidate,
    aktuel_id: str,
    aktuel_tekst: str = "",
    *,
    tillad_tekst_fallback: bool = True,
) -> bool:
    """Er kandidaten den AKTUELLE besked — af identitet, ikke af tekst?

    Beskedens identitet er autoritativ: en milepæls ``ref`` er beskedens
    ``message_id``. Kun når identiteten ikke findes (ingen session, ingen
    ``current_message_id``) falder reglen tilbage til NØJAGTIG normaliseret
    lighed — aldrig præfiks, som ville kunne fjerne en historisk relation der
    blot begynder som den aktuelle besked.

    ``tillad_tekst_fallback=False`` bruges FØR udvælgelse: der må kun en
    autoritativ identitet fjerne en kandidat. En historisk besked med identisk
    tekst men anden identitet skal bevares — og uden identitet kan man ikke
    skelne de to, så kandidaten bliver stående.
    """
    if c.kind != "samtalespor":
        return False
    if aktuel_id:
        return str(c.ref or "").strip() == aktuel_id
    if not tillad_tekst_fallback:
        return False
    titel = _norm_tekst(c.title)
    return bool(titel) and titel == aktuel_tekst


def resolve_context(
    user_message: str,
    *,
    session_id: str = "",
    token_budget: int | None = None,
    now: datetime | None = None,
    current_message_id: str | None = None,
    prior: PriorResolution | None = None,
) -> Resolution:
    """Resolvér relevant kontekst for én besked. Fail-closed: fejl → abstention.

    Interne målepunkter lægges i ``Resolution.timings`` (ms): ``scope``, hver
    kandidatkilde (``source:<navn>``), ``scoring`` og ``total``. Målt 25/12-2026
    (Smoke7): hele fasen var 0,3–1,5 ms undtagen milepæls-kilden, der udløste
    en LLM-segmentering (cheap-lane-poolens SSL-retries ~20 s pr. forsøg) →
    101 s / 81 s. Historikken læses nu uden navigation.
    """
    _t0 = time.monotonic()
    timings: dict[str, float] = {}
    query = " ".join(str(user_message or "").split()).strip()
    budget = DEFAULT_TOKEN_BUDGET if token_budget is None else max(1, int(token_budget))
    if not query:
        return _timing_result(
            Resolution(abstain=True, reason="tom besked", budget=budget), timings, _t0
        )

    _ts = time.monotonic()
    try:
        from core.services.scoped_recall_policy import require_private_scope

        require_private_scope(session_id)
    except Exception as exc:  # manglende autoritativ scope → ingen kontekst, aldrig hele tabellen
        timings["scope"] = round((time.monotonic() - _ts) * 1000.0, 2)
        return _timing_result(
            Resolution(abstain=True, reason=f"ingen autoritativ scope: {exc}", budget=budget),
            timings,
            _t0,
        )
    timings["scope"] = round((time.monotonic() - _ts) * 1000.0, 2)

    if current_message_id is None:
        _ts = time.monotonic()
        current_message_id = _aktuelt_besked_id(session_id)
        timings["aktuel"] = round((time.monotonic() - _ts) * 1000.0, 2)
    now_dt = now or _now_utc()
    sources: list[tuple[str, Any]] = [
        ("samtalespor", lambda: _milestone_candidates(query, session_id, before=current_message_id)),
        ("forpligtelse", lambda: _open_loop_candidates(query, now_dt)),
        ("runtime-tråd", lambda: _thread_candidates(query, now_dt)),
        ("informationsrelation", lambda: _recall_candidates(query, session_id, now_dt)),
    ]
    candidates: list[Candidate] = []
    consulted: list[str] = []
    for name, fn in sources:
        consulted.append(name)
        _tk = time.monotonic()
        candidates.extend(fn())
        timings[f"source:{name}"] = round((time.monotonic() - _tk) * 1000.0, 2)

    res = select_candidates(
        candidates,
        user_message=query,
        session_id=session_id,
        current_message_id=current_message_id,
        prior=prior,
        budget=budget,
        consulted=consulted,
        timings=timings,
    )
    return _timing_result(res, timings, _t0)


def select_candidates(
    candidates: list[Candidate],
    *,
    user_message: str = "",
    session_id: str = "",
    current_message_id: str | None = None,
    prior: PriorResolution | None = None,
    budget: int | None = None,
    consulted: list[str] | None = None,
    timings: dict[str, float] | None = None,
    prior_entydig: bool = True,
) -> Resolution:
    """Valglogikken — ÉN implementering, delt af runtime og evaluering.

    Ren funktion over en kandidatliste: ingen kilder, ingen I/O. Den
    sekventielle evaluering kalder denne med sine forudberegnede kandidater,
    så den ikke kan måle en anden kæde end den runtime faktisk bruger.

    ``prior_entydig=False`` findes KUN for at kunne reproducere den målte
    negative evidens (den rå kontinuitetsvariant, 25/12-2026: 3 korrekte og 6
    nye falske). Runtime kalder altid med standarden (True).
    """
    timings = timings if timings is not None else {}
    budget = DEFAULT_TOKEN_BUDGET if budget is None else max(1, int(budget))
    consulted = list(consulted or [])
    query = " ".join(str(user_message or "").split()).strip()

    # Identitets-baseret deduplikering FØR udvælgelse: den aktuelle besked er
    # grundlaget for relevansvurderingen (``query``), men må ikke selv optage
    # en plads blandt udvalgte historiske relationer. Udelukkelsen sker før
    # ``top``/``MAX_CANDIDATES``/budgettet, så en frigjort plads ikke fortrænger
    # andre kandidater — og ikke automatisk fyldes (tærsklen er uændret).
    _t_id = time.monotonic()
    if current_message_id is None:
        aktuel_id = _aktuelt_besked_id(session_id)
    else:
        aktuel_id = str(current_message_id or "").strip()
    aktuel_tekst = _norm_tekst(query)
    før_dedup = len(candidates)
    candidates = [
        c
        for c in candidates
        if not _er_aktuelt_besked(
            c, aktuel_id, aktuel_tekst, tillad_tekst_fallback=False
        )
    ]
    timings["dedup"] = round((time.monotonic() - _t_id) * 1000.0, 2)
    timings["dedup_fjernet"] = float(før_dedup - len(candidates))

    if not candidates:
        return Resolution(
            abstain=True,
            reason="ingen kandidater",
            budget=budget,
            consulted=consulted,
        )

    _tk = time.monotonic()
    seen: set[tuple[str, str, str]] = set()
    unique: list[Candidate] = []
    prior_injected = set(prior.injected_thread_ids) if prior else set()
    prior_selected = set(prior.selected_thread_ids) if prior else set()
    # Kontinuitet er kun et signal når forrige turs relation er ENTYDIGT
    # understøttet: har flere prior-tråde semantisk støtte i denne besked, er
    # kontinuiteten tvetydig og tilføjer ingen information — kun bias.
    # Målt 25/12-2026: uden dette løftede signalet 3 korrekte OG 6 falske med
    # identisk evidensprofil (sem 0.20, base 0.181 → 0.234).
    if prior_entydig and (prior_injected or prior_selected):
        _prior_all = prior_injected | prior_selected
        _hits = {
            c.ref
            for c in candidates
            if c.kind == "runtime-tråd"
            and c.ref in _prior_all
            and float(c.axes.get("semantics", 0.0)) > 0.0
        }
        if len(_hits) != 1:
            prior_injected, prior_selected = set(), set()
    for c in candidates:
        key = (c.kind, c.ref, c.title[:80])
        if key in seen:
            continue
        seen.add(key)
        strength = 0.0
        if c.kind == "runtime-tråd":
            if c.ref in prior_injected:
                strength = CONTINUITY_INJECTED
            elif c.ref in prior_selected:
                strength = CONTINUITY_SELECTED
        if strength > 0.0:
            c.axes["continuity"] = strength
            c.reason = f"{c.reason} · kontinuitet (forrige tur)".strip(" ·")
        c.score = _weighted(c.axes) + _continuity_score(c.axes, strength)
        unique.append(c)
    timings["scoring"] = round((time.monotonic() - _tk) * 1000.0, 2)

    ordered = sorted(unique, key=lambda c: c.score, reverse=True)
    top = ordered[0].score
    if top < ABSTAIN_THRESHOLD:
        return Resolution(
            abstain=True,
            reason=f"bedste kandidat under tærsklen ({top:.2f})",
            budget=budget,
            consulted=consulted,
        )

    # En kandidat uden semantisk overlap er ikke en relation — den bar kun
    # aktualitet og proveniens. Maalt 24/12-2026: med recency≈1.0 og
    # provenance=1.0 scorede en vilkaarlig traad 0.25 og «har du set vejret»
    # abstenérede aldrig. Semantik er derfor en forudsaetning, ikke en vaegt.
    ordered = [c for c in ordered if c.axes.get("semantics", 0.0) > 0.0]
    if not ordered:
        return Resolution(
            abstain=True,
            reason="ingen semantisk relation",
            budget=budget,
            consulted=consulted,
        )
    top = ordered[0].score
    if top < ABSTAIN_THRESHOLD:
        return Resolution(
            abstain=True,
            reason=f"bedste kandidat under tærsklen ({top:.2f})",
            budget=budget,
            consulted=consulted,
        )

    second = ordered[1].score if len(ordered) > 1 else 0.0
    uncertain = (top - second) < UNCERTAIN_MARGIN or top < ABSTAIN_THRESHOLD * 1.6

    selected: list[Candidate] = []
    used = 0
    for c in ordered[:MAX_CANDIDATES]:
        # Kun kandidater over abstentionstærsklen er "relevansvalgte spor" (L2 §4):
        # en milepæl uden semantisk overlap bar kun proveniens og skal ikke med.
        if c.score < ABSTAIN_THRESHOLD:
            continue
        body = f"{c.title} {c.text}".strip()
        est = max(1, len(body) // 4)
        if used + est > budget:
            remaining = budget - used
            if remaining <= 20:
                continue
            c.text = c.text[: max(0, (remaining - len(c.title)) * 4)]
            est = max(1, len(f"{c.title} {c.text}".strip()) // 4)
        c.token_estimate = est
        c.uncertain = uncertain
        used += est
        selected.append(c)
        if used >= budget:
            break

    return Resolution(
        candidates=selected,
        abstain=False,
        uncertain=uncertain,
        reason="relevante kandidater fundet",
        tokens_used=used,
        budget=budget,
        consulted=consulted,
    )


def format_resolution(res: Resolution) -> str:
    """Kompakt tekstblok for en Resolution — delt af P2 og chat-kontrakten (P3)."""
    if res.abstain or not res.candidates:
        return ""
    lines = ["[KONTEKST-RESOLUTION — relevansvalgte spor, ikke en komplet liste]"]
    if res.uncertain:
        lines.append("relation usikker — svar på det sikre; spørg kun hvis konsekvensfuldt")
    for c in res.candidates:
        line = f"  · {c.kind}: {c.title}"
        if c.text and c.text != c.title:
            line += f" — {c.text[:120]}"
        lines.append(line)
    return "\n".join(lines)


def _norm_tekst(text: str) -> str:
    return " ".join(str(text or "").split()).strip().lower()


def _aktuelt_besked_id(session_id: str) -> str:
    """Den aktuelle brugerbeskeds autoritative identitet (message_id).

    Beskeden persisteres i ``chat_messages`` før runnet starter, så den seneste
    user-række i sessionen ER den aktuelle besked. Uden identiteten kan
    filteret kun sammenligne tekst — og tekst kan ikke skelne to beskeder der
    begynder ens.
    """
    sid = (session_id or "").strip()
    if not sid:
        return ""
    try:
        from core.runtime.db_core import connect

        with connect() as conn:
            row = conn.execute(
                "SELECT message_id FROM chat_messages WHERE session_id = ? "
                "AND role = 'user' ORDER BY id DESC LIMIT 1",
                (sid,),
            ).fetchone()
        return str(row[0] or "") if row else ""
    except Exception:  # identiteten er en berigelse — fejl falder tilbage til eksakt lighed
        return ""


def filtrer_dubletter(
    res: Resolution,
    *,
    user_message: str,
    session_id: str = "",
    current_message_id: str | None = None,
) -> Resolution:
    """Fjern poster hvis indhold prompten allerede bærer.

    Identiteten afgør, ikke teksten: en milepæls ``ref`` er beskedens
    ``message_id``, og posten er den AKTUELLE besked hvis og kun hvis dens
    ``ref`` er den aktuelle beskeds id. Tekstlig lighed (præfiks) kunne ikke
    skelne to beskeder med samme begyndelse og kunne fjerne en historisk
    relation der blot startede ens.

    Kan identiteten ikke slås op (fx ingen session), er kun NØJAGTIG
    normaliseret lighed nok til at kalde posten aktuel — aldrig præfiks.

    Den aktuelle besked fjernes. Historik-posterne bevares, men markeres som
    ``fremhaevelse`` — de gentager noget der findes, men peger på en relation.
    """
    if res.abstain or not res.candidates:
        return res
    _t_id = time.monotonic()
    aktuel = _norm_tekst(user_message)
    if current_message_id is None:
        aktuel_id = _aktuelt_besked_id(session_id)
    else:
        aktuel_id = str(current_message_id or "").strip()
    res.timings["identitet"] = round((time.monotonic() - _t_id) * 1000.0, 2)
    _t_fil = time.monotonic()
    beholdt: list[Candidate] = []
    for c in res.candidates:
        if _er_aktuelt_besked(c, aktuel_id, aktuel):
            continue  # aktuel besked: ren dublering, ingen relation at markere
        if c.kind == "samtalespor" and _norm_tekst(c.title):
            c.reason = f"{c.reason} · fremhaevelse (gentager historik)".strip(" ·")
        beholdt.append(c)
    res.timings["filtrering"] = round((time.monotonic() - _t_fil) * 1000.0, 2)
    if not beholdt:
        return Resolution(
            abstain=True,
            reason="kun dubleringer tilbage efter selektivitet",
            budget=res.budget,
            consulted=res.consulted,
            timings=dict(res.timings),
        )
    res.candidates = beholdt
    res.tokens_used = sum(max(1, len(f"{c.title} {c.text}".strip()) // 4) for c in beholdt)
    return res


def build_context_resolution_section(user_message: str, session_id: str = "") -> str:
    """Kompakt dynamisk-hale-sektion. Tom når flaget er fra eller resolveren abstenérer."""
    if not contextual_resolution_enabled():
        return ""
    return format_resolution(resolve_context(user_message, session_id=session_id))
