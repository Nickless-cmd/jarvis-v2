"""Tilbageblik efter stilhed — saml løse ender op fra en afsluttet samtale.

Jarvis har faste kig (heartbeat/outreach) og ting med konkret tid på
(scheduled_tasks/routines), men intet pas, der efter en samtale går stille
genlæser den og spørger: hvad står stadig åbent? Denne producent lukker
det hul — og kun det. Arkitekturen er uændret: producent →
``proactive_candidates``, så presence-gate, caps og digest i
``proactivity_bridge`` gælder uændret. Ingen parallel hukommelse eller kø,
og automatiske observationer erklæres IKKE som tråde i
``runtime_thread_registry`` (en erklæret tråd er en bevidst handling;
det her er en observation, der kan foreslå opfølgning).

Stabilisering efter aktiveringsblokerende review (18/12-2026). De tre
centrale fejl i den første version, og hvad der gælder nu:

1. Kronologisk efterfølgelse er ikke semantisk indfrielse. Før talte
   ENHVER senere assistentbesked som svar på et spørgsmål. Nu tæller kun
   (a) den umiddelbart følgende assistentbesked (samtalestruktur: den er
   svaret på netop den tur, medmindre den selv er et løfte/udskydelse
   eller et modspørgsmål), eller (b) en senere besked bundet til
   spørgsmålet via en eksplicit identitet (fx ``PR #34``).
2. Generiske indfrielsesfraser ("det er gjort", "her er svaret") lukker
   ingenting alene. Regex er detektion, aldrig autoritativ indfrielse:
   en frase undertrykker kun en løkke, når den samme sætning er bundet
   til løkkens identitet (delt eksplicit id eller mindst to delte
   indholdsord), og negationen er sætningslokal. Én frase kan altså ikke
   undertrykke flere uafhængige løfter. (Historisk: Jarvis lukkede før
   51 løkker på terminal run-status, ingen påvist løst — den fejlkategori
   gentages ikke her. En model må senere FORESLÅ lukning via closure
   proposals; den lukker ikke selv.)
3. Loaderen brugte ``LIMIT 5`` før eligibility, så fem nye/aktive
   sessioner kunne sulte en stille session for evigt (session-
   starvation). Nu afgøres eligibility i SQL FØR limit: stille nok,
   præcis én principal, højst ét workspace, og ikke allerede scannet/
   aktivt claimet — ældste stille session først.

Plus: claim er nu en lease med recovery (crash efter claim taber ikke
løkken for evigt), kandidat-id er stabilt afledt af løkke-identiteter
(idempotency på identitet, ikke tekst), åbne forpligtelser ældre end de
seneste 60 beskeder bevares via mønster-prefilter i SQL, scan-status,
forpligtelsesstatus og leveringsstatus holdes adskilt, og fejl
rapporteres struktureret i stedet for at blive slugt i debug-log.

Flag: ``conversation_lookback_enabled``, default False. Slået fra er
tick() en no-op, der ikke engang læser databasen.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Iterable

logger = logging.getLogger(__name__)

QUIET_MINUTES_DEFAULT = 45
MAX_LOOPS_IN_CANDIDATE = 3
_MAX_TEXT_CHARS = 240
_MAX_CANDIDATE_CHARS = 900
_CLAIM_LEASE_SECONDS = 900
_RETRY_AFTER_SECONDS = 6 * 3600
_MAX_MESSAGES_PER_SESSION = 2000
_DEADLINE_STALE_DAYS = 14

_PROMISE_PATTERNS = (
    re.compile(r"\bjeg vender tilbage\b", re.IGNORECASE),
    re.compile(r"\bjeg (?:tjekker|undersøger|kigger på) (?:det|den|dette)\b", re.IGNORECASE),
    re.compile(r"\bkommer tilbage med\b", re.IGNORECASE),
)
_DEFERRED_PATTERNS = (
    re.compile(r"\bvi (?:tager|beslutter|afgør) (?:det|den) (?:senere|i morgen)\b", re.IGNORECASE),
    re.compile(r"\b(?:beslutning\w*|valg\w*) (?:står|er) (?:stadig )?åben\b", re.IGNORECASE),
    re.compile(r"\bventer på (?:dit|jeres) (?:svar|ja|valg)\b", re.IGNORECASE),
)
_NEGATION = re.compile(r"\b(?:ikke|aldrig)\b", re.IGNORECASE)
_FULFILLED_PATTERNS = (
    re.compile(r"\bher er (?:svaret|resultatet|det)\b", re.IGNORECASE),
    re.compile(r"\bsvaret er\b", re.IGNORECASE),
    re.compile(r"\bdet er (?:gjort|klaret|færdigt|fundet)\b", re.IGNORECASE),
    re.compile(r"\b(?:besluttet|afgjort|valgt)\b", re.IGNORECASE),
)
# Eksplicitte identiteter, der kan binde en senere besked til en løkke.
_ID_PATTERNS = (
    re.compile(r"\bPR\s*#?\d+\b", re.IGNORECASE),
    re.compile(r"#\d+\b"),
    re.compile(r"«([^»]{3,80})»"),
    re.compile(r"\b[A-ZÆØÅ]{2,}[-_]\d+\b"),
)
_WORD = re.compile(r"[0-9A-Za-zÆØÅæøå]+")
_STOP = frozenset({
    "hvad", "hvor", "hvilken", "hvilket", "hvilke", "hvorfor", "hvornår",
    "hvordan", "blev", "var", "har", "havde", "det", "der", "den", "til",
    "fra", "med", "for", "som", "jeg", "mig", "du", "dig", "vores", "mine",
    "dine", "siger", "sagde", "om", "og", "kan", "skal", "ikke", "eller",
    "vender", "tilbage", "kommer", "tjekker", "undersøger", "kigger",
    "beslutningen", "beslutning", "står", "stadig", "åben", "senere",
    "svaret", "resultatet", "gjort", "klaret", "færdigt", "fundet",
    "besluttet", "afgjort", "valgt", "her", "venter", "tager", "beslutter",
    "afgør", "morgen", "senest", "fristen", "frist", "deadline",
})
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_WEEKDAYS = {
    "mandag": 0, "tirsdag": 1, "onsdag": 2, "torsdag": 3,
    "fredag": 4, "lørdag": 5, "søndag": 6,
}
_DEADLINE_CONTEXT = re.compile(
    r"\b(?:senest|frist\w*|deadline|inden|husk|skal|aflever\w*|send\w*|svar\w*)\b",
    re.IGNORECASE,
)
_DATE_RE = re.compile(r"\b(\d{1,2})[./-](\d{1,2})(?:[./-](\d{2,4}))?\b")
_RELATIVE_DAY_RE = re.compile(
    r"\b(i morgen|på (mandag|tirsdag|onsdag|torsdag|fredag|lørdag|søndag)"
    r"|senest (mandag|tirsdag|onsdag|torsdag|fredag|lørdag|søndag))\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Message:
    role: str
    text: str
    created_at: datetime
    message_id: str = ""
    session_id: str = ""
    user_id: str = ""
    workspace: str = ""
    # chat_messages.id og id'et på den forrige besked i SAMME session,
    # når loaderen kender dem. 0 = ukendt (direkte konstruerede
    # lister), hvor liste-naboskab er det eneste, der findes. Loaderen
    # filtrerer, så liste-naboskab alene ikke beviser, at en besked var
    # den umiddelbare efterfølger i samtalen — og id'er er tabel-
    # globale, så seq+1-naboskab brydes af beskeder fra andre
    # sessioner skrevet ind imellem (Codex-review PR #39, fund 4).
    # Naboskab afgøres derfor på prev_seq, som er sessionslokal.
    seq: int = 0
    prev_seq: int = 0


@dataclass(frozen=True)
class OpenLoop:
    kind: str  # unanswered_question | promise | deferred_decision | deadline
    text: str
    # Stabil identitet bundet til kildebeskeden — ikke til teksten. To ens
    # formulerede løfter i to beskeder er to forpligtelser; samme besked
    # scannet to gange er én.
    identity: str = ""
    source_message_id: str = ""
    session_id: str = ""
    user_id: str = ""
    workspace: str = ""
    deadline: str = ""  # ISO-dato når den kunne opløses, ellers ""


def _clean(text: str, limit: int = _MAX_TEXT_CHARS) -> str:
    cleaned = " ".join(str(text or "").split()).strip()
    if len(cleaned) > limit:
        cleaned = cleaned[: max(0, limit - 1)].rstrip() + "…"
    return cleaned


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_SPLIT.split(str(text or "")) if s.strip()]


def _identities(text: str) -> set[str]:
    out: set[str] = set()
    for pattern in _ID_PATTERNS:
        for match in pattern.finditer(str(text or "")):
            value = match.group(1) if match.groups() and match.group(1) else match.group(0)
            out.add(" ".join(value.lower().split()))
    return out


def _content_words(text: str) -> set[str]:
    return {
        w.lower() for w in _WORD.findall(str(text or ""))
        if len(w) >= 4 and w.lower() not in _STOP
    }


def _bound_to(source_text: str, evidence_text: str) -> bool:
    """Er evidensbeskeden bundet til kildens identitet/objekt?

    Delt eksplicit id er nok. Ellers kræves mindst to delte indholdsord,
    så en generisk frase ("det er gjort") ikke kan lukke en løkke om et
    emne, den ikke nævner.
    """
    if _identities(source_text) & _identities(evidence_text):
        return True
    return len(_content_words(source_text) & _content_words(evidence_text)) >= 2


def _pattern_hit_not_negated(text: str, patterns: Iterable[re.Pattern]) -> bool:
    """Mønster-træf hvor negationen er lokal til sætningen FØR træffet.

    "Jeg vender tilbage, ikke i morgen men fredag" er stadig et løfte;
    "det er ikke sådan, at jeg vender tilbage" er ikke.
    """
    for sentence in _sentences(text):
        for pattern in patterns:
            match = pattern.search(sentence)
            if match and not _NEGATION.search(sentence[: match.start()]):
                return True
    return False


def _fulfilled_later(source: Message, later: list[Message]) -> bool:
    """Identitetsbundet indfrielse senere i samtalen.

    En generisk frase alene lukker ingenting; frasen skal stå i en
    sætning, der nævner løkkens objekt/identitet, uden negation i
    sætningen. Hver løkke vurderes for sig, så én frase ikke kan
    undertrykke flere uafhængige løfter.
    """
    for msg in later:
        if msg.role != "assistant":
            continue
        for sentence in _sentences(msg.text):
            if _NEGATION.search(sentence):
                continue
            if any(p.search(sentence) for p in _FULFILLED_PATTERNS) and _bound_to(
                source.text, sentence
            ):
                return True
    return False


def _question_answered(index: int, msgs: list[Message]) -> bool:
    """Svar på et spørgsmål kræver binding, ikke bare efterfølgelse."""
    question = msgs[index]
    later_start = index + 1
    if index + 1 < len(msgs):
        nxt = msgs[index + 1]
        # Kun en virkelig umiddelbar efterfølger tæller som turens svar.
        # Loaderen bevarer udvalgte gamle beskeder uden for vinduet, så
        # to beskeder kan stå ved siden af hinanden i den filtrerede
        # liste uden at have gjort det i samtalen — det naboskab må
        # ikke besvare et spørgsmål, den fulde historik lader stå åbent.
        truly_next = (
            not question.seq or not nxt.prev_seq or nxt.prev_seq == question.seq
        )
        if truly_next and nxt.role == "assistant" and _clean(nxt.text):
            # Umiddelbart følgende assistentbesked ER svaret på turen —
            # medmindre den selv udskyder/løfter eller er et modspørgsmål.
            # Et sådant ikke-svar afvises kun som svar-evidens for sig
            # selv: et senere identitetsbundet svar tæller stadig, så
            # spørgsmålet ikke erklæres ubesvaret, efter løftet faktisk
            # blev indfriet (Codex-review PR #39). Den afviste besked
            # springes over i det senere tjek, så dens egen nævnelse af
            # identiteten ("jeg vender tilbage om PR #34") ikke i sig
            # selv tæller som svaret.
            if (
                _pattern_hit_not_negated(nxt.text, _PROMISE_PATTERNS)
                or _pattern_hit_not_negated(nxt.text, _DEFERRED_PATTERNS)
                or nxt.text.strip().endswith("?")
            ):
                later_start = index + 2
            else:
                return True
    # Senere svar tæller kun bundet til spørgsmålets eksplicitte identitet.
    q_ids = _identities(question.text)
    if q_ids:
        for msg in msgs[later_start:]:
            if msg.role == "assistant" and q_ids & _identities(msg.text):
                return True
    return False


def _resolve_deadline(msg: Message, now: datetime) -> tuple[str, str] | None:
    """(tekst, ISO-dato) for en frist i beskeden, eller None.

    En bar dato er ikke en frist ("mødet 1.12" er historik); der kræves
    frist-kontekst i sætningen. Relative dage opløses mod beskedens
    eget tidspunkt. En frist, der allerede var passeret, da den blev
    nævnt, er ikke en åben forpligtelse; en frist passeret for mere end
    _DEADLINE_STALE_DAYS siden præsenteres ikke længere.
    """
    msg_date = msg.created_at.date()
    for sentence in _sentences(msg.text):
        if not _DEADLINE_CONTEXT.search(sentence):
            continue
        if re.search(r"\bfrist\w* (?:var|udløb)\b", sentence, re.IGNORECASE):
            continue
        resolved: date | None = None
        date_match = _DATE_RE.search(sentence)
        if date_match:
            day, month = int(date_match.group(1)), int(date_match.group(2))
            year_raw = date_match.group(3)
            try:
                if year_raw:
                    year = int(year_raw)
                    if year < 100:
                        year += 2000
                    resolved = date(year, month, day)
                else:
                    resolved = date(msg_date.year, month, day)
                    if resolved < msg_date:
                        # "senest 1.1" nævnt i december er næste år.
                        resolved = date(msg_date.year + 1, month, day)
            except ValueError:
                resolved = None
        if resolved is None:
            rel = _RELATIVE_DAY_RE.search(sentence)
            if rel:
                token = rel.group(0).lower()
                if token == "i morgen":
                    resolved = msg_date + timedelta(days=1)
                else:
                    weekday = _WEEKDAYS[token.split()[-1]]
                    delta = (weekday - msg_date.weekday()) % 7
                    resolved = msg_date + timedelta(days=delta)
        if resolved is None:
            # Frist nævnt uden opløselig dato ("senest fredag" fanges
            # ovenfor; "fristen er stram" gør ikke). Kun ordet
            # senest/frist/deadline alene bærer en løkke.
            if re.search(r"\b(?:senest|frist\w*|deadline)\b", sentence, re.IGNORECASE):
                return _clean(sentence), ""
            continue
        if resolved < msg_date:
            continue
        if resolved < now.date() - timedelta(days=_DEADLINE_STALE_DAYS):
            continue
        return _clean(sentence), resolved.isoformat()
    return None


def _loop_identity(kind: str, msg: Message, position: int, extra: str = "") -> str:
    basis = "|".join([
        kind, msg.session_id, msg.user_id, msg.workspace,
        msg.message_id or f"pos:{position}", extra,
    ])
    return "loop-" + hashlib.sha256(basis.encode("utf-8")).hexdigest()[:20]


def extract_open_loops(
    messages: Iterable[Message], *, now: datetime | None = None
) -> list[OpenLoop]:
    """Løse ender i én samtale, i samtaleorden, dedupliceret på identitet."""
    msgs = [m for m in messages if _clean(m.text)]
    if now is None:
        now = max((m.created_at for m in msgs), default=datetime.now(timezone.utc))
    loops: list[OpenLoop] = []
    seen: set[str] = set()

    def add(kind: str, text: str, msg: Message, position: int,
            extra: str = "", deadline: str = "") -> None:
        identity = _loop_identity(kind, msg, position, extra)
        if identity in seen:
            return
        seen.add(identity)
        loops.append(OpenLoop(
            kind=kind, text=_clean(text), identity=identity,
            source_message_id=msg.message_id, session_id=msg.session_id,
            user_id=msg.user_id, workspace=msg.workspace, deadline=deadline,
        ))

    for i, msg in enumerate(msgs):
        later = msgs[i + 1:]
        if msg.role == "assistant" and _pattern_hit_not_negated(msg.text, _PROMISE_PATTERNS):
            if not _fulfilled_later(msg, later):
                add("promise", msg.text, msg, i)
        if _pattern_hit_not_negated(msg.text, _DEFERRED_PATTERNS):
            if not _fulfilled_later(msg, later):
                add("deferred_decision", msg.text, msg, i)
        deadline = _resolve_deadline(msg, now)
        if deadline is not None:
            text, iso = deadline
            add("deadline", text, msg, i, extra=iso, deadline=iso)
        if msg.role == "user" and "?" in msg.text:
            if not _question_answered(i, msgs):
                add("unanswered_question", msg.text, msg, i)
    return loops


def build_candidate_text(loops: list[OpenLoop]) -> str:
    """Én kort kandidat-tekst, eller tom streng når der intet er at samle op.

    Præsentationsgrænser: højst MAX_LOOPS_IN_CANDIDATE løkker nævnes,
    resten tælles eksplicit ("+N flere") i stedet for at forsvinde tavst,
    og hele teksten holdes under køens 1000-tegns loft, så intet
    afkortes midt i en løkke af ``proactive_candidates``.
    """
    if not loops:
        return ""
    labels = {
        "unanswered_question": "ubesvaret spørgsmål",
        "promise": "lovet opfølgning",
        "deferred_decision": "åben beslutning",
        "deadline": "nævnt frist",
    }
    shown = loops[:MAX_LOOPS_IN_CANDIDATE]
    omitted = len(loops) - len(shown)
    suffix = f"; +{omitted} flere åbne punkter" if omitted else ""
    prefix = "Fra vores sidste samtale står det her stadig åbent — "
    budget = _MAX_CANDIDATE_CHARS - len(prefix) - len(suffix)
    per_loop = max(40, budget // max(1, len(shown)))
    parts = []
    for loop in shown:
        label = labels.get(loop.kind, loop.kind)
        text = _clean(loop.text, max(20, per_loop - len(label) - 2))
        parts.append(f"{label}: {text}")
    return prefix + "; ".join(parts) + suffix


def candidate_id_for(loops: list[OpenLoop], *, session_id: str,
                     user_id: str, workspace: str) -> str:
    """Stabil kandidat-identitet: samme løkker+ejer ⇒ samme id, på tværs
    af genstarter, workers og crash-recovery. Ikke tekstbaseret."""
    basis = "|".join([
        session_id, user_id, workspace,
        *sorted(loop.identity for loop in loops),
    ])
    return "cl-" + hashlib.sha256(basis.encode("utf-8")).hexdigest()[:24]


def should_look_back(
    messages: list[Message],
    *,
    now: datetime,
    quiet_minutes: int = QUIET_MINUTES_DEFAULT,
    last_seen_message_id: str = "",
) -> bool:
    if not messages:
        return False
    last = messages[-1]
    if last.message_id and last.message_id == last_seen_message_id:
        return False
    age_minutes = (now - last.created_at).total_seconds() / 60.0
    return age_minutes >= quiet_minutes


# ── Scan-markør / claim i runtime_state_kv ──────────────────────────────
# Nøglen binder workspace, principal, session og sidste besked-id (per-
# event identitet: første claim blokerer ikke senere tilbageblik i samme
# session). Værdien adskiller scan-status fra levering:
#   claimed: lease med udløb — crash efter claim kan overtages efter
#            udløb i stedet for at tabe løkken for evigt.
#   retry:   enqueue afvist/fejlet — næste forsøg efter next_attempt_at.
#   done:    scannet færdig (kandidat accepteret, ingen løkker, eller
#            erstattet af nyere besked). Done siger intet om levering;
#            leveringsstatus bor i proactive_candidates.
# Legacy-værdi {"last_message_id": ...} uden state læses som done.
_MARKER_PREFIX = "conversation_lookback."


def _marker_key(workspace: str, user_id: str, session_id: str, last_message_id: str = "") -> str:
    return f"{_MARKER_PREFIX}{workspace}|{user_id}|{session_id}|{last_message_id}"


def _connect():
    from core.runtime.db import connect

    return connect()


def _state_value(state: str, last_message_id: str, *, now: datetime,
                 candidate_id: str = "", attempts: int = 0,
                 outcome: str = "") -> str:
    value: dict[str, Any] = {
        "v": 2, "state": state, "last_message_id": last_message_id,
        "candidate_id": candidate_id, "attempts": attempts,
        "updated_at": now.isoformat(),
    }
    if state == "claimed":
        value["expires_at"] = (now + timedelta(seconds=_CLAIM_LEASE_SECONDS)).isoformat()
    if state == "retry":
        value["next_attempt_at"] = (now + timedelta(seconds=_RETRY_AFTER_SECONDS)).isoformat()
    if outcome:
        value["outcome"] = outcome
    return json.dumps(value)


def _parse_state(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):  # korrupt/legacy markør uden gyldig JSON = allerede behandlet
        return {"state": "done", "legacy": True}
    if not isinstance(value, dict):
        return {"state": "done", "legacy": True}
    if "state" not in value:
        value = {**value, "state": "done", "legacy": True}
    return value


def _read_state(key: str) -> dict[str, Any] | None:
    """Markør-tilstand. Kaster ved DB-fejl: ukendt tilstand må ikke læses
    som 'ikke set' (det ville give dubletter) — kalderen rapporterer og
    springer sessionen over (fail-closed)."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT value_json FROM runtime_state_kv WHERE key = ?", (key,)
        ).fetchone()
    return _parse_state(str(row[0])) if row else None


