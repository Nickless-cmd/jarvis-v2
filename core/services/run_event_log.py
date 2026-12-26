"""In-memory, append-only, offset-indekseret event-log PR. RUN.

Den autoritative sandhed om en visible-runs v2-SSE-frames. Et detached run
appender hertil fra sin baggrundstråd; HTTP-endpoints læser fra et offset og
streamer videre. Keyed pr. run_id (IKKE session — det var A3's fejl, hvor
overlappende runs i samme session klobbede hinandens buffer).

--workers 1 → delt in-memory på tværs af alle endpoints + baggrundstråde.
"""
from __future__ import annotations

import json
import logging
import sys
import threading
import time
from uuid import uuid4

logger = logging.getLogger(__name__)
_lock = threading.Lock()
# run_id -> {session_id, frames: list[str], base: int, done: bool,
#            last_append_at: float, created_at: float}
# `base` = globalt indeks for frames[0] (ring-buffer-offset, se _MAX_FRAMES).
_RUNS: dict[str, dict] = {}
# RING-VINDUE pr. run (2026-08-19, Bjørn: "streaming stopper pludselig i chatview,
# liveness fortsætter… klipper gerne midt i runde 5"). FØR var dette en HÅRD cap:
# frame 4001+ blev DROPPET (kun terminal reserveret) — og da den LIVE subscriber
# læser fra SAMME buffer som replay, frøs chatview midt i runden mens routens egne
# pings holdt liveness kørende. Lange agentiske runs rammer 4000 omkring runde 4-6
# fordi thinking-deltas (deepseek reasoning), text-deltas og tool-frames alle
# tæller. NU: ring-buffer — ældste frames rulles ud (base rykker), live læsere ved
# hovedet sultes ALDRIG, hukommelsesværnet består (samme vindue). En efternøler
# under base får en gap-markør i stedet for tavshed (read_from).
_MAX_FRAMES = 4000   # runaway-VINDUE pr. run (ring, ikke hård cap)
_ROLL_CHUNK = 256    # rul i klumper så del-operationen amortiseres


def _is_terminal_frame(frame: str) -> bool:
    """Er denne SSE-frame en TERMINAL-frame (message_stop)? Klienterne forlader kun
    'working' på message_stop — derfor MÅ den ALDRIG falde for frame-cap'en (F11)."""
    return "event: message_stop" in frame or '"type": "message_stop"' in frame \
        or '"type":"message_stop"' in frame


def _is_ephemeral_frame(frame: str) -> bool:
    """ping/retry-frames er KEEPALIVE-støj på den direkte stream — de er irrelevante
    at replaye til en sen re-subscriber og må ikke æde cap-budgettet på lange runs
    (F11). last_append_at opdateres uanset, så liveness-detektion er upåvirket."""
    return "event: ping" in frame or '"type": "ping"' in frame \
        or '"type":"ping"' in frame or frame.startswith("retry:")
# Liveness-loft: et run regnes live så længe en frame (inkl. 5s-pings) er kommet
# inden for dette vindue. Hævet 20→45s (2026-06-29): ping-loopet kører på det
# detached event-loop og SULTES når en tool-runde udfører synkront/blokerende
# arbejde der ikke giver kontrol tilbage til loopet (jf. reference_async_blocking_
# worker) → last_append_at fryser i hele tool-runden. Med 20s droppede et langt
# tool-run ud af live_run_ids midt i runden → desk-klienten aborterede sin EGEN
# stadig-levende stream ("mobil tog over / desk hænger"). 45s er et sikkert gulv
# der dækker realistiske blokerende tool-runder uden at forsinke død-detektion
# nævneværdigt (klientens 90s ping-watchdog er den egentlige død-garanti).
_LIVE_IDLE_S = 45.0
_KEEP_DONE_PER_SESSION = 1  # behold seneste afsluttede log pr. session til sen reconnect
_CREATE_GRACE_S = 60.0  # nyt run uden appends taelles live i assembly-vinduet (sync assembly blokerer ping-loop)


# Eksakt samme SSE-form som anthropic_sse_emitter.message_stop — klienterne
# (desk/mobil) forlader KUN 'working' på message_stop. Vi opfinder ikke et nyt event.
SYNTHETIC_MESSAGE_STOP = 'event: message_stop\ndata: {"type": "message_stop"}\n\n'


_DURABLE_FRAME_TOKEN = object()
_DURABLE_PENDING: set[str] = set()
# run_id -> (journal-identitet, session_id) mens et release ikke er gemt. Læses
# UDEN _lock af journalen: append() holder _lock mens den tager journal-låsen.
_UNPERSISTED: dict[str, tuple[str, str]] = {}


def _account_frame(st: dict, frame: str) -> None:
    """Count Python string storage without making a second copy of the frame."""
    size = sys.getsizeof(frame)
    st["retained_py_bytes"] = int(st.get("retained_py_bytes", 0)) + size
    st["total_py_bytes"] = int(st.get("total_py_bytes", 0)) + size
    st["max_frame_py_bytes"] = max(int(st.get("max_frame_py_bytes", 0)), size)


