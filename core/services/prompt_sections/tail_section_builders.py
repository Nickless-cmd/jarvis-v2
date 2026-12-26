"""Smaa, selvstaendige sektionsbyggere til promptens dynamiske hale.

Boy Scout-udskillelse (2026-10-07) fra ``core/services/prompt_contract.py`` (4.833 linjer): den naermeste
sammenhaengende gruppe ved tilfoejelsen af agenttilstanden i halen (G5) - de per-tur-sektioner der hver bygger
en kort tekst (eller ``None``) uden at dele tilstand med resten af assemblyen: Central-notices, aabne loefter,
forbundne apps, aabne spoergsmaal og tids-pinen. Koden er uaendret; ``prompt_contract`` re-eksporterer navnene,
saa kaldere og tests der importerer dem derfra virker som foer.
"""
from __future__ import annotations

import logging
import time
from datetime import UTC, datetime

LOGGER = logging.getLogger(__name__)

_CENTRAL_NOTICES_CACHE_TTL_S = 60.0
_CENTRAL_NOTICES_CACHE: tuple[float, str | None] | None = None


def _clear_central_notices_cache() -> None:
    """Test/operatør-søm: næste læsning henter et nyt incident-snapshot."""
    global _CENTRAL_NOTICES_CACHE
    _CENTRAL_NOTICES_CACHE = None


def _alder_tekst(ts: str, *, nu: datetime) -> str:
    """Kort alder ('23m', '2d 6t') fra en ISO-tidsstempel. Tom streng hvis den ikke kan læses."""
    try:
        tid = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if tid.tzinfo is None:
            tid = tid.replace(tzinfo=UTC)
        sek = max(0, int((nu - tid).total_seconds()))
    except Exception:
        return ""
    if sek < 3600:
        return f"{sek // 60}m"
    if sek < 86400:
        return f"{sek // 3600}t"
    d, rest = divmod(sek, 86400)
    return f"{d}d {rest // 3600}t" if rest >= 3600 else f"{d}d"


def _central_notices_section(session_id: str | None = None) -> str | None:
    """Centralens aktuelle tilstand med VIGTIGHEDSGRAD — så Jarvis ser den uden at spørge.

    Målt 11/11-2026: Centralen stod RØD (incident 16954, error, API-latens 1790ms) i over
    en time uden at Jarvis nævnte det; Bjørn opdagede det selv. Samme dag havde incident
    16740 (severe, «Too many open files» på runtime.json) stået ULØST og USYNLIG i to døgn.

    Det sidste var ikke en tilfældig fejl: den gamle sektion filtrerede bevidst ``severe``
    fra («dem ntfy'er Centralen»). Antagelsen holdt ikke — en push-notifikation læses ikke
    som kontekst, og Jarvis kunne hverken vægte eller nævne den. Derfor: begge røde grader
    vises nu, højest først. Gul (info) vises kun som ET ANTAL — de 27 uløste info-rækker er
    gate/promise-støj, og listet enkeltvis ville de drukne det røde (målt: 27 info mod 2 røde).

    Tom når intet rødt eller gult findes → 0 tokens. Ejer-gated: fail-CLOSED via
    ``is_owner_app_session``, så en medlems- eller gæstesession aldrig ser Centralens
    interne tilstand. Selv-sikker: crash = tom sektion, ikke crashet prompt."""
    global _CENTRAL_NOTICES_CACHE
    # Gaten står FØR cachen: ellers kunne en medlems-session få en cachet ejer-sektion.
    try:
        from core.identity.owner_resolver import is_owner_app_session
        if not is_owner_app_session(session_id):
            return None
    except Exception:
        return None  # fail-closed: kan ejerskabet ikke bevises, lækker vi intet

    now = time.monotonic()
    if (_CENTRAL_NOTICES_CACHE is not None
            and now - _CENTRAL_NOTICES_CACHE[0] < _CENTRAL_NOTICES_CACHE_TTL_S):
        return _CENTRAL_NOTICES_CACHE[1]
    try:
        from core.runtime.db_central_incidents import list_central_incidents
        incidents = list_central_incidents(unresolved_only=True, limit=60)
        # FÆLDE (målt): resolved=0 betyder IKKE «uløst problem» — 27 af de 29 uløste rækker
        # er info-støj. Filtrér derfor på SEVERITY, ikke på resolved alene.
        roede = [
            i for i in incidents
            if str(i.get("severity")) in ("severe", "error")
            and str(i.get("kind")) != "fail_open"        # sikkerheds-rækker har egen vej
        ]
        gule = [i for i in incidents if str(i.get("severity")) == "info"]
        if not roede and not gule:
            _CENTRAL_NOTICES_CACHE = (now, None)
            return None

        nu = datetime.now(UTC)
        antal_severe = sum(1 for i in roede if str(i.get("severity")) == "severe")
        antal_error = len(roede) - antal_severe

        lines: list[str] = []
        if roede:
            # Højeste grad først — Jarvis skal kunne vægte, ikke blot se.
            roede.sort(key=lambda i: (str(i.get("severity")) != "severe", -int(i.get("id") or 0)))
            dele = [f"{antal_severe} severe"] if antal_severe else []
            if antal_error:
                dele.append(f"{antal_error} error")
            lines.append(f"🔴 RØD — {', '.join(dele)} uløst")
            seen: set[str] = set()
            for i in roede[:5]:
                nerve = f"{i.get('cluster')}/{i.get('nerve')}"
                if nerve in seen:
                    continue
                seen.add(nerve)
                grad = str(i.get("severity"))
                mark = "🔴" if grad == "severe" else "🟠"
                alder = _alder_tekst(str(i.get("ts") or ""), nu=nu)
                hale = f" · {alder} gammel" if alder else ""
                lines.append(f"  {mark} {grad} · {nerve}{hale}")
                lines.append(f"     {str(i.get('message') or '')[:110]}")
        if gule:
            if roede:
                lines.append(f"  🟡 +{len(gule)} gule (info) — gate/promise-støj, ikke vist")
            else:
                lines.append(f"🟡 GUL — {len(gule)} info-rækker uløst, ingen rød tilstand")
        if not lines:
            _CENTRAL_NOTICES_CACHE = (now, None)
            return None
        section = "[CENTRAL-TILSTAND]\n" + "\n".join(lines)
        _CENTRAL_NOTICES_CACHE = (now, section)
        return section
    except Exception:
        return None  # selv-sikker: crash = tom sektion, ikke crashet prompt