def _claim(key: str, last_message_id: str, candidate_id: str, now: datetime) -> bool:
    """Atomisk lease-claim. Kun én worker vinder; et udløbet claim eller
    et forfaldent retry kan overtages med compare-and-swap på den gamle
    værdi, så to samtidige overtagelser ikke begge vinder."""
    claimed = _state_value("claimed", last_message_id, now=now, candidate_id=candidate_id)
    with _connect() as conn:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO runtime_state_kv (key, value_json, updated_at) "
            "VALUES (?, ?, ?)",
            (key, claimed, now.isoformat()),
        )
        if cursor.rowcount == 1:
            conn.commit()
            return True
        row = conn.execute(
            "SELECT value_json FROM runtime_state_kv WHERE key = ?", (key,)
        ).fetchone()
        if row is None:
            conn.commit()
            return False
        old_raw = str(row[0])
        state = _parse_state(old_raw) or {}
        now_iso = now.isoformat()
        takeover = (
            (state.get("state") == "claimed" and str(state.get("expires_at") or "") <= now_iso)
            or (state.get("state") == "retry"
                and str(state.get("next_attempt_at") or "") <= now_iso)
        )
        if not takeover:
            conn.commit()
            return False
        attempts = int(state.get("attempts") or 0) + 1
        claimed = _state_value(
            "claimed", last_message_id, now=now,
            candidate_id=candidate_id, attempts=attempts,
        )
        cursor = conn.execute(
            "UPDATE runtime_state_kv SET value_json = ?, updated_at = ? "
            "WHERE key = ? AND value_json = ?",
            (claimed, now_iso, key, old_raw),
        )
        conn.commit()
        return cursor.rowcount == 1


