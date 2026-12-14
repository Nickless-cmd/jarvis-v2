"""Fælles proces-stream for CLI-ruterne — linjer mens de ankommer, ikke bagefter.

Hvorfor filen findes
--------------------
Indtil 6/12-2026 læste ``run_task_cli`` sin subprocess med ``communicate()`` i en
løkke. Den frigiver først stdout når processen er død. En session-identitet der
ankom i strømmens anden linje kunne derfor først læses bagefter — og netop i den
afbrydelse hvor recovery har brug for den, var den tabt. Identiteten var
implementeret, men ikke reddet.

Streamingen her giver tre ting:

1. Linjer leveres så snart de ankommer, gennem ``on_line``.
2. Session-identiteten kan derfor persisteres UNDER kørslen (se
   ``agentic_checkpoints.bind_cli_session``).
3. stderr læses samtidig i sin egen tråd, så et fyldt stderr-rør ikke kan låse
   processen. Det er den dødlås ``communicate()`` findes for at undgå, og den
   skal stadig undgås her — derfor to tråde og en kø, ikke én sekventiel læser.

Tre sandheder der ikke må gættes (rettet 6/12-2026, fundet i review)
--------------------------------------------------------------------
Et lukket rør, en persisteret identitet og en afsluttet proces er TRE separate
påstande. Før blev de behandlet som én:

* **Røret lukker ≠ processen er død.** Et barn kan lukke sit stdout og leve
  videre. Blev det læst som «færdig», frigav kalderen et run der stadig skrev,
  og en ``None``-returnkode blev tolket som en fejlet kørsel. Nu bæres
  ``still_running`` ud, så kalderen kan dræbe og fejle ærligt i stedet for at
  gætte.
* **Identitet læst ≠ identitet gemt.** Fejlede persistensen, blev den tidligere
  slugt i ``on_line`` og ``session_id`` returneret som om alt var i orden — så
  recovery troede den kunne genoptage et run hvis session kun fandtes i denne
  proces' hukommelse. Nu kaldes ``on_session`` og svaret bæres ud som
  ``session_persisted``.
"""
from __future__ import annotations

import json
import logging
import queue
import threading
import time
from typing import Any, Callable

logger = logging.getLogger(__name__)

#: Hvor tit hovedløkken kigger efter nye linjer, afbrydelse og tidsloft.
POLL_S = 0.1


def session_id_from_line(provider: str, line: str) -> str:
    """Native session-identitet fra ÉN linje af CLI'ens strøm, eller ``""``.

    Formerne er ikke ens, og de er ikke lige godt bevist:

    * ``codex-cli``  — ``thread.started`` bærer ``thread_id``. Dokumenteret i
      openai/codex ``exec_events.rs``; ikke live-verificeret på denne vært.
    * ``claude-cli`` — ``system``/``init`` og ``result`` bærer ``session_id``.
      Anthropics dokumentation; ikke live-verificeret på denne vært.
    * ``agy-cli``    — ``init`` bærer ``conversation_id``. MÅLT i den ægte
      capture ``tests/fixtures/agy_stream_success.ndjson``.

    En linje der ikke er JSON, eller som ikke bærer identiteten, giver ``""`` —
    aldrig et gæt. Adapteren skal kunne se forskel på «ingen identitet i denne
    linje» og «her er den».
    """
    tekst = str(line or "").strip()
    if not tekst.startswith("{"):
        return ""
    try:
        blob = json.loads(tekst)
    except (TypeError, ValueError):  # ugyldig JSON er ikke et objekt — teksten er stadig et svar
        return ""
    if not isinstance(blob, dict):
        return ""
    if provider == "codex-cli":
        if blob.get("type") != "thread.started":
            return ""
        tråd = blob.get("thread")
        if isinstance(tråd, dict):
            return str(tråd.get("id") or "").strip()
        return str(blob.get("thread_id") or "").strip()
    if provider == "claude-cli":
        return str(blob.get("session_id") or "").strip()
    if provider == "agy-cli":
        if blob.get("event") != "init":
            return ""
        return str(blob.get("conversation_id") or "").strip()
    return ""


def _poll(proc: Any) -> int | None:
    """Processens returnkode hvis den er afsluttet, ellers ``None``.

    ``poll`` er den eneste kilde der skelner «kører endnu» fra «afsluttet»;
    ``returncode`` alene er ``None`` i begge tilfælde indtil nogen har kaldt
    ``wait``/``poll``. Test-doubles uden ``poll`` falder tilbage på
    ``returncode``, så de ikke pludselig melder en levende proces.
    """
    poll = getattr(proc, "poll", None)
    if poll is None:
        return getattr(proc, "returncode", 0)
    try:
        return poll()
    except Exception:  # en double uden reel proces kan ikke svare — fald tilbage på returncode
        logger.debug("cli-stream: proc.poll kastede", exc_info=True)
        return getattr(proc, "returncode", 0)


