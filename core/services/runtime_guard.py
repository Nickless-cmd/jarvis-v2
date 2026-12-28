"""Vagt: rejs `jarvis-runtime` når den er død.

## Hullet, målt 18/10-2026

Runtime lå død i **55 minutter** (19:32:47 → 20:28:05) uden at nogen rejste
den. Bjørn opdagede det, ikke systemet. Tre ting gjorde det muligt, alle målt:

1. **Begge units har `Restart=on-failure`.** En pæn SIGTERM giver exit 0, og
   systemd genstarter derfor *aldrig* en frivilligt stoppet service. Det var
   ikke et crash — journalen viser `Deactivated successfully`, 31/31
   nedlukningstrin, 2,07 s.
2. **`/health` på 8080 svarede `ok` hele tiden.** API og runtime er to
   services på to porte, og API'ets svar er ikke bevis på at hjertet slår.
   Derfor kunne hele samtalen køre videre oven på en død runtime.
3. **Der fandtes ingen vagt.** Fem `jarvis-*`-timers kørte (memtrack,
   cutoff-detector, mem-guard, model-sweep, account2-v6) — ingen af dem
   spurgte om runtime levede.

## Hvorfor vagten ikke bor i runtime

Det er den vigtigste arkitektur-beslutning her. En vagt inde i runtime's eget
heartbeat kan pr. definition ikke rejse runtime når runtime er død. Den skal
køre **udenfor**, som en systemd-timer. Alt nedenfor er derfor ren logik der
kan kaldes fra en oneshot-service, ikke fra et heartbeat-tick.

## Tilstande under opstart og drift

`aktiv` og `sund` er ikke det samme, og forskellen er farlig:

| systemd | port 8011 | betydning | handling |
|---|---|---|---|
| active | svarer | sund | intet |
| inactive | intet svar | død | **start** |
| active | intet svar | ny hovedproces inden for opstartsfristen | **vent** |
| active | intet svar | hængt proces | **restart** |
| inactive | svarer | nogen ANDEN holder porten | **blind** — ingen handling |

Den sidste række er den vigtige. Svarer porten men systemd siger «ikke aktiv»,
så er det ikke vores runtime der svarer — og at starte en ny ville enten fejle
på portkollision eller give to processer der kæmper om samme port. Vi ved det
ikke, og så gætter vi ikke: vi melder blindhed. Samme kontrakt som
`ci_status_watch` (rate-limit er blindhed, ikke sundhed).

## Rate-limit: en vagt der selv bliver problemet

Rejser den tre gange inden for 30 minutter uden at tilstanden holder, stopper
den og melder det i stedet. En vagt der genstarter i ring er værre end ingen
vagt — den skjuler årsagen og brænder CPU. Grænsen er målt mod den konkrete
fejl: en enkelt genstart tog 6 sekunder (20:28:00 → 20:28:06), så tre forsøg
inden for 30 minutter er rigelig luft til en ægte hikke og alt for lidt til en
genstarts-loop.

## Loggen har altid en STARTLINJE

Hver kørsel skriver én linje, også når alt er i orden. En 0-byte log kan ikke
skelne «aldrig kørt» fra «dræbt undervejs» fra «venter stadig» — den skelnen
er hele pointen med en vagt, så loggen må ikke være tavs når den er rask.

## OOM-detektion (målt 19/12-2026)

`jarvis-runtime` blev OOM-dræbt kl. 03:01:43 (`CONSTRAINT_MEMCG`, 7G peak).
Systemd genstartede den efter 5 sekunder (`Restart=always`), og kl. 03:02:07
loggede vagten `aktiv=active sund=True -> ok` uden spor af dræbningen.
Yderligere nulstiller systemd `Result` til `success` ved næste start, så en
vagt der kun læser `Result` eller `/health` bliver blind for OOM-kills.

Derfor læser vagten på hver kørsel både:
1. `systemctl show jarvis-runtime -p Result -p NRestarts -p ExecMainStatus -p InvocationID`
2. systemd's egne enhedsbeskeder i journalen (`UNIT=jarvis-runtime.service _PID=1`),
   fremadskridende via `--after-cursor` (fallback `--since -180s`), og
3. kernens OOM-linjer via `journalctl -k` (best-effort; kan være tom i LXC).

Opdages et OOM-kill — enten direkte (`Result=oom-kill`) eller efter genstart
via `NRestarts`-delta/journal — vil vagten:
(a) logge tydeligt og skelne `oom-kill` fra `success` og `signal`,
(b) varsle Bjørn via ntfy med cooldown, og
(c) publicere eventet `runtime.oom_kill_detected` (flushet til SQLite), så
    OOM-kills kan tælles over tid.
"""
from __future__ import annotations

import json
import logging
import subprocess
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic_ns
from typing import Any

logger = logging.getLogger(__name__)

#: Runtime'ens port. API'et er 8080 og siger intet om denne.
PORT = 8011
SERVICE = "jarvis-runtime"

#: Systemd's officielle MESSAGE_ID for "The kernel OOM killer killed some processes in this unit."
_SYSTEMD_OOM_MESSAGE_ID = "fe6faa94e7774663a0da52717891d8ef"

#: Fallback-vindue i journalen når der endnu ikke findes en gemt cursor (fx første kørsel).
_OOM_JOURNAL_VINDUE_SEKUNDER = 180

#: Hvor længe vi venter på at en rejst service svarer, før vi kalder det fejl.
START_VENT_SEKUNDER = 25

#: Hvor mange rejs-forsøg der må ske inden for vinduet før vagten giver op.
MAKS_FORSOEG = 3
FORSOEG_VINDUE = timedelta(minutes=30)

#: Én notifikation pr. tilstand pr. dette interval. Uden den ville en vedvarende
#: fejl ringe på Bjørns telefon hvert minut.
VARSEL_COOLDOWN = timedelta(minutes=15)