def unpersisted_release(identities: set[str]) -> tuple[str, str] | None:
    """(run_id, session_id) hvis et af id'erne har et ikke-gemt release."""
    for rid, (identity, session_id) in list(_UNPERSISTED.items()):
        if {rid, identity} & identities:
            return rid, session_id
    return None


def _flush_releases(st: dict) -> bool:
    """Gem og udsend tilbageholdte releases i rækkefølge. Kaldes UNDER _lock."""
    pending = st.get("pending_releases") or []
    while pending:
        rid, frame = pending[0]
        if not _persist_replay_frame(
            rid, str(st.get("session_id") or ""),
            int(st.get("base", 0)) + len(st["frames"]), frame,
            terminal=False, release_complete=len(pending) == 1,
        ):
            return False
        pending.pop(0)
        st["frames"].append(frame)
        _account_frame(st, frame)
        _DURABLE_PENDING.add(rid)
        if not pending:
            _UNPERSISTED.pop(rid, None)
    return True


def _hold_release(rid: str, st: dict, frame: str) -> None:
    """Fail closed: husk releaset og sæt en varig markør. Kaldes UNDER _lock."""
    st.setdefault("pending_releases", []).append((rid, frame))
    session_id = str(st.get("session_id") or "")
    identity = ""
    try:
        identity = _journal_identity(rid)
        _UNPERSISTED[rid] = (identity, session_id)
        if identity:
            from core.services.run_stream_replay_store import mark_release_missing

            mark_release_missing(identity, replay_run_id=rid, session_id=session_id)
    except Exception:
        # Markøren i hukommelsen står; journalen får den ved næste afregning.
        _UNPERSISTED[rid] = (identity, session_id)
        logger.warning("run-stream: release-markør ikke gemt run=%s", rid, exc_info=True)


class _DurableReplayFrame(str):
    """Exact frame loaded from the strict restart journal, with local evidence."""

    def __new__(cls, value: str, run_id: str):
        instance = super().__new__(cls, value)
        instance._durable_token = _DURABLE_FRAME_TOKEN
        instance._durable_run_id = run_id
        return instance


def is_durable_surface_frame(value: object, run_id: str) -> bool:
    """Whether ``value`` was loaded as an exact release from durable replay."""
    return (
        isinstance(value, _DurableReplayFrame)
        and getattr(value, "_durable_token", None) is _DURABLE_FRAME_TOKEN
        and getattr(value, "_durable_run_id", None) == str(run_id or "")
        and "flade_surface_release" in value
    )


def _durable_snapshot(run_id: str) -> dict | None:
    try:
        from core.services.run_stream_replay_store import load

        return load(run_id)
    except Exception:
        logger.warning("run-stream: durable replay could not be read for %s", run_id, exc_info=True)
        return None


def _journal_identity(run_id: str) -> str:
    """Find the existing in-flight record for a relay wrapper."""
    from core.services.in_flight_runs import get_record

    if get_record(run_id) is not None:
        return run_id
    try:
        from core.runtime.db_run_alias import indre_for

        inner = indre_for(run_id)
        return inner if inner and get_record(inner) is not None else ""
    except Exception:  # ukendt identitet -> ingen durabel skrivning (fail closed)
        return ""


def _surface_release_payload(frame: str, run_id: str) -> dict | None:
    """Return a currently proven release payload; malformed/foreign is unknown."""
    if "flade_surface_release" not in frame:
        return None
    try:
        event_name = next(
            line[6:].strip() for line in frame.splitlines() if line.startswith("event:")
        )
        raw = "\n".join(
            line[5:].lstrip() for line in frame.splitlines() if line.startswith("data:")
        )
        event = json.loads(raw)
        payload = event.get("payload")
        surfaces = payload.get("surfaces") if isinstance(payload, dict) else None
        if (
            event_name != "system_event"
            or event.get("type") != "system_event"
            or event.get("kind") != "flade_surface_release"
            or payload.get("run_id") != run_id
        ):
            return None
        from core.services.flade_surface_provenance import provenance

        return payload if provenance.verify(run_id, surfaces) else None
    except (StopIteration, AttributeError, TypeError, ValueError, json.JSONDecodeError):  # misdannet frame er ikke et bevist release
        return None


def _persist_replay_frame(
    run_id: str, session_id: str, frame_index: int, frame: str, *, terminal: bool,
    release_complete: bool = False,
) -> bool:
    try:
        identity = _journal_identity(run_id)
        if not identity:
            return False
        from core.services.run_stream_replay_store import record_frame

        return record_frame(
            identity,
            replay_run_id=run_id,
            session_id=session_id,
            frame_index=frame_index,
            frame=frame,
            terminal=terminal,
            release_complete=release_complete,
        )
    except Exception:
        logger.warning("run-stream: durable replay write failed for %s", run_id, exc_info=True)
        return False