def _finish_claim(key: str, last_message_id: str, candidate_id: str,
                  now: datetime, *, outcome: str) -> bool:
    """claimed → done, kun for den kandidat der ejer claimet."""
    done = _state_value("done", last_message_id, now=now,
                        candidate_id=candidate_id, outcome=outcome)
    with _connect() as conn:
        cursor = conn.execute(
            "UPDATE runtime_state_kv SET value_json = ?, updated_at = ? "
            "WHERE key = ? AND json_valid(value_json) "
            "AND json_extract(value_json, '$.state') = 'claimed' "
            "AND json_extract(value_json, '$.candidate_id') = ?",
            (done, now.isoformat(), key, candidate_id),
        )
        conn.commit()
        return cursor.rowcount == 1


def _release_claim(key: str, last_message_id: str, candidate_id: str,
                   now: datetime) -> bool:
    """claimed → retry med backoff. Afvist enqueue taber ikke løkken,
    men prøver heller ikke igen hvert tik i al evighed."""
    retry = _state_value("retry", last_message_id, now=now, candidate_id=candidate_id)
    with _connect() as conn:
        cursor = conn.execute(
            "UPDATE runtime_state_kv SET value_json = ?, updated_at = ? "
            "WHERE key = ? AND json_valid(value_json) "
            "AND json_extract(value_json, '$.state') = 'claimed' "
            "AND json_extract(value_json, '$.candidate_id') = ?",
            (retry, now.isoformat(), key, candidate_id),
        )
        conn.commit()
        return cursor.rowcount == 1


