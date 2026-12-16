"""In-flight run tracker for resume-after-interrupt.

When a visible run starts, we drop a small record on disk. When it
completes (success OR fail OR cancel), we clear it. If a record
survives to the next visible turn for the same session, the prompt
assembler surfaces it as: "Du blev afbrudt midt i: <excerpt>" so the
model can ask the user whether to continue or restart.

Without this, a service restart, browser crash, or unhandled exception
silently drops whatever Jarvis was working on — the user has no signal
to follow up, and Jarvis has no memory of the dropped task. The whole
agentic-parity stack is undermined when interrupted work just vanishes.

Pattern follows phase 0's state_store (atomic JSON file).
"""
from __future__ import annotations

import logging
import os
import fcntl
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from core.runtime import state_store

logger = logging.getLogger(__name__)

_STATE_KEY = "in_flight_runs"
_EXCERPT_LIMIT = 240
# A run that's been "in flight" for less than this is probably just still
# streaming on another worker, NOT actually interrupted. Avoid the false
# positive where the next user message races the previous run's finally
# block.
_MIN_AGE_TO_SURFACE_SECONDS = 90
_RESUME_WORDS = (
    "fortsæt", "fortsaet", "prøv igen", "prov igen", "igen", "go on",
    "continue", "resume", "samle op", "kør videre", "kor videre",
)
_RESTART_WORDS = (
    "start forfra", "ny opgave", "glem den", "drop den", "restart",
    "start over", "ignore previous", "glem det",
)

_TERMINAL_STATUSES = {"completed", "cancelled", "failed_terminal"}


class StaleRecoveryClaim(RuntimeError):
    """A superseded recovery generation attempted to mutate durable truth."""


@contextmanager
def _med_laas():
    """Serialize recovery-journal read/modify/write across API and runtime."""
    path = state_store._path(_STATE_KEY).with_suffix(".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


# ── Ejer-identitet (12/9-2026) ───────────────────────────────────────────────
# Hvorfor: api- og runtime-processen kører SAMME app (`apps.api.jarvis_api.app:app`)
# mod SAMME delte `in_flight_runs.json`. Uden en ejer på posten kunne den ene
# proses nedluknings-sweep stemple den andens aktive ture — målt på
# `visible-d1fa743d`, der stod `interrupted`/`api-nedlukning` kl. 17:39:47 mens
# den kørte videre og sluttede `completed` 17:43:08. Flaget målte «min proces
# lukker», ikke «dette run er dødt».


def _proc_start_ticks(pid: int) -> str | None:
    """Start-tid for ``pid`` (Linux: ``/proc/<pid>/stat`` felt 22).

    Tre udfald, og forskellen er hele pointen:
    ``None`` = processen findes ikke (bevis) · ``""`` = findes, men vi kunne
    ikke læse starttiden (et spørgsmål) · ellers selve start-tiden.

    Hvorfor ikke bare pid'en: Linux genbruger pid'er. Uden start-tiden kunne en
    post fra en død proces se ud som om den tilhørte en helt ny proces med samme
    pid — og så ville sweepen stemple en levende turs post, eller lade en ægte
    zombie ligge.
    """
    try:
        with open(f"/proc/{pid}/stat", "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return None
    except Exception:  # journal writes must survive optional role discovery failure
        return ""
    try:
        # ``comm`` (felt 2) kan indeholde både mellemrum og parenteser, så vi
        # splitter efter den SIDSTE ')'. Derefter starter felt 3 ved index 0 —
        # og felt 22 (starttime) er index 19.
        return data.rsplit(b")", 1)[1].split()[19].decode()
    except Exception:
        return ""


def current_owner() -> str:
    """Denne proces' identitet: ``<pid>:<starttime>``.

    Skrives på hver in-flight-post, så posten bærer HVEM der ejer den — ikke kun
    hvornår den blev skrevet.
    """
    pid = os.getpid()
    return f"{pid}:{_proc_start_ticks(pid) or ''}"


def _producer_process() -> str:
    """Stable service role for locating a run's process-local stream."""
    try:
        from core.services.central_xproc import process_role

        role = str(process_role() or "").strip().lower()
        return role if role in {"api", "runtime"} else ""
    except Exception:
        return ""


def owner_still_alive(owner: str) -> bool | None:
    """Kører den proces der ejer posten stadig?

    ``True`` = lever · ``False`` = væk · ``None`` = kunne ikke afgøres.
    ``None`` er ikke ``False``: en post vi ikke kan afgøre ejerskabet på må ikke
    stemples på et gæt.
    """
    if not owner:
        return None
    pid_str, _, start = str(owner).partition(":")
    try:
        pid = int(pid_str)
    except Exception:
        return None
    if pid <= 0:
        return None
    nuvaerende = _proc_start_ticks(pid)
    if nuvaerende is None:
        return False                    # processen findes ikke → ejeren er væk
    if nuvaerende == "":
        return None                     # findes måske — vi kunne ikke læse den
    if not start:
        return True                     # ingen starttid at sammenligne med
    return nuvaerende == start          # samme pid, NY starttid = genbrugt pid


def _load() -> dict[str, dict[str, Any]]:
    raw = state_store.load_json(_STATE_KEY, {})
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for k, v in raw.items():
        if isinstance(v, dict):
            out[str(k)] = v
    return out


def _save(records: dict[str, dict[str, Any]]) -> None:
    state_store.save_json_strict(_STATE_KEY, records)


#: Hvor længe en AFSLUTTET post bliver liggende. Journalen havde ingen
#: oprydning overhovedet, og det kostede: målt 20/9-2026 lå der 460 poster,
#: og 456 af dem var `completed`/`cancelled` — arbejde der for længst var
#: færdigt. Ingen læser dem: `claim_due_recovery` og `recovery_snapshot`
#: ser KUN på `recovering`/`running`. Filen var vokset til 521 KB på fire
#: dage, og hver eneste mutation læste og skrev den HELT.
#:
#: Et døgn er ikke et gæt: `session_boot_reconciler` bruger posterne til at
#: kende et run efter en genstart, og dens egen drift-grænse er seks timer.
#: Et døgn giver den fire gange den margin.
AFSLUTTET_OPBEVARING_S = 86400.0
_AFSLUTTEDE = ("completed", "cancelled", "failed_terminal")


def _ryd_afsluttede(records: dict[str, dict[str, Any]]) -> int:
    """Fjern afsluttede poster ældre end opbevaringen. Giver antallet fjernet.

    Kører inde i `_mutate`, altså under låsen og på den ordbog der er ved at
    blive skrevet — så oprydningen aldrig kan tabe en samtidig ændring.
    """
    graense = datetime.now(UTC) - timedelta(seconds=AFSLUTTET_OPBEVARING_S)
    doede = []
    for noegle, rec in records.items():
        if str(rec.get("status") or "") not in _AFSLUTTEDE:
            continue
        t = _parsed(rec.get("settled_at")) or _parsed(rec.get("started_at"))
        if t is not None and t < graense:
            doede.append(noegle)
    for noegle in doede:
        records.pop(noegle, None)
    return len(doede)


def _mutate(fn):
    with _med_laas():
        records = _load()
        result = fn(records)
        fjernet = _ryd_afsluttede(records)
        _save(records)
        if fjernet:
            logger.info("in_flight_runs: ryddede %d afsluttede poster", fjernet)
        return result


def _record_key(records: dict[str, dict[str, Any]], identity: str) -> str | None:
    value = str(identity or "")
    if value in records:
        return value
    for key, rec in records.items():
        if value in {str(rec.get("task_id") or ""), str(rec.get("run_id") or "")}:
            return key
    return None


def _family(records: dict[str, dict[str, Any]], key: str) -> list[str]:
    """``key`` og de poster der deler dens task_id eller run_id."""
    def ids(rec):
        return {str(rec.get("task_id") or ""), str(rec.get("run_id") or "")} - {""}

    mine = ids(records[key])
    return [key] + [k for k, r in records.items() if k != key and mine & ids(r)]


def _replay_uncommitted(rec: dict[str, Any]) -> bool:
    """Har posten gemt replay-evidens, hvis terminal endnu ikke er committet?"""
    replay = rec.get("stream_replay")
    return isinstance(replay, dict) and replay.get("terminal") is not True


def _defer_completion(records: dict[str, dict[str, Any]], key: str) -> bool:
    """Udskyd «completed», hvis et led i opgaven mangler sin gemte terminal."""
    open_keys = [
        k for k in _family(records, key)
        if str(records[k].get("status") or "") not in _TERMINAL_STATUSES
    ]
    from core.services.run_event_log import unpersisted_release

    missing = unpersisted_release({
        str(value) for k in open_keys
        for value in (k, records[k].get("task_id"), records[k].get("run_id")) if value
    })
    if missing and open_keys:
        from core.services.run_stream_replay_store import flag_release_missing

        # Markøren kan have fejlet ved release-tidspunktet: skriv den nu.
        flag_release_missing(records[key], *missing)
    if not any(_replay_uncommitted(records[k]) for k in open_keys):
        return False
    for k in open_keys:
        rec = records[k]
        rec["completion_pending"] = True
        # «running» uden recovery_owner: hverken dispatcher eller oprydning
        # tager den, så evidensen bliver liggende.
        rec["status"] = "running"
        rec["recovery_owner"] = ""
        rec["recovery_lease_until"] = ""
        rec["next_attempt_at"] = ""
    return True


def _promote_pending_completion(records: dict[str, dict[str, Any]], key: str) -> None:
    """Terminalen er gemt: frigiv den udskudte «completed» (inde i ``_mutate``)."""
    for k in _family(records, key):
        rec = records[k]
        if rec.pop("completion_pending", False):
            rec["status"] = "completed"
            rec["exit_reason"] = "completed"
            rec["settled_at"] = _iso()
            rec["notice_pending"] = False


def _iso(value: datetime | None = None) -> str:
    return (value or datetime.now(UTC)).isoformat()


def _parsed(value: object) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value or ""))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except Exception:
        return None