def synthetic_terminal_frame(
    run_id: str = "", session_id: str = "", reason: str = "subscriber_timeout"
) -> str:
    """H1/G6: byg en syntetisk terminal-SSE-frame til en subscriber der GIVER OP uden
    at have set 'done'. Fyrer samtidig den (ellers døde) subscriber_timeout-nerve.
    SELV-SIKKER: kaster ALDRIG — en fejl her må ikke ramme den hotte SSE-generator;
    værst-fald returneres frame'en alligevel så klienten stadig forlader 'working'."""
    try:
        from core.services import stream_sentinel
        stream_sentinel.note_event(
            run_id, "subscriber_timeout", session_id, reason=reason,
        )
    except Exception:
        pass
    import json
    from core.services.visible_terminal_policy import recovery_notice
    payload = {
        "type": "system_event",
        "kind": "run_recovery",
        "payload": recovery_notice(reason),
    }
    delta = {
        "type": "message_delta",
        "delta": {"stop_reason": "recovering"},
        "usage": {
            "input_tokens": 0, "output_tokens": 0,
            "cache_hit_tokens": 0, "cache_miss_tokens": 0,
        },
    }
    return (
        f"event: system_event\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        f"event: message_delta\ndata: {json.dumps(delta)}\n\n"
        + SYNTHETIC_MESSAGE_STOP
    )


def create(run_id: str, session_id: str, surface: str = "") -> None:
    rid = (run_id or "").strip()
    if not rid:
        return
    with _lock:
        _DURABLE_PENDING.discard(rid)
        _UNPERSISTED.pop(rid, None)
        _RUNS[rid] = {
            "session_id": (session_id or "").strip(),
            # Fladen turen blev skrevet fra ("desk" | "mobil" | ""). Loggen er
            # det ENESTE sted et push kender til et run — den har kun run_id.
            "surface": str(surface or "").strip().lower(),
            "frames": [],
            "base": 0,
            "done": False,
            "last_append_at": time.monotonic(),
            "created_at": time.monotonic(),
            "subscribers": 0,
            "consumed": False,
            "cap_hit": False,  # har vi allerede emitteret ring-roll-nerven for runnet?
            "retained_py_bytes": 0,
            "total_py_bytes": 0,
            "max_frame_py_bytes": 0,
        }


# ── Aliaser (17/9-2026) ────────────────────────────────────────────────────
# Loggen oprettes under det id `claim_or_create` finder paa, men selve runnet
# (start_visible_run) laver sit EGET id og sender DET til klienten i
# system_event(kind=run). Klienterne bruger det til stop og til genoptagelse.
# Stop slaar runnet op og virker; genoptagelse slog LOGGEN op og fik 404 —
# «run not found» midt i et run der koerte 32 s endnu (maalt 17/9 06:37).
# Appen tolker 404 som «runnet blev faerdigt mens du var vaek» og giver op.
_ALIASER: dict[str, str] = {}
# Samme par, modsat vej: log-id -> runnets EGET id. Klienten kender kun sit
# eget id (det faar den i system_event(kind=run)), saa et endpoint der svarer
# med LOG-id'et giver den et id den ikke kan genkende — og dens «er det mit
# eget run?»-guard fejler altid. Maalt 3/10-2026: liveness-linjen blinkede
# 5-20 s efter hvert svar, fordi klienten taendte paa sin EGEN efterbehandling.
_ALIASER_OMVENDT: dict[str, str] = {}


def _hent(run_id: str) -> dict | None:
    """Loggens tilstand for et id — log-id'et selv eller et alias. Kaldes UNDER _lock."""
    rid = (run_id or "").strip()
    st = _RUNS.get(rid)
    if st is None and rid in _ALIASER:
        st = _RUNS.get(_ALIASER[rid])
    return st


def alias(extern_id: str, log_id: str) -> None:
    """Lad `extern_id` (runnets eget id) pege paa loggen `log_id`."""
    ext = (extern_id or "").strip()
    lid = (log_id or "").strip()
    if not ext or not lid or ext == lid:
        return
    with _lock:
        if lid in _RUNS:
            _ALIASER[ext] = lid
            _ALIASER_OMVENDT[lid] = ext