def _pending_promises_section(session_id: str | None) -> str | None:
    """Bjørn-gate (16. jun 2026): rejs Jarvis' åbne fremtids-løfter prominent, så
    han konfronteres med dem NÆSTE tur i stedet for at glide. None hvis ingen.

    Det manglende ansvarligheds-stykke i lie-crisis'en: unfinished_intent fanger
    løftet i selve turen, men intet holdt ham ansvarlig på tværs af ture. Læser
    `promise_ledger.pending_promises`. Placeres øverst i den DYNAMISKE assembly."""
    sid = (session_id or "").strip()
    if not sid:
        return None
    try:
        from core.services.promise_ledger import pending_promises
        pend = pending_promises(sid)
    except Exception:
        # Løfte-værnet må ikke forsvinde TAVST. Sektionen udelades (prompten skal
        # kunne bygges), men fejlen skal kunne ses: et ledger-fejl betyder at
        # Jarvis ikke konfronteres med sine uindfriede løfter den tur.
        # (Målt 9/10-2026: dette fald var ét af 24 tavse i prompt_sections.)
        LOGGER.warning("_pending_promises_section: kunne ikke læse løfter - udelades", exc_info=True)
        return None
    if not pend:
        return None
    lines = [f'- "{str(p.get("text", "")).strip()}"' for p in pend[-3:] if p.get("text")]
    if not lines:
        return None
    return (
        "⚠️ ÅBNE LØFTER (Bjørn-gate) — i de seneste ture sagde du at du ville gøre "
        "følgende. FØR du svarer noget andet: har du FAKTISK gjort det med værktøjer "
        "i denne tur? Hvis ja, vis beviset (commit-hash fra git log, test-output). "
        "Hvis nej, så GØR det nu — eller sig ærligt og kort at du ikke har gjort det "
        "endnu. Ingen flere 'jeg gør det'-løfter uden handling:\n" + "\n".join(lines)
    )