def _check_claim(
    rec: dict[str, Any], *, expected_generation: int | None, expected_owner: str,
) -> None:
    if expected_generation is not None and int(
        rec.get("recovery_generation") or 0
    ) != int(expected_generation):
        raise StaleRecoveryClaim("recovery generation was superseded")
    if expected_owner and str(rec.get("recovery_owner") or "") != str(expected_owner):
        raise StaleRecoveryClaim("recovery owner was superseded")


def mark_started(
    *,
    run_id: str,
    session_id: str | None,
    user_message: str,
    kind: str = "visible",
    provider: str = "",
    model: str = "",
    task_id: str = "",
    recovery_generation: int = 0,
    recovery_attempt: int = 0,
    recovery_limit: int = 3,
    approval_mode: str = "ask",
    thinking_mode: str = "think",
    tool_scope: str = "",
    surface: str = "",
    force_user_id: str = "",
    local_tool_exec: bool = False,
) -> None:
    """Record that a run is in flight. Keyed by run_id (unique).

    Side effect: clears any prior in_flight records for the same session.
    A new turn implies the previous turn finished (or won't finish) — keep
    only the most recent so the digest never sees zombies left behind by
    crashes, killed runs, or finally-blocks that didn't complete.

    ``kind`` (visible|autonomous|heartbeat, default visible), ``provider`` and
    ``model`` are additive, backward-compatible metadata: existing callers that
    omit them get the visible/empty defaults. The boot-reconciler uses them to
    describe which kinds of run were orphaned by a crash.

    ``owner_proc`` (12/9-2026) er denne proces' identitet (pid + starttid).
    Uden den kunne en nedluknings-sweep i én proces stemple en aktiv tur i en
    anden — begge services kører samme app mod samme delte fil. Poster uden
    feltet (ældre, eller skrevet af en test) falder tilbage til alders-filteret.
    """
    if not run_id:
        return
    sid = str(session_id or "")
    def change(records):
        # ARV AF KAEDEN. En genoptagelse stempler sit kaedenummer paa run_id
        # FOER koerslen journalfoerer sig selv (`stempl_genoptagelse`).
        # `start_visible_run` — den der kalder herind — har ingen
        # recovery-parametre og ville skrive 0 hen over stemplet. Saa talte
        # baade loftet i `claim_due_recovery` og dommen i
        # `visible_terminal_policy` forfra ved hvert led i kaeden.
        tidligere = records.get(str(run_id)) or {}
        kaede = max(int(recovery_attempt),
                    int(tidligere.get("recovery_attempt") or 0))
        slaegt = max(int(recovery_generation),
                     int(tidligere.get("recovery_generation") or 0))
        # RYDNING. Docstringen har altid lovet dette; koden gjorde det ikke.
        # Maalt 30/9-2026: 174 poster, 149 af dem paa ÉN samtale, i en fil paa
        # 287 kB som `_mutate` skriver HELT om under laasen ved hvert
        # fremskridts-stempel.
        #
        # Et ULAEST varsel overlever med vilje: det er den eneste besked om at
        # en opgave blev opgivet, og `recovery_snapshot` henter den netop paa
        # `failed_terminal` + `notice_pending`.
        if sid:
            doede = [
                noegle for noegle, rec in records.items()
                if noegle != str(run_id)
                and str(rec.get("session_id") or "") == sid
                and str(rec.get("status") or "") in _AFSLUTTEDE
                and not rec.get("notice_pending")
            ]
            for noegle in doede:
                records.pop(noegle, None)
        producer_process = _producer_process()
        if not producer_process:
            previous_role = str(tidligere.get("producer_process") or "")
            producer_process = previous_role if previous_role in {"api", "runtime"} else ""
        records[str(run_id)] = {
            # OPGAVENS id arves fra stemplet (14/10-2026). `start_visible_run`
            # kalder herind UDEN recovery-parametre, og uden arven skiftede
            # hvert led i kaeden identitet. Maalt i produktionen:
            # `detached-run visible-9ae8aafd fortsaetter opgave visible-9f31b94c`
            # — hvor `9f31b94c` selv var en fortsaettelse af `visible-ea72d19e`.
            # Er identiteten ny ved hvert led, er der ikke ÉN opgave men en
            # raekke af enkelte, og saa kan ingen taeller samle dem.
            "task_id": str(task_id or tidligere.get("task_id") or run_id),
            "run_id": str(run_id),
            "session_id": sid,
            "status": "running",
            "kind": str(kind or "visible"),
            "provider": str(provider or ""),
            "model": str(model or ""),
            "approval_mode": "trust" if approval_mode == "trust" else "ask",
            "thinking_mode": str(thinking_mode or "think"),
            "tool_scope": str(tool_scope or ""),
            "surface": str(surface or ""),
            "force_user_id": str(force_user_id or ""),
            "local_tool_exec": bool(local_tool_exec),
            "excerpt": (user_message or "")[:_EXCERPT_LIMIT],
            "original_request": str(user_message or ""),
            "started_at": _iso(),
            "last_progress_at": _iso(),
            "last_tool": "",
            "owner_proc": current_owner(),
            "producer_process": producer_process,
            "recovery_generation": max(0, slaegt),
            "recovery_attempt": max(0, kaede),
            "recovery_limit": max(0, int(recovery_limit)),
            "recovery_owner": "",
            "recovery_lease_until": "",
            "next_attempt_at": "",
            "notice_pending": False,
        }
    _mutate(change)


def stempl_genoptagelse(
    *,
    run_id: str,
    session_id: str = "",
    task_id: str = "",
    recovery_attempt: int = 0,
    recovery_generation: int = 0,
) -> None:
    """Skriv kaedenummeret paa en genoptagelse FOER den journalfoerer sig selv.

    `start_user_run_detached` kender kaeden — den staar i kravet den fik af
    `claim_due_recovery`. Men det er `start_visible_run` der kalder
    `mark_started`, og den har ingen recovery-parametre. Tallet naaede derfor
    kun en log-linje i `detached_run`, og hver genoptagelse registrerede sig som
    forsoeg 0.

    Maalt 30/9-2026 i én samtale: ti genoptagelser, ni af dem med
    `recovery_attempt=1`. Hvert led var altsaa sit eget foerste forsoeg, loftet
    paa tre blev aldrig naaet, og kaederne laa i forlaengelse af hinanden uden
    ende — tre af dem inden for 24 minutter.

    Stemplet er en HALV post. `mark_started` skriver den faerdig et oejeblik
    senere og arver tallet herfra.
    """
    if not run_id or int(recovery_attempt) <= 0:
        return

    def change(records):
        rec = records.get(str(run_id))
        if rec is None:
            rec = {
                "run_id": str(run_id),
                "task_id": str(task_id or run_id),
                "session_id": str(session_id or ""),
                "status": "running",
                "kind": "visible",
                "started_at": _iso(),
                "last_progress_at": _iso(),
                "owner_proc": current_owner(),
                "producer_process": _producer_process(),
                "notice_pending": False,
            }
            records[str(run_id)] = rec
        rec["recovery_attempt"] = max(0, int(recovery_attempt))
        rec["recovery_generation"] = max(0, int(recovery_generation))
        return True

    try:
        _mutate(change)
    except Exception:
        logger.warning("kunne ikke stemple genoptagelsen %s", run_id,
                       exc_info=True)