def log_run_id(run_id: str, *, session_id: str = "") -> str | None:
    """Log-id'et for et klient-id — eller None når bindingen ikke kan bevises.

    Spejler ``klient_run_id``: den ene gaar log -> klient, denne klient -> log.
    Uden den projicerer en abonnent paa runnets eget id mod et id som
    flade-frigivelsen (bundet under log-id'et) aldrig baerer.

    Fail-closed: ukendt id, tvetydig relation (to eksterne id'er mod samme
    log), fremmed session og stale alias (loggen findes ikke laengere) giver
    None — en abonnent maa ikke projicere mod et gaettet id. En varig replay
    efter genstart er det eneste bevis uden for processen: replay-lagerets
    ``run_id`` og ``session_id`` skal matche begge.
    """
    rid = (run_id or "").strip()
    sid = (session_id or "").strip()
    if not rid or not sid:
        return None
    with _lock:
        if rid in _RUNS:
            if str(_RUNS[rid].get("session_id") or "") != sid:
                return None
            return rid
        lid = _ALIASER.get(rid)
        if lid is not None:
            st = _RUNS.get(lid)
            if st is None:
                return None  # stale alias: loggen er væk
            if _ALIASER_OMVENDT.get(lid) != rid:
                return None  # tvetydig: flere eksterne id'er mod samme log
            if str(st.get("session_id") or "") != sid:
                return None
            return lid
    snapshot = _durable_snapshot(rid)
    if (
        snapshot is not None
        and str(snapshot.get("run_id") or "") == rid
        and str(snapshot.get("session_id") or "") == sid
    ):
        return rid
    return None


def klient_run_id(run_id: str) -> str:
    """Det id KLIENTEN kender for dette run — aliaset hvis der findes et.

    Loggen oprettes under et id; runnet laver sit eget og sender det til
    klienten i ``system_event(kind=run)``. ``aabne_run_ids`` returnerer
    LOG-id'et, saa et endpoint der svarer med det giver klienten et id den
    ikke kan genkende — og dens «er det mit eget run?»-guard fejler altid.
    Ukendt id (aliaset er endnu ikke sat) giver id'et selv: fail-open, som foer.
    """
    rid = (run_id or "").strip()
    with _lock:
        return _ALIASER_OMVENDT.get(rid) or rid


def run_id_fra_ramme(frame: str) -> str | None:
    """run_id fra en system_event(kind=run)-ramme, ellers None. Kaster aldrig."""
    try:
        import json as _json
        for linje in frame.splitlines():
            if linje.startswith("data:"):
                d = _json.loads(linje[5:].strip())
                if d.get("type") == "system_event" and d.get("kind") == "run":
                    rid = (d.get("payload") or {}).get("run_id")
                    return str(rid) if rid else None
    except Exception:
        return None
    return None


#: De TRE udfald af et ejerskabs-opslag. Kun ``owned`` må afregne en opgave.
EJERSKAB_OWNED = "owned"
EJERSKAB_FOREIGN = "foreign"
EJERSKAB_UNKNOWN = "unknown"


def ramme_ejerskab(kandidat: str, vores_log_id: str) -> str:
    """Hvem ejer dette run-id: os, en anden — eller kan det ikke afgoeres?

    ``er_fremmed_log_id`` svarer kun paa «er dette et LOG-id?» (findes i
    ``_RUNS``). Et fremmed runs EGET id ligger i ``_ALIASER`` og slap derfor
    igennem — vaernet var smallere end rapporten gav indtryk af (ChatGPT,
    14/10-2026).

    TRE udfald, ikke to (ChatGPT's fjerde indvending, samme dag): et UKENDT id
    er ikke det samme som et EJET. Fail-open her ville genskabe praecis den fejl
    vaernet findes for — et fremmed «faerdig» kunne lukke vores koerende opgave.

    ``owned``   — id'et ER vores log, eller alias for NETOP vores log.
    ``foreign`` — id'et er log for en anden, eller alias for en anden.
    ``unknown`` — hverken log eller alias her. Relationen kan ikke afgoeres.

    Retningen er valgt paa asymmetrien: at lukke en LEVENDE opgave paa et
    fremmed signal TABER arbejde. At lade en faerdig opgave ligge og tage den
    igen koster ét forsoeg mere, og forsoegs-loftet fanger den. Derfor afviser
    ``unknown`` — tvivlen skal falde ud til at bevare opgaven.

    AERLIG BEGRAENSNING: ``_RUNS``/``_ALIASER`` er PROCESLOKALE og forsvinder
    ved genstart. De er praecise nok til frame-routing i én proces — ikke et
    varigt, tvaerproces bevis for ejerskab. Et id der blev kendt foer en
    genstart er derfor ``unknown`` bagefter, og opgaven tages igen.
    """
    rid = str(kandidat or "").strip()
    vores = str(vores_log_id or "").strip()
    if not rid or not vores:
        # Uden et eget log-id findes der intet at holde kandidaten op imod.
        return EJERSKAB_UNKNOWN
    if rid == vores:
        return EJERSKAB_OWNED
    with _lock:
        # Alias for en ANDEN log end vores → beviseligt fremmed.
        peger_paa = _ALIASER.get(rid)
        if peger_paa is not None:
            return EJERSKAB_OWNED if peger_paa == vores else EJERSKAB_FOREIGN
        # Et log-id vi ikke selv oprettede → fremmed.
        if rid in _RUNS:
            return EJERSKAB_FOREIGN
    return EJERSKAB_UNKNOWN