def _write_done(key: str, last_message_id: str, now: datetime, *, outcome: str) -> bool:
    """Done uden forudgående claim (ingen løkker). Overtager kun et
    udløbet/forfaldent claim, aldrig et aktivt eller en done."""
    done = _state_value("done", last_message_id, now=now, outcome=outcome)
    with _connect() as conn:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO runtime_state_kv (key, value_json, updated_at) "
            "VALUES (?, ?, ?)",
            (key, done, now.isoformat()),
        )
        if cursor.rowcount == 1:
            conn.commit()
            return True
        row = conn.execute(
            "SELECT value_json FROM runtime_state_kv WHERE key = ?", (key,)
        ).fetchone()
        if row is None:
            conn.commit()
            return False
        old_raw = str(row[0])
        state = _parse_state(old_raw) or {}
        now_iso = now.isoformat()
        takeover = (
            (state.get("state") == "claimed" and str(state.get("expires_at") or "") <= now_iso)
            or (state.get("state") == "retry"
                and str(state.get("next_attempt_at") or "") <= now_iso)
        )
        if not takeover:
            conn.commit()
            return False
        cursor = conn.execute(
            "UPDATE runtime_state_kv SET value_json = ?, updated_at = ? "
            "WHERE key = ? AND value_json = ?",
            (done, now_iso, key, old_raw),
        )
        conn.commit()
        return cursor.rowcount == 1