#: Anon-loft for den FOREBYGGENDE genstart af runtime.
#:
#: MÅLT 16.–20/12-2026: kernen dræbte runtime ni gange med `anon-rss ~5,05 GiB`
#: (memory.max 7 GiB + 1 GiB swap; page cache er reclaimable og tælles ikke med).
#: Normal drift er 0,8–3,1 GiB anon, og spidser er målt til 4,01 GiB. 4 GiB udløste
#: derfor genstart på normaldrift (målt 24/12-2026: hver 1,5–3 time). Hævet til
#: 4,3 GiB: 0,29 GiB over den målte spids og 0,3 GiB under det hårde loft.
MEM_ANON_TAERSKEL = int(4.3 * 1024**3)

#: High pressure is a warning, never proof that a healthy service is idle.
#: The systemd memory limit and recovery of a dead service are unchanged.
MEM_ANON_HAARDT_LOFT = int(4.6 * 1024**3)

#: Genstarten må ikke selv blive en løkke: fejler den, prøver vi igen efter dette.
MEM_GENSTART_COOLDOWN = timedelta(minutes=15)

#: Rod for cgroup-fs. Egen konstant så parseren kan testes uden at røre hostens.
_CGROUP_ROOT = Path("/sys/fs/cgroup")


def laes_anon_bytes(service: str = SERVICE) -> int | None:
    """Læs `anon` fra service-cgroup'ens memory.stat — None hvis den ikke kan læses.

    `memory.current` tæller også page cache, og den frigiver kernen selv under
    pres (samme fejl bed mem-guard på api'et 7/9-2026: den genstartede en rask
    proces tre gange på et cache-tal). Det tal der vælter loftet er `anon`.
    """
    try:
        svar = subprocess.run(
            ["systemctl", "show", service, "-p", "ControlGroup", "--value"],
            capture_output=True, text=True, timeout=10, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("runtime_guard: kunne ikke laese ControlGroup: %s", exc)
        return None
    cg = (svar.stdout or "").strip()
    if not cg:
        return None
    try:
        with open(_CGROUP_ROOT / cg.lstrip("/") / "memory.stat", encoding="utf-8") as fh:
            for linje in fh:
                dele = linje.split()
                if len(dele) == 2 and dele[0] == "anon":
                    return int(dele[1])
    except (OSError, ValueError) as exc:
        logger.warning("runtime_guard: kunne ikke laese memory.stat: %s", exc)
    return None


def _registrér_memgenstart(*, anon_bytes: int, health_after: bool) -> None:
    """Skriv den forebyggende genstart til Central, så den kan tælles over tid."""
    try:
        from core.runtime.db_central_incidents import record_central_incident

        record_central_incident(
            cluster="runtime", nerve="guard_restart", kind="memory_restart",
            severity="warning",
            message=(
                f"Runtime brugte {anon_bytes / 1024**3:.2f} GiB anon af 7 GiB loftet; "
                f"vagten genstartede den forebyggende. Sund efter: {health_after}."
            ),
        )
    except Exception as exc:
        logger.warning("runtime_guard: Central-incident fejlede: %s", exc)


def _aktiv_tur() -> str:
    """Run-id på en levende synlig tur, ``""`` hvis ingen, ``"?"`` hvis det ikke kan afgøres (så venter vi hellere).

    Samme forespørgsel som `scripts/deferred_restart.py` (der også kører i en separat proces): den aktive tilstand og
    `is_visible_run_alive`, som kontrollerer at runnet faktisk lever og ikke bare står i tilstanden.
    """
    try:
        # Multiple autonomous conversations can overlap. The most recent
        # shared visible slot alone does not represent every live worker.
        from core.services import in_flight_runs
        live = in_flight_runs.levende_koersler()
        if live:
            return str(live[0].get("run_id") or "?")
    except Exception:
        logger.warning("runtime_guard: running journal unavailable", exc_info=True)
        return "?"
    try:
        from core.services.visible_runs import is_visible_run_alive
        from core.services.visible_runs_sections.run_control_state import _get_active_visible_run_state
    except Exception:
        logger.warning("runtime_guard: kan ikke importere aktiv-tilstanden", exc_info=True)
        return "?"
    try:
        rid = str((_get_active_visible_run_state() or {}).get("run_id") or "")
    except Exception:
        logger.warning("runtime_guard: kunne ikke laese aktiv-tilstanden", exc_info=True)
        return "?"
    if not rid:
        return ""
    try:
        return rid if is_visible_run_alive(rid) else ""
    except Exception:
        logger.warning("runtime_guard: kunne ikke doemme run %s", rid[:12], exc_info=True)
        return "?"


def _haandter_memtryk(state: dict[str, Any]) -> dict[str, Any]:
    """Forebyggende genstart når anon nærmer sig cgroup-loftet.

    Kernen dræber den største proces i cgroup'en (uvicorn) når memory.max
    rammes — et SIGKILL midt i arbejdet, og systemd nulstiller `Result` så
    sporet forsvinder. En genstart ved 4,3 GiB anon koster ~5 s og efterlader
    en linje i loggen.
    """
    anon = laes_anon_bytes()
    udfald: dict[str, Any] = {
        "anon_bytes": anon,
        "taerskel_bytes": MEM_ANON_TAERSKEL,
        "genstartet": False,
    }
    if anon is None or anon <= MEM_ANON_TAERSKEL:
        return udfald

    nu = _nu()
    sidst_tekst = str(state.get("mem_genstart") or "")
    if sidst_tekst:
        try:
            if nu - datetime.fromisoformat(sidst_tekst) < MEM_GENSTART_COOLDOWN:
                udfald["cooldown"] = True
                _log(
                    f"anon={anon / 1024**3:.2f} GiB > taerskel "
                    f"{MEM_ANON_TAERSKEL / 1024**3:.1f} GiB — inden for cooldown, genstarter ikke"
                )
                return udfald
        except ValueError:
            # Utæt stempel betyder «vi ved ikke hvornår» — genstart frem for at vente.
            pass

    gb = anon / 1024**3
    tur = _aktiv_tur()
    if tur:
        udfald.update(udskudt=True, tur=tur, hoejt_tryk=anon >= MEM_ANON_HAARDT_LOFT)
        _log(f"anon={gb:.2f} GiB — tur {tur[:12]} aktiv eller ukendt, venter paa idle")
        return udfald
    _log(
        f"anon={gb:.2f} GiB > {MEM_ANON_TAERSKEL / 1024**3:.1f} GiB "
        f"(loft 7 GiB) -> forebyggende genstart"
    )
    ok, detalje = _rejs("restart")
    udfald["genstartet"] = ok
    udfald["detalje"] = detalje

    if not ok:
        _log(f"forebyggende genstart MISLYKKEDES: {detalje}")
        udfald["varslet"] = _varsl(
            f"Runtime brugte {gb:.1f} GB anon og jeg kunne ikke genstarte den: {detalje}",
            "Jarvis runtime-vagt: kunne ikke genstarte", state=state, noegle="memmislykket",
        )
        return udfald

    state["mem_genstart"] = _nu().isoformat()
    import time

    svarer = False
    for _ in range(START_VENT_SEKUNDER):
        time.sleep(1)
        if probe_health():
            svarer = True
            break
    udfald["sund_efter"] = svarer
    _registrér_memgenstart(anon_bytes=anon, health_after=svarer)
    _log(
        f"forebyggende genstart UDFOERT, port {PORT} svarer "
        f"{'igen' if svarer else 'IKKE'}"
    )
    udfald["varslet"] = _varsl(
        f"Runtime brugte {gb:.1f} GB anon af 7 GB loftet — jeg genstartede den før "
        f"kernen naaede at OOM-draebe den. Port {PORT} svarer "
        f"{'igen' if svarer else 'IKKE'}.",
        "Jarvis runtime-vagt: forebyggende genstart", state=state, noegle="memgenstart",
    )
    return udfald

#: Loggen ligger under `~/.jarvis-v2/logs/` og ikke i `/var/log`, fordi vagten
#: kører som `bs` — og det SKAL den: `ntfy_gateway._load_config()` og
#: `Path.home()` peger på Bjørns config, så en root-proces ville lede efter
#: `/root/.jarvis-v2/config/runtime.json`, ikke finde den, og tie stille om
#: at den ikke kunne varsle. Målt 18/10-2026: første udgave skrev til
#: `/var/log` og fik `Permission denied` — vagten kørte, men efterlod ingen
#: spor, hvilket er præcis den tavshed en vagt ikke må have.
_LOG_STI = Path.home() / ".jarvis-v2" / "logs" / "runtime-guard.log"
_STATE_STI = Path.home() / ".jarvis-v2" / "state" / "runtime_guard.json"


def _nu() -> datetime:
    return datetime.now(UTC)


def _parse_int(vaerdi: str | None) -> int | None:
    if vaerdi is None:
        return None
    tekst = str(vaerdi).strip()
    if not tekst:
        return None
    try:
        return int(tekst)
    except ValueError:  # journalfeltet er ikke et tal - behandles som ukendt
        return None


def _parse_journal_ts(raat: Any) -> str:
    """Konvertér journalctl's `__REALTIME_TIMESTAMP` (mikrosekunder) til ISO UTC."""
    us = _parse_int(str(raat) if raat is not None else None)
    if us is None or us <= 0:
        return ""
    try:
        return datetime.fromtimestamp(us / 1_000_000, tz=UTC).isoformat()
    except (OSError, OverflowError, ValueError):  # ugyldigt tidsstempel i journalen
        return ""


def probe_health(port: int = PORT, timeout: float = 3.0) -> bool:
    """Svarer runtime'ens `/health`? Netværksfejl betyder NEJ, ikke «ved det ikke».

    Vi spørger bevidst det samme endpoint som `restart_self`'s smoke-test gør.
    En proces der kører men ikke svarer er præcis den tilstand en
    `Restart=on-failure` aldrig fanger.
    """
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/health", timeout=timeout
        ) as svar:
            return svar.status == 200
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError):  # porten er LUKKET — det er et svar, ikke en fejl der må kaste
        return False