def stream_process(
    proc: Any,
    *,
    provider: str = "",
    on_line: Callable[[str], None] | None = None,
    on_session: Callable[[str], bool] | None = None,
    timeout_s: float = 45 * 60.0,
    cancelled: Callable[[], bool] | None = None,
    poll_s: float = POLL_S,
) -> dict[str, Any]:
    """Læs ``proc`` linje for linje og returnér hele dens output.

    Returnerer ``{stdout, stderr, streamed, timed_out, cancelled, session_id,
    session_persisted, still_running}``.

    ``timed_out`` og ``cancelled`` betyder at løkken stoppede før processen selv
    afsluttede. Den dræbes IKKE her — kalderen ejer stop-politikken (SIGKILL til
    hele procesgruppen), og at blande de to gjorde det før uklart hvem der
    afgjorde et afbrudt run.

    ``streamed: False`` betyder at processen ikke havde et rør at læse fra (fx en
    test-double), og at outputtet blev hentet med ``communicate``. Feltet findes
    så det aldrig ser ud som om identiteten blev persisteret undervejs, når den
    ikke kunne blive det.

    ``on_session`` kaldes én gang, når identiteten er fundet, og dens svar er
    ``session_persisted``. Uden den er svaret ``False``: strømmen kan ikke selv
    gemme noget, og et «ved det ikke» må ikke se ud som en gemt binding.
    """
    stdout_pipe = getattr(proc, "stdout", None)
    stderr_pipe = getattr(proc, "stderr", None)
    if not hasattr(stdout_pipe, "readline"):
        out, err = proc.communicate(timeout=timeout_s)
        return {
            "stdout": str(out or ""),
            "stderr": str(err or ""),
            "streamed": False,
            "timed_out": False,
            "cancelled": False,
            "session_id": "",
            "session_persisted": False,
            "still_running": False,
        }

    linjer: queue.Queue[str | None] = queue.Queue()
    stderr_stumper: list[str] = []
    session_id = ""
    session_persisted = False

    def _gem(sid: str) -> bool:
        """Persistér identiteten NU — og sig ærligt om det lykkedes."""
        if on_session is None:
            return False
        try:
            return bool(on_session(sid))
        except Exception:
            # En fejlet persistens må ikke se ud som en gemt identitet: recovery
            # ville så tro den kunne genoptage et run hvis session kun findes i
            # denne proces' hukommelse. Årsagen logges, svaret er nej.
            logger.warning("cli-stream: kunne ikke persistere session-identitet", exc_info=True)
            return False

    def _laes_stdout() -> None:
        try:
            for linje in iter(stdout_pipe.readline, ""):
                linjer.put(linje)
        except Exception:
            # Et rør der falder bort er ikke en tavs hændelse: den tomme strøm
            # bliver nedenfor tolket som «ingen leverance», og det er den
            # korrekte dom — men årsagen skal stå i loggen.
            logger.debug("cli-stream: stdout-roer faldt bort", exc_info=True)
        finally:
            linjer.put(None)

    def _laes_stderr() -> None:
        try:
            for linje in iter(stderr_pipe.readline, ""):
                stderr_stumper.append(linje)
        except Exception:
            # stderr er diagnostik, ikke leverance. Falder røret bort, er det
            # tomme stderr stadig sandt om hvad vi SÅ — men ikke om hvad der stod.
            logger.debug("cli-stream: stderr-roer faldt bort", exc_info=True)

    stdout_tråd = threading.Thread(target=_laes_stdout, daemon=True, name="cli-stdout")
    stderr_tråd = threading.Thread(target=_laes_stderr, daemon=True, name="cli-stderr")
    stdout_tråd.start()
    stderr_tråd.start()

    started = time.monotonic()
    opsamlet: list[str] = []
    afsluttet = False
    afbrudt = False
    timeout_ramt = False

    while True:
        try:
            linje = linjer.get(timeout=poll_s)
        except queue.Empty:
            linje = ""
        if linje is None:
            afsluttet = True
            break
        if linje:
            opsamlet.append(linje)
            if on_line is not None:
                try:
                    on_line(linje)
                except Exception:
                    # En fejl i callbacken må ikke dræbe strømlæsningen: så ville
                    # et persistens-forsøg kunne koste hele leverancen.
                    logger.debug("cli-stream: on_line kastede", exc_info=True)
            if not session_id:
                fundet = session_id_from_line(provider, linje)
                if fundet:
                    session_id = fundet
                    session_persisted = _gem(fundet)
        if cancelled is not None and cancelled():
            afbrudt = True
            break
        if time.monotonic() - started >= timeout_s:
            timeout_ramt = True
            break

    still_running = False
    if afsluttet:
        # Røret lukkede = processen er ved at afslutte. ``returncode`` sættes
        # kun af wait/poll; uden dette ville kalderen læse den som ``None`` og
        # melde en normal kørsel som fejl.
        try:
            proc.wait(timeout=10)
        except Exception:  # wait kan fejle hvis processen allerede er hoestet — returnkoden er laest
            logger.debug("cli-stream: proc.wait efter stream slut", exc_info=True)
        # Et lukket stdout-rør betyder IKKE at processen er død. Lever den
        # videre, er det kalderens sag at dræbe den — men den skal vide det,
        # ellers frigives et run der stadig skriver.
        still_running = _poll(proc) is None
    stderr_tråd.join(timeout=2)
    # Tøm det der allerede lå i køen — ellers tabes de sidste linjer ved et
    # afbrudt run, netop hvor fejlbeskeden skal bære dem.
    while True:
        try:
            rest = linjer.get_nowait()
        except queue.Empty:  # koen er toemt — der er ikke flere linjer at hente
            break
        if rest is None:
            break
        opsamlet.append(rest)

    return {
        "stdout": "".join(opsamlet),
        "stderr": "".join(stderr_stumper),
        "streamed": True,
        "timed_out": timeout_ramt,
        "cancelled": afbrudt,
        "session_id": session_id,
        "session_persisted": session_persisted,
        "still_running": still_running,
    }