def _flag_enabled() -> bool:
    try:
        from core.runtime.settings import load_settings

        return bool(getattr(load_settings(), "conversation_lookback_enabled", False))
    except Exception:
        logger.warning("conversation_lookback: flag kunne ikke læses", exc_info=True)
        return False


# Mønster-prefilter til SQL: åbne forpligtelser ældre end det seneste
# vindue skal bevares, så loaderen henter vinduet PLUS alle beskeder, der
# kan bære en løkke, uanset alder (med et hårdt loft, der rapporteres).
# Listen SKAL holdes synkroniseret med _PROMISE_PATTERNS,
# _DEFERRED_PATTERNS og _FULFILLED_PATTERNS: en frase, regexerne kender,
# men prefilteren ikke gør, genopliver en indfriet forpligtelse (eller
# taber en åben), så snart den falder ud af det seneste vindue
# (Codex-review PR #39: "her er det" manglede). Synkroniseringen er
# dækket af en test, der opregner hver mønster-alternation.
_PREFILTER_LIKES = (
    "%vender tilbage%", "%kommer tilbage med%", "%tjekker det%",
    "%tjekker den%", "%undersøger%", "%kigger på%", "%senere%",
    "%tager det i morgen%", "%tager den i morgen%",
    "%beslutter det i morgen%", "%beslutter den i morgen%",
    "%afgør det i morgen%", "%afgør den i morgen%",
    "%står åben%", "%er åben%", "%stadig åben%",
    "%venter på dit%", "%venter på jeres%",
    "%senest%", "%frist%", "%deadline%", "%?%",
    # Deadline-kilder: relativ dag med frist-kontekst, men uden
    # senest/frist/deadline, skal også bevares uden for vinduet.
    "%i morgen%", "%på mandag%", "%på tirsdag%", "%på onsdag%",
    "%på torsdag%", "%på fredag%", "%på lørdag%", "%på søndag%",
    # Indfrielsesfraser skal med, ellers kan en gammel løkke ikke ses
    # indfriet uden for vinduet.
    "%her er svaret%", "%her er resultatet%", "%her er det%",
    "%svaret er%",
    "%det er gjort%", "%det er klaret%", "%det er færdigt%",
    "%det er fundet%", "%besluttet%", "%afgjort%", "%valgt%",
)
# Identitetsbærende assistentbeskeder er svar-evidens uden for vinduet:
# _question_answered accepterer et senere svar bundet til spørgsmålets
# eksplicitte identitet, også uden indfrielsesfrase eller spørgsmålstegn
# ("PR #34 er merged."). Bevares de ikke, genopstår et besvaret
# spørgsmål som åben løkke (Codex-review PR #39, fund 3). Klausulerne
# spejler _ID_PATTERNS og må gerne over-bevare: det hårde loft
# rapporteres, og extract afgør den præcise binding.
_IDENTITY_CLAUSE = (
    "role = 'assistant' AND ("
    "content LIKE '%#%' OR content LIKE '%«%'"
    " OR content GLOB '*[Pp][Rr] [0-9]*'"
    " OR content GLOB '*[Pp][Rr][0-9]*'"
    " OR content GLOB '*[A-Z][A-Z]*[-_][0-9]*'"
    " OR content GLOB '*[ÆØÅ][A-ZÆØÅ]*[-_][0-9]*'"
    ")"
)
# Deadline-kilde med numerisk dato og frist-kontekst, men uden
# senest/frist/deadline ("Husk at sende rapporten 20.12."), spejler
# _DEADLINE_CONTEXT + _DATE_RE.
_DEADLINE_DATE_CLAUSE = (
    "content GLOB '*[0-9][./-][0-9]*' AND ("
    "lower(content) LIKE '%inden%' OR lower(content) LIKE '%husk%'"
    " OR lower(content) LIKE '%skal%' OR lower(content) LIKE '%aflever%'"
    " OR lower(content) LIKE '%send%' OR lower(content) LIKE '%svar%'"
    ")"
)