def systemd_tilstand(service: str = SERVICE) -> str:
    """`active`, `inactive`, `activating`, `deactivating` eller `unknown`.

    `activating`/`deactivating` er ikke «død» — det er en planlagt overgang, og
    vagten må ikke blande sig. Målt 18/10-2026: en genstart af runtime tager
    ~6 sekunder, så et minut-interval rammer det vindue jævnligt.
    """
    try:
        svar = subprocess.run(
            ["systemctl", "is-active", service],
            capture_output=True, text=True, timeout=10, check=False,
        )
        tekst = (svar.stdout or "").strip()
        return tekst or "unknown"
    except (OSError, subprocess.SubprocessError):  # kan vi ikke SPØRGE systemd, er svaret ukendt — ikke «død», så vagten venter
        return "unknown"


def laes_systemd_status(service: str = SERVICE) -> dict[str, Any]:
    """Læs `Result`, `NRestarts`, `ExecMainStatus` (og `InvocationID`) fra systemd.

    Systemd nulstiller `Result` til `success` ved næste opstart, så `Result`
    alene fanger kun OOM i det korte vindue før systemd genstarter enheden.
    Sammen med `NRestarts`-delta og journalen kan et OOM-kill ikke skjules.
    """
    ukendt: dict[str, Any] = {
        "result": "unknown",
        "n_restarts": None,
        "exec_main_status": None,
        "invocation_id": "",
    }
    try:
        svar = subprocess.run(
            [
                "systemctl", "show", service,
                "-p", "Result",
                "-p", "NRestarts",
                "-p", "ExecMainStatus",
                "-p", "InvocationID",
                "-p", "ActiveState",
                "-p", "SubState",
                "-p", "MainPID",
                "-p", "ExecMainStartTimestampMonotonic",
            ],
            capture_output=True, text=True, timeout=10, check=False,
        )
        if svar.returncode != 0:
            return ukendt
    except (OSError, subprocess.SubprocessError):  # systemctl utilgaengelig - status er ukendt
        return ukendt

    felter: dict[str, str] = {}
    for linje in (svar.stdout or "").splitlines():
        if "=" not in linje:
            continue
        noegle, _, vaerdi = linje.partition("=")
        felter[noegle.strip()] = vaerdi.strip()

    if not felter:
        return ukendt

    result_raat = (felter.get("Result") or "").strip().lower()
    status = {
        "result": result_raat or "unknown",
        "n_restarts": _parse_int(felter.get("NRestarts")),
        "exec_main_status": _parse_int(felter.get("ExecMainStatus")),
        "invocation_id": (felter.get("InvocationID") or "").strip(),
    }
    # Type=simple announces active before uvicorn starts listening. systemd
    # reports microseconds on the same monotonic clock as monotonic_ns().
    start_us = _parse_int(felter.get("ExecMainStartTimestampMonotonic"))
    if (felter.get("ActiveState") == "active" and felter.get("SubState") == "running"
            and (_parse_int(felter.get("MainPID")) or 0) > 0 and start_us is not None and start_us > 0):
        status["age_us"] = monotonic_ns() // 1_000 - start_us
    return status