def aktiv_kaede_nr(session_id: str) -> int:
    """Hvilket forsoeg i raekken er samtalens NYESTE synlige koersel?

    Journalen er den eneste taeller der overlever et procesksifte: den synlige
    tur og den der genoptager den behoever ikke koere i samme proces.
    `auto_continuation._KAEDE` var en modul-dict, og dens skriver havde nul
    kaldere — se `kaede_nr` der.

    NYESTE, ikke stoerste. En helt ny brugertur journalfoerer sig med 0 og
    nulstiller dermed kaeden af sig selv, mens en gammel post der aldrig blev
    ryddet ikke kan forgifte den. Det bevarer den levetid det gamle register
    havde med vilje: et kaedetal maa ikke kunne blokere en fortsaettelse timer
    senere af en grund ingen kan se.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return 0
    kandidater = [
        rec for rec in _load().values()
        if str(rec.get("session_id") or "") == sid
        and str(rec.get("kind") or "visible") == "visible"
    ]
    if not kandidater:
        return 0
    nyeste = max(kandidater, key=lambda r: str(r.get("started_at") or ""))
    return max(0, int(nyeste.get("recovery_attempt") or 0))


def aktiv_kaede(session_id: str) -> tuple[int, str]:
    """Samtalens aktive kæde: ``(kaedenummer, opgavens id)`` for den NYESTE post.

    `aktiv_kaede_nr` giver kun TALLET. En starter der tager en forpligtelse op
    skal ogsaa kende OPGAVENS id — ellers skifter kæden navn ved hvert led, og
    saa er der ikke én opgave men en række af enkelte, som ingen tæller kan
    samle (målt 14/10-2026: `visible-9ae8aafd fortsaetter opgave
    visible-9f31b94c`, hvor `9f31b94c` selv var en fortsættelse).

    Samme udvælgelse som `aktiv_kaede_nr` — den NYESTE, ikke den største — saa
    de to kan ikke svare forskelligt om samme samtale.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return 0, ""
    kandidater = [
        rec for rec in _load().values()
        if str(rec.get("session_id") or "") == sid
        and str(rec.get("kind") or "visible") == "visible"
    ]
    if not kandidater:
        return 0, ""
    nyeste = max(kandidater, key=lambda r: str(r.get("started_at") or ""))
    kaede = max(0, int(nyeste.get("recovery_attempt") or 0))
    opgave = str(nyeste.get("task_id") or nyeste.get("run_id") or "")
    return kaede, opgave


def aktiv_kaede_for_opgave(session_id: str, task_id: str) -> int:
    """Hvor langt er DENNE opgaves kæde nået? 0 = ingen post for opgaven.

    `aktiv_kaede` svarer på «hvad er samtalens nyeste kæde». Det er det rigtige
    spørgsmål når vi ikke ved hvilken opgave vi står i — men det er det FORKERTE
    når vi gør. Målt 14/10-2026 (ChatGPT's anden indvending): opgave A stod på
    forsøg 2 i samtalen, opgave B blev vækket med sit EGET eksplicitte id — og
    arvede A's tal, `recovery_attempt=3`. Identiteten var rigtig, budgettet
    lånt, og loftet på tre kunne omgås ved at skifte opgave i samme samtale.

    Opslaget er derfor på OPGAVENS poster, ikke samtalens: nyeste post hvis
    `task_id` (eller `run_id`, for et led der endnu ikke har arvet et id) matcher.
    Er der ingen post for opgaven, er svaret 0 — et nyt led i en kæde vi ikke
    har set før, og så er ét forsøg det ærlige tal.
    """
    sid = str(session_id or "").strip()
    opgave = str(task_id or "").strip()
    if not sid or not opgave:
        return 0
    kandidater = [
        rec for rec in _load().values()
        if str(rec.get("session_id") or "") == sid
        and str(rec.get("kind") or "visible") == "visible"
        and opgave in {str(rec.get("task_id") or ""), str(rec.get("run_id") or "")}
    ]
    if not kandidater:
        return 0
    nyeste = max(kandidater, key=lambda r: str(r.get("started_at") or ""))
    return max(0, int(nyeste.get("recovery_attempt") or 0))


#: Origins der TAGER EN FORPLIGTELSE OP — i modsætning til dem der starter en
#: NY opgave. Maalt 14/10-2026 ved hvert kaldested i repoet:
#:
#:   recurring · scheduled · dream · heartbeat · session_spawn ·
#:   agent-completion · autonomous        → NYE opgaver
#:   wakeup · inbox · continuation        → løfter en forpligtelse der FINDES
#:
#: Uden denne skelnen stemplede et nyt run sin identitet fra samtalens nyeste
#: kæde — og en fælles SAMTALE blev læst som en fælles OPGAVE. Maalt: en
#: `recurring`-opgave der fyrede midt i en genoptagelses-kæde blev stemplet med
#: kaedens `task_id` og `recovery_attempt=3`. Det fjerner ikke
#: identitets-problemet, det vender det om: to uafhaengige opgaver med ÉN
#: identitet. (ChatGPT's indvending, 14/10-2026.)
_FORTSAETTELSES_ORIGINS = frozenset({"wakeup", "inbox", "continuation"})


def stempl_aktiv_kaede(*, run_id: str, session_id: str, origin: str = "",
                       task_id: str = "") -> bool:
    """Stempl samtalens aktive kæde paa et nyt run. True = der blev stemplet.

    Kaldt af ALLE run-startere (14/10-2026). Foer stemplede kun `detached_run`
    — genoptagelses-dispatcherens ene vej — saa en fortsaettelse der blev
    startet ad en anden vej (`living_executive`, `wakeup_dispatcher`,
    `inbox_idle_waker`) fik en FRISK post paa forsoeg 0. Hvert led var sit eget
    foerste forsoeg, og loftet paa tre kunne pr. konstruktion ikke naas.

    ``origin`` er ikke pynt — den er det ENESTE signal der skelner en
    fortsaettelse fra en ny opgave i samme samtale. En samtale er ikke en
    forpligtelse: en `recurring`-paamindelse der fyrer midt i en kaede er et
    FRISKT arbejde, og gav vi den kaedens id, delte to opgaver identitet. Er
    oprindelsen ikke en der tager en forpligtelse op, røres posten ikke.

    Er kæden 0, er der ingen aktiv kæde: posten er en frisk opgave, og vi rører
    den ikke. Det er den almindelige brugertur (som nulstiller kæden ved at
    journalfoere sig med 0) og enhver opgave i en samtale uden historik.

    Er kæden > 0 OG oprindelsen tager en forpligtelse op, er samtalens arbejde
    midt i en genoptagelses-sekvens, og runnet er et LED i den. Det arver baade
    opgavens id og kæden + 1.

    Self-safe: kan stemplet ikke skrives, starter runnet alligevel. Et manglende
    stempel giver den gamle fejl (et led for meget), ikke en død kørsel — og
    den er at foretrække frem for at give to opgaver samme identitet.
    """
    if not run_id:
        return False
    # EKSPLICIT OPGAVE-ID (14/10-2026). Bærer kalderen det, VED vi hvilken
    # forpligtelse runnet hører til — og origin-gaten nedenfor degraderes fra
    # «det eneste signal» til en FALLBACK for de kaldesteder der ikke kan svare.
    # Det er hele pointen: `source_id → task_id → claim → run_id → outcome`.
    # En `wakeup` eller en inbox-post KAN være en fortsættelse, men den kan også
    # være helt nyt arbejde — origin alene kan ikke afgøre det, og gættede vi,
    # gav vi to opgaver samme identitet (målt: en `recurring`-opgave arvede en
    # kædes `task_id` og `recovery_attempt=3`).
    eksplicit = str(task_id or "").strip()
    if not eksplicit and str(origin or "").strip() not in _FORTSAETTELSES_ORIGINS:
        return False
    try:
        if eksplicit:
            # OPGAVENS EGEN KÆDE (14/10-2026). Er id'et kendt, er samtalens
            # nyeste post det FORKERTE sted at hente tallet: en anden opgave i
            # samme samtale ville laane sit budget ud (målt: B arvede A's
            # `recovery_attempt=3`). Vi slaar op på opgavens egne poster.
            kaede = aktiv_kaede_for_opgave(session_id, eksplicit)
            opgave = eksplicit
        else:
            kaede, opgave = aktiv_kaede(session_id)
            if kaede <= 0:
                return False
        # Tallet er stadig et bedste bud naar journalen ikke kan svare: vi VED
        # opgaven (eksplicit), men ikke hvor langt kæden er nået. Er den 0, er
        # dette i det mindste ét forsøg brugt — runnet ER en fortsættelse.
        stempl_genoptagelse(
            run_id=run_id,
            session_id=str(session_id or ""),
            task_id=eksplicit or opgave,
            recovery_attempt=(kaede + 1) if kaede > 0 else 1,
            recovery_generation=0,
        )
        return True
    except Exception:  # noqa: BLE001 — self-safe: et manglende stempel maa ikke dræbe runnet
        logger.warning("kunne ikke stemple den aktive kaede paa %s", run_id,
                       exc_info=True)
        return False


def _genoptagelse_opbrugt(rec: dict[str, Any]) -> bool:
    """Er genoptagelses-budgettet brugt op? Saa er posten OPGIVET, ikke i gang.

    Samme regel som `visible_terminal_policy.decide_terminal` og
    `claim_due_recovery` bruger — men de to skriver aldrig status-feltet om,
    saa `recovering` blev staaende som et loefte der ikke kunne holdes.
    """
    if str(rec.get("status") or "") != "recovering":
        return False
    return int(rec.get("recovery_attempt") or 0) >= max(
        0, int(rec.get("recovery_limit") or 3)
    )