def _owner_scope() -> tuple[str, str]:
    """Autoritativ ejer + workspace fra identitetslaget.

    Uden en registreret ejer med role='owner' og et workspace læses intet:
    legacy uden stempel, autonome sessioner og fremmede workspaces må
    aldrig være kilder til en besked til maskinens ejer.
    """
    try:
        from core.identity.owner_resolver import owner_user_id
        from core.identity.users import find_user_by_discord_id

        owner = str(owner_user_id() or "").strip()
        registered = find_user_by_discord_id(owner) if owner else None
        workspace = str(getattr(registered, "workspace", "") or "").strip()
        if not owner or not workspace or getattr(registered, "role", "") != "owner":
            return "", ""
        return owner, workspace
    except Exception:
        logger.warning("conversation_lookback: ejer kunne ikke slås op", exc_info=True)
        return "", ""


def _owner_aliases(owner: str) -> tuple[str, ...]:
    """Alle id-formater ejeren kan stå med i chat_sessions.owner_user_id.

    Discord-id'et er den kanoniske identitet, men sessioner oprettet før
    ~midten af december er stemplet med den registrerede uid-hash
    (users.user_id). Uden begge formater matcher eligibility-join'en aldrig
    de gamle sessioner, og forfaldne retry-markører bliver aldrig genforsøgt.
    """
    aliases = [owner]
    try:
        from core.identity import user_db

        row = user_db.find_user_by_discord_id(owner)
        uid = str((row or {}).get("user_id") or "").strip()
        if uid and uid != owner:
            aliases.append(uid)
    except Exception:
        logger.warning("conversation_lookback: uid-alias kunne ikke slås op", exc_info=True)
    return tuple(aliases)


def _load_recent_sessions(
    limit: int = 60,
    max_sessions: int = 5,
    *,
    now: datetime | None = None,
    quiet_minutes: int = QUIET_MINUTES_DEFAULT,
) -> tuple[list[list[Message]], dict[str, Any]]:
    """Berettigede stille sessioner — eligibility FØR limit, scopet til ejeren.

    SQL afgør: sessionen er ejerens (chat_sessions.owner_user_id + chat-%
    id), beskederne ligger i ejerens workspace, sidste besked er ældre end
    quiet-grænsen, præcis én principal, højst ét workspace, og ingen
    done/aktiv-claim/ikke-forfalden-retry markør for netop den sidste
    besked. Ældste stille session først, så ingen sulter bag nyere
    aktivitet. Kaster ved DB-fejl, så 'fejl' ikke ligner 'ingen beskeder'.
    """
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(minutes=quiet_minutes)).isoformat()
    now_iso = now.isoformat()
    stats: dict[str, Any] = {"eligible_total": 0, "returned": 0, "truncated_sessions": 0}
    owner, workspace = _owner_scope()
    if not owner:
        return [], stats
    aliases = _owner_aliases(owner)
    owner_marks = ",".join("?" for _ in aliases)
    with _connect() as conn:
        eligible_sql = f"""
            WITH scoped AS (
                SELECT m.id AS id, m.session_id AS session_id,
                       m.message_id AS message_id, m.role AS role,
                       m.user_id AS user_id, m.workspace_name AS workspace_name,
                       m.created_at AS created_at
                FROM chat_messages m
                JOIN chat_sessions s ON s.session_id = m.session_id
                WHERE s.owner_user_id IN ({owner_marks}) AND s.session_id LIKE 'chat-%'
                  AND m.workspace_name = ?
            ),
            per_session AS (
                SELECT session_id, MAX(id) AS last_id,
                       COUNT(DISTINCT CASE WHEN role = 'user' AND user_id <> '' THEN user_id END) AS principals,
                       COUNT(DISTINCT CASE WHEN workspace_name <> '' THEN workspace_name END) AS workspaces
                FROM scoped GROUP BY session_id
            )
            SELECT p.session_id, last.message_id, last.created_at
            FROM per_session p
            JOIN scoped last ON last.id = p.last_id
            WHERE p.principals = 1 AND p.workspaces <= 1
              AND replace(last.created_at, 'Z', '+00:00') <= ?
              AND NOT EXISTS (
                    SELECT 1 FROM runtime_state_kv kv
                    WHERE substr(kv.key, 1, ?) = ?
                      AND substr(kv.key, length(kv.key) - length('|' || p.session_id || '|' || last.message_id) + 1)
                          = '|' || p.session_id || '|' || last.message_id
                      AND (
                            NOT json_valid(kv.value_json)
                            OR json_extract(kv.value_json, '$.state') IS NULL
                            OR json_extract(kv.value_json, '$.state') = 'done'
                            OR (json_extract(kv.value_json, '$.state') = 'claimed'
                                AND COALESCE(json_extract(kv.value_json, '$.expires_at'), '') > ?)
                            OR (json_extract(kv.value_json, '$.state') = 'retry'
                                AND COALESCE(json_extract(kv.value_json, '$.next_attempt_at'), '') > ?)
                          )
                  )
            ORDER BY replace(last.created_at, 'Z', '+00:00') ASC, p.session_id ASC
        """
        params = (*aliases, workspace, cutoff, len(_MARKER_PREFIX), _MARKER_PREFIX, now_iso, now_iso)
        total = conn.execute(
            f"SELECT COUNT(*) FROM ({eligible_sql})", params
        ).fetchone()
        stats["eligible_total"] = int(total[0]) if total else 0
        session_rows = conn.execute(
            eligible_sql + " LIMIT ?", (*params, int(max_sessions))
        ).fetchall()
        like_clause = " OR ".join("lower(content) LIKE ?" for _ in _PREFILTER_LIKES)
        all_rows = []
        for session_id, _last_id, _last_at in session_rows:
            rows = conn.execute(
                "SELECT m.id, m.message_id, m.session_id, m.role, m.content, ? AS user_id, "
                "m.created_at, m.workspace_name, "
                # Forrige besked i samme session (fuld historik, ikke
                # den filtrerede liste): sessionslokalt naboskab.
                "(SELECT MAX(p.id) FROM chat_messages p"
                " WHERE p.session_id = m.session_id"
                "   AND p.id < m.id) AS prev_id "
                "FROM chat_messages m WHERE m.session_id = ?"
                "  AND m.workspace_name = ?"
                "  AND (m.role = 'assistant' OR (m.role = 'user' AND m.user_id = ?))"
                "  AND m.session_id IN (SELECT session_id FROM chat_sessions"
                f"                        WHERE owner_user_id IN ({owner_marks}) AND session_id LIKE 'chat-%')"
                "  AND ("
                "  m.id IN (SELECT id FROM chat_messages WHERE session_id = ? ORDER BY id DESC LIMIT ?)"
                f"  OR ({like_clause})"
                f"  OR ({_IDENTITY_CLAUSE})"
                f"  OR ({_DEADLINE_DATE_CLAUSE})"
                # Beskeden umiddelbart efter et spørgsmål skal med, også
                # uden for vinduet: ellers ser et besvaret gammelt
                # spørgsmål ubesvaret ud, fordi svaret blev filtreret væk.
                "  OR m.id IN (SELECT (SELECT MIN(n.id) FROM chat_messages n"
                "                    WHERE n.session_id = q.session_id AND n.id > q.id)"
                "            FROM chat_messages q"
                "            WHERE q.session_id = ? AND q.content LIKE '%?%')"
                ") ORDER BY m.id DESC LIMIT ?",
                (owner, session_id, workspace, owner, *aliases, session_id, int(limit),
                 *_PREFILTER_LIKES, session_id, _MAX_MESSAGES_PER_SESSION + 1),
            ).fetchall()
            if len(rows) > _MAX_MESSAGES_PER_SESSION:
                stats["truncated_sessions"] += 1
                rows = rows[:_MAX_MESSAGES_PER_SESSION]
            all_rows.append(rows)
    sessions: list[list[Message]] = []
    for rows in all_rows:
        messages: list[Message] = []
        for seq, message_id, sid, role, content, user_id, created_at, workspace, prev_seq in reversed(rows):
            try:
                ts = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
            except ValueError:
                logger.warning(
                    "conversation_lookback: ugyldigt tidsstempel i session %s",
                    sid, exc_info=True,
                )
                continue
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            messages.append(Message(
                role=str(role), text=str(content), created_at=ts,
                message_id=str(message_id), session_id=str(sid),
                user_id=str(user_id or ""), workspace=str(workspace or ""),
                seq=int(seq or 0), prev_seq=int(prev_seq or 0),
            ))
        if messages:
            sessions.append(messages)
    stats["returned"] = len(sessions)
    if stats["eligible_total"] > stats["returned"]:
        logger.info(
            "conversation_lookback: %d berettigede sessioner, %d behandles i dette pas "
            "(resten venter — ældste først, ingen starvation)",
            stats["eligible_total"], stats["returned"],
        )
    return sessions, stats