def _er_systemd_oom_entry(entry: dict[str, Any]) -> bool:
    unit_result = str(entry.get("UNIT_RESULT") or "").strip().lower()
    if unit_result == "oom-kill":
        return True
    msg_id = str(entry.get("MESSAGE_ID") or "").strip().lower()
    if msg_id == _SYSTEMD_OOM_MESSAGE_ID:
        return True
    msg_low = str(entry.get("MESSAGE") or "").lower()
    return (
        "failed with result 'oom-kill'" in msg_low
        or "oom killer killed" in msg_low
        or "oom-kill" in msg_low
    )


def laes_systemd_oom_journal(
    service: str = SERVICE,
    *,
    siden_cursor: str = "",
    siden_sekunder: int = _OOM_JOURNAL_VINDUE_SEKUNDER,
) -> dict[str, Any]:
    """Læs systemd PID 1's egne livscyklus-linjer for enheden fra journalen.

    Filtrering på `UNIT=<service>.service _PID=1` springer applikationens egne
    loglinjer over og læser kun systemd's afslutnings- og OOM-meddelelser.
    Med `siden_cursor` avancerer vi uden huller eller dubletter mellem ticks.
    """
    tom: dict[str, Any] = {
        "oom_fundet": False,
        "oom_linjer": [],
        "seneste_unit_result": "",
        "oom_invocation_id": "",
        "oom_tid": "",
        "memory_peak_linje": "",
        "cursor": siden_cursor,
    }
    unit = service if service.endswith(".service") else f"{service}.service"
    basis_cmd = ["journalctl", f"UNIT={unit}", "_PID=1", "-o", "json", "--no-pager"]

    def _koer(ekstra: list[str]) -> subprocess.CompletedProcess[str] | None:
        try:
            return subprocess.run(
                basis_cmd + ekstra,
                capture_output=True, text=True, timeout=10, check=False,
            )
        except (OSError, subprocess.SubprocessError):  # journalctl utilgaengelig - ingen loglinjer
            return None

    svar = _koer([f"--after-cursor={siden_cursor}"]) if siden_cursor else _koer(["--since", f"-{siden_sekunder}s"])
    if svar is None:
        return tom
    # En forældet cursor efter journal-rotation fejler med non-zero; fald tilbage til tidsvinduet.
    if svar.returncode != 0 and siden_cursor:
        svar = _koer(["--since", f"-{siden_sekunder}s"])
        if svar is None or svar.returncode != 0:
            return tom
    elif svar.returncode != 0:
        return tom

    oom_fundet = False
    oom_linjer: list[str] = []
    seneste_unit_result = ""
    oom_invocation_id = ""
    oom_tid = ""
    memory_peak_linje = ""
    sidste_cursor = siden_cursor

    for raa_linje in (svar.stdout or "").splitlines():
        tekst = raa_linje.strip()
        if not tekst:
            continue
        try:
            entry = json.loads(tekst)
        except ValueError:  # ikke-JSON-linje i journalen springes over
            continue
        if not isinstance(entry, dict):
            continue

        if entry.get("__CURSOR"):
            sidste_cursor = str(entry["__CURSOR"])

        unit_result = str(entry.get("UNIT_RESULT") or "").strip().lower()
        if unit_result:
            seneste_unit_result = unit_result

        msg = str(entry.get("MESSAGE") or "").strip()
        inv_id = str(entry.get("INVOCATION_ID") or "").strip()

        if _er_systemd_oom_entry(entry):
            oom_fundet = True
            if msg and msg not in oom_linjer and len(oom_linjer) < 5:
                oom_linjer.append(msg)
            if inv_id:
                oom_invocation_id = inv_id
            ts = _parse_journal_ts(entry.get("__REALTIME_TIMESTAMP"))
            if ts:
                oom_tid = ts
        elif oom_fundet and "memory peak" in msg.lower():
            if not oom_invocation_id or not inv_id or inv_id == oom_invocation_id:
                memory_peak_linje = msg

    return {
        "oom_fundet": oom_fundet,
        "oom_linjer": oom_linjer,
        "seneste_unit_result": seneste_unit_result,
        "oom_invocation_id": oom_invocation_id,
        "oom_tid": oom_tid,
        "memory_peak_linje": memory_peak_linje,
        "cursor": sidste_cursor,
    }


def _er_kernel_oom_linje(linje: str) -> bool:
    lav = linje.lower()
    if any(
        markoer in lav
        for markoer in (
            "oom-kill",
            "out of memory: killed process",
            "memory cgroup out of memory",
            "oom_reaper",
        )
    ):
        return True
    return "killed process" in lav and ("anon-rss" in lav or "oom" in lav)