def _connected_connectors_section() -> str | None:
    """Surface brugerens FORBUNDNE plugins/connectors så Jarvis ved han har adgang.

    Bjørn 17. jun: "vi skal være sikre på at de apps der er connectet faktisk vises
    for ham så han ved han har adgang og hvordan han skal bruge dem." Læser
    connectors.list_for_user(current_user_id) og lister kun OAuth-connectors der er
    BÅDE connected OG enabled (de lokale som computer-use kender han allerede via tools).
    """
    try:
        from core.identity.workspace_context import current_user_id
        from core.services.connectors import list_for_user
        uid = (current_user_id() or "").strip()
        if not uid:
            return None
        items = list_for_user(uid)
    except Exception:
        # Uden dette ser Jarvis ikke sine forbundne apps og kan tro han ikke har
        # adgang. Sektionen udelades, men fejlen skal kunne ses.
        LOGGER.warning("_connected_connectors_section: kunne ikke læse connectors - udelades", exc_info=True)
        return None
    # Per-connector "sådan bruger du den"-hint (tool-navne). Udvid efterhånden.
    _HINTS = {
        "github": "kald github_list_issues(repo='ejer/navn') eller github_list_prs(repo=…)",
        "gmail": "kald gmail_search(query='is:unread') eller gmail_list() — brugerens egen indbakke",
        "google-calendar": "kald calendar_list_events() — brugerens kommende aftaler",
        "google-drive": "kald drive_search(query=…) — brugerens egne Drive-filer",
        "google-docs": "kald docs_read(document_id=…) — læs et Google-dokument",
        "google-sheets": "kald sheets_read(spreadsheet_id=…, range='Ark1!A1:D20')",
        "google-slides": "kald slides_read(presentation_id=…)",
    }
    lines: list[str] = []
    for c in items:
        if c.get("kind") != "oauth":
            continue
        if not (c.get("connected") and c.get("enabled")):
            continue
        hint = _HINTS.get(str(c.get("id") or ""))
        name = str(c.get("name") or c.get("id") or "")
        lines.append(f"- {name}: forbundet" + (f" — {hint}" if hint else ""))
    if not lines:
        return None
    return (
        "🔌 FORBUNDNE APPS (plugins) — brugeren har forbundet disse i Marketplace, og "
        "du HAR adgang til dem lige nu via dine værktøjer. Brug dem når det er relevant "
        "i stedet for at sige at du ikke kan:\n" + "\n".join(lines)
    )


def _open_questions_section(*, limit: int = 5) -> str | None:
    """Surface curiosity_daemon._open_questions into the visible prompt.

    The daemon collects questions Jarvis wondered about but didn't pursue
    (gaps in thoughts, "ved ikke", "..."). Without surfacing them they die
    in the buffer. Showing the recent N gives the model a chance to bring
    one up if it's relevant to the current turn.
    """
    try:
        from core.services.curiosity_daemon import _open_questions
        questions = list(_open_questions)[:limit]
    except Exception:
        # Åbne spørgsmål dør i bufferen hvis de ikke overflades; et tavst fald her
        # ville skjule at overfladningen holdt op med at virke.
        LOGGER.warning("_open_questions_section: kunne ikke læse åbne spørgsmål - udelades", exc_info=True)
        return None
    if not questions:
        return None
    # Compact: show count + first question only; full list via search_memory
    if len(questions) <= 2:
        bullets = "\n".join(f"- {q}" for q in questions)
        return (
            "Open questions you're carrying (use search_memory for more):\n"
            f"{bullets}"
        )
    first = questions[0]
    return (
        f"Open questions: {len(questions)} unresolved (first: \"{first[:80]}\"). "
        "Use search_memory for full list."
    )


def _time_pin_section() -> str:
    """Prominent, unmissable time indicator — placed high in every system prompt.

    Returns a bold-marked block with exact UTC + local Copenhagen time. The
    model MUST use this when answering any time-related question.

    2026-05-22 (Claude): rewrote from manual UTC+2 offset to ZoneInfo. The
    original had three bugs that — ironically — made the Lying Engine's
    Lag 1 itself lie about time:
      1. Hardcoded `local_offset = 2` → wrong by 1h all winter (CET, UTC+1).
      2. Midnight-cross: `local_day = now.day` ignored that wrapping past
         24h flips the calendar day forward.
      3. Year-cross: month/year similarly never updated when local time
         crossed New Year while UTC was still on Dec 31.

    Now uses `zoneinfo.ZoneInfo("Europe/Copenhagen")` — DST + day + month +
    year all derive correctly from astimezone().
    """
    from zoneinfo import ZoneInfo

    from core.runtime.clock import now_utc as _clock_now_utc

    now_utc = _clock_now_utc()
    local = now_utc.astimezone(ZoneInfo("Europe/Copenhagen"))
    tz_abbrev = local.strftime("%Z")  # CEST in summer, CET in winter
    utc_str = now_utc.strftime("%Y-%m-%d %H:%M")
    # Use English month for international parsability (Jarvis' prompt sprog
    # is mixed Danish/English; "May" parses the same regardless of language layer).
    local_date = local.strftime("%d. %B %Y")
    local_time = local.strftime("%H:%M")
    return (
        "⏰═══════════════════════════════════⏰\n"
        f"⏰ DANSK TID — {local_time} {tz_abbrev}, {local_date} ⏰\n"
        "⏰═══════════════════════════════════⏰\n"
        "Use PRECISELY this timestamp if you mention time/date in your answer.\n"
        "Don't guess — read above. It's your one true time reference."
    )