def recovery_snapshot(session_id: str) -> dict[str, Any] | None:
    """Hvad er der at genoptage for DENNE samtale? `None` = ingenting.

    Opgave 7 (17/9-2026): en klient der kommer tilbage efter en genstart
    spurgte den proces-lokale hændelseslog, og den er tom efter en genstart.
    «Tom log» blev læst som «turen er færdig» — mens journalen på disken
    stadig havde en opgave der var på vej til at blive taget op igen.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return None
    # `failed_terminal` ER med — men kun saa laenge den har et ulaest varsel.
    # Uden den ville en opgave der loeb toer (eller hvis genoptagelses-vindue
    # udloeb) bare FORSVINDE fra klienten: indikatoren slukkede, og han fik
    # aldrig at vide at hans spoergsmaal blev opgivet. Varslet fjernes naedenfor
    # naar det er hentet, saa det siges praecis en gang.
    kandidater = [
        rec for rec in _load().values()
        if str(rec.get("session_id") or "") == sid
        and str(rec.get("kind") or "visible") == "visible"
        and not rec.get("wake_kind")   # en agent-vaekning er ikke en afbrudt opgave
        and (
            str(rec.get("status") or "") in {"recovering", "running"}
            or (str(rec.get("status") or "") == "failed_terminal"
                and bool(rec.get("notice_pending")))
        )
    ]
    if not kandidater:
        return None
    # 3/10-2026: et `recovering`-run hvis genoptagelses-budget er BRUGT OP er
    # ikke «i gang» — det er opgivet. Policy-laget ved det allerede
    # (`visible_terminal_policy.decide_terminal`: forsoeg >= loft →
    # FAILED_TERMINAL), og dispatcheren goer det samme naar vinduet udloeber
    # (se `claim_due_recovery`). Men status-feltet blev staaende som
    # `recovering`, og DETTE lag laeste det som «der er noget at genoptage» —
    # for evigt, med loeftet «checkpointet er bevaret til genoptagelse».
    #
    # Maalt 3/10-2026: 13 poster i én samtale, alle `shutdown` 3/3. Banneret
    # stod over composeren ved HVER afsluttet tur, fordi klienten spoerger
    # igen hver gang en tur slutter — og `_kvitter_varsel` kun ramte
    # `failed_terminal`, saa en `recovering`-post blev aldrig brugt op.
    # Vi lukker dem nu: saa kvitteres de, og `_ryd_afsluttede` rydder dem.
    opbrugte = [r for r in kandidater if _genoptagelse_opbrugt(r)]
    if opbrugte:
        # Én begivenhed (typisk én genstart), ikke tretten. Kun den nyeste faar
        # ordet; resten lukkes tavst. Han fik «runtime genstarter» da det skete,
        # og et banner pr. draebt forsoeg er stoj — ikke et svar.
        nyeste_opbrugte = max(
            opbrugte,
            key=lambda r: str(r.get("settled_at") or r.get("started_at") or ""),
        )
        for _rec in opbrugte:
            rid = str(_rec.get("run_id") or _rec.get("task_id") or "")
            try:
                settle_terminal(
                    rid,
                    status="failed_terminal",
                    reason="genoptagelses-forsoegene-opbrugt",
                )
            except Exception:
                logger.warning(
                    "kunne ikke lukke en opbrugt genoptagelse %s", rid,
                    exc_info=True,
                )
            # Kopien skal matche filen: `settle_terminal` skrev den nye
            # `exit_reason`, og beskeden laeses fra KOPIEN. Glemmer jeg det,
            # lover `recovery_notice` genoptagelse paa grund af den GAMLE
            # grund («shutdown») — praecis den fejl testen fandt.
            _rec["status"] = "failed_terminal"
            _rec["exit_reason"] = "genoptagelses-forsoegene-opbrugt"
            _rec["notice_pending"] = _rec is nyeste_opbrugte
            if _rec is not nyeste_opbrugte:
                _kvitter_varsel(rid)
    # Den nyeste først: en samtale kan have en gammel post der aldrig blev ryddet.
    rec = max(kandidater, key=lambda r: str(r.get("settled_at") or r.get("started_at") or ""))
    status = str(rec.get("status") or "")
    if status == "running" and not rec.get("recovery_owner"):
        return None            # en helt almindelig kørende tur — intet at genoptage
    grund = str(rec.get("exit_reason") or rec.get("interruption_reason") or "")
    from core.services.visible_terminal_policy import recovery_notice
    svar = {
        "task_id": str(rec.get("task_id") or rec.get("run_id") or ""),
        "run_id": str(rec.get("run_id") or ""),
        "state": status,
        "reason": grund,
        "recovery_attempt": int(rec.get("recovery_attempt") or 0),
        "recovery_limit": int(rec.get("recovery_limit") or 3),
        # Kun det brugeren må se: hans egen anmodning, ikke intern tilstand.
        "checkpoint_summary": str(rec.get("summary") or rec.get("excerpt") or "")[:400],
        "notice": recovery_notice(grund or "unknown", continuing=status != "failed_terminal"),
    }
    if status == "failed_terminal":
        _kvitter_varsel(str(rec.get("task_id") or rec.get("run_id") or ""))
    return svar


def _kvitter_varsel(task_id: str) -> None:
    """Varslet er hentet — sig det ikke igen.

    Uden kvitteringen ville et opgivet run staa som «afbrudt» i klienten indtil
    posten blev ryddet (et doegn), og det ville ligne noget der stadig skete.
    """
    if not task_id:
        return

    def change(records):
        key = _record_key(records, task_id)
        if key is None:
            return False
        records[key]["notice_pending"] = False
        return True
    try:
        _mutate(change)
    except Exception:
        logger.warning("kunne ikke kvittere for genoptagelses-varslet %s",
                       task_id, exc_info=True)


def queue_steer(run_id: str, text: str) -> bool:
    """Gem en brugerbesked der ikke kunne leveres til en kørende tur.

    Opgave 5 (17/9-2026): skrev brugeren mens turen var ved at dø, forsvandt
    beskeden. Den hørte til opgaven, ikke til segmentet — så den lægges i
    opgavens post og følger med ind i fortsættelsen.
    """
    besked = str(text or "").strip()
    if not run_id or not besked:
        return False

    def change(records):
        key = _record_key(records, run_id)
        if key is None:
            return False
        koe = list(records[key].get("pending_steers") or [])
        if besked in koe:
            return True            # samme besked to gange er én besked
        koe.append(besked[:2000])
        records[key]["pending_steers"] = koe[-10:]
        records[key]["last_progress_at"] = _iso()
        return True

    return bool(_mutate(change))


def mark_tool(run_id: str, tool_name: str) -> None:
    """Update the last-tool-attempted hint for an in-flight run."""
    if not run_id or not tool_name:
        return
    def change(records):
        key = _record_key(records, run_id)
        if key is not None:
            records[key]["last_tool"] = str(tool_name)[:80]
            records[key]["last_progress_at"] = _iso()
    _mutate(change)
    # Side-task heartbeat is runtime-owned: the model does not need to
    # remember a second status call for every tool step.
    try:
        from core.services.side_tasks import record_run_progress
        record_run_progress(run_id, current_step=f"tool:{str(tool_name)[:120]}")
    except Exception:
        logger.debug("kunne ikke spejle side-task-progress for %s", run_id,
                     exc_info=True)


def mark_completed(run_id: str) -> None:
    """Clear an in-flight record on success/fail/cancel — all the same to us;
    only *unresolved* records should reach the next prompt build."""
    if not run_id:
        return
    def change(records):
        key = _record_key(records, run_id)
        if key is not None and not _defer_completion(records, key):
            records.pop(key, None)
    _mutate(change)


def mark_interrupted(run_id: str, *, reason: str = "", summary: str = "") -> None:
    """Keep an in-flight record as a resumable interrupted run."""
    if not run_id:
        return
    def change(records):
        key = _record_key(records, run_id)
        if key is None or records[key].get("completion_pending"):
            return
        rec = records[key]
        rec["status"] = "interrupted"
        rec["interruption_reason"] = str(reason or "")[:120]
        rec["interruption_summary"] = str(summary or "")[:240]
        now = _iso()
        rec.setdefault("first_interrupted_at", rec.get("interrupted_at") or now)
        rec["interrupted_at"] = now
    _mutate(change)


def settle_recovering(
    run_id: str,
    *,
    reason: str,
    summary: str = "",
    checkpoint_ref: str = "",
    recovery_limit: int = 3,
    expected_generation: int | None = None,
    expected_owner: str = "",
    final_synthesis_pending: bool = False,
) -> dict[str, Any]:
    """Durably make a run claimable without erasing its task identity."""
    def change(records):
        key = _record_key(records, run_id)
        if key is None:
            raise KeyError(f"unknown in-flight run: {run_id}")
        rec = records[key]
        _check_claim(
            rec,
            expected_generation=expected_generation,
            expected_owner=expected_owner,
        )
        if str(rec.get("status") or "") in _TERMINAL_STATUSES or rec.get("completion_pending"):
            return dict(rec)
        now = _iso()
        rec.setdefault("task_id", str(rec.get("run_id") or key))
        rec["status"] = "recovering"
        rec["exit_reason"] = str(reason or "unknown")[:160]
        rec["interruption_reason"] = rec["exit_reason"]
        rec["interruption_summary"] = str(summary or reason or "")[:500]
        rec["checkpoint_ref"] = str(checkpoint_ref or rec.get("checkpoint_ref") or "")
        rec["recovery_limit"] = max(0, int(recovery_limit))
        rec.setdefault("recovery_attempt", 0)
        rec.setdefault("recovery_generation", 0)
        rec.setdefault("first_interrupted_at", rec.get("interrupted_at") or now)
        rec["settled_at"] = now
        rec["interrupted_at"] = now
        rec["notice_pending"] = True
        rec["final_synthesis_pending"] = bool(final_synthesis_pending)
        rec["recovery_owner"] = ""
        rec["recovery_lease_until"] = ""
        # Et nyt doedt segment = en ny serie udskydelser. Uden nulstillingen
        # ville en opgave der EN gang ventede laenge paa en optaget samtale
        # arve den lange ventetid resten af sit liv.
        rec["recovery_deferrals"] = 0
        rec.setdefault("next_attempt_at", "")
        return dict(rec)
    return _mutate(change)


def get_record(identity: str) -> dict[str, Any] | None:
    """Return a copy of one task/run record without changing ownership."""
    records = _load()
    key = _record_key(records, identity)
    return dict(records[key]) if key is not None else None


def settle_waiting(run_id: str, *, reason: str) -> dict[str, Any]:
    """Persist a user/approval wait without making the task dispatchable."""
    def change(records):
        key = _record_key(records, run_id)
        if key is None:
            raise KeyError(f"unknown in-flight run: {run_id}")
        rec = records[key]
        rec.setdefault("task_id", str(rec.get("run_id") or key))
        rec["status"] = "waiting_for_user"
        rec["exit_reason"] = str(reason or "waiting_for_user")[:160]
        rec["settled_at"] = _iso()
        rec["recovery_owner"] = ""
        rec["recovery_lease_until"] = ""
        rec["notice_pending"] = True
        return dict(rec)
    return _mutate(change)


def settle_terminal(
    run_id: str,
    *,
    status: str,
    reason: str = "",
    expected_generation: int | None = None,
    expected_owner: str = "",
) -> dict[str, Any] | None:
    """Persist a genuine terminal state and revoke every recovery claim."""
    normalized = str(status or "")
    if normalized not in _TERMINAL_STATUSES:
        raise ValueError(f"invalid terminal status: {normalized}")

    def change(records):
        key = _record_key(records, run_id)
        if key is None:
            return None
        rec = records[key]
        _check_claim(
            rec,
            expected_generation=expected_generation,
            expected_owner=expected_owner,
        )
        rec.setdefault("task_id", str(rec.get("run_id") or key))
        if normalized == "completed" and _defer_completion(records, key):
            logger.warning("in_flight_runs: completed udskudt for %s — terminal "
                           "replay er ikke gemt", key[:24])
            return dict(rec)
        rec.pop("completion_pending", None)
        rec["status"] = normalized
        rec["exit_reason"] = str(reason or normalized)[:160]
        rec["settled_at"] = _iso()
        rec["recovery_owner"] = ""
        rec["recovery_lease_until"] = ""
        rec["next_attempt_at"] = ""
        # VARSLET KRAEVER EN MODTAGER (28/10-2026). `recovery_snapshot` er den
        # eneste laeser, og den filtrerer `kind != "visible"` fra — en autonom
        # post kunne derfor baere et varsel som ALDRIG blev hentet. Posten blev
        # holdt i live af `not rec.get("notice_pending")` i rydningen og
        # forsvandt foerst ved 24-timers-graensen, uden at nogen fik besked.
        # Maalt: tre autonome poster fra 26.-27/10 stod saadan.
        # Et varsel uden modtager er ikke en besked, det er en laas.
        rec["notice_pending"] = (
            normalized == "failed_terminal"
            and str(rec.get("kind") or "visible") == "visible"
        )

        # SOESKENDE-SWEEP (14/10-2026). Maalt: en genoptagelse opretter sin EGEN
        # post — `mark_started(run_id=<nyt>, task_id=<opgavens>)` — saa kaeden
        # har to poster for ÉN opgave. `_record_key` vaelger den EKSAKTE noegle
        # foerst, saa et drop paa opgavens id lukkede originalen og efterlod
        # genoptagelsen som `running`. Den blev staaende: `running` er hverken
        # terminal (saa `_ryd_afsluttede` springer den over) eller doed (saa
        # `mark_started`s rydning springer den over). Maalt 14/10-2026:
        # `visible-1ade5e96` (task_id = `visible-b39af970`) stod `running` i et
        # kvarter, gav 404 i klienten og holdt en steer fanget i `pending_steers`.
        #
        # En opgave er ÉN opgave, uanset hvor mange led kaeden har. Lukkes den,
        # lukkes hvert ikke-terminalt led der deler dens task_id eller run_id.
        # `notice_pending=False` med vilje: den primaere post baerer varslet, og
        # et soeskende maa ikke give Bjørn en dublet.
        faelles = {str(rec.get("task_id") or ""), str(rec.get("run_id") or "")} - {""}
        for soester_noegle, soester in list(records.items()):
            if soester_noegle == key:
                continue
            if str(soester.get("status") or "") in _TERMINAL_STATUSES:
                continue
            if not (faelles & {str(soester.get("task_id") or ""),
                              str(soester.get("run_id") or "")}):
                continue
            soester.setdefault("task_id", str(soester.get("run_id") or soester_noegle))
            soester.pop("completion_pending", None)
            soester["status"] = normalized
            soester["exit_reason"] = (
                f"soeskende lukket med {key[:24]}: {str(reason or normalized)[:90]}"
            )[:160]
            soester["settled_at"] = _iso()
            soester["recovery_owner"] = ""
            soester["recovery_lease_until"] = ""
            soester["next_attempt_at"] = ""
            soester["notice_pending"] = False
            logger.info(
                "in_flight_runs: lukkede soeskende-post %s — deler task_id med %s",
                soester_noegle[:24], key[:24])
        return dict(rec)
    return _mutate(change)


def claim_due_recovery(
    *,
    owner: str,
    lease_seconds: float = 120.0,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Atomically claim one due visible recovery task."""
    from core.services.visible_terminal_policy import is_non_retryable_recovery_reason

    instant = now or datetime.now(UTC)

    def change(records):
        candidates: list[tuple[str, dict[str, Any]]] = []
        udloebne: list[str] = []
        for key, rec in records.items():
            status = str(rec.get("status") or "")
            # `genoptagelig` skiller «kommer ind i loekken» fra «kan tages».
            # En `interrupted`-post skal ALDERS-VURDERES (se udloebs-blokken
            # nedenfor), men den er ikke en genoptagelses-kandidat: den vej gaar
            # gennem `settle_recovering`, ikke herfra. (14/10-2026.)
            genoptagelig = False
            if status == "recovering":
                genoptagelig = True
            elif status == "running" and rec.get("recovery_owner"):
                lease = _parsed(rec.get("recovery_lease_until"))
                if lease is not None and lease > instant:
                    continue
                genoptagelig = True
            elif status == "interrupted":
                pass          # kun alders-vurdering — aldrig kandidat
            else:
                continue
            # FOR GAMMEL TIL AT GENOPTAGE. Hidtil var der ingen aldersgraense
            # her overhovedet — kun `interrupted_for_session` havde en. Det
            # gjorde ikke noget saa laenge et taellefejl braendte budgettet paa
            # halvandet minut (se `release_recovery_claim`), for saa stoppede
            # opgaven af sig selv. Naar udskydelser ikke laengere koster et
            # forsoeg, kan en post vente i dagevis — og en fortsaettelse af et
            # spoergsmaal fra i forgaars er ikke hjaelp, den er stoej i en
            # samtale der for laengst er gaaet videre.
            #
            # 30/9-2026: tjekket laa EFTER kind-filteret, saa vinduet saa kun
            # den synlige lane. Og `_ryd_afsluttede` tager kun `_AFSLUTTEDE`,
            # hvori `recovering` ikke staar. En AUTONOM post der naaede
            # `recovering` var derfor dobbelt uudslettelig: den kunne hverken
            # genoptages eller udloebe. Maalt: én fra 29/9 kl. 14:38 stod der
            # stadig et doegn senere, med et ulaest varsel ingen kunne naa.
            #
            # Vinduet gaelder nu ALLE slags. Selve genoptagelsen — og alt
            # nedenfor — er stadig kun den synlige lanes.
            settled = _parsed(rec.get("settled_at")) or _parsed(rec.get("interrupted_at"))
            if settled is not None and (
                instant - settled
            ).total_seconds() > GENOPTAGELSES_VINDUE_TIMER * 3600.0:
                udloebne.append(key)
                continue
            # 14/10-2026: `interrupted` naaede ALDRIG hertil foer. Den faldt i
            # `else: continue` foer alders-tjekket, og `interrupted` staar ikke
            # i `_AFSLUTTEDE`, saa aldersfejningen tog den heller ikke. Maalt:
            # 12 autonome `interrupted`-poster, op til 70 timer gamle, som
            # hverken kunne genoptages eller udloebe. Nu faar de deres dom her,
            # og falder ud lige efter — de genoptages stadig aldrig.
            if not genoptagelig:
                continue
            if str(rec.get("kind") or "visible") != "visible":
                continue
            # Den ydre detached stream har sit eget run-id og kan efterlade en
            # halv recovery-post uden original_request. At genoptage den ville
            # starte en betalt model med kun "Fortsæt hvor du slap." som opgave.
            if not any(str(rec.get(field) or "").strip() for field in (
                "original_request", "user_message", "original_message", "excerpt",
            )):
                rec["status"] = "failed_terminal"
                rec["exit_reason"] = "recovery-original-request-missing"
                rec["settled_at"] = instant.isoformat()
                rec["recovery_owner"] = ""
                rec["recovery_lease_until"] = ""
                rec["next_attempt_at"] = ""
                rec["notice_pending"] = False
                continue
            if is_non_retryable_recovery_reason(rec.get("exit_reason")):
                rec["status"] = "failed_terminal"
                rec["settled_at"] = instant.isoformat()
                rec["recovery_owner"] = ""
                rec["recovery_lease_until"] = ""
                rec["next_attempt_at"] = ""
                rec["notice_pending"] = True
                continue
            due = _parsed(rec.get("next_attempt_at"))
            if due is not None and due > instant:
                continue
            exhausted = int(rec.get("recovery_attempt") or 0) >= int(
                rec.get("recovery_limit") or 3)
            if exhausted and not bool(rec.get("final_synthesis_pending")):
                continue
            candidates.append((key, rec))
        # De udloebne afregnes HER, i samme mutation. Sprang vi dem bare over,
        # ville de ligge som `recovering` for evigt og se genoptagelige ud.
        for key in udloebne:
            gammel = records[key]
            gammel["status"] = "failed_terminal"
            gammel["exit_reason"] = "genoptagelses-vinduet udloeb"
            gammel["settled_at"] = instant.isoformat()
            gammel["recovery_owner"] = ""
            gammel["recovery_lease_until"] = ""
            gammel["next_attempt_at"] = ""
            gammel["final_synthesis_pending"] = False
            # Kun den synlige lane kan hente varselet (se `settle_terminal`).
            gammel["notice_pending"] = (
                str(gammel.get("kind") or "visible") == "visible")
        if not candidates:
            return None
        key, rec = min(
            candidates,
            key=lambda item: str(
                item[1].get("settled_at") or item[1].get("started_at") or ""
            ),
        )
        rec.setdefault("task_id", str(rec.get("run_id") or key))
        # Ejer-stemplet FØR kravet. Kravet overskriver `recovery_owner`, og en
        # udskydelse skal kunne give posten tilbage til den ejer der STOD der
        # (se `release_recovery_claim`). Uden stemplet blev ejerskabet ryddet,
        # og en kørsel der VAR startet kunne ikke afregne. (Målt 25/9-2026.)
        rec["recovery_prev_owner"] = str(rec.get("recovery_owner") or "")
        rec["status"] = "running"
        rec["recovery_generation"] = int(rec.get("recovery_generation") or 0) + 1
        rec["recovery_attempt"] = int(rec.get("recovery_attempt") or 0) + 1
        rec["recovery_owner"] = str(owner)
        rec["owner_proc"] = str(owner)
        rec["recovery_claimed_at"] = instant.isoformat()
        rec["recovery_lease_until"] = (
            instant + timedelta(seconds=max(1.0, float(lease_seconds)))
        ).isoformat()
        rec["next_attempt_at"] = ""
        rec["recovery_mode"] = (
            "final_synthesis" if rec.get("final_synthesis_pending") else "continue"
        )
        rec["final_synthesis_pending"] = False
        return dict(rec)
    return _mutate(change)