def _session_last_message_id(session_id: str) -> str:
    with _connect() as conn:
        row = conn.execute(
            "SELECT message_id FROM chat_messages WHERE session_id = ? "
            "ORDER BY id DESC LIMIT 1",
            (session_id,),
        ).fetchone()
    return str(row[0]) if row else ""


def _enqueue(text: str, *, session_id: str, user_id: str,
             candidate_id: str) -> dict[str, Any]:
    from core.services.proactive_candidates import add_candidate

    # user_id gives altid eksplicit og ikke-tom af kalderen: ejeren
    # gættes aldrig fra kontekst/session her.
    return add_candidate(
        source="conversation_lookback", text=text, priority="medium",
        kind="open_loop", session_id=session_id, user_id=user_id,
        candidate_id=candidate_id,
    )


def _publish(kind: str, payload: dict[str, Any]) -> None:
    """Beslutnings-telemetri til eventbus/Centralen. Metadata only:
    ingen beskedtekst, ingen bruger-id — kun udfald, tællere og id'er."""
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish(kind, payload)
    except Exception:
        logger.warning("conversation_lookback: event kunne ikke publiceres",
                       exc_info=True)


def _session_ref(session_id: str) -> str:
    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:12]


def tick(
    _seconds: float = 0.0,
    *,
    now: datetime | None = None,
    loader: Callable[[], Any] | None = None,
    enqueue: Callable[..., dict[str, Any]] | None = None,
    enabled: bool | None = None,
    quiet_minutes: int = QUIET_MINUTES_DEFAULT,
    read_state: Callable[[str], dict[str, Any] | None] | None = None,
    claim: Callable[[str, str, str, datetime], bool] | None = None,
    finish_claim: Callable[..., bool] | None = None,
    release_claim: Callable[[str, str, str, datetime], bool] | None = None,
    write_done: Callable[..., bool] | None = None,
    revalidate: Callable[[str, str], bool] | None = None,
    publish: Callable[[str, dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Ét tilbageblik-pas. Selv-sikker: kaster aldrig ind i heartbeat,
    men fejl sluges ikke — de rapporteres struktureret i resultatet,
    logges som warning og publiceres som metadata-event. En fejl i én
    session stopper ikke de øvrige."""
    if enabled is None:
        enabled = _flag_enabled()
    if not enabled:
        return {"status": "disabled"}
    now = now or datetime.now(timezone.utc)
    publish = publish or _publish
    errors: list[dict[str, str]] = []
    skipped: dict[str, int] = {}

    def note_skip(reason: str) -> None:
        skipped[reason] = skipped.get(reason, 0) + 1

    def note_error(stage: str, exc: Exception, session_id: str = "") -> None:
        errors.append({
            "stage": stage, "error_type": type(exc).__name__,
            "session_ref": _session_ref(session_id) if session_id else "",
        })
        logger.warning(
            "conversation_lookback: fejl i %s (session %s): %s",
            stage, _session_ref(session_id) if session_id else "-", exc,
            exc_info=True,
        )

    try:
        if loader is not None:
            loaded = loader()
        else:
            loaded = _load_recent_sessions(now=now, quiet_minutes=quiet_minutes)
    except Exception as exc:
        note_error("load", exc)
        publish("conversation_lookback.tick", {
            "outcome": "error", "stage": "load", "errors": len(errors),
        })
        return {"status": "error", "stage": "load", "errors": errors}
    if isinstance(loaded, tuple):
        sessions, scan = loaded
    else:
        sessions, scan = loaded, {}
    if not sessions:
        return {"status": "no_messages", "scan": scan, "errors": errors}

    read_state = read_state or _read_state
    claim = claim or _claim
    finish_claim = finish_claim or _finish_claim
    release_claim = release_claim or _release_claim
    write_done = write_done or _write_done
    enqueue = enqueue or _enqueue
    if revalidate is None:
        def revalidate(session_id: str, last_message_id: str) -> bool:
            return _session_last_message_id(session_id) == last_message_id

    scanned = 0
    for messages in sessions:
        if not messages:
            continue
        session_id = messages[-1].session_id
        try:
            principals = {m.user_id for m in messages if m.user_id}
            workspaces = {m.workspace for m in messages if m.workspace}
            session_ids = {m.session_id for m in messages if m.session_id}
            if len(session_ids) > 1 or len(principals) != 1 or len(workspaces) > 1:
                # Isolation: blandet/ukendt ejerskab leveres aldrig til
                # den første ejer, der tilfældigvis står i listen.
                note_skip("isolation")
                continue
            owner = next(iter(principals))
            workspace = next(iter(workspaces), "")
            last = messages[-1]
            if not should_look_back(messages, now=now, quiet_minutes=quiet_minutes):
                note_skip("not_quiet")
                continue
            key = _marker_key(workspace, owner, session_id, last.message_id)
            state = read_state(key)
            if state is not None:
                state_name = str(state.get("state") or "done")
                if state_name == "done":
                    note_skip("already_scanned")
                    continue
                if state_name == "claimed" and str(state.get("expires_at") or "") > now.isoformat():
                    note_skip("claim_active")
                    continue
                if state_name == "retry" and str(state.get("next_attempt_at") or "") > now.isoformat():
                    note_skip("retry_backoff")
                    continue
            scanned += 1
            loops = extract_open_loops(messages, now=now)
            text = build_candidate_text(loops)
            if not text:
                if not write_done(key, last.message_id, now, outcome="no_loops"):
                    note_skip("done_write_lost")
                continue
            candidate_id = candidate_id_for(
                loops, session_id=session_id, user_id=owner, workspace=workspace,
            )
            if not claim(key, last.message_id, candidate_id, now):
                note_skip("claim_lost")
                continue
            # Revalidér før enqueue: er samtalen genoptaget siden
            # scanningen, er dette event erstattet af den nye besked,
            # som får sit eget tilbageblik. (Revalidering ved selve
            # LEVERINGEN kræver en hook i bridgen — åbent punkt.)
            try:
                still_current = revalidate(session_id, last.message_id)
            except Exception as exc:
                note_error("revalidate", exc, session_id)
                release_claim(key, last.message_id, candidate_id, now)
                continue
            if not still_current:
                finish_claim(key, last.message_id, candidate_id, now,
                             outcome="superseded")
                note_skip("superseded")
                continue
            try:
                result = enqueue(
                    text, session_id=session_id, user_id=owner,
                    candidate_id=candidate_id,
                )
            except Exception as exc:
                note_error("enqueue", exc, session_id)
                release_claim(key, last.message_id, candidate_id, now)
                continue
            result_status = str(result.get("status") or "")
            if result_status in ("added", "duplicate"):
                # duplicate med SAMME candidate_id = crash-recovery:
                # kandidaten nåede køen før et crash, og genforsøget
                # genkender den på identitet i stedet for at dublere.
                recovered = (
                    result_status == "duplicate"
                    and str(result.get("candidate_id") or "") == candidate_id
                )
                completed = finish_claim(
                    key, last.message_id, candidate_id, now,
                    outcome="recovered" if recovered else result_status,
                )
                if not completed:
                    note_skip("completion_lost")
                publish("conversation_lookback.candidate", {
                    "outcome": result_status, "recovered": recovered,
                    "candidate_id": candidate_id, "loops": len(loops),
                    "session_ref": _session_ref(session_id),
                    "scan": scan, "skipped": skipped, "errors": len(errors),
                })
                return {
                    "status": "candidate", "loops": len(loops),
                    "candidate_id": candidate_id, "recovered": recovered,
                    "result": result, "scan": scan, "scanned": scanned,
                    "skipped": skipped, "errors": errors,
                }
            # Afvist (fx kind-cap): claimet går i retry-backoff i stedet
            # for at blive slettet (tab) eller stående (evig blokering).
            release_claim(key, last.message_id, candidate_id, now)
            note_skip(f"enqueue_{result_status or 'unknown'}")
        except Exception as exc:
            note_error("session", exc, session_id)
            continue
    publish("conversation_lookback.tick", {
        "outcome": "no_candidate", "scanned": scanned,
        "scan": scan, "skipped": skipped, "errors": len(errors),
    })
    return {
        "status": "error" if errors and scanned == 0 else "not_quiet_or_seen",
        "scan": scan, "scanned": scanned, "skipped": skipped, "errors": errors,
    }
