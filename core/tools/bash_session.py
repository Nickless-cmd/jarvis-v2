"""Persistent bash sessions — Jarvis' one-shot bash forced him to restart his
shell mental model with every call. ``cd /repo`` didn't survive, virtualenvs
had to be re-activated, env-vars vanished. This is the single largest UX gap
between Claude Code's harness and Jarvis' own toolset.

Architecture:
- jarvis-api runs 4 uvicorn workers; each worker has its own process memory.
  A bash session opened in worker A is invisible to worker B, so the very
  next turn — load-balanced to a different worker — sees "unknown session_id"
  and Jarvis loses all shell state.
- Fix: a singleton **bash session daemon** owns every session. The daemon
  listens on a Unix socket; any worker (or the runtime, or a CLI) opens the
  socket and proxies the call. The first process to need a session spawns
  the daemon (file-lock guarded so only one ever runs).

Wire protocol: line-delimited JSON over the socket.
- Request: {"op": "open"|"run"|"close"|"list", ...args}
- `list` svarer pr. session: session_id, alive, idle_seconds, busy, command.
- Response: {"status": "ok"|"error", ...payload}

Containment:
- Subprocess inherits the same env Jarvis runs in (no privilege escalation).
- Output capped per call to keep the model context bounded.
- Hard cap of 8 concurrent sessions to prevent runaway spawn.
- Daemon idle-reaps sessions after 30 minutes of inactivity.
- Daemon itself self-exits if it has had no sessions for 60 minutes.
"""
from __future__ import annotations

import fcntl
import codecs
import json
import logging
import os
import pty
import select
import signal
import socket
import subprocess
import sys
import termios
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

_STATE_DIR = Path.home() / ".jarvis-v2" / "state"
_SOCKET_PATH = _STATE_DIR / "bash_session.sock"
_LOCK_PATH = _STATE_DIR / "bash_session.lock"
_DAEMON_LOG = _STATE_DIR / "bash_session_daemon.log"
# PID-fil (fix 13. sep 2026): uden den kunne klienten ikke skelne en LEVENDE
# daemon fra en HÆNGENDE, og kunne derfor ikke dræbe den. Se _ensure_daemon_running.
_PID_PATH = _STATE_DIR / "bash_session.pid"
_MAX_SESSIONS = 8
_OUTPUT_LIMIT_BYTES = 32 * 1024
_DEFAULT_TIMEOUT = 30

#: Variabler daemonen og dens shells IKKE må arve fra den proces der startede
#: daemonen. `DBUS_SESSION_BUS_ADDRESS` får Python-processer i shellen til at
#: vælge den låste SecretService-nøgleringe, og `keyring_store` hang da på en
#: oplåsnings-dialog der aldrig kommer (CT105 12/11-2026: 33 kald ramte
#: 120 s-timeouten). Serverens egne processer har ingen D-Bus.
_ARVES_IKKE: tuple[str, ...] = ("DBUS_SESSION_BUS_ADDRESS",)


def _uden_arvede(env: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in env.items() if k not in _ARVES_IKKE}


def _daemon_env() -> dict[str, str]:
    """Miljøet daemonen startes med: den startende proces' miljø, uden D-Bus."""
    return _uden_arvede(dict(os.environ))


def _shell_env() -> dict[str, str]:
    """Miljøet en session-shell startes med (PTY-indstillinger + uden D-Bus)."""
    return dict(
        _daemon_env(),
        PS1="",
        # PS2="" bevidst: protokollen wrapper hver kommando i "{ ... }",
        # så bash printer ALTID continuation-prompt som normal del af flowet
        # — PS2 kan derfor ikke bruges til desync-detektion (afprøvet og
        # forkastet 18. aug 2026: gav falsk positiv på hver kommando).
        PS2="",
        TERM="dumb",
        # 2026-05-16 fix: pty hænger fordi git/less/man auto-pager
        # venter på "Press RETURN to continue". Tving alle pagers
        # til at bare dumpe output uden interaktion.
        GIT_PAGER="cat",
        PAGER="cat",
        LESS="FRX",  # F=quit-if-one-screen, R=raw, X=no-init
        # Forhindre interaktive prompts fra andre værktøjer
        DEBIAN_FRONTEND="noninteractive",
    )

_IDLE_SESSION_TTL = 30 * 60
_IDLE_DAEMON_TTL = 60 * 60
_CLIENT_CONNECT_TIMEOUT = 5.0
#: Hvor længe `close` venter på at få sessionens lås, udelukkende for at
#: lukke pty-fd'en. Drabet er sket før vi venter, så en kørende `run` slipper
#: låsen straks; fristen er en bagstopper, ikke en forventning.
_CLOSE_FD_WAIT_S = 2.0


# ─────────────────────────────────────────────────────────────────────
#  _Session — owns a single PTY-backed bash subprocess.
#  Lives only inside the daemon process.
# ─────────────────────────────────────────────────────────────────────