def renew_recovery_lease(
    task_id: str,
    generation: int,
    *,
    owner: str,
    lease_seconds: float = 120.0,
    now: datetime | None = None,
) -> bool:
    instant = now or datetime.now(UTC)

    def change(records):
        key = _record_key(records, task_id)
        if key is None:
            return False
        rec = records[key]
        if (
            str(rec.get("recovery_owner") or "") != str(owner)
            or int(rec.get("recovery_generation") or 0) != int(generation)
            or str(rec.get("status") or "") != "running"
        ):
            return False
        rec["recovery_lease_until"] = (
            instant + timedelta(seconds=max(1.0, float(lease_seconds)))
        ).isoformat()
        rec["last_progress_at"] = instant.isoformat()
        return True
    return bool(_mutate(change))


def release_recovery_claim(
    task_id: str,
    generation: int,
    *,
    owner: str,
    reason: str,
    retry_after_s: float,
    attempted: bool = True,
    now: datetime | None = None,
) -> bool:
    """Giv kravet tilbage.

    ``attempted=False`` betyder: der blev ALDRIG forsoegt en start. Saa rulles
    forsoegstaelleren, GENERATIONEN, ejerskabet og retten til en slutrunde
    tilbage, for kravet var et opslag, ikke et forsoeg.

    Hvorfor det skel findes: `claim_due_recovery` er noedt til at TAGE kravet
    for overhovedet at kunne se hvilken samtale opgaven hoerer til, og den
    taeller et forsoeg i samme mutation. Dispatcheren opdager foerst BAGEFTER
    at samtalen har et levende run, og udskyder. Maalt 24/9-2026 paa CT105 stod
    12 poster som `recovering` med ``recovery_attempt=3``, ``recovery_limit=3``
    og ``exit_reason="samtalen har et levende run"`` — alle tolv, og ikke EN af
    dem var nogensinde blevet startet. Tre udskydelser a 30 sekunder braendte
    hele budgettet paa halvandet minuts optaget samtale, og bagefter sprang
    `claim_due_recovery` posten over for evigt.

    En start der bliver FORSOEGT og fejler taeller stadig — ellers ville en
    permanent brudt start proeve i det uendelige.
    """
    instant = now or datetime.now(UTC)

    def change(records):
        key = _record_key(records, task_id)
        if key is None:
            return False
        rec = records[key]
        if (
            str(rec.get("recovery_owner") or "") != str(owner)
            or int(rec.get("recovery_generation") or 0) != int(generation)
        ):
            return False
        rec["status"] = "recovering"
        rec["exit_reason"] = str(reason or "recovery-dispatch-failed")[:160]
        rec["recovery_owner"] = ""
        rec["recovery_lease_until"] = ""
        if not attempted:
            rec["recovery_attempt"] = max(0, int(rec.get("recovery_attempt") or 0) - 1)
            # GENERATIONEN OG EJERSKABET RULLES TILBAGE MED. Et opslag er ikke
            # en ny identitet: kravet tog generationen for at kunne SE samtalen,
            # og uden tilbagerulningen steg den for hvert opslag.
            #
            # Maalt 25/9-2026 i journalen: `visible-d9ab73c5` stod med
            # `recovery_generation=10`, `recovery_attempt=1` og 9 udskydelser —
            # 10 = 1 forsoeg + 9 opslag. Samme aritmetik paa tre andre poster.
            #
            # Konsekvensen var ikke kosmetisk. Den koersel der FAKTISK var
            # startet afregnede med den generation den blev startet med;
            # `_check_claim` kastede StaleRecoveryClaim, `_afregn_genoptaget_run`
            # slugte den som en advarsel — og opgaven blev ALDRIG lukket. Den
            # faldt tilbage til forfald, blev udskudt igen, og rundgangen
            # gentog sig. Det er «genoptagelsen braekker sig».
            rec["recovery_generation"] = max(
                0, int(rec.get("recovery_generation") or 0) - 1)
            rec["recovery_owner"] = str(rec.get("recovery_prev_owner") or "")
            rec["recovery_prev_owner"] = ""
            # Kravet ryddede flaget da det satte `recovery_mode`. Naar intet
            # blev startet, skal retten til slutrunden tilbage — ellers svarer
            # han aldrig paa det han naaede.
            if str(rec.get("recovery_mode") or "") == "final_synthesis":
                rec["final_synthesis_pending"] = True
            rec["recovery_deferrals"] = int(rec.get("recovery_deferrals") or 0) + 1
        if attempted and int(rec.get("recovery_attempt") or 0) >= int(
            rec.get("recovery_limit") or 3
        ) and not bool(rec.get("final_synthesis_pending")):
            rec["status"] = "failed_terminal"
            rec["settled_at"] = instant.isoformat()
            rec["next_attempt_at"] = ""
            # Kun den synlige lane kan hente varselet (se `settle_terminal`).
            rec["notice_pending"] = (
                str(rec.get("kind") or "visible") == "visible")
            return True
        rec["next_attempt_at"] = (
            instant + timedelta(seconds=max(0.0, float(retry_after_s)))
        ).isoformat()
        rec["notice_pending"] = True
        return True
    return bool(_mutate(change))