def laes_kernel_oom_journal(*, siden_sekunder: int = _OOM_JOURNAL_VINDUE_SEKUNDER) -> list[str]:
    """Læs kernens OOM-kill-linjer via `journalctl -k` (best-effort).

    I en uprivilegeret LXC-container kan `journalctl -k` være tom fordi hosten
    ejer kernel-ringbufferen. En tom liste er derfor ikke en fejl.
    """
    try:
        svar = subprocess.run(
            ["journalctl", "-k", "--since", f"-{siden_sekunder}s", "--no-pager", "-o", "short-iso"],
            capture_output=True, text=True, timeout=5, check=False,
        )
        if svar.returncode != 0:
            return []
    except (OSError, subprocess.SubprocessError):  # journalctl utilgaengelig - ingen OOM-fund
        return []

    fund: list[str] = []
    for linje in (svar.stdout or "").splitlines():
        ren = linje.strip()
        if ren and _er_kernel_oom_linje(ren):
            fund.append(ren)
    return fund[-5:]


def vurder_oom(
    systemd_status: dict[str, Any],
    *,
    tidligere_n_restarts: int | None = None,
    systemd_journal: dict[str, Any] | None = None,
    kernel_oom_linjer: list[str] | None = None,
) -> dict[str, Any]:
    """Ren OOM-klassificering uden I/O — skelner `oom-kill` fra `success`/`signal`.

    Kombinerer det aktuelle `Result`-felt, `NRestarts`-delta, systemd's
    enhedsjournal og evt. kernens `journalctl -k`-linjer, så et OOM-kill
    opdages selv når systemd allerede har genstartet enheden og nulstillet
    `Result` til `success`.
    """
    raw_result = str(systemd_status.get("result") or "unknown").strip().lower() or "unknown"
    n_restarts = _parse_int(systemd_status.get("n_restarts"))
    exec_main_status = _parse_int(systemd_status.get("exec_main_status"))
    invocation_id = str(systemd_status.get("invocation_id") or "").strip()

    tidligere = _parse_int(tidligere_n_restarts)
    if n_restarts is not None and tidligere is not None and n_restarts > tidligere:
        n_restarts_delta = n_restarts - tidligere
    else:
        n_restarts_delta = 0

    j = systemd_journal or {}
    journal_oom = bool(j.get("oom_fundet"))
    journal_unit_result = str(j.get("seneste_unit_result") or "").strip().lower()
    journal_linjer = [str(l).strip() for l in (j.get("oom_linjer") or []) if str(l).strip()]
    oom_invocation_id = str(j.get("oom_invocation_id") or "").strip() or invocation_id
    oom_tid = str(j.get("oom_tid") or "").strip()
    memory_peak_linje = str(j.get("memory_peak_linje") or "").strip()
    k_linjer = [str(l).strip() for l in (kernel_oom_linjer or []) if str(l).strip()]

    oom_detekteret = False
    kilde = ""
    effektiv_result = raw_result

    if raw_result == "oom-kill":
        oom_detekteret = True
        effektiv_result = "oom-kill"
        kilde = "systemctl_result"
    elif journal_oom:
        oom_detekteret = True
        effektiv_result = "oom-kill"
        kilde = "nrestarts_delta+systemd_journal" if n_restarts_delta > 0 else "systemd_journal"
    elif n_restarts_delta > 0 and k_linjer:
        oom_detekteret = True
        effektiv_result = "oom-kill"
        kilde = "nrestarts_delta+kernel_journal"
    elif raw_result == "success" and n_restarts_delta > 0 and journal_unit_result and journal_unit_result != "success":
        effektiv_result = journal_unit_result

    signatur = ""
    if oom_detekteret:
        if j.get("oom_invocation_id") or oom_tid:
            signatur = f"journal:{j.get('oom_invocation_id') or ''}:{oom_tid}"
        elif raw_result == "oom-kill":
            signatur = f"result:{invocation_id}:{n_restarts}:{exec_main_status}"
        else:
            signatur = f"kernel:{invocation_id}:{n_restarts}:{k_linjer[-1][:80] if k_linjer else ''}"

    return {
        "oom_detekteret": oom_detekteret,
        "effektiv_result": effektiv_result,
        "raw_result": raw_result,
        "kilde": kilde,
        "n_restarts": n_restarts,
        "n_restarts_delta": n_restarts_delta,
        "exec_main_status": exec_main_status,
        "invocation_id": oom_invocation_id,
        "oom_tid": oom_tid,
        "memory_peak_linje": memory_peak_linje,
        "journal_linjer": journal_linjer,
        "kernel_linjer": k_linjer,
        "signatur": signatur,
    }


def _format_status_del(oom: dict[str, Any]) -> str:
    """Kort, maskinlæsbar statusdel til loglinjen — skelner `oom-kill` fra `success`/`signal`."""
    dele = [f"result={oom['effektiv_result']}"]
    if oom.get("raw_result") and oom["raw_result"] != oom["effektiv_result"]:
        dele.append(f"systemctl_result={oom['raw_result']}")
    if oom.get("n_restarts") is not None:
        delta = int(oom.get("n_restarts_delta") or 0)
        delta_del = f"(+{delta})" if delta > 0 else ""
        dele.append(f"n_restarts={oom['n_restarts']}{delta_del}")
    if oom.get("exec_main_status") is not None:
        dele.append(f"exec_status={oom['exec_main_status']}")
    return " ".join(dele)


def beslut(aktiv: str, sund: bool) -> str:
    """Ren beslutningsfunktion — ingen I/O, så den kan testes uden systemd.

    Returnerer en af: ``ok``, ``start``, ``restart``, ``blind``, ``vent``.
    """
    aktiv_norm = (aktiv or "unknown").strip().lower()

    # En planlagt overgang er ikke en fejl. Vent til næste tick.
    if aktiv_norm in {"activating", "deactivating", "reloading"}:
        return "vent"

    if aktiv_norm == "active":
        return "ok" if sund else "restart"

    if aktiv_norm == "inactive":
        # Porten svarer, men systemd siger at vores service ikke kører. Så er
        # det en ANDEN proces der holder porten. Vi gætter ikke.
        return "blind" if sund else "start"

    # failed / unknown: vi kan ikke læse tilstanden. Behandl som død, men
    # `unknown` fra en manglende systemctl er blindhed, ikke et svar.
    if aktiv_norm == "failed":
        return "start"
    return "blind"