class _Session:
    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.lock = threading.Lock()
        self.last_used = time.time()
        #: Titel og rolle skrives ved `open` (29/9-2026).
        #:
        #: `arbejde` markerer den DELTE shell som det almindelige `bash`-
        #: vaerktoej bruger. Den er server-info, ikke en opgave, og panelet
        #: skal ikke vise den. Foer blev den filtreret ved at sammenligne med
        #: en PROCES-GLOBAL — og da daemonen overlever genstarte, slap hver ny
        #: procesgenerations arbejds-shell igennem som en raekke «aaben shell».
        #: Maalt 29/9-2026: fire efterladte arbejds-shells i panelet.
        #:
        #: `titel` er hvad sessionen er TIL. Skrives af den der aabner den,
        #: ligesom baggrunds-jobbenes titel — ellers maa panelet gaette.
        self.titel = ""
        self.arbejde = False
        # Den almindelige `bash`-shell tilhører én chat/run-scope. Daemonen
        # overlever API-genstarter, så scopet skal leve HER og ikke kun i den
        # proceslokale pool; ellers bliver alle shells anonyme efter restart.
        self.arbejde_scope = ""
        #: Kommandoen fra sidste `run`. Kun meningsfuld MENS laasen holdes —
        #: derfor ryddes den aldrig, og `_list_row` viser den kun naar
        #: `lock.locked()`. Det sparer et try/finally om hele `run`s krop,
        #: og laasen kan ikke komme ud af trit med sig selv.
        self.running_command = ""
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            try:
                os.execvpe(
                    "bash",
                    ["bash", "--noprofile", "--norc", "-i"],
                    _shell_env(),
                )
            except Exception:
                os._exit(127)
        try:
            attrs = termios.tcgetattr(self.fd)
            attrs[3] &= ~termios.ECHO
            termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
        except Exception:
            pass
        time.sleep(0.2)
        self._drain_pending(timeout=0.4)

    def _drain_pending(self, timeout: float) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            r, _, _ = select.select([self.fd], [], [], 0.05)
            if not r:
                return
            try:
                os.read(self.fd, 4096)
            except OSError:
                return

    def alive(self) -> bool:
        try:
            pid, _ = os.waitpid(self.pid, os.WNOHANG)
            return pid == 0
        except ChildProcessError:
            return False

    def _resync(self, probe_timeout: float = 3.0) -> bool:
        """Bryd shell'en ud af en hængende/continuation-tilstand og bekræft at den svarer.

        Rod (Bjørn 18. aug 2026 — "alle hans tools sluges, især bash"): efterlader en
        kommando shell'en i continuation-tilstand (uafsluttet quote/brace/heredoc), spises
        både ``}``-linjen og END-markeren som en del af den ventende konstruktion → markeren
        kommer aldrig → timeout. Uden resync forbliver den DELTE shell desynket, så HVER
        efterfølgende kommando sluges: intet output, ingen filer, ingen fejl.

        Ctrl-C (``\\x03``) på PTY'en sender SIGINT til foreground-gruppen: bash forkaster en
        ventende continuation-linje og dræber en langvarig kommando → tilbage til prompt.
        Derefter probes med en unik markør; svarer den, er sessionen brugbar igen.
        Returnerer False hvis shell'en ikke kan reddes (kalderen lukker og genåbner).
        """
        try:
            os.write(self.fd, b"\x03")          # afbryd ventende konstruktion/kommando
            time.sleep(0.05)
            os.write(self.fd, b"\n")            # tom linje → frisk prompt
        except OSError:
            return False
        self._drain_pending(timeout=0.3)

        probe = f"__JARVIS_PROBE_{uuid.uuid4().hex}__"
        try:
            os.write(self.fd, f'echo "{probe}"\n'.encode())
        except OSError:
            return False
        probe_b = probe.encode()
        buf = b""
        deadline = time.time() + max(0.5, float(probe_timeout))
        while time.time() < deadline:
            r, _, _ = select.select([self.fd], [], [], 0.1)
            if not r:
                if not self.alive():
                    return False
                continue
            try:
                chunk = os.read(self.fd, 4096)
            except OSError:
                return False
            if not chunk:
                return False
            buf += chunk
            if probe_b in buf:
                self._drain_pending(timeout=0.2)   # ryd resten af probe-ekkoet
                return True
        return False

    def run(
        self,
        command: str,
        timeout: float = _DEFAULT_TIMEOUT,
        on_output: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        if not self.alive():
            return {"status": "error", "error": "session terminated"}

        dispatched_at = time.monotonic()
        self.lock.acquire()
        lock_acquired_at = time.monotonic()
        first_output_at: float | None = None
        had_output = False
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        captured = b""

        def _timed(payload: dict[str, Any]) -> dict[str, Any]:
            ended_at = time.monotonic()
            payload["_timing"] = {
                "route": "server_persistent_shell",
                "dispatch_to_lock_ms": max(0, round((lock_acquired_at - dispatched_at) * 1000)),
                "dispatch_to_spawn_ms": None,
                "first_output_ms": (
                    None
                    if first_output_at is None
                    else max(0, round((first_output_at - dispatched_at) * 1000))
                ),
                "process_ms": max(0, round((ended_at - lock_acquired_at) * 1000)),
                "had_output": had_output,
            }
            return payload

        def _emit(data: bytes, *, final: bool = False) -> None:
            nonlocal captured, first_output_at, had_output
            if data:
                had_output = True
                if first_output_at is None:
                    first_output_at = time.monotonic()
                captured = (captured + data)[-_OUTPUT_LIMIT_BYTES * 2 :]
            text = decoder.decode(data, final=final)
            if text and on_output is not None:
                try:
                    on_output(text)
                except Exception as exc:
                    logger.debug("bash_session live-output callback failed: %s", exc)

        try:
            self.last_used = time.time()
            self.running_command = command[:160]
            # Ryd efterladt output fra en tidligere timeout/afbrudt kommando, så det ikke
            # blandes ind i denne kommandos output eller forvirrer marker-detektionen.
            self._drain_pending(timeout=0.05)
            marker = f"__JARVIS_END_{uuid.uuid4().hex}__"
            # `set -o pipefail` (29/9-2026). Uden den er `$?` efter `{ cmd ; }`
            # status for SIDSTE led i en pipe — altsaa `tail`. Maalt 28-29/9:
            # `git commit … 2>&1 | tail -40` gav exit 0 selv naar en hook
            # AFVISTE commit'en. Fejlen forsvandt i tavshed, og et afvist
            # commit lignede et der lykkedes; Bjørn maatte sige det til mig.
            # Med pipefail rapporterer pipen sit foerste fejlende led.
            #
            # SIGPIPE (141) normaliseres til 0: `cmd | head -5` lukker pipe'en
            # tidligt, og 141 fra den vej er ikke en fejl — uden denne linje
            # ville pipefail goere enhver `| head` til en falsk fejl.
            _rc_norm = '[ "${_jarvis_rc:-0}" -eq 141 ] && _jarvis_rc=0'
            payload = (
                f"{{ set -o pipefail; {command}\n"
                f"}} ; _jarvis_rc=$? ; {_rc_norm} ; echo \"{marker} $_jarvis_rc\"\n"
            ).encode()
            try:
                os.write(self.fd, payload)
            except OSError as exc:
                return _timed({"status": "error", "error": f"write failed: {exc}"})

            pending = b""
            exit_code: int | None = None
            deadline = time.time() + max(1.0, float(timeout))
            marker_b = marker.encode()

            while time.time() < deadline:
                r, _, _ = select.select([self.fd], [], [], 0.2)
                if not r:
                    if not self.alive():
                        break
                    continue
                try:
                    chunk = os.read(self.fd, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                pending += chunk
                marker_at = pending.find(marker_b)
                if marker_at >= 0 and b"\n" in pending[marker_at + len(marker_b):]:
                    pre = pending[:marker_at]
                    post = pending[marker_at + len(marker_b):]
                    _emit(pre)
                    tail = post.split(b"\n", 1)[0].strip()
                    try:
                        exit_code = int(tail.decode().split()[0])
                    except Exception:
                        exit_code = None
                    pending = b""
                    break
                if marker_at >= 0:
                    _emit(pending[:marker_at])
                    pending = pending[marker_at:]
                    continue
                keep = 0
                max_keep = min(len(pending), len(marker_b) - 1)
                for size in range(max_keep, 0, -1):
                    if pending.endswith(marker_b[:size]):
                        keep = size
                        break
                safe_end = len(pending) - keep
                if safe_end:
                    _emit(pending[:safe_end])
                    pending = pending[safe_end:]
            else:
                # Timeout: enten kører kommandoen stadig, ELLER shell'en står i en
                # continuation-tilstand og har spist markøren. I begge tilfælde er den
                # DELTE shell ubrugelig for næste kald hvis vi ikke rydder op — det var
                # roden til "alle mine bash-kald sluges" (18. aug 2026). Resync nu.
                _recovered = self._resync()
                if not _recovered:
                    # Kan ikke reddes → dræb shellen, så kalderens "session
                    # terminated"-sti åbner en frisk session ved næste kald i
                    # stedet for at sluge alt.
                    #
                    # `terminate()`, IKKE `close()`. Vi står inde i `with
                    # self.lock`, og `close()` tog den samme lås. threading.Lock
                    # er ikke rekursiv, så tråden ventede på sig selv — for
                    # evigt. Målt 26/9-2026 med `_resync` tvunget til False:
                    # `run` vendte aldrig tilbage, og `lock.locked()` var stadig
                    # True efter 15 s. Derfra hang sessionens daemon-tråd, og
                    # reaperens egen `s.close()` på den ville hænge med — så
                    # idle-oprydning og daemonens selv-nedlukning stoppede også.
                    # Klienten timede ud og fik `_client_call` til at dræbe hele
                    # daemonen, hvilket tog ALLE sessioner med.
                    #
                    # Fd'en lukkes ikke her; det gør reaperen når den popper
                    # sessionen, og da er låsen fri.
                    try:
                        self.terminate()
                    except Exception:
                        pass
                    _emit(pending, final=True)
                    return _timed({
                        "status": "error",
                        "session_id": self.session_id,
                        "command": command[:160],
                        "error": "session terminated (desync efter timeout — genåbnes ved næste kald)",
                        "output": _decode(captured)[-_OUTPUT_LIMIT_BYTES:],
                    })
                _emit(pending, final=True)
                return _timed({
                    "status": "timeout",
                    "session_id": self.session_id,
                    "command": command[:160],
                    "timeout_seconds": timeout,
                    "output": _decode(captured)[-_OUTPUT_LIMIT_BYTES:],
                    "note": "Command did not finish within timeout (afbrudt; sessionen er "
                    "resynkroniseret og klar til næste kommando).",
                })

            if pending:
                _emit(pending)
            _emit(b"", final=True)
            return _timed({
                "status": "ok",
                "session_id": self.session_id,
                "command": command[:160],
                "exit_code": exit_code,
                "output": _decode(captured)[-_OUTPUT_LIMIT_BYTES:],
            })
        finally:
            self.lock.release()

    def terminate(self) -> None:
        """Dræb shellen UDEN at tage sessionens lås.

        Låsen holdes af en kørende kommando i op til 300 sekunder. Tog
        drabet den med, kunne en session der var i gang hverken lukkes
        udefra (målt: 10,2 s ventetid, hvorefter klienten dræbte hele
        daemonen og tog uvedkommende sessioner med) eller indefra (`run`
        kalder dette fra sin egen lås-blok — se dér).

        At dræbe processen er i sig selv låsefrit: en `run` der select'er
        på pty'en får EOF når bash dør, returnerer og slipper låsen.
        """
        try:
            if self.alive():
                os.kill(self.pid, signal.SIGTERM)
                for _ in range(10):
                    if not self.alive():
                        break
                    time.sleep(0.1)
                if self.alive():
                    os.kill(self.pid, signal.SIGKILL)
        except Exception as exc:
            logger.debug("bash_session %s terminate failed: %s", self.session_id, exc)

    def _reap_now(self, timeout: float = 2.0) -> bool:
        """Høst barnet efter drabet. True når det er væk.

        HVORFOR (18/10-2026): ``terminate()`` sender SIGKILL som sidste udvej
        og vender tilbage UDEN at kalde ``alive()`` bagefter — og SIGKILL er
        ikke instant, så et kald lige efter ville stadig se den som levende.
        ``_reaper`` pop'er samtidig sessionen ud af ``sessions`` FØR den kalder
        ``close()``, så ingen ser den igen: barnet blev liggende som zombie.
        Målt: 30 ``bash``-zombier på 23 timer, alle med daemonen som forælder.
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                pid, _ = os.waitpid(self.pid, os.WNOHANG)
            except ChildProcessError:  # allerede høstet — målet er nået
                return True
            if pid == self.pid:
                return True
            time.sleep(0.05)
        return False

    def close(self) -> None:
        """Dræb shellen og luk pty'en. Vender tilbage selv om en kommando kører."""
        self.terminate()
        self._reap_now()
        # Fd'en maa kun lukkes naar ingen select'er paa den: lukkes den under
        # en anden traads select(), kan nummeret blive genbrugt af en helt
        # anden fil. Bash er doed nu, saa en koerende `run` slipper laasen med
        # det samme. Faar vi den ikke inden fristen, lader vi fd'en staa frem
        # for at lukke den under nogen — den foelger med naar daemonen doer, og
        # der er hoejst `_MAX_SESSIONS` af dem.
        fik = self.lock.acquire(timeout=_CLOSE_FD_WAIT_S)
        try:
            if fik:
                try:
                    os.close(self.fd)
                except OSError:
                    pass
            else:
                logger.debug("bash_session %s: fd ikke lukket — laasen var optaget",
                             self.session_id)
        finally:
            if fik:
                self.lock.release()


def _list_row(sid: str, sess: _Session, now: float) -> dict[str, Any]:
    """Én række i `list`-svaret.

    Udskilt fra handleren i `_daemon_main` så den kan testes uden at starte en
    daemon — det er præcis denne payload baggrundsjob-panelet læser.

    `busy` er LÅSEN selv, ikke et sideløbende flag: `run` holder sessionens
    lås i hele kommandoens levetid, så de to kan ikke komme ud af trit. Før
    denne række fandtes, svarede `list` det samme uanset om der kørte noget,
    og daemonen er tråd-per-forbindelse — et opslag bliver altså besvaret midt
    i en kørsel. Panelet skrev «intet kører» på ren tro.

    `last_used` sættes ved kommandoens START, så mens den kører ER
    `idle_seconds` dens hidtidige køretid. Er sessionen ledig, er det tiden
    siden sidste kommando blev startet.
    """
    optaget = sess.lock.locked()
    return {
        "session_id": sid,
        "alive": sess.alive(),
        "idle_seconds": int(now - sess.last_used),
        "busy": optaget,
        # Sat ved `open`. `arbejde` afgoer om panelet viser den overhovedet;
        # `titel` er hvad den viser i stedet for «aaben shell».
        "titel": sess.titel,
        "arbejde": sess.arbejde,
        "arbejde_scope": sess.arbejde_scope,
        # `running_command` ryddes aldrig; den er kun sand mens låsen holdes.
        "command": sess.running_command if optaget else "",
    }


def _decode(buf: bytes) -> str:
    try:
        return buf.decode("utf-8", errors="replace").replace("\r\n", "\n")
    except Exception:
        return repr(buf)


# ─────────────────────────────────────────────────────────────────────
#  Daemon server — runs in a single dedicated process.
# ─────────────────────────────────────────────────────────────────────


def _daemon_main() -> int:
    """Singleton bash-session daemon. Listens on the Unix socket, owns sessions."""
    _STATE_DIR.mkdir(parents=True, exist_ok=True)
    log = open(_DAEMON_LOG, "a", buffering=1)
    log.write(f"[{time.time():.0f}] daemon starting pid={os.getpid()}\n")

    try:
        if _SOCKET_PATH.exists():
            _SOCKET_PATH.unlink()
    except OSError:
        pass

    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.bind(str(_SOCKET_PATH))
    except OSError as exc:
        log.write(f"bind failed: {exc}\n")
        return 1
    sock.listen(16)
    os.chmod(_SOCKET_PATH, 0o600)
    try:
        _PID_PATH.write_text(str(os.getpid()))
    except OSError as exc:
        log.write(f"pid file write failed: {exc}\n")

    sessions: dict[str, _Session] = {}
    sess_lock = threading.Lock()
    last_activity = [time.time()]

    def _reap_orphans() -> int:
        """Høst ALLE døde børn, ikke kun sessionernes. Sikkerhedsnet.

        HVORFOR (18/10-2026): en session der pop'es ud af ``sessions`` uden at
        ``close()`` når at reape — eller en ``pty.fork`` der fejler halvvejs i
        ``_Session.__init__`` — efterlader ellers et lig som ingen ser igen.
        ``WNOHANG`` returnerer kun døde børn, så levende shells er urørte; en
        shell der allerede er høstet giver ``ChildProcessError`` i ``alive()``,
        som allerede tolker det som «død».
        """
        n = 0
        while True:
            try:
                pid, _ = os.waitpid(-1, os.WNOHANG)
            except (ChildProcessError, OSError):  # ingen børn tilbage at høste
                break
            if pid == 0:
                break
            n += 1
        return n

    def _reaper() -> None:
        while True:
            time.sleep(60)
            now = time.time()
            _reap_orphans()
            # VIGTIGT (fix 13. sep 2026): pop under låsen, luk UDENFOR.
            # `s.close()` tager sessionens EGEN lås, som en igangværende `run` holder
            # i op til kommandotidens timeout (max 300s). Blev lukningen gjort inde i
            # sess_lock, blokerede det HVER open/run i hele daemonen — mens `ping`
            # (som ikke rører låsen) stadig svarede, så klienten troede alt var vel.
            # Det var den 5-timers tavse hængning: daemonen så sund ud og blev derfor
            # aldrig erstattet.
            with sess_lock:
                stale = [
                    sid for sid, s in sessions.items()
                    if (not s.alive()) or (now - s.last_used > _IDLE_SESSION_TTL)
                ]
                doomed = [sessions.pop(sid) for sid in stale if sid in sessions]
                self_exit = (not sessions) and (now - last_activity[0] > _IDLE_DAEMON_TTL)
            for s in doomed:
                s.close()
                log.write(f"[{now:.0f}] reaped session {s.session_id}\n")
            if self_exit:
                log.write(f"[{now:.0f}] daemon self-exit (idle)\n")
                try:
                    _PID_PATH.unlink()
                except OSError:
                    pass
                os._exit(0)

    threading.Thread(target=_reaper, name="bash-daemon-reaper", daemon=True).start()

    def _handle(client: socket.socket) -> None:
        try:
            client.settimeout(310.0)
            data = b""
            while b"\n" not in data:
                chunk = client.recv(8192)
                if not chunk:
                    return
                data += chunk
                if len(data) > 1_000_000:
                    return
            line = data.split(b"\n", 1)[0]
            try:
                req = json.loads(line.decode("utf-8"))
            except Exception as exc:
                _send(client, {"status": "error", "error": f"bad json: {exc}"})
                return
            last_activity[0] = time.time()
            op = str(req.get("op") or "").strip()

            if op == "open":
                with sess_lock:
                    alive_count = sum(1 for s in sessions.values() if s.alive())
                    if alive_count >= _MAX_SESSIONS:
                        for sid in [sid for sid, s in sessions.items() if not s.alive()]:
                            sessions.pop(sid, None)
                        if sum(1 for s in sessions.values() if s.alive()) >= _MAX_SESSIONS:
                            _send(client, {"status": "error",
                                           "error": f"max {_MAX_SESSIONS} concurrent sessions"})
                            return
                    sid = f"bsh-{uuid.uuid4().hex[:10]}"
                # _Session() fork'er en bash og dræner PTY'en (~0.6s). Det må ikke
                # ske under sess_lock — så venter open/run for alle andre imens.
                try:
                    sess = _Session(sid)
                    # Maerkningen sker HER, ved fødselen, og ikke i panelet:
                    # daemonen ved hvad den selv lavede, og den overlever
                    # genstarte — saa en forladt arbejds-shell bliver ved med
                    # at vaere maerket som arbejde hele sin levetid.
                    sess.titel = str(req.get("titel") or "")[:120]
                    sess.arbejde = bool(req.get("arbejde"))
                    sess.arbejde_scope = str(req.get("arbejde_scope") or "")[:240]
                except Exception as exc:
                    _send(client, {"status": "error", "error": f"spawn failed: {exc}"})
                    return
                with sess_lock:
                    sessions[sid] = sess
                _send(client, {"status": "ok", "session_id": sid})

            elif op == "run":
                sid = str(req.get("session_id") or "")
                cmd = str(req.get("command") or "")
                timeout = req.get("timeout") or _DEFAULT_TIMEOUT
                with sess_lock:
                    sess = sessions.get(sid)
                if sess is None:
                    _send(client, {"status": "error", "error": f"unknown session_id {sid}"})
                    return
                if not sess.alive():
                    with sess_lock:
                        sessions.pop(sid, None)
                    _send(client, {"status": "error", "error": "session terminated; open a new one"})
                    return
                try:
                    timeout = max(1.0, min(float(timeout), 300.0))
                except Exception:
                    timeout = _DEFAULT_TIMEOUT
                stream_output = bool(req.get("stream"))
                sequence = [0]

                def _stream(chunk: str) -> None:
                    sequence[0] += 1
                    _send_live_nonblocking(client, {
                        "type": "output_delta",
                        "stream": "combined",
                        "seq": sequence[0],
                        "chunk": chunk,
                    })

                result = sess.run(
                    cmd,
                    timeout=timeout,
                    on_output=_stream if stream_output else None,
                )
                _send(client, {"type": "result", **result} if stream_output else result)

            elif op == "close":
                sid = str(req.get("session_id") or "")
                with sess_lock:
                    sess = sessions.pop(sid, None)
                if sess is None:
                    _send(client, {"status": "ok", "note": f"session {sid} was not open"})
                else:
                    sess.close()
                    _send(client, {"status": "ok", "session_id": sid, "closed": True})

            elif op == "list":
                now_l = time.time()
                with sess_lock:
                    snapshot = [_list_row(sid, s, now_l) for sid, s in sessions.items()]
                _send(client, {"status": "ok", "sessions": snapshot, "count": len(snapshot)})

            elif op == "ping":
                _send(client, {"status": "ok", "pong": True})

            else:
                _send(client, {"status": "error", "error": f"unknown op: {op}"})
        except Exception as exc:
            log.write(f"handler error: {exc}\n")
            try:
                _send(client, {"status": "error", "error": f"handler crash: {exc}"})
            except Exception:
                pass
        finally:
            try:
                client.close()
            except Exception:
                pass

    while True:
        try:
            client, _ = sock.accept()
        except Exception as exc:
            log.write(f"accept error: {exc}\n")
            time.sleep(0.5)
            continue
        threading.Thread(target=_handle, args=(client,), daemon=True).start()


def _send(client: socket.socket, payload: dict[str, Any]) -> None:
    try:
        client.sendall((json.dumps(payload) + "\n").encode("utf-8"))
    except Exception:
        pass


def _send_live_nonblocking(client: socket.socket, payload: dict[str, Any]) -> bool:
    """Best-effort live projection; never hold the shell session on a slow reader."""
    data = (json.dumps(payload) + "\n").encode("utf-8")
    try:
        return client.send(data, socket.MSG_DONTWAIT) == len(data)
    except (BlockingIOError, InterruptedError, TimeoutError, OSError):  # blokeret lytter maa ikke bremse sessionen — rammen droppes
        return False


# ─────────────────────────────────────────────────────────────────────
#  Client — every worker uses this. Auto-spawns daemon on demand.
# ─────────────────────────────────────────────────────────────────────


def _read_daemon_pid() -> int | None:
    """Læs daemonens PID fra pid-filen. None hvis den ikke findes/er ulaesbar."""
    try:
        return int(_PID_PATH.read_text().strip())
    except Exception:
        return None


def _pid_is_our_daemon(pid: int) -> bool:
    """Kill-guard: kun en ÆGTE bash-session-daemon. En genbrugt PID må aldrig rammes."""
    if pid <= 1:
        return False
    try:
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode()
    except OSError:
        return False
    return "bash_session" in cmdline and "--daemon" in cmdline


def _kill_daemon(pid: int) -> None:
    """SIGTERM, derefter SIGKILL. Gør intet hvis PID'en ikke er vores daemon."""
    if not _pid_is_our_daemon(pid):
        return
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return
    for _ in range(20):
        if not Path(f"/proc/{pid}").exists():
            return
        time.sleep(0.1)
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass
    for _ in range(10):
        if not Path(f"/proc/{pid}").exists():
            return
        time.sleep(0.1)


def _force_restart_daemon() -> bool:
    """Dræb en hængende daemon og start en frisk. True hvis den svarer bagefter."""
    hung = _read_daemon_pid()
    if hung is not None:
        logger.warning("bash_session: daemon %s svarer ikke — dræber og genstarter", hung)
        _kill_daemon(hung)
    try:
        if _SOCKET_PATH.exists():
            _SOCKET_PATH.unlink()
    except OSError:
        pass
    _spawn_daemon()
    for _ in range(50):
        if _ping_daemon():
            return True
        time.sleep(0.1)
    return False


def _ensure_daemon_running() -> bool:
    """Return True if a reachable daemon exists. Spawn one if not."""
    if _ping_daemon():
        return True
    # Ping fejlede, men der kan STADIG leve en daemon-proces: den hænger, holder
    # socket'en, og en ny daemon ville kæmpe med den om stien. Dræb den først —
    # ellers arver vi den hængende daemon (13. sep 2026: 5 timer uden shell).
    hung = _read_daemon_pid()
    if hung is not None and _pid_is_our_daemon(hung):
        logger.warning("bash_session: hængende daemon %s fundet — dræber", hung)
        _kill_daemon(hung)
        try:
            if _SOCKET_PATH.exists():
                _SOCKET_PATH.unlink()
        except OSError:
            pass
    _STATE_DIR.mkdir(parents=True, exist_ok=True)
    # Use a file lock to ensure only one process spawns the daemon.
    lock_fd = os.open(str(_LOCK_PATH), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            got_lock = True
        except BlockingIOError:
            got_lock = False
        if got_lock:
            # We own the lock; spawn the daemon.
            _spawn_daemon()
            # Wait briefly for socket to come up.
            for _ in range(40):
                if _ping_daemon():
                    return True
                time.sleep(0.1)
            return _ping_daemon()
        # Someone else is spawning. Wait for them.
        for _ in range(60):
            if _ping_daemon():
                return True
            time.sleep(0.1)
        return _ping_daemon()
    finally:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
        except Exception:
            pass
        os.close(lock_fd)


def _spawn_daemon() -> None:
    """Fork a detached daemon process running _daemon_main()."""
    args = [sys.executable, "-m", "core.tools.bash_session", "--daemon"]
    try:
        subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
            env=_daemon_env(),
        )
    except Exception as exc:
        logger.warning("bash_session: spawn daemon failed: %s", exc)


def _ping_daemon() -> bool:
    if not _SOCKET_PATH.exists():
        return False
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(1.0)
        s.connect(str(_SOCKET_PATH))
        s.sendall(b'{"op":"ping"}\n')
        data = b""
        while b"\n" not in data:
            chunk = s.recv(4096)
            if not chunk:
                break
            data += chunk
        s.close()
        return b'"pong": true' in data or b'"pong":true' in data
    except Exception:
        return False


def _client_call_once(
    payload: dict[str, Any],
    timeout: float = 310.0,
    on_output: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """Ét IPC-forsøg mod daemonen. Ingen selv-helbredelse — se _client_call."""
    if not _ensure_daemon_running():
        return {"status": "error", "error": "bash session daemon unavailable"}
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(_CLIENT_CONNECT_TIMEOUT)
        s.connect(str(_SOCKET_PATH))
        s.settimeout(timeout)
        s.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        data = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
            if len(data) > 4_000_000:
                break
            while b"\n" in data:
                line, data = data.split(b"\n", 1)
                if not line:
                    continue
                frame = json.loads(line.decode("utf-8"))
                frame_type = frame.get("type")
                if frame_type == "output_delta":
                    if on_output is not None:
                        try:
                            on_output(
                                stream=str(frame.get("stream") or "combined"),
                                seq=int(frame.get("seq") or 0),
                                chunk=str(frame.get("chunk") or ""),
                            )
                        except Exception as exc:
                            logger.debug("bash_session client output callback failed: %s", exc)
                    continue
                if frame_type == "result":
                    s.close()
                    return {key: value for key, value in frame.items() if key != "type"}
                # A frame without a type is the legacy terminal response.
                if frame_type is None:
                    s.close()
                    return frame
        s.close()
        if not data:
            return {"status": "error", "error": "empty response from daemon"}
        frame = json.loads(data.decode("utf-8"))
        return {key: value for key, value in frame.items() if key != "type"}
    except Exception as exc:
        return {"status": "error", "error": f"daemon ipc failed: {exc}"}


def _client_call(
    payload: dict[str, Any],
    timeout: float = 310.0,
    on_output: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """Send ét kald til daemonen — og helbred den selv hvis den er hængt.

    Rod (målt 13. sep 2026): daemonen kunne hænge mens den STADIG svarede på ping
    (`ping` rører ikke sess_lock, `open` gør). Klienten havde ingen selv-helbredelse,
    så hvert kald timede ud i 5+ timer — også efter en service-genstart, fordi systemd
    kalder en gammel daemon for "left-over process" og IGNORERER den frem for at dræbe
    den. Fixet: når IPC fejler, dræb den hængende daemon og start en frisk.

    SIKKERHED: en `run` gentages ALDRIG — kommandoen kan være delvist udført. Ved en
    run-heal returneres en eksplicit fejl, så kalderen åbner en frisk session. Det er
    samme kontrakt som desync-stien i `_Session.run`.
    """
    call_kwargs = {"on_output": on_output} if on_output is not None else {}
    result = _client_call_once(payload, timeout=timeout, **call_kwargs)
    if result.get("status") != "error":
        return result
    err = str(result.get("error") or "")
    # Kun en IPC-hængning skal udløse et drab. Applikationsfejl (ukendt session_id,
    # spawn failed, max sessions) er svar fra en SUND daemon — dem rører vi ikke.
    if not err.startswith("daemon ipc failed"):
        return result
    if not _force_restart_daemon():
        return result
    if str(payload.get("op") or "") == "run":
        return {
            "status": "error",
            "session_id": str(payload.get("session_id") or ""),
            "error": "session lost (daemonen var hængt og blev genstartet — åbn en ny session)",
        }
    return _client_call_once(payload, timeout=timeout, **call_kwargs)


# ─────────────────────────────────────────────────────────────────────
#  Tool entrypoints (unchanged signatures — drop-in replacement).
# ─────────────────────────────────────────────────────────────────────


def _exec_bash_session_open(args: dict[str, Any]) -> dict[str, Any]:
    return _client_call(
        {"op": "open", "titel": str(args.get("titel") or "")}, timeout=10.0)


def _open_arbejdssession(scope: str = "") -> dict[str, Any]:
    """Aabn den DELTE arbejds-shell — den `bash`-vaerktoejet genbruger.

    Adskilt fra `_exec_bash_session_open` fordi den ikke er en opgave. Den
    skal ikke i baggrundsjob-panelet, og daemonen maerker den derfor ved
    fødselen frem for at panelet gaetter bagefter.
    """
    return _client_call(
        {"op": "open", "arbejde": True, "arbejde_scope": str(scope)[:240]},
        timeout=10.0,
    )


def _exec_bash_session_run(args: dict[str, Any]) -> dict[str, Any]:
    sid = str(args.get("session_id") or "").strip()
    cmd = str(args.get("command") or "")
    timeout = args.get("timeout") or _DEFAULT_TIMEOUT
    if not sid:
        return {"status": "error", "error": "session_id is required"}
    if not cmd:
        return {"status": "error", "error": "command is required"}
    try:
        timeout = max(1.0, min(float(timeout), 300.0))
    except Exception:
        timeout = _DEFAULT_TIMEOUT
    from core.runtime.settings import load_settings
    from core.services.tool_execution_trace import emit_current_output, note_executor_timing, observe_bash_execution

    live_output = bool(load_settings().live_tool_output_enabled)

    def _on_output(*, stream: str, seq: int, chunk: str) -> None:
        emit_current_output(stream, chunk, seq=seq)

    with observe_bash_execution():
        svar = _client_call(
            {
                "op": "run",
                "session_id": sid,
                "command": cmd,
                "timeout": timeout,
                "stream": live_output,
            },
            timeout=timeout + 10.0,
            on_output=_on_output if live_output else None,
        )
    timing = svar.pop("_timing", None)
    note_executor_timing(str(args.get("_runtime_tool_use_id") or ""), timing)
    # K10: sig det ogsaa naar modellen kalder sessionen DIREKTE. `bash`
    # rapporterede paa sin vedvarende gren, men denne indgang gik udenom.
    from core.services.shell_confinement_report import VEDVARENDE, vedhaeft
    return vedhaeft(svar, VEDVARENDE)


def _exec_bash_session_close(args: dict[str, Any]) -> dict[str, Any]:
    sid = str(args.get("session_id") or "").strip()
    if not sid:
        return {"status": "error", "error": "session_id is required"}
    return _client_call({"op": "close", "session_id": sid}, timeout=10.0)


def _exec_bash_session_list(_args: dict[str, Any]) -> dict[str, Any]:
    return _client_call({"op": "list"}, timeout=5.0)


BASH_SESSION_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "bash_session_open",
            "description": (
                "Spawn a persistent bash shell. Returns a session_id you reuse "
                "across calls so cd, env-vars, virtualenvs, sourced files all "
                "persist. Sessions live in a singleton daemon — they survive "
                "across all jarvis-api workers and across worker round-robin. "
                "Idle sessions die after 30 min. Send `titel` med hvad "
                "sessionen er TIL — den er linje 1 i baggrundsjob-panelet, og "
                "uden den staar der bare «aaben shell»."
            ),
            "parameters": {"type": "object", "properties": {
                "titel": {"type": "string", "description": (
                    "Kort titel paa hvad sessionen bruges til, fx «bygger klienten».")},
            }, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "bash_session_run",
            "description": (
                "Run a command in an open bash session. Same shell state as "
                "previous calls (cd, env, aliases). Returns exit_code, output. "
                "Output capped at 32 KB. Default timeout 30s, max 300s."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string", "description": "Returned by bash_session_open."},
                    "command": {"type": "string", "description": "Shell command to run."},
                    "timeout": {"type": "number", "description": "Seconds before timing out (default 30, max 300)."},
                },
                "required": ["session_id", "command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "bash_session_close",
            "description": "Terminate a bash session and free its slot.",
            "parameters": {
                "type": "object",
                "properties": {"session_id": {"type": "string"}},
                "required": ["session_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "bash_session_list",
            "description": "List currently open bash sessions and their idle time.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--daemon":
        sys.exit(_daemon_main())