# En afbrudt tur er en genoptagelses-kandidat i timer, ikke i uger. FOER havde
# `interrupted_for_session` INGEN aldersgraense: den returnerede den nyeste
# `interrupted`-post for en session for evigt, og baade `resume_context` og selve
# prompt-teksten («du blev afbrudt») hang paa den. En post der aldrig aeldes ville
# altsaa blive tilbudt som genoptagelse i det uendelige. (Jarvis' fund, 11/9-2026.)
GENOPTAGELSES_VINDUE_TIMER = 24.0


def _friskere_end(rec: dict[str, Any], graense: datetime) -> bool:
    """Er posten ung nok til at vaere en genoptagelses-kandidat?

    Bruger `interrupted_at` naar den findes, ellers `started_at`. Kan tiden
    ikke laeses, svarer vi True: en post vi ikke kan datere maa ikke forsvinde
    tavst — fravaer af tidsstempel er ikke bevis for aelde.
    """
    ulaeselige: list[str] = []
    for felt in ("interrupted_at", "started_at"):
        raa = str(rec.get(felt) or "").strip()
        if not raa:
            continue
        try:
            t = datetime.fromisoformat(raa)
        except Exception:
            ulaeselige.append(f"{felt}={raa!r}")
            continue
        if t.tzinfo is None:
            t = t.replace(tzinfo=UTC)
        return t >= graense
    # Retningen er rigtig — vi bevarer frem for at smide vaek — men den maa
    # ikke vaere TAVS. Var der et tidsstempel som `fromisoformat` ikke kunne
    # laese, er posten en evighedskandidat, og ingen ville opdage det.
    # `mark_interrupted` skriver altid `interrupted_at`, saa dette er den
    # defensive gren: rammer den, er der sket noget med formatet.
    # (Jarvis' indvending, 11/9-2026.)
    if ulaeselige:
        logger.warning(
            "in-flight-post kunne ikke dateres — beholdes som "
            "genoptagelses-kandidat uden aldersgraense: run=%s session=%s %s",
            rec.get("run_id", "?"), rec.get("session_id", "?"),
            " ".join(ulaeselige))
    return True