def append(run_id: str, frame: str) -> bool:
    rid = (run_id or "").strip()
    if not rid or not frame:
        return False
    cap_just_hit = False
    size_sample = None
    with _lock:
        st = _hent(rid)
        if st is None:
            return False
        st["last_append_at"] = time.monotonic()
        # Ephemeral keepalive (ping/retry): opdater liveness men persistér IKKE i
        # replay-bufferen — så de ikke æder cap-budgettet (F11).
        if _is_ephemeral_frame(frame):
            return True
        terminal = _is_terminal_frame(frame)
        if terminal and st.get("terminal_committed"):
            return True  # retry efter commit: hverken ny skrivning eller dublet
        held = any(f == frame for _, f in st.get("pending_releases") or [])
        flushed = _flush_releases(st)
        if held:
            return flushed  # samme release igen: aldrig en dublet
        if terminal and not flushed:
            st["pending_terminal"] = frame
            logger.warning("run-stream: terminal held, release not persisted run=%s", rid)
            return False
        frame_index = int(st.get("base", 0)) + len(st["frames"])
        release = _surface_release_payload(frame, rid)
        if release is not None:
            # A release presented as durable without a durable record is a
            # false success.  Keep ordinary text streaming, but hold this
            # identity frame (and the terminal) until it is persisted.
            if not flushed or not _persist_replay_frame(
                rid, str(st.get("session_id") or ""), frame_index, frame,
                terminal=False, release_complete=True,
            ):
                _hold_release(rid, st, frame)
                logger.warning("run-stream: surface release not appended because persistence failed run=%s", rid)
                return False
            _DURABLE_PENDING.add(rid)
        if terminal and rid in _DURABLE_PENDING:
            if not _persist_replay_frame(
                rid, str(st.get("session_id") or ""), frame_index, frame, terminal=True
            ):
                # Fail closed: terminalen udsendes ikke, og pending-evidensen
                # beholdes til retry_terminal(). mark_done() afviser imens.
                st["pending_terminal"] = frame
                logger.warning("run-stream: terminal replay was not committed run=%s", rid)
                return False
            _DURABLE_PENDING.discard(rid)
            st["pending_terminal"] = None
            st["terminal_committed"] = True
        # RING: appender ALTID (live læsere må aldrig sultes — det frøs chatview
        # midt i runde 5). Over vinduet rulles de ÆLDSTE frames ud i klumper og
        # base rykker tilsvarende; globale indekser forbliver monotone.
        st["frames"].append(frame)
        _account_frame(st, frame)
        if len(st["frames"]) > _MAX_FRAMES:
            removed = st["frames"][:_ROLL_CHUNK]
            st["frames"][:_ROLL_CHUNK] = []
            st["retained_py_bytes"] -= sum(sys.getsizeof(old) for old in removed)
            st["base"] = int(st.get("base", 0)) + _ROLL_CHUNK
            if st["base"] == _ROLL_CHUNK or st["base"] % (4 * _ROLL_CHUNK) == 0:
                # Samples survive a process crash; a done-only log would miss the worst run.
                size_sample = (
                    st["base"] + len(st["frames"]), len(st["frames"]),
                    st["retained_py_bytes"], st["total_py_bytes"], st["max_frame_py_bytes"],
                )
            if not st.get("cap_hit"):
                st["cap_hit"] = True
                cap_just_hit = True
    if cap_just_hit:
        _emit_cap_nerve(rid)
        # Synlig i journald (trace-sinken er in-memory og forsvinder ved restart —
        # dét skjulte denne bug i månedsvis). Én linje pr. run.
        print(f"[run_event_log] ring-roll: run={rid[:24]} vindue={_MAX_FRAMES} "
              f"(ældste frames beskæres; live stream upåvirket)", flush=True)
    if size_sample is not None:
        logger.info(
            "run-stream-buffer-progress run=%s total_frames=%d retained_frames=%d "
            "retained_py_bytes=%d total_py_bytes=%d max_frame_py_bytes=%d",
            rid, *size_sample,
        )
    return True


_RETRY_START_S = 0.5
_RETRY_MAX_S = 30.0


def terminal_pending(run_id: str) -> bool:
    """True mens en release- eller terminalframe ikke er gemt."""
    with _lock:
        st = _hent(run_id)
        return bool(st and (st.get("pending_terminal") or st.get("pending_releases")))


def retry_terminal(run_id: str) -> bool:
    """Prøv at gemme og udsende det tilbageholdte. Idempotent."""
    with _lock:
        st = _hent(run_id)
        frame = st.get("pending_terminal") if st else None
        if st is not None and not frame:
            return _flush_releases(st)
    return append(run_id, frame) if frame else True


def wait_for_terminal_commit(run_id: str) -> None:
    """Bloker producenten, til den tilbageholdte terminal er gemt.

    Intet loft med vilje: at give op ville enten udsende en uverificeret
    terminal eller frigive runnet. Dør processen, tager recovery-dispatcheren
    over fra journalen. Kaldes kun fra producentens egen tråd.
    """
    delay = _RETRY_START_S
    while terminal_pending(run_id):
        touch_liveness(run_id)
        if retry_terminal(run_id):
            return
        time.sleep(delay)
        delay = min(delay * 2, _RETRY_MAX_S)


