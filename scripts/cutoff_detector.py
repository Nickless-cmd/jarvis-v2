#!/usr/bin/env python3
"""Detektor for ture der ender uden assistent-svar ("tavse cutoffs").

FLYTTET IND I REPOET 14/10-2026
--------------------------------
Scriptet levede fra 30/8 til 14/10 som `/usr/local/sbin/jarvis-cutoff-detector.py`
— uden for git, uden test, usynligt for enhver der laeste koden. Men det skrev
til `central_incidents`, altsaa til Centralen. Maalt 14/10: 307 fund i alt, og
ingen kunne se hvad der skrev dem; jeg ledte selv i repoet fire gange og
konkluderede fejlagtigt "skriveren er ufundet", fordi et instrument uden for
repoet er usynligt for kode-grep.

Det hoerer her. `scripts/` scannes af `api_docs_gen`, importeres direkte i tests,
og baerer i forvejen `silent_chain_verify.py` — samme slags bagud-maaling.

TRE BLINDE PLETTER RETTET SAMME DAG (alle maalt, ikke gaettet)
--------------------------------------------------------------
1. `api_restarted_near` svarede "nej (stroemmen doede)" VED KONSTRUKTION.
   Den ledte efter systemds besked `Started jarvis-api`, som `bs` ikke kunne se.
   Kommentaren paastod at `bs` hverken var i `adm` eller `systemd-journal` —
   det er ikke laengere sandt: gruppen `systemd-journal` (gid 999) blev tilfoejet
   senere, og `bs` ER medlem nu (maalt 14/10: `id` viser `999(systemd-journal)`,
   og journalen giver 9 traef paa baade `Started jarvis-api` og uvicorns
   `Started server process` over 24 timer). Fejlen var altsaa selvhelet —
   men koden kunne ikke SELV se forskel, og ville blive tavst blind igen hvis
   gruppen forsvandt. Den svarer nu `None` ("ved ikke") naar journalen ikke kan
   laeses. Fravaer af svar maa aldrig bekraeftes som svar.
2. "sidste kald '2026-10-09'" var en DATO, ikke et vaerktoejsnavn. Raekkens
   format er `[tool_result:<id>]\\n[<navn>]: …` — med et LINJESKIFT mellem
   klammerne. Parserens `"] ["` fandt ingen i headeren og gled ned i selve
   resultatet, hvor den greb den foerste `] [` den kunne finde. Parseren ligger
   nu i `sidste_vaerktoej()`, er ankret til starten, og har en test.
3. FALSK POSITIV: et run der svarede — bare i en ANDEN session. Detektoren
   maalte assistent-svar i runnets EGEN session. Men `auto-recurring-*` er
   recurring-opgavernes FAELLES auto-session, og baade morgenmedicinen og
   morgenbriefen leverede deres svar gennem `notify_user` til Bjorns samtale.
   Sessionen fik derfor kun `tool`-raekker, og detektoren saa en tavs tur der
   ikke var tavs. Maalt 14/10: begge nats fund (04:20 og 05:05) var falske —
   begge runs staar `completed` i `visible_runs` (44 og 63 s, tom `error`).
   Rettelsen hviler paa den VARIGE kobling run -> session, som er
   `events.kind = 'runtime.autonomous_run_started'` (baerer baade `run_id` og
   `session_id`). `visible_runs` har ingen `session_id`-kolonne, og
   `run_event_log.session_for_run` er in-memory og kan ikke bruges af et
   script. Ligger sessionens sidste besked INDE i et `completed`-run uden fejl
   for NETOP denne session, OG runnet konkret leverede via `notify_user`,
   springes fundet over. `completed` alene er ikke bevis for et svar.

HVORFOR DEN FINDES (30-08-2026)
--------------------------------
Jarvis blev gentagne gange kappet midt i en tur — og INTET sted fangede det:
`visible_runs` fik ingen raekke, runtime-journalen intet spor, `central_incidents`
intet. Koerslen bliver nemlig ikke *fejlet*, den bliver **kasseret**: dens levetid er
bundet til klientens socket, og der findes hverken `is_disconnected` eller
`CancelledError` nogen steder i `apps/api/jarvis_api/`. Forsvinder klienten et
oejeblik, doer turen tavst.

Udelukket ved maaling samme dag: det er IKKE kontekst-bloat (~38k tokens, tool-results
225-699 tegn) og IKKE runde-cap (17 kald brugt, cap er 100, en tidligere tur i samme
session brugte 137). Og det er *tilfaeldigt* — hvilket i sig selv udelukker enhver
deterministisk graense.

DENNE DETEKTOR RETTER INTET. Den goer det usynlige synligt: den observerer kun
resultatet i chat_messages og roerer ikke stream-vejen. Naar den naeste tur bliver
kappet, staar der hvornaar, i hvilken session, hvor mange vaerktoejskald den naaede,
hvad det sidste kald var, og om api'et blev genstartet omkring tidspunktet (som
skelner "processen doede" fra "stroemmen doede").

Brug:
    python scripts/cutoff_detector.py
    JARVIS_CUTOFF_DB=/tmp/kopi.db python scripts/cutoff_detector.py
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

# Repo-roden udledes af filens placering frem for at vaere hardcodet: systemd
# saetter PYTHONPATH, men et script der selv ved hvor det bor kan flyttes.
_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

# JARVIS_CUTOFF_DB lader detektoren testes mod en KOPI af databasen, saa man
# aldrig behoever skrive kunstige raekker ind i den rigtige chat-historik.
DB = os.environ.get("JARVIS_CUTOFF_DB") or os.path.expanduser("~/.jarvis-v2/state/jarvis.db")
STATE = os.environ.get("JARVIS_CUTOFF_STATE") or os.path.expanduser("~/.jarvis-v2/state/cutoff-detector-seen.json")
LOG = os.path.expanduser("~/.jarvis-v2/logs/cutoff-detector.log")

# En tur er "strandet" naar sidste besked er tool/user og der er gaaet saa lang tid
# at et svar burde vaere kommet. 180 s er rundhaandet: enkelte vaerktoejskald tager
# et minut, men tre minutters tavshed efter et tool-resultat er ikke normalt.
STALE_SECONDS = 180
# Kig kun paa aktivitet det seneste doegn — aeldre strandede ture er historik.
LOOKBACK_HOURS = 24

# Journalen kan naegte os indsigt. Det sker som en ADVARSEL paa stderr, mens
# exit-koden stadig er 0 og uddata er tom — altsaa praecis den form hvor et
# "kunne ikke laese" nemt forveksles med et "leste, intet fundet".
_INGEN_JOURNALADGANG = "not seeing messages from other users"


def log(msg: str) -> None:
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as fh:
        fh.write(f"{datetime.now(UTC).isoformat()} {msg}\n")


SEEN_CAP = 500


class _Seen(set):
    """Set der husker INDSAETTELSESRAEKKEFOELGEN, saa beskaering kan bevare de nyeste.

    Foer 15/12-2026 gemte `save_seen` `sorted(seen)[-500:]`: alfabetisk beskaering.
    Noeglerne er `chat-<hex>:<msg>` og `vr:<run>`, saa raekkefoelgen siger intet om
    alder — gamle, allerede rapporterede noegler blev tilfaeldigt droppet, og
    detektoren fyrede igen paa samme session (683 gange i loggen).
    """

    def __init__(self, items=()):
        super().__init__()
        self._order: list[str] = []
        for i in items:
            self.add(i)

    def add(self, item):  # noqa: D401
        if item not in self:
            self._order.append(item)
        super().add(item)

    def newest(self, n: int) -> list[str]:
        return self._order[-n:]


def load_seen() -> set[str]:
    try:
        return _Seen(json.load(open(STATE)))
    except Exception:  # state-filen kan mangle eller vaere halvskrevet — tom liste
        return _Seen()


def save_seen(seen: set[str]) -> None:
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        tmp = STATE + ".tmp"
        keep = seen.newest(SEEN_CAP) if isinstance(seen, _Seen) else sorted(seen)[-SEEN_CAP:]
        with open(tmp, "w") as fh:
            json.dump(keep, fh)
        os.replace(tmp, STATE)
    except Exception:  # best-effort: uskrivbar state maa ikke vaelte detektoren
        pass


def sidste_vaerktoej(content: str) -> str:
    """Vaerktoejsnavnet fra en `tool`-raekkes content — eller "-".

    FORMATET ER MAALT (14/10-2026), ikke gaettet. Raekken ser saadan ud:

        [tool_result:tool-result-96aeff7b806641f5a8d9e34277d1330c]
        [send_ntfy]: Beskeden er leveret til din enhed.

    Der er et LINJESKIFT mellem `]` og `[send_ntfy]:` — ikke et mellemrum.
    Den foerste udgave soegte efter `"] ["`, fandt ingen i headeren, og gled
    derfor ned i selve RESULTATET, hvor den greb den foerste `] [` den kunne
    finde. Maalt konsekvens: fundet kl. 05:04:35 skrev "sidste kald
    '2026-10-09'" — en DATO fra et resultat langt inde i indholdet.

    Ankret til starten med `\\s*` mellem klammerne, saa baade linjeskift- og
    mellemrums-varianten rammes, og et `] [` inde i resultatet ikke kan vinde.
    """
    m = re.match(r"\s*\[[^\]]*\]\s*\[([^\]]{1,80})\]\s*:", str(content or ""))
    if not m:
        return "-"
    # Et logformat med én linje pr. fund maa aldrig kunne braekkes af sit eget
    # indhold (maalt 11/9-2026: et navn med linjeskift delte posten i to).
    return " ".join(m.group(1).split())[:40] or "-"


def til_utc(tekst: object) -> datetime | None:
    """ISO-tidsstreg -> tz-aware datetime, eller None hvis den er ulaesbar.

    Udskilt 14/10-2026: moensteret (parse, og saet UTC hvis tidszonen mangler)
    stod tre steder med hver sin `try/except`. `None` er et aerligt svar her —
    "ved ikke" — og kalderen vaelger selv om posten skal springes over eller
    beholdes med den vaerdi den havde. At gaette en tid ville skrive et forkert
    tal ind i Centralen.
    """
    try:
        t = datetime.fromisoformat(str(tekst))
    except (TypeError, ValueError):  # ikke en ISO-tid => "ved ikke", ikke et gaet
        return None
    return t.replace(tzinfo=UTC) if t.tzinfo is None else t


def api_restarted_near(when: datetime) -> bool | None:
    """Blev jarvis-api genstartet omkring tidspunktet?

    Skelner "processen doede" fra "stroemmen doede" — to helt forskellige fejl
    med samme symptom. Svarer `True`/`False`, eller `None` naar journalen ikke
    kunne laeses: fravaer af svar maa ikke bekraeftes som svar.

    Historikken er vaerd at kende. Kommentaren her stod i den eksterne udgave
    og paastod at skelnen returnerede "nej" VED KONSTRUKTION, fordi `bs` ikke
    var i `adm` eller `systemd-journal`:

        Maalt over 24 timer i den journal vi FAKTISK kan laese:
            "Started jarvis-api"       0
            "Stopped jarvis-api"       0
            "systemd"                  0
            "Started server process"  64   <- uvicorns egen stdout

    Det var sandt den 11/9-2026. Det er ikke sandt nu: `bs` er medlem af
    `systemd-journal` (gid 999), og samme maaling giver 9 traef paa BEGGE
    moenstre over 24 timer (verificeret 14/10). Koden kunne bare ikke selv se
    forskel — og ville blive tavst blind igen hvis gruppen forsvandt. Derfor
    tjekker den nu eksplicit om journalen naegtede adgang.
    """
    try:
        lo = (when - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S")
        hi = (when + timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S")
        p = subprocess.run(
            ["journalctl", "-u", "jarvis-api", "--since", lo, "--until", hi,
             "--no-pager", "-o", "cat"],
            capture_output=True, text=True, timeout=20)
        if _INGEN_JOURNALADGANG in (p.stderr or ""):
            return None
        if p.returncode != 0:
            return None
        # `Started jarvis-api` er systemds EGEN besked; `Started server process`
        # er uvicorns stdout. Vi tager begge — den ene kan vaere skjult for os
        # mens den anden er der.
        return any(m in (p.stdout or "") for m in (
            "Started server process", "Finished server process",
            "Started jarvis-api", "Stopped jarvis-api"))
    except Exception:  # journalen kunne ikke spoerges => "ved ikke", ikke "nej"
        return None


def doede_runs_uden_svar(con, siden_ts: str) -> list[dict]:
    """Runs der DOEDE uden at naa at skrive noget.

    Detektoren laeser `chat_messages`. En tur der doer FOER sin foerste
    skrivning efterlader ingen besked at se paa - og er derfor usynlig for
    netop det instrument vi byggede til at fange den.

    Maalt 11/9-2026: fem ture doede paa `append_chat_message` ->
    `chat session not found`, 6-17 sekunder inde, alle foer den agentiske
    loekke. `visible_runs` baerer alle fem som `failed` med fejlstrengen.
    Detektoren saa nul. (Jarvis' fund.)
    """
    # SKEMAET, IKKE GAETTET. Foerste udgave spurgte efter `session_id` og
    # `error_message`; tabellen har hverken. Faldbacken slugte det, saa hver
    # post kom ud som "? :: ... fejl: (ingen)" - et fund uden indhold, hvilket
    # er praecis den slags tomme bekraeftelse vi har jaget hele natten.
    #   visible_runs: id run_id lane provider model status started_at
    #                 finished_at text_preview error capability_id user_id
    #                 workspace_name
    try:
        rows = con.execute(
            "SELECT run_id, status, started_at, error, lane, provider, model "
            "FROM visible_runs WHERE started_at > ? AND status IN ('failed','cancelled') "
            "ORDER BY started_at DESC LIMIT 40", (siden_ts,)).fetchall()
    except Exception:  # skema-drift: hellere nul fund end at vaelte hele koerslen
        return []
    ud = []
    for r in rows:
        d = dict(r)
        ud.append({
            "run_id": str(d.get("run_id") or ""),
            "lane": str(d.get("lane") or ""),
            "model": f"{d.get('provider') or '?'}/{d.get('model') or '?'}",
            "status": str(d.get("status") or ""),
            "fejl": " ".join(str(d.get("error") or "").split())[:160],
            "started_at": str(d.get("started_at") or ""),
        })
    return ud


# Et run der aldrig fik `finished_at` (processen doede midt i det) maa ikke
# skjule en kappet tur for evigt. Efter en time regnes det ikke laengere som
# levende, og fundet kommer — forsinket, ikke tabt.
AABENT_RUN_MAX_SEKUNDER = 3600


def aabent_run_for_session(con, sid: str) -> bool | None:
    """Har sessionen et visible-run der er startet men ikke afsluttet?

    Maalt 6/12-2026 (incident 18804): et kode-run koerte pytest i 252 s, mens
    tre chat-runs i SAMME session overskrev `visible_runs.active_run`. Noeglen
    holder ét run, saa `turen_koerer_stadig` svarede «ved ikke», og detektoren
    skrev en tavs cutoff 22 s foer testen kom tilbage. Runnet afsluttede pænt
    seks minutter senere.

    `visible_runs` har ingen `session_id`; koblingen staar i
    `runtime.visible_run_tail`, som baerer baade run_id og session_id.
    """
    graense = (datetime.now(UTC) - timedelta(seconds=AABENT_RUN_MAX_SEKUNDER)).isoformat()
    try:
        rows = con.execute(
            "SELECT payload_json FROM events WHERE kind = 'runtime.visible_run_tail' "
            "AND created_at > ? AND payload_json LIKE ?",
            (graense, f'%"{sid}"%')).fetchall()
        run_ids = set()
        for r in rows:
            p = json.loads(r[0] or "{}") or {}
            if p.get("session_id") == sid and p.get("run_id"):
                run_ids.add(str(p["run_id"]))
        if not run_ids:
            return False
        marks = ",".join("?" * len(run_ids))
        aaben = con.execute(
            f"SELECT 1 FROM visible_runs WHERE run_id IN ({marks}) "
            "AND finished_at IS NULL AND started_at > ? LIMIT 1",
            (*run_ids, graense)).fetchone()
    except Exception:  # skema-drift eller DB-hikke: ved ikke, ikke et nej
        return None
    return aaben is not None


def turen_koerer_stadig(con, sid: str) -> bool | None:
    """Er der et LEVENDE visible-run for denne session lige nu?

    Detektoren kunne ikke skelne "turen koerer stadig" fra "turen blev kappet".
    Den saa kun at sidste `chat_messages`-raekke var `tool`/`user` og aeldre end
    STALE_SECONDS - og en tur midt i et langt vaerktoejskald opfylder praecis
    det. De tre nyeste fund i loggen (7, 12 og 17 vaerktoejskald) var netop
    saadanne ture; de blev aldrig kappet.

    `visible_runs.active_run` friskes ved hvert kald, saa raekkens `updated_at`
    er et paalideligt livstegn - uafhaengigt af hvordan nyttelasten er formet.
    """
    if aabent_run_for_session(con, sid) is True:
        return True
    try:
        r = con.execute(
            "SELECT value_json, updated_at FROM runtime_state_kv WHERE key = ?",
            ("visible_runs.active_run",)).fetchone()
        if not r:
            return False
        data = json.loads(r["value_json"] or "{}") or {}
        if not data.get("active"):
            return False
        # Hoejst ét aktivt visible-run ad gangen. Baerer nyttelasten en session,
        # skal den matche; goer den ikke, spaerrer vi kun paa friskhed.
        kendt = str(data.get("session_id") or "")
        if kendt and kendt != sid:
            # Noeglen holder ÉT run. Et samtidigt autonomt run kan have
            # overskrevet den, saa "en anden session er aktiv" udelukker IKKE
            # at DENNE ogsaa er levende. Det er uafgjort, ikke et nej.
            return None
        t = datetime.fromisoformat(str(r["updated_at"]))
        if t.tzinfo is None:
            t = t.replace(tzinfo=UTC)
        return (datetime.now(UTC) - t).total_seconds() < STALE_SECONDS
    except Exception:
        # FOER: `return False` — en DB-hikke blev altsaa til et FUND, ikke til
        # "ved ikke". Det er praecis den sammenblanding vi fjernede fra
        # claim-guarden i nat: fravaer af svar maa ikke bekraeftes som svar.
        return None


def _genstart_dom(restarted: bool | None) -> str:
    """Teksten der gaar i fundet. `None` maa ikke lyde som et svar."""
    if restarted is True:
        return "JA (processen doede)"
    if restarted is False:
        return "nej (stroemmen doede)"
    return "KUNNE IKKE AFGOERES (journalen svarede ikke)"


def run_ids_pr_session(con, cutoff_ts: str) -> dict[str, list[str]]:
    """session_id -> [run_id] for autonome runs startet i vinduet.

    Koblingen run -> session findes ikke i `visible_runs` (ingen `session_id`-
    kolonne) og ikke i `run_event_log` (in-memory, doer med processen). Den
    findes i `events`, hvor `runtime.autonomous_run_started` baerer BEGGE id'er
    — og den tabel er varig og laeses paa tvaers af processer.

    Ét opslag for hele koerslen, ikke ét pr. session: indekset
    `idx_events_kind_created` goer det til ~5 ms for 35 raekker i doegnet.
    """
    ud: dict[str, list[str]] = {}
    try:
        rows = con.execute(
            "SELECT payload_json FROM events "
            "WHERE kind = 'runtime.autonomous_run_started' AND created_at > ?",
            (cutoff_ts,)).fetchall()
    except Exception:  # skema-drift: hellere ingen kobling end at vaelte koerslen
        return ud
    for r in rows:
        try:
            p = json.loads(r["payload_json"] or "{}") or {}
        except Exception:  # ulaesbar nyttelast: spring posten over, gaet ikke
            continue
        sid = str(p.get("session_id") or "")
        rid = str(p.get("run_id") or "")
        if sid and rid:
            ud.setdefault(sid, []).append(rid)
    return ud


def svar_leveret_eksternt(
    con, sid: str, run_ids: list[str], tavs_ts: datetime,
) -> str | None:
    """Leverede et PAENT afsluttet run konkret sit svar i en anden session?

    Returnerer run_id'et hvis ja — ellers None. Det kraever baade
    `status='completed'` med tom `error` OG et succesfuldt `notify_user`-resultat
    i samme sessions run-vindue. Et completed run er ikke i sig selv et svar:
    en kappet tur kan stadig blive lukket som completed.

    Tidskriteriet: sessionens sidste besked skal ligge INDE i runnets vindue
    [started_at, finished_at]. Maalt 14/10 rammer det begge nats falske fund
    praecist, uden tolerance — 04:15:28 i [04:14:28, 04:15:31] og 05:01:08 i
    [05:00:28, 05:01:12].
    """
    if not run_ids:
        return None
    pladsholdere = ",".join("?" * len(run_ids))
    try:
        rows = con.execute(
            f"SELECT run_id, status, error, started_at, finished_at FROM visible_runs "
            f"WHERE run_id IN ({pladsholdere})", run_ids).fetchall()
    except Exception:  # skema-drift: hellere intet svar end et gaettet
        return None
    for r in rows:
        if str(r["status"] or "").lower() != "completed":
            continue
        if str(r["error"] or "").strip():
            continue  # afsluttet MED fejl — ikke et svar
        start = til_utc(r["started_at"])
        slut = til_utc(r["finished_at"])
        if start is None or slut is None:
            continue
        if not start <= tavs_ts <= slut:
            continue
        try:
            leveringer = con.execute(
                "SELECT content FROM chat_messages "
                "WHERE session_id = ? AND role = 'tool' "
                "AND created_at >= ? AND created_at <= ?",
                (sid, str(r["started_at"]), str(r["finished_at"])),
            ).fetchall()
        except Exception:  # uden leveringsbevis maa completed ikke daempe
            continue
        for levering in leveringer:
            content = str(levering["content"] or "")
            if (sidste_vaerktoej(content) == "notify_user"
                    and "Delivered to:" in content):
                return str(r["run_id"])
    return None


def run_startet_for_session(con, sid: str, efter_ts: str) -> bool | None:
    """Blev der overhovedet STARTET et run for denne session efter beskeden?

    Målt 31/10-2026: Mikkels tur kl. 11:27:42 blev afvist med HTTP 403 af
    enheds-reglen. Beskeden blev persisteret (channel.chat_message_appended),
    men der blev aldrig oprettet et run — `visible_runs` havde nul rækker for
    sessionen. Detektoren kaldte det «tavs cutoff: 0 værktøjskald, 0s» og
    sendte fejlsøgningen efter en død stream i timevis.

    True = et run blev startet (en kappet tur er stadig den rigtige dom).
    False = intet run blev nogensinde oprettet — anmodningen blev afvist før
            streamen, og Jarvis' loop var aldrig involveret.
    None = kunne ikke afgøres; dommen må ikke blive skarpere end målingen.
    """
    try:
        r = con.execute(
            "SELECT 1 FROM events WHERE kind IN "
            "('runtime.visible_run_tail', 'runtime.autonomous_run_started') "
            "AND created_at > ? AND payload_json LIKE ? LIMIT 1",
            (efter_ts, f'%"{sid}"%')).fetchone()
    except Exception:  # skema-drift: hellere ingen dom end en gaettet
        return None
    if r is not None:
        return True
    # En rutinekoersel efterlader sig ingen af de to events — dens levetid staar
    # i `routine_runs`. Uden dette fald er svaret altid "aldrig startet" for en
    # rutine-session, uanset hvor mange gange den faktisk koerte.
    return _rutine_run_startet(con, sid, efter_ts)


RUTINE_SESSION_PRAEFIKS = "routine-"
# Rutinens beskeder skrives ved AFLUTNING, saa `finished_at` ligger typisk
# millisekunder foer beskedens tidsstempel. Vinduet skal vaere snavert: et run
# fra en TIDLIGERE tur maa ikke goere en afvist tur til en kappet tur — samme
# vaern som `test_event_foer_beskeden_taeller_ikke` vogter.
RUTINE_VINDUE_SEKUNDER = 120


def _rutine_run_startet(con, sid: str, efter_ts: str) -> bool | None:
    """Blev der startet en RUTINEKOERSEL der svarer til beskeden?

    Maalt 21/11-2026 (incident 17698): nattrutinen «Sansernes Arkiv» koerte
    `run_0a40d4c0be…` fra 21:02:43 til 21:05:19 og skrev BAADE bruger- og
    assistent-raekken kl. 21:05:19.355217. Detektoren kaldte turen «aldrig
    startet», fordi den kun kigger efter events EFTER beskedens tidsstempel —
    og rutinens start ligger 157 sekunder FOER den.

    `session_id` er tom i 235 af 238 `routine_runs`-raekker, saa koblingen gaar
    gennem navnet: rutinens session er `routine-<routine_id>`.
    """
    if not sid.startswith(RUTINE_SESSION_PRAEFIKS):
        return False
    besked_ts = til_utc(efter_ts)
    if besked_ts is None:
        return None
    try:
        rows = con.execute(
            "SELECT finished_at FROM routine_runs "
            "WHERE routine_id = ? AND finished_at IS NOT NULL "
            "ORDER BY finished_at DESC LIMIT 3",
            (sid[len(RUTINE_SESSION_PRAEFIKS):],)).fetchall()
    except Exception:  # aeldre db uden tabellen: "ved ikke", ikke "afvist"
        return None
    for r in rows:
        slut = til_utc(r["finished_at"])
        if slut is None:
            continue
        if abs((besked_ts - slut).total_seconds()) <= RUTINE_VINDUE_SEKUNDER:
            return True
    return False


def beskeder_for_session(con, sid: str, limit: int = 60) -> list:
    """Nyeste besked foerst — med INSERTIONSRAEKKEFOELGE som tie-break.

    Maalt 21/11-2026 (incident 17698): en rutinekoersel persisterer baade
    bruger- og assistent-raekken ved afslutning, saa de har IDENTISK
    `created_at` (begge 21:05:19.355217). Uden et tie-break returnerede SQLite
    `user` foerst, og detektoren saa en tur uden svar — selv om assistent-
    svaret laa paa naeste raekke og turen sluttede paent.

    `rowid` frem for `id`: i produktion er `id` INTEGER PRIMARY KEY og altsaa
    det samme, men test-fixturene opretter tabellen uden den kolonne.
    """
    return con.execute(
        "SELECT message_id, role, content, created_at FROM chat_messages "
        "WHERE session_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
        (sid, limit)).fetchall()


def _kort_udfald(con, message_id: str) -> str:
    """Et godkendelses-korts udfald — ``pending`` naar det ikke kan afgoeres.

    Maalt 22/11-2026: raekken baerer ``status`` i ``content_json``
    (``approved``/``denied``/``pending``). Kan feltet ikke laeses — fx i en
    test-fixture uden kolonnen — behandles kortet som ``pending``. Tvivl maa
    ikke goere en tavs tur til en besvaret tur.
    """
    try:
        row = con.execute(
            "SELECT content_json FROM chat_messages WHERE message_id = ?",
            (message_id,)).fetchone()
    except Exception:      # skema uden content_json: svar ikke skarpere end maalt
        return "pending"
    if row is None or not row["content_json"]:
        return "pending"
    try:
        blokke = json.loads(row["content_json"])
    except Exception:      # ulaesbar JSON: svar «ved ikke» frem for at gætte et udfald
        return "pending"
    if not isinstance(blokke, list):
        return "pending"
    for blok in blokke:
        if isinstance(blok, dict) and blok.get("type") == "approval":
            status = str(blok.get("status") or "").strip()
            if status:
                return status
    return "pending"


def svar_foer_sene_kort(con, rows) -> bool:
    """Svarede turen — og kom de nyeste raekker fra godkendelses-afviklingen?

    Maalt 22/11-2026 (incident 17722): turen svarede kl. 22:28:07 og sluttede
    paent. Ni minutter senere blev to kort afgjort, og
    `resolve_pending_approval` skrev `approval_request` + `tool` ind i
    SAMTALEN — efter svaret. Detektoren kigger paa den NYESTE raekke, saa den
    skrev «turen endte uden assistent-svar» om en tur der havde svaret.

    Et AFVENTENDE kort er det modsatte tilfaelde: det blev vist MIDT i turen,
    foer svaret. Det maa ikke springes over — en tur der doede med et aabent
    kort ER en tavs tur, og fejlen skal blive staaende.

    Det parrede `tool`-svar skrives i samme sekund som kortet; derfor parres
    de paa tidsstemplet og ikke paa raekkefoelgen alene.
    """
    i = 0
    set_kort = False
    kort_ts = None
    while i < len(rows):
        rolle = str(rows[i]["role"] or "")
        if rolle == "approval_request":
            if _kort_udfald(con, str(rows[i]["message_id"])) == "pending":
                return False
            set_kort = True
            kort_ts = til_utc(rows[i]["created_at"])
            i += 1
            continue
        if rolle == "tool" and set_kort:
            ts = til_utc(rows[i]["created_at"])
            if kort_ts is not None and ts is not None and abs((ts - kort_ts).total_seconds()) <= 2:
                i += 1
                continue
        break
    if not set_kort or i >= len(rows):
        return False
    return str(rows[i]["role"] or "") == "assistant"


def main() -> int:
    if not os.path.exists(DB):
        return 0
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    cutoff_ts = (datetime.now(UTC) - timedelta(hours=LOOKBACK_HOURS)).isoformat()

    sessions = [r[0] for r in con.execute(
        "SELECT DISTINCT session_id FROM chat_messages WHERE created_at > ?",
        (cutoff_ts,)).fetchall()]

    # Koblingen run -> session bygges ÉN gang for hele koerslen. Uden den kan vi
    # ikke se at et svar blev leveret i en anden session (docstring, plet 3).
    runs_pr_session = run_ids_pr_session(con, cutoff_ts)

    seen = load_seen()
    found = 0

    # DEN ANDEN KLASSE: runs der doede foer deres foerste skrivning. De har
    # ingen `chat_messages`-raekke, saa loekken nedenfor kan ikke se dem.
    for _d in doede_runs_uden_svar(con, cutoff_ts):
        _key = f"vr:{_d['run_id']}"
        if _key in seen:
            continue
        seen.add(_key)
        found += 1
        log(f"{_d['run_id'][:28]} :: doedt run uden svar: {_d['status']} "
            f"({_d['lane']} {_d['model']}) start {_d['started_at'][11:19]}, "
            f"fejl: {_d['fejl'] or '(ingen fejlstreng gemt)'}")

    for sid in sessions:
        rows = beskeder_for_session(con, sid)
        if not rows:
            continue
        last = rows[0]
        if last["role"] == "assistant":
            continue  # turen sluttede pænt
        if last["role"] == "compact_marker":
            # En compact_marker skrives EFTER svaret (343 raekker i basen). Den er
            # ikke et manglende svar — men den maa kun godkendes hvis der ligger et
            # assistent-svar i SAMME tur. Ellers er turen reelt strandet, og
            # markoeren maa ikke skjule det.
            svarede = False
            for _r in rows[1:]:
                if _r["role"] == "user":
                    break          # turen startede her — intet svar inden
                if _r["role"] == "assistant":
                    svarede = True
                    break
            if svarede:
                continue  # turen svarede, markoeren kom bagefter

        if svar_foer_sene_kort(con, rows):
            # Turen svarede, og de nyeste raekker er et AFGJORT kort skrevet af
            # godkendelses-afviklingen bagefter. Ikke en tavs tur.
            continue

        last_at = til_utc(last["created_at"])
        if last_at is None:
            continue  # ulaesbar tidsstreg: spring posten over, gaet ikke
        age = (datetime.now(UTC) - last_at).total_seconds()
        if age < STALE_SECONDS:
            continue  # kan stadig vaere i gang

        key = f"{sid}:{last['message_id']}"
        if key in seen:
            continue

        _levende = turen_koerer_stadig(con, sid)
        if _levende is True:
            continue   # den er i gang - ikke kappet

        # Svarede et run i DENNE session — bare et andet sted hen? Saa er den
        # manglende assistent-raekke det RIGTIGE udfald, ikke en kappet tur.
        if svar_leveret_eksternt(con, sid, runs_pr_session.get(sid, []), last_at):
            continue

        # Forensik: hvor langt naaede turen?
        tools = 0
        started = last_at
        last_tool = "-"
        for r in rows:  # nyeste foerst
            if r["role"] == "tool":
                tools += 1
                if last_tool == "-":
                    last_tool = sidste_vaerktoej(r["content"])
            elif r["role"] == "user":
                # Turen startede her. Er tidsstegen ulaesbar, beholdes `last_at`
                # som start — den er sat foer loekken, saa `started` er bundet
                # uanset hvad, og en varighed paa 0s er aerligere end et gaet.
                fundet_start = til_utc(r["created_at"])
                if fundet_start is not None:
                    started = fundet_start
                break
        dur = int((last_at - started).total_seconds())
        restarted = api_restarted_near(last_at)

        # 31/10-2026: blev turen overhovedet STARTET? En klient der afvises før
        # streamen persisterer sin besked, men opretter intet run. Det er ikke
        # en kappet tur, og at kalde det en «tavs cutoff» peger fejlsøgningen
        # det forkerte sted hen — mod Jarvis' loop i stedet for klientens 403.
        _startet = run_startet_for_session(con, sid, started.isoformat())
        if _startet is False:
            _msg = (f"turen blev ALDRIG STARTET: beskeden blev persisteret, men intet run "
                    f"blev oprettet. Det er ikke en kappet stream — den mest sandsynlige "
                    f"aarsag er at anmodningen blev afvist foer streamen (fx 403 fra "
                    f"enheds-reglen). Tjek klientens HTTP-status, ikke Jarvis' loop. "
                    f"tavs i {int(age)}s")
            _msg = " ".join(_msg.split())
            log(f"{sid} :: {_msg}")
            try:
                from core.runtime.db_central_incidents import record_central_incident
                record_central_incident(
                    cluster="runtime", nerve="turn_never_started",
                    kind="turn_rejected_before_stream",
                    severity="warning", message=_msg, session_id=sid, dedup=True)
            except Exception as e:  # aldrig lade detektoren vaelte noget
                log(f"kunne ikke skrive central incident: {e}")
            seen.add(key)
            found += 1
            continue

        msg = (f"tavs cutoff: turen endte uden assistent-svar efter {tools} værktøjskald "
               f"({dur}s), sidste kald '{last_tool}', tavs i {int(age)}s. "
               f"api-genstart omkring tidspunktet: {_genstart_dom(restarted)}"
               + ("" if _levende is not None
                  else ". LEVENDE TUR: KUNNE IKKE AFGØRES — dommen er svagere end den ser ud"))
        msg = " ".join(msg.split())
        log(f"{sid} :: {msg}")

        try:
            from core.runtime.db_central_incidents import record_central_incident
            record_central_incident(
                cluster="runtime", nerve="silent_cutoff", kind="turn_without_reply",
                severity="error", message=msg, session_id=sid, dedup=True)
        except Exception as e:  # aldrig lade detektoren vaelte noget
            log(f"kunne ikke skrive central incident: {e}")

        seen.add(key)
        found += 1

    save_seen(seen)
    if found:
        print(f"registreret {found} tavse cutoff(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