def interrupted_for_session(session_id: str | None) -> dict[str, Any] | None:
    """Return the most recent in-flight record for this session, or None.

    "Most recent" matters because a brief race during normal completion can
    leave a stale record momentarily; the freshest one is the most likely
    candidate for "this is what I was doing".

    Samme to værn som `stopped_for_session` (4/12-2026):
    1. Kun ``kind == "visible"`` (eller tom/legacy): autonome runs har ingen
       recovery-dispatcher og stemples ``interrupted`` ved nedlukning i delte
       sessioner (``chat-nexus-peer``, ``auto-work-*``). Uden filteret forgiftede
       én afbrudt vækning alle efterfølgende uafhængige runs i 24 timer med
       ``resume_context=True`` (max_rounds 45→18, max_empty 20→10) — målt som
       årsagen bag 5/6 ``looped``-runs 3/12-2026 og 3/3 2/12-2026.
    2. Er en nyere synlig tur allerede afsluttet (``_EFTER_STOP``) efter
       afbrydelsen, er samtalen kommet videre, og den gamle afbrydelse må ikke
       længere beskære efterfølgende ture.
    """
    if not session_id:
        return None
    sid = str(session_id)
    graense = datetime.now(UTC) - timedelta(hours=GENOPTAGELSES_VINDUE_TIMER)
    records = _load()
    candidates = [
        r for r in records.values()
        if r.get("session_id") == sid
        and str(r.get("kind") or "visible") == "visible"
        # `or "interrupted"` FOER: en post UDEN status talte som afbrudt. En
        # default der laeses som en dom — samme figur som `holder: True` ved
        # nul kontrollerede paastande. Nu kraeves det udtrykkeligt.
        and str(r.get("status") or "") == "interrupted"
        and _friskere_end(r, graense)
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda r: str(r.get("started_at", "")), reverse=True)
    nyeste = candidates[0]
    afbrudt_tid = str(nyeste.get("interrupted_at") or nyeste.get("started_at") or "")
    if afbrudt_tid:
        for r in records.values():
            if str(r.get("session_id") or "") != sid:
                continue
            if str(r.get("kind") or "visible") != "visible":
                continue
            if str(r.get("status") or "") not in _EFTER_STOP:
                continue
            if str(r.get("settled_at") or "") > afbrudt_tid:
                return None
    return nyeste


#: Årsager der betyder «brugeren trykkede stop». Bevidst kun det EKSPLICITTE
#: stop: `user-steer-stop` er en ny besked der styrer turen, og der ER den nye
#: tur fortsættelsen — et «du stoppede mig»-varsel ville være støj oven på den.
_STOP_REASONS = frozenset({"user-cancelled"})

#: Status der beviser at samtalen er kommet videre EFTER stoppet.
_EFTER_STOP = ("completed", "failed_terminal")


def stopped_for_session(session_id: str | None) -> dict[str, Any] | None:
    """Returnér det run brugeren stoppede i denne samtale — hvis stoppet stadig
    er det sidste der skete her. Ellers None.

    Hvorfor den findes (16/11-2026, Bjørn): «de burde ikk dø, men endten lande i
    din inbox eller i en kø». Et stop ER endeligt med vilje — før 17/9 blev
    stoppet behandlet som en afbrudt tur, og så startede brugerens eget stop af
    sig selv. Men arbejdet forsvandt også: `settle_terminal` skrev posten som
    `cancelled`, og den eneste læser, `interrupted_for_session`, kræver
    `interrupted`. Checkpointet blev liggende på disken uden en eneste læser —
    sporet fandtes, men indgangsbetingelsen kunne aldrig opfyldes.

    Den her funktion åbner IKKE genoptagelse. Den giver næste tur noget at
    SPØRGE om. Forskellen er hele pointen: en post der venter på brugeren er
    ikke en kørsel der starter sig selv.

    Reglen om «sidste begivenhed» er udledt, ikke flaget: så snart en senere tur
    er sluttet normalt, er samtalen kommet videre, og varselet forsvinder af sig
    selv. Et forbrugs-flag ville kræve at man stolede på at præcis den prompt der
    blev bygget, også nåede modellen.
    """
    if not session_id:
        return None
    sid = str(session_id)
    graense = datetime.now(UTC) - timedelta(hours=GENOPTAGELSES_VINDUE_TIMER)
    records = _load()
    stopped = [
        r for r in records.values()
        if str(r.get("session_id") or "") == sid
        and str(r.get("kind") or "visible") == "visible"
        and str(r.get("status") or "") == "cancelled"
        and str(r.get("exit_reason") or "") in _STOP_REASONS
        and _friskere_end(r, graense)
    ]
    if not stopped:
        return None
    stopped.sort(
        key=lambda r: str(r.get("settled_at") or r.get("started_at") or ""),
        reverse=True,
    )
    nyeste = stopped[0]
    stoppet_tid = str(nyeste.get("settled_at") or "")
    if stoppet_tid:
        for r in records.values():
            if str(r.get("session_id") or "") != sid:
                continue
            if str(r.get("status") or "") not in _EFTER_STOP:
                continue
            if str(r.get("settled_at") or "") > stoppet_tid:
                return None
    return nyeste