def _emit_cap_nerve(run_id: str) -> None:
    """Observe (cluster='stream', nerve='relay_frame_cap') at ring-vinduet begyndte
    at rulle (ældste frames beskæres). Live stream er UPÅVIRKET — nerven er nu
    ren telemetri om lange runs, ikke et tab. Selv-sikker."""
    try:
        from core.services.central_core import central
        central().observe({
            "cluster": "stream", "nerve": "relay_frame_cap",
            "run_id": str(run_id or ""), "max_frames": _MAX_FRAMES,
            "detail": "ring-vindue ruller — ældste frames beskåret; live stream upåvirket",
        })
    except Exception:
        pass


def touch_liveness(run_id: str) -> None:
    """Opdatér et runs liveness (last_append_at) UDEN at persistere en frame.

    Til en tool-eksekverings-heartbeat der vil holde runnet i live_run_ids mens en
    lang tool-runde kører, men ikke har en SSE-frame at appende. Selv-sikker: gør
    intet hvis runnet ikke findes eller allerede er done. Bemærk: hjælper KUN hvis
    den kaldes fra en tråd der faktisk kører mens tool'et arbejder — et heartbeat
    på det samme blokerede event-loop sultes ligesom ping-loopet, og da er
    _LIVE_IDLE_S-gulvet det reelle værn."""
    with _lock:
        st = _hent(run_id)
        if st is not None and not st["done"]:
            st["last_append_at"] = time.monotonic()


def mark_done(run_id: str) -> bool:
    """Luk loggen. False (og intet ændres) mens terminalen ikke er gemt."""
    sizes = None
    with _lock:
        st = _hent(run_id)
        if st is not None:
            if st.get("pending_terminal") or st.get("pending_releases"):
                logger.warning("run-stream: mark_done afvist, replay ikke gemt run=%s", run_id)
                return False
            st["done"] = True
            sizes = (
                int(st.get("base", 0)) + len(st["frames"]),
                len(st["frames"]),
                int(st.get("retained_py_bytes", 0)),
                int(st.get("total_py_bytes", 0)),
                int(st.get("max_frame_py_bytes", 0)),
                len(_RUNS),
                sum(int(run.get("retained_py_bytes", 0)) for run in _RUNS.values()),
            )
        _DURABLE_PENDING.discard((run_id or "").strip())
    if sizes is not None:
        # Size metadata only: no frame payload, prompt, session or tool output.
        logger.info(
            "run-stream-buffer run=%s total_frames=%d retained_frames=%d retained_py_bytes=%d "
            "total_py_bytes=%d max_frame_py_bytes=%d runs=%d global_retained_py_bytes=%d",
            run_id, *sizes,
        )
    return True


# Gap-markør til en efternøler-læser hvis position er rullet ud af ring-vinduet.
# system_event — klienterne ignorerer ukendte kinds; bedre et hul med besked end
# frossen tavshed. DB har altid det endelige svar.
GAP_FRAME = (
    'event: system_event\n'
    'data: {"type": "system_event", "kind": "relay_gap", '
    '"detail": "tidlig del af streamen beskaaret (ring-vindue) - fortsaetter live"}\n\n'
)


def gap_frame(resume_idx: int) -> str:
    """Gap-markoeren MED den globale position rammerne efter den starter ved.

    Klienterne taeller modtagne rammer som genoptagelses-maerke. Markoeren er
    ikke selv en log-ramme, og rammerne efter den starter ved `base` — ikke ved
    klientens gamle position. Uden tallet kunne klienten ikke vide hvor den stod,
    og naeste genoptagelse bad om et forkert indeks (16/9-2026).
    """
    return (
        'event: system_event\n'
        'data: {"type": "system_event", "kind": "relay_gap", '
        f'"resume_idx": {int(resume_idx)}, '
        '"detail": "tidlig del af streamen beskaaret (ring-vindue) - fortsaetter live"}\n\n'
    )


def er_gap_frame(frame: str) -> bool:
    """Er rammen en gap-markoer (med eller uden position)?"""
    return frame.startswith('event: system_event\ndata: {"type": "system_event", "kind": "relay_gap"')


def read(run_id: str, from_idx: int) -> tuple[list[str], bool]:
    """Bagudkompatibel læser (globalt from_idx). For ikke-rullede runs (base=0)
    identisk med før. En efternøler under base får vinduet fra base — brug
    read_from() i stream-loops for korrekt indeks-bogføring + gap-markør."""
    with _lock:
        st = _hent(run_id)
        if st is None:
            return ([], False)
        start = max(int(from_idx) - int(st.get("base", 0)), 0)
        return (st["frames"][start:], bool(st["done"]))