def _laes_state() -> dict[str, Any]:
    try:
        return json.loads(_STATE_STI.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # manglende eller korrupt state er en FØRSTE kørsel — tomt bogholderi, ikke en fejl
        return {}


def _skriv_state(state: dict[str, Any]) -> None:
    try:
        _STATE_STI.parent.mkdir(parents=True, exist_ok=True)
        _STATE_STI.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError as exc:
        # Bevidst ikke fatal: en vagt der ikke kan gemme sin bogholderi skal
        # stadig kunne rejse runtime. Men den skal sige det.
        logger.warning("runtime_guard: kunne ikke skrive state: %s", exc)


def _log(linje: str) -> None:
    """Skriv ALTID en linje — også ved «alt er fint»."""
    tekst = f"{datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S')} {linje}\n"
    try:
        _LOG_STI.parent.mkdir(parents=True, exist_ok=True)
        with _LOG_STI.open("a", encoding="utf-8") as fh:
            fh.write(tekst)
    except OSError as exc:
        # Kan loggen ikke skrives, er det stadig ikke en grund til at lade
        # runtime ligge død. Men fejlen skal ud i journalen, ikke forsvinde.
        logger.warning("runtime_guard: kunne ikke skrive log (%s): %s", _LOG_STI, exc)
    logger.info("runtime-guard: %s", linje.rstrip())


def _varsl(
    besked: str,
    titel: str,
    *,
    state: dict[str, Any],
    noegle: str,
    tags: list[str] | None = None,
) -> bool:
    """Send til Bjørns telefon — men ikke oftere end cooldown tillader.

    Går gennem `ntfy_gateway.send_notification`, som er den ægte port: den
    læser server/topic/token fra runtime.json og sætter User-Agent (uden den
    afviser Cloudflare med error 1010 — målt to gange, ntfy og mcp.exa.ai).
    """
    nu = _nu()
    sidst_tekst = str(state.get(f"varsel_{noegle}") or "")
    if sidst_tekst:
        try:
            sidst = datetime.fromisoformat(sidst_tekst)
            if nu - sidst < VARSEL_COOLDOWN:
                return False
        except ValueError:  # et utæt tidsstempel betyder «vi ved ikke hvornår» — så varsler vi frem for at tie
            pass
    try:
        from core.services.ntfy_gateway import send_notification

        send_notification(besked, title=titel, priority="high", tags=tags or ["wrench"])
        state[f"varsel_{noegle}"] = nu.isoformat()
        return True
    except Exception as exc:  # porten må ikke kunne vælte vagten
        logger.warning("runtime_guard: kunne ikke varsle: %s", exc)
        return False


def _publicer_oom_event(oom: dict[str, Any], *, service: str = SERVICE) -> bool:
    """Skriv `runtime.oom_kill_detected` til eventbussen og flush før oneshot afslutter.

    Oneshot-servicen afslutter straks efter `main()`, så uden `flush()` ville
    eventbussens daemon-writer-tråd blive dræbt før SQLite-INSERT'en committer.
    """
    payload: dict[str, Any] = {
        "service": service,
        "result": oom["effektiv_result"],
        "raw_result": oom["raw_result"],
        "kilde": oom["kilde"],
        "n_restarts": oom["n_restarts"],
        "n_restarts_delta": oom["n_restarts_delta"],
        "exec_main_status": oom["exec_main_status"],
        "invocation_id": oom["invocation_id"],
        "oom_tid": oom["oom_tid"],
        "memory_peak": oom["memory_peak_linje"],
        "journal_linjer": list(oom["journal_linjer"])[:5],
        "kernel_linjer": list(oom["kernel_linjer"])[:5],
    }
    try:
        from core.eventbus.bus import event_bus

        seq = event_bus.publish("runtime.oom_kill_detected", payload)
        event_bus.flush(timeout=5.0)
        return seq is not None
    except Exception as exc:  # eventbussen må aldrig vælte vagten
        logger.warning("runtime_guard: kunne ikke publicere runtime.oom_kill_detected: %s", exc)
        return False


def _haandter_oom(
    oom: dict[str, Any],
    *,
    state: dict[str, Any],
    tør_handle: bool,
    service: str = SERVICE,
) -> tuple[bool, bool]:
    """Log, skriv event og varsl ved OOM-kill. Returnerer ``(event_skrevet, varslet)``."""
    if not oom["oom_detekteret"]:
        return False, False

    detaljer: list[str] = []
    if oom.get("journal_linjer"):
        detaljer.append(oom["journal_linjer"][-1])
    if oom.get("memory_peak_linje"):
        detaljer.append(oom["memory_peak_linje"])
    if oom.get("kernel_linjer"):
        detaljer.append(f"kernel={oom['kernel_linjer'][-1]}")
    ekstra = f" | {' | '.join(detaljer)}" if detaljer else ""

    _log(
        f"OOM-KILL DETEKTERET: service={service} {_format_status_del(oom)} "
        f"kilde={oom['kilde']}{ekstra}"
    )

    if not tør_handle:
        return False, False

    event_skrevet = False
    signatur = str(oom.get("signatur") or "")
    if not signatur or signatur != str(state.get("sidste_oom_signatur") or ""):
        event_skrevet = _publicer_oom_event(oom, service=service)
        if signatur:
            state["sidste_oom_signatur"] = signatur
        state["oom_kills_observeret"] = int(state.get("oom_kills_observeret") or 0) + 1

    besked_dele = [
        f"{service} blev OOM-dræbt (kilde: {oom['kilde']}, {_format_status_del(oom)})."
    ]
    if oom.get("memory_peak_linje"):
        besked_dele.append(oom["memory_peak_linje"])
    elif oom.get("journal_linjer"):
        besked_dele.append(oom["journal_linjer"][-1])
    if oom.get("kernel_linjer"):
        besked_dele.append(f"Kerne: {oom['kernel_linjer'][-1]}")

    oom_varslet = _varsl(
        " ".join(besked_dele),
        "Jarvis runtime-vagt: OOM-kill detekteret",
        state=state,
        noegle="oom_kill",
        tags=["rotating_light", "warning"],
    )
    return event_skrevet, oom_varslet


def _rejs(handling: str, service: str = SERVICE) -> tuple[bool, str]:
    """Kør systemctl. `sudo -n` fordi oneshot-servicen ikke må hænge på en prompt."""
    verb = "start" if handling == "start" else "restart"
    try:
        svar = subprocess.run(
            ["sudo", "-n", "systemctl", verb, service],
            capture_output=True, text=True, timeout=60, check=False,
        )
        if svar.returncode != 0:
            fejl = (svar.stderr or svar.stdout or "").strip()[:300]
            return False, f"systemctl {verb} rc={svar.returncode}: {fejl}"
        return True, f"systemctl {verb} ok"
    except (OSError, subprocess.SubprocessError) as exc:  # kastede systemctl, bærer vi fejlen ORDRET videre — en vagt der ikke kan rejse skal sige hvorfor
        return False, f"systemctl {verb} kastede: {exc}"


def _rapportér_hængt_restart(*, detected_at: datetime, recovered_at: datetime,
                            health_after: bool) -> None:
    """Record an external guard restart after acting; never delay the restart itself."""
    last_tick = None
    try:
        from core.runtime.db_core import connect
        with connect() as conn:
            row = conn.execute(
                "SELECT started_at FROM heartbeat_runtime_ticks WHERE started_at <= ? "
                "ORDER BY started_at DESC LIMIT 1", (detected_at.isoformat(),),
            ).fetchone()
            if row:
                last_tick = datetime.fromisoformat(str(row[0]).replace("Z", "+00:00"))
                if last_tick.tzinfo is None:
                    last_tick = last_tick.replace(tzinfo=UTC)
    except Exception as exc:
        logger.warning("runtime_guard: heartbeat-tid ukendt: %s", exc)
    interval = (f"{max(0.0, (recovered_at - last_tick).total_seconds()) / 60:.2f} min "
                "fra sidste tick-start til guard-kontrol" if last_tick else "heartbeat-interval ukendt")
    try:
        from core.runtime.db_central_incidents import record_central_incident
        incident = record_central_incident(
            cluster="runtime", nerve="guard_restart", kind="hang_restart", severity="error",
            message=f"Runtime svarede ikke; guard genstartede. Sund efter: {health_after}; {interval}.",
        )
        if incident is None:
            logger.warning("runtime_guard: Central-incident blev ikke registreret")
    except Exception as exc:
        logger.warning("runtime_guard: Central-incident fejlede: %s", exc)


def tjek_og_rejs(*, tør_handle: bool = True) -> dict[str, Any]:
    """Én kørsel af vagten. Returnerer hvad den så og hvad den gjorde.

    ``tør_handle=False`` gør den til en ren observatør — brugt af tests og af
    et manuelt «vis mig hvad du ville gøre».
    """
    aktiv = systemd_tilstand()
    sund = probe_health()
    handling = beslut(aktiv, sund)

    state = _laes_state()
    state_foer = json.dumps(state, sort_keys=True)

    sd_status = laes_systemd_status()
    sd_journal = laes_systemd_oom_journal(siden_cursor=str(state.get("journal_cursor") or ""))

    tidligere_n_restarts = _parse_int(state.get("sidste_n_restarts"))
    aktuel_n_restarts = _parse_int(sd_status.get("n_restarts"))
    har_restart_delta = (
        aktuel_n_restarts is not None
        and tidligere_n_restarts is not None
        and aktuel_n_restarts > tidligere_n_restarts
    )
    kernel_oom_linjer: list[str] = []
    if (
        str(sd_status.get("result") or "").strip().lower() == "oom-kill"
        or bool(sd_journal.get("oom_fundet"))
        or har_restart_delta
    ):
        kernel_oom_linjer = laes_kernel_oom_journal()

    oom = vurder_oom(
        sd_status,
        tidligere_n_restarts=tidligere_n_restarts,
        systemd_journal=sd_journal,
        kernel_oom_linjer=kernel_oom_linjer,
    )
    if aktuel_n_restarts is not None:
        state["sidste_n_restarts"] = aktuel_n_restarts
    if sd_journal.get("cursor"):
        state["journal_cursor"] = str(sd_journal["cursor"])

    oom_event_skrevet, oom_varslet = _haandter_oom(
        oom, state=state, tør_handle=tør_handle
    )
    status_del = _format_status_del(oom)
    oom_suffiks = " (OOM-KILL DETEKTERET)" if oom["oom_detekteret"] else ""

    resultat: dict[str, Any] = {
        "tid": _nu().isoformat(),
        "aktiv": aktiv,
        "sund": sund,
        "handling": handling,
        "udfoert": False,
        "detalje": "",
        "varslet": oom_varslet,
        "systemd_result": oom["effektiv_result"],
        "n_restarts": oom["n_restarts"],
        "exec_main_status": oom["exec_main_status"],
        "oom_detekteret": oom["oom_detekteret"],
        "oom_event_skrevet": oom_event_skrevet,
        "oom_varslet": oom_varslet,
        "oom": oom,
    }

    if handling == "ok":
        _log(f"aktiv={aktiv} sund=True {status_del} -> ok{oom_suffiks}")
        # En rask tilstand skal rydde rate-limit, ellers bærer en gammel
        # hændelse straffen ind i en fremtidig, urelateret fejl.
        if state.get("forsøg"):
            state["forsøg"] = []
        if tør_handle:
            resultat["memtryk"] = _haandter_memtryk(state)
        if tør_handle and json.dumps(state, sort_keys=True) != state_foer:
            _skriv_state(state)
        return resultat

    if handling == "vent":
        _log(f"aktiv={aktiv} sund={sund} {status_del} -> vent (planlagt overgang){oom_suffiks}")
        if tør_handle and json.dumps(state, sort_keys=True) != state_foer:
            _skriv_state(state)
        return resultat

    if handling == "blind":
        _log(f"aktiv={aktiv} sund={sund} {status_del} -> blind (porten svarer, men ikke vores service){oom_suffiks}")
        resultat["detalje"] = "porten svarer uden at systemd kender servicen"
        if tør_handle:
            resultat["varslet"] = bool(
                resultat["varslet"]
                or _varsl(
                    f"Runtime-vagten kan ikke afgøre tilstanden: systemd siger "
                    f"'{aktiv}', men port {PORT} svarer. Jeg har ikke genstartet "
                    f"noget — det kan være en anden proces på porten.",
                    "Jarvis runtime-vagt: blind", state=state, noegle="blind",
                )
            )
            _skriv_state(state)
        return resultat

    # The next timer tick can follow a slow systemctl restart immediately.
    # Give a *running* service time to warm up. A dead one still needs start.
    if handling == "restart" and aktiv == "active" and state.get("mem_genstart"):
        try:
            age = (_nu() - datetime.fromisoformat(state["mem_genstart"])).total_seconds()
        except (ValueError, TypeError):
            age = None
        if age is not None and 0 <= age < 120:
            resultat.update(handling="vent", detalje="startup after memory restart")
            _log(f"sund=False efter memgenstart ({age:.0f}s) -> vent paa opstart")
            return resultat

    age_us = sd_status.get("age_us", -1)
    if handling == "restart" and 0 <= age_us < START_VENT_SEKUNDER * 1_000_000:
        resultat.update(handling="vent", detalje=f"opstart ({age_us / 1_000_000:.1f}s)")
        _log(f"aktiv={aktiv} sund={sund} {status_del} -> vent {resultat['detalje']}{oom_suffiks}")
        if tør_handle and json.dumps(state, sort_keys=True) != state_foer:
            _skriv_state(state)
        return resultat

    # handling er 'start' eller 'restart' — nu gælder rate-limit.
    nu = _nu()
    forsoeg = [
        t for t in (state.get("forsøg") or [])
        if isinstance(t, str) and _nu() - datetime.fromisoformat(t) < FORSOEG_VINDUE
    ]
    if len(forsoeg) >= MAKS_FORSOEG:
        _log(f"aktiv={aktiv} sund={sund} {status_del} -> GIVER OP ({len(forsoeg)} forsøg i vinduet){oom_suffiks}")
        resultat["detalje"] = f"rate-limit: {len(forsoeg)} forsøg uden virkning"
        if tør_handle:
            resultat["varslet"] = bool(
                resultat["varslet"]
                or _varsl(
                    f"Runtime er nede, og jeg har forsøgt at rejse den "
                    f"{len(forsoeg)} gange inden for 30 minutter uden at det holdt. "
                    f"Jeg stopper med at genstarte i ring — der er noget galt, som "
                    f"en genstart ikke løser.",
                    "Jarvis runtime-vagt: giver op", state=state, noegle="opgivet",
                )
            )
            _skriv_state(state)
        return resultat

    resultat["detalje"] = f"{handling}: aktiv={aktiv} sund={sund}"
    if not tør_handle:
        _log(f"aktiv={aktiv} sund={sund} {status_del} -> {handling} (tør-kørsel, intet udført){oom_suffiks}")
        return resultat

    ok, detalje = _rejs(handling)
    forsoeg.append(nu.isoformat())
    state["forsøg"] = forsoeg
    resultat["udfoert"] = ok
    resultat["detalje"] = detalje

    if not ok:
        _log(f"aktiv={aktiv} sund={sund} {status_del} -> {handling} MISLYKKEDES: {detalje}{oom_suffiks}")
        resultat["varslet"] = bool(
            resultat["varslet"]
            or _varsl(
                f"Runtime er nede og jeg kunne ikke rejse den: {detalje}",
                "Jarvis runtime-vagt: kunne ikke rejse runtime",
                state=state, noegle="mislykket",
            )
        )
        _skriv_state(state)
        return resultat

    # Vent og se om den faktisk kom op — «systemctl start returnerede 0» er
    # ikke det samme som «runtime lever». Det er hele dagens lære.
    import time

    svarer = False
    for _ in range(START_VENT_SEKUNDER):
        time.sleep(1)
        if probe_health():
            svarer = True
            break

    resultat["sund_efter"] = svarer
    if handling == "restart":
        _rapportér_hængt_restart(detected_at=nu, recovered_at=_nu(), health_after=svarer)
    if svarer:
        _log(f"aktiv={aktiv} sund={sund} {status_del} -> {handling} UDFØRT, port {PORT} svarer{oom_suffiks}")
        resultat["varslet"] = bool(
            resultat["varslet"]
            or _varsl(
                f"Runtime var {'nede' if handling == 'start' else 'hængt'} "
                f"(systemd: {aktiv}). Jeg rejste den, og port {PORT} svarer igen. "
                f"API'et kørte hele tiden, så du ville ikke have mærket det.",
                "Jarvis runtime-vagt: rejst", state=state, noegle="rejst",
            )
        )
    else:
        _log(
            f"aktiv={aktiv} sund={sund} {status_del} -> {handling} UDFØRT, men port {PORT} "
            f"svarer IKKE efter {START_VENT_SEKUNDER}s{oom_suffiks}"
        )
        resultat["varslet"] = bool(
            resultat["varslet"]
            or _varsl(
                f"Jeg rejste runtime, men port {PORT} svarer stadig ikke efter "
                f"{START_VENT_SEKUNDER} sekunder. Processen kører, men hjertet slår ikke.",
                "Jarvis runtime-vagt: rejst men død", state=state, noegle="dod",
            )
        )
    _skriv_state(state)
    return resultat


def main() -> int:
    """Entry point for oneshot-servicen. Exit 0 uanset — en vagt må ikke crashe."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        resultat = tjek_og_rejs()
        logger.info("runtime-guard resultat: %s", json.dumps(resultat, ensure_ascii=False))
    except Exception as exc:  # vagten selv må aldrig efterlade os blinde
        _log(f"KRASH: {type(exc).__name__}: {exc}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