def list_running_orphans(
    stale_after_s: float,
    *,
    dying_owner: str | None = None,
) -> list[dict[str, Any]]:
    """Return ``running`` records whose OWNER is gone — i.e. genuine zombies.

    Hvem er en forladt post? (12/9-2026.) Før var svaret «enhver ``running``-post
    ældre end ``stale_after_s``». Det er et svar om TID, ikke om ejerskab — og
    api- og runtime-processen kører SAMME app mod SAMME delte ``in_flight_runs``.
    En nedlukning af den ene stemplede derfor den andens aktive ture: målt på
    ``visible-d1fa743d``, der stod ``interrupted``/``api-nedlukning`` kl. 17:39:47
    mens den kørte videre og sluttede ``completed`` 17:43:08.

    Reglen er nu, pr. post med et ``owner_proc``:

    - ejeren ER ``dying_owner`` (os selv, vi er ved at lukke) → forladt, stempl.
    - ejeren lever → IKKE forladt. Det er søster-processens tur, ikke vores.
    - ejeren er væk → forladt (crash).
    - ejerskabet kan ikke afgøres, eller posten har slet ingen ejer (ældre post,
      eller skrevet af en test) → alders-filteret afgør, præcis som før.
      Bagudkompatibelt: ingen eksisterende kald ændrer adfærd for sådanne poster.

    Pure read (no writes). Records med et ``started_at`` vi ikke kan læse
    rapporteres konservativt IKKE — vi stempler kun en post vi kan bekræfte.
    """
    now = datetime.now(UTC)
    out: list[dict[str, Any]] = []
    for rec in _load().values():
        if str(rec.get("status") or "running") != "running":
            continue
        started_iso = str(rec.get("started_at") or "")
        if not started_iso:
            continue
        try:
            started_dt = datetime.fromisoformat(started_iso)
        except Exception:
            continue
        gammel_nok = (now - started_dt).total_seconds() >= float(stale_after_s)

        owner = str(rec.get("owner_proc") or "")
        if owner:
            if dying_owner and owner == str(dying_owner):
                out.append(rec)      # os selv — vi er ved at dø
                continue
            alive = owner_still_alive(owner)
            if alive is False:
                out.append(rec)      # ejeren er væk = ægte zombie
                continue
            if alive is True:
                continue             # lever — ikke vores at stemple
            # alive is None → kunne ikke afgøres; alderen afgør nedenfor.
        if gammel_nok:
            out.append(rec)
    return out


def levende_koersler(
    *,
    session_id: str = "",
    max_alder_s: float = 1800.0,
) -> list[dict[str, Any]]:
    """Records der LEVER lige nu — cross-proces. Ren læsning, ingen skrivning.

    Hvorfor den findes (13/10-2026)
    -------------------------------
    `run_event_log` er in-memory PR. PROCES. jarvis-runtime (8011) kører
    daemonerne; jarvis-api (8080) serverer desk'en. En vagt i den ene proces
    kan derfor bogstaveligt talt ikke se den andens runs — og det er ikke en
    teori. Målt 13/10-2026 stod `autonomous-af9f…` og `visible-4f70…` begge
    `running` i SAMME session `chat-6f46…` med 31 sekunders mellemrum, fordi
    wakeup-vagten spurgte den lokale log og fik «ingen».

    Denne fil ER den delte sandhed: `state/in_flight_runs.json` under flock,
    hver post med `owner_proc` = `<pid>:<starttid>`, og `owner_still_alive`
    spørger /proc — så et genbrugt pid ikke narrer os.

    Reglen pr. post:
      * status != "running"  → ikke levende.
      * ejeren er VÆK        → ikke levende (ægte zombie; `list_running_orphans`
                               er den der må stemple den).
      * ellers               → STILSTANDEN afgør: `last_progress_at` (sat ved
                               hvert værktøjskald) skal være yngre end
                               ``max_alder_s``.

    ``max_alder_s`` måler altså STILSTAND, ikke samlet levetid: et run der har
    kørt i en time men rørte sig for to minutter siden er levende. Et run der
    ikke har rørt sig i 30 minutter er dødt nok — uden det loft ville en post
    der aldrig blev afmeldt blokere hvert efterfølgende wakeup for evigt.
    ``max_alder_s <= 0`` slår loftet fra (kun ejer-testen afgør).
    """
    out: list[dict[str, Any]] = []
    sid = str(session_id or "")
    nu = datetime.now(UTC)
    for rec in _load().values():
        if str(rec.get("status") or "running") != "running":
            continue
        if sid and str(rec.get("session_id") or "") != sid:
            continue
        owner = str(rec.get("owner_proc") or "")
        if owner and owner_still_alive(owner) is False:
            continue                        # ejeren findes ikke = ægte zombie
        if max_alder_s > 0:
            sidste = (_parsed(rec.get("last_progress_at"))
                      or _parsed(rec.get("started_at")))
            if sidste is None:
                continue                    # uden et tidspunkt gætter vi ikke
            if (nu - sidste).total_seconds() > float(max_alder_s):
                continue
        out.append(rec)
    return out


def clear_session(session_id: str | None) -> int:
    """Drop all in-flight records for a session (used when user explicitly
    says 'restart' / 'forget that')."""
    if not session_id:
        return 0
    sid = str(session_id)
    def change(records):
        to_drop = [k for k, v in records.items() if v.get("session_id") == sid]
        for key in to_drop:
            records.pop(key, None)
        return len(to_drop)
    return int(_mutate(change))


def classify_resume_intent(user_message: str) -> str:
    """Classify whether a user message should resume an interrupted run."""
    normalized = " ".join(str(user_message or "").strip().lower().split())
    if not normalized:
        return "unclear"
    if any(word in normalized for word in _RESTART_WORDS):
        return "restart"
    if any(word in normalized for word in _RESUME_WORDS):
        return "resume"
    return "unclear"


def interruption_prompt_section(
    session_id: str | None,
    user_message: str = "",
) -> str | None:
    """Format an interrupted record as a system-prompt block, or None.

    Race-aware: only surfaces if the in_flight record is older than
    _MIN_AGE_TO_SURFACE_SECONDS. The previous run's finally-block (which
    calls mark_completed) runs *after* the [DONE] event reaches the
    client, so a fast follow-up message can race the cleanup. A genuine
    interruption (crash, restart) leaves the record older than the
    threshold and surfaces correctly.
    """
    rec = interrupted_for_session(session_id)
    if not rec:
        return None
    intent = classify_resume_intent(user_message)
    if intent == "restart":
        return None
    started_iso = str(rec.get("started_at") or "")
    if started_iso:
        try:
            started_dt = datetime.fromisoformat(started_iso)
            age = (datetime.now(UTC) - started_dt).total_seconds()
            if age < _MIN_AGE_TO_SURFACE_SECONDS:
                return None
        except Exception:
            pass
    excerpt = str(rec.get("excerpt") or "(intet uddrag)")
    last_tool = str(rec.get("last_tool") or "")
    reason = str(rec.get("interruption_reason") or "")
    started_at = started_iso[11:19] if started_iso else ""
    tool_clause = f" — sidste tool var {last_tool}" if last_tool else ""
    reason_clause = f" Årsag: {reason}." if reason else ""
    checkpoint = ""
    try:
        from core.services.agentic_checkpoints import checkpoint_prompt_section
        checkpoint = checkpoint_prompt_section(session_id) or ""
    except Exception:
        checkpoint = ""
    conclusion = ""
    try:
        from core.services.agentic_working_conclusions import working_conclusion_prompt_section
        conclusion = working_conclusion_prompt_section(session_id) or ""
    except Exception:
        conclusion = ""
    if intent == "resume":
        policy = (
            "AUTO-RESUME: Brugerens besked betyder fortsæt/prøv igen. "
            "Fortsæt fra checkpointet uden at spørge først, og undgå at gentage allerede udførte tools medmindre inputfilerne er ændret."
        )
    else:
        policy = (
            "Intent er ikke tydelig resume. Spørg kort om du skal fortsætte fra checkpointet eller starte forfra, før du bruger mere tool-budget."
        )
    return (
        "Du blev afbrudt midt i en opgave (startet "
        f"{started_at}{tool_clause}):\n"
        f"  \"{excerpt}\"\n"
        f"{reason_clause}\n"
        f"{checkpoint + chr(10) if checkpoint else ''}"
        f"{conclusion + chr(10) if conclusion else ''}"
        f"{policy}"
    )


def stopped_prompt_section(session_id: str | None) -> str | None:
    """Formatér et brugerstoppet run som system-prompt-blok — eller None.

    Svarer til `interruption_prompt_section`, men med den MODSATTE politik: et
    stop må ikke genoptages af sig selv. Blokken bærer checkpointet, så næste tur
    ved hvad der faktisk blev gjort, og beder om at spørge — ikke om at fortsætte.
    """
    rec = stopped_for_session(session_id)
    if not rec:
        return None
    excerpt = str(rec.get("excerpt") or "(intet uddrag)")
    last_tool = str(rec.get("last_tool") or "")
    started_iso = str(rec.get("started_at") or "")
    started_at = started_iso[11:19] if started_iso else ""
    tool_clause = f" — sidste tool var {last_tool}" if last_tool else ""
    checkpoint = ""
    try:
        from core.services.agentic_checkpoints import checkpoint_prompt_section
        checkpoint = checkpoint_prompt_section(session_id) or ""
    except Exception:
        checkpoint = ""
    return (
        "Brugeren STOPPEDE dig midt i en opgave (startet "
        f"{started_at}{tool_clause}):\n"
        f"  \"{excerpt}\"\n"
        f"{checkpoint + chr(10) if checkpoint else ''}"
        "Stoppet var bevidst og er endeligt — genoptag det IKKE af dig selv. "
        "Sig kort hvad der nåede at blive gjort, og spørg om du skal fortsætte."
    )