def read_from(run_id: str, from_idx: int) -> tuple[list[str], bool, int]:
    """Ring-bevidst læser: returnerer (frames, done, next_idx) hvor next_idx er det
    GLOBALE indeks læseren skal fortsætte fra. Hvis from_idx er rullet ud af
    vinduet (efternøler/re-subscriber), prependes GAP_FRAME så klienten ved at der
    mangler et stykke — i stedet for stille duplikater eller tavshed."""
    with _lock:
        st = _hent(run_id)
        if st is None:
            st = None
        else:
            base = int(st.get("base", 0))
            done = bool(st["done"])
            if from_idx < base:
                frames = list(st["frames"])
                return ([gap_frame(base)] + frames, done, base + len(frames))
            start = int(from_idx) - base
            frames = st["frames"][start:]
            return (frames, done, int(from_idx) + len(frames))
    snapshot = _durable_snapshot(run_id)
    if snapshot is None:
        return ([], False, int(from_idx))
    entries = snapshot["frames"]
    selected = [(index, frame) for index, frame in entries if index >= int(from_idx)]
    if not selected:
        return ([], True, max(int(from_idx), entries[-1][0] + 1))
    frames = [
        _DurableReplayFrame(frame, str(run_id))
        if "flade_surface_release" in frame
        else frame
        for _, frame in selected
    ]
    first_index = selected[0][0]
    if int(from_idx) < first_index:
        frames.insert(0, gap_frame(first_index))
    return (frames, True, selected[-1][0] + 1)


def active_run_for_session(session_id: str) -> str | None:
    sid = (session_id or "").strip()
    newest: tuple[float, str] | None = None
    with _lock:
        for rid, st in _RUNS.items():
            if st["session_id"] == sid and not st["done"]:
                if newest is None or st["created_at"] > newest[0]:
                    newest = (st["created_at"], rid)
    return newest[1] if newest else None


def is_live(run_id: str) -> bool:
    with _lock:
        st = _hent(run_id)
        if not st or st["done"]:
            return False
        now = time.monotonic()
        # Live hvis nylig append ELLER for nyligt oprettet (assembly-grace).
        return ((now - st["last_append_at"]) < _LIVE_IDLE_S
                or (now - st["created_at"]) < _CREATE_GRACE_S)


def is_open(run_id: str) -> bool:
    """True while the detached producer still owns an unfinished run.

    Freshness is a UI/liveness signal, not proof that a blocking provider or
    tool call has died. Stream consumers use this state to avoid cancelling an
    open producer merely because it has not emitted a frame recently.
    """
    with _lock:
        st = _hent(run_id)
        return bool(st) and not bool(st["done"])


def last_activity_at(run_id: str) -> float | None:
    """Seneste livstegn (monotonic) for et run — eller None hvis loggen ikke kender det.

    Kilden er ``last_append_at``, som opdateres ved HVER frame (inkl. 5s-pings) og af
    ``touch_liveness``. Det er derfor det tætteste vi kommer på «runnet lever lige nu»
    uden at gætte ud fra starttidspunktet: et run der venter minutter på et
    provider-svar har ingen indholds-frames, men det har stadig pings — og et run der
    er virkelig dødt holder OGSÅ op med at pinge.

    Bruges af ``stream_sentinel`` til at måle STILHED frem for ALDER (17/10-2026).
    Uden den flagede sentinel levende runs som zombier: et run midt i tre
    provider-timeouts à ~90s overskred 300s-tærsklen og blev erklæret dødt 1m43s
    før det faktisk afsluttede rent (målt på incident 14176).
    """
    with _lock:
        st = _hent(run_id)
        return float(st["last_append_at"]) if st else None


def live_run_ids() -> list[str]:
    now = time.monotonic()
    with _lock:
        return [
            rid for rid, st in _RUNS.items()
            if not st["done"] and (
                (now - st["last_append_at"]) < _LIVE_IDLE_S
                or (now - st["created_at"]) < _CREATE_GRACE_S
            )
        ]


def hale(run_id: str, n: int = 80) -> list[str]:
    """De seneste `n` frames for et run (tom liste hvis ukendt). Til
    tilstands-hjernens «hvad laver han lige nu» — læser kun, ændrer intet."""
    with _lock:
        st = _hent(run_id)
        return list(st["frames"][-n:]) if st else []


def aabne_run_ids(max_alder_s: float = 1800.0) -> list[str]:
    """Runs der stadig er ÅBNE (ikke markeret færdige), og yngre end
    `max_alder_s`.

    Til tilstands-hjernens «arbejder». `live_run_ids` kræver en frame inden
    for _LIVE_IDLE_S, og under et langt værktøjskald kommer der ingen — så
    røg et run ud midt i svaret og kom igen bagefter (målt 19/9-2026: Jarvis-
    figurens taleboble forsvandt og kom tilbage midt i et svar). Et run er i
    gang til det er FÆRDIGT, ikke til det holder en pause. Alders-loftet er
    værnet mod en zombie der aldrig blev markeret færdig."""
    nu = time.monotonic()
    with _lock:
        return [rid for rid, st in _RUNS.items()
                if not st["done"] and (nu - st["created_at"]) < max_alder_s]


def set_surface(run_id: str, surface: str) -> None:
    """Notér hvilken flade turen blev skrevet fra. Tom streng roerer intet.

    `claim_or_create` opretter loggen foer kalderen kender fladen, saa den
    saettes bagefter. Tomt ind maa ALDRIG slette en flade der allerede staar
    der — en fortsaettelse uden flade ville ellers goere turen hjemloes.
    """
    val = str(surface or "").strip().lower()
    if not val:
        return
    with _lock:
        st = _hent(run_id)
        if st is not None:
            st["surface"] = val


def surface_for_run(run_id: str) -> str:
    """Fladen turen blev skrevet fra, eller "" naar den ikke er kendt."""
    with _lock:
        st = _hent(run_id)
        return str((st or {}).get("surface") or "")


def session_for_run(run_id: str) -> str | None:
    with _lock:
        st = _hent(run_id)
        if st:
            return st["session_id"]
    snapshot = _durable_snapshot(run_id)
    return str(snapshot["session_id"]) if snapshot is not None else None


def prune() -> None:
    """Behold alle ikke-done runs + de seneste _KEEP_DONE_PER_SESSION done-runs
    pr. session; drop ældre afsluttede logs (DB har det endelige svar)."""
    with _lock:
        done_by_session: dict[str, list[tuple[float, str]]] = {}
        for rid, st in _RUNS.items():
            if st["done"]:
                done_by_session.setdefault(st["session_id"], []).append((st["created_at"], rid))
        drop: set[str] = set()
        for _sid, runs in done_by_session.items():
            runs.sort(reverse=True)
            for _ts, rid in runs[_KEEP_DONE_PER_SESSION:]:
                drop.add(rid)
        for rid in drop:
            _RUNS.pop(rid, None)
            _DURABLE_PENDING.discard(rid)
        for ext in [e for e, lid in _ALIASER.items() if lid not in _RUNS]:
            _ALIASER.pop(ext, None)
        for lid in [l for l in _ALIASER_OMVENDT if l not in _RUNS]:
            _ALIASER_OMVENDT.pop(lid, None)


def subscriber_opened(run_id: str) -> None:
    with _lock:
        st = _hent(run_id)
        if st is not None:
            st["subscribers"] = int(st.get("subscribers", 0)) + 1


def subscriber_closed(run_id: str) -> None:
    with _lock:
        st = _hent(run_id)
        if st is not None:
            st["subscribers"] = max(0, int(st.get("subscribers", 0)) - 1)


def mark_consumed(run_id: str) -> None:
    """En subscriber yieldede message_stop -> nogen saa runnet til ende."""
    with _lock:
        st = _hent(run_id)
        if st is not None:
            st["consumed"] = True


def was_consumed_or_active(run_id: str) -> bool:
    """True hvis en levende subscriber saa/ser runnet til ende -> undertryk push."""
    with _lock:
        st = _hent(run_id)
        if st is None:
            return False
        return bool(st.get("consumed")) or int(st.get("subscribers", 0)) > 0


def claim_or_create(
    session_id: str,
    stale_cap_s: float = 150.0,
    *,
    exclude: set[str] | frozenset[str] | None = None,
) -> tuple[str, bool]:
    """Atomisk find-eller-opret pr. session — under én laas, saa samtidige POSTs
    (hurtige gen-sends) ikke begge opretter et run (rod-aarsag til hard-block).
    Et run maa aldrig erstattes ud fra alder alene: lange runs er normale, og
    den detached ejer markerer altid done ved ren afslutning eller crash.
    ``stale_cap_s`` beholdes kun for kaldskompatibilitet. Returnerer
    (run_id, is_new).

    ``exclude``: run-id'er der ikke må genbruges — fx en log der stod åben for
    et run der ER afsluttet (``recovering``). Uden det ville en ny brugerbesked
    blive hægtet på en død kø og få tom leverance.
    """
    sid = (session_id or "").strip()
    now = time.monotonic()
    skip = set(exclude or ())
    with _lock:
        existing = None
        newest = -1.0
        for rid, st in _RUNS.items():
            if rid in skip:
                continue
            if st["session_id"] == sid and not st["done"]:
                if st["created_at"] > newest:
                    newest = st["created_at"]
                    existing = rid
        if existing is not None:
            return existing, False
        rid = f"visible-{uuid4().hex}"
        _RUNS[rid] = {
            "session_id": sid,
            "surface": "",
            "frames": [],
            "base": 0,
            "done": False,
            "last_append_at": now,
            "created_at": now,
            "subscribers": 0,
            "consumed": False,
            "cap_hit": False,
            "retained_py_bytes": 0,
            "total_py_bytes": 0,
            "max_frame_py_bytes": 0,
        }
        return rid, True
