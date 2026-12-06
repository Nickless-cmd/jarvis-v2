"""Antigravity CLI (``agy``) som tredje CLI-rute for ``Task`` — kommando og output.

``agent_cli_backend`` ejer livscyklussen (preflight, worktree, proces, bogføring);
her ligger kun det der er specifikt for ``agy``: hvordan den startes, og hvordan
dens ``stream-json`` læses. Formen er målt 2/12-2026 mod ``agy`` 1.5.22 på CT105.

## Strømmen

Én JSON pr. linje. ``init`` først, derefter ``step_update`` pr. trin og til sidst
``result``. Et værktøjskald er et ``step_update`` med ``step_type == "tool"``; det
sendes både som ``ACTIVE`` og ``DONE``, så kun ``DONE`` tælles (samme grund som
Codex' ``item.started``/``item.completed``). ``result.response`` er leverancen og
``result.usage`` tokens.

## Skriveværnet — den vigtige forskel til de to andre ruter

Claude har ``--permission-mode plan`` (en instruks) og Codex ``--sandbox read-only``
(kernen). ``agy`` har ingen af delene der holder. MÅLT 2/12-2026:

* ``--mode plan`` skriver ikke i arbejdsmappen, men i stedet for at svare laver
  agenten en «implementeringsplan» i sin egen ``~/.gemini``-mappe, og svaret
  peger på filen. Det er ikke en leverance.
* Standardtilstanden skriver frit — også med ``--sandbox``, som ikke blokerede
  noget her.
* ``permissions.deny`` rammer kun shell (``command(*)``); filværktøjerne hedder
  ``write_file``/``edit_file`` i trinene, ikke som i ``init``-listen, og blev ikke
  stoppet.

Derfor håndhæves «læsende» med **bubblewrap** omkring processen: hele filsystemet
er read-only, kun ``agy``'s egen tilstandsmappe er skrivbar. Det er kernehåndhævet
(målt: en fil blev ikke oprettet, en anden uændret, og shell-skrivningen fejlede) og
altså STÆRKERE end Claudes plan mode. Mangler ``bwrap``, afvises en læsende opgave
frem for at køre uden værn.

En skrivende opgave kører i sit eget worktree (som de andre ruter) med
``--mode accept-edits`` og en sessionsregel der tillader shell: uden den afviser
headless-tilstanden hver kommando («a tool required the "command" permission that
headless mode cannot prompt for»), og en agent der ikke kan køre det den skrev,
kan ikke verificere sit eget arbejde.

## Tomt svar er en fejl

Målt: en afvist kommando giver ``status: SUCCESS`` og ``response: ""``. Det er en
tom leverance der ligner succes, og den behandles som fejl.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

# Headless-tilstanden kan ikke spørge om tilladelser, så hvert værktøj agenten
# bruger skal stå her — ellers afvises det automatisk og svaret bliver tomt.
# Målt 3/12-2026: `command(*)` alene dækkede ikke filværktøjerne, og en
# kode-opgave endte som «status SUCCESS, response ""» fordi `read_file` blev
# auto-afvist. Med `read_file(*)`, `write_file(*)` og `edit_file(*)` leverede
# samme prompt både læsning og skrivning.
_ALLOW_SHELL = {"permissions": {"allow": [
    "command(*)",
    "read_file(*)",
    "write_file(*)",
    "edit_file(*)",
]}}


class AgyOutputError(RuntimeError):
    """Outputtet var ikke en gyldig ``agy`` stream-json, eller kørslen mislykkedes."""


def bwrap_executable() -> str | None:
    return shutil.which("bwrap")


def _writable_state_dirs() -> list[str]:
    """De mapper ``agy`` selv skriver i — uden dem kan den ikke starte.

    ``~/.gemini`` rummer samtaler og dens «brain»; ``~/.cache`` staging og
    opdaterings-tilstand. Begge oprettes hvis de mangler, fordi ``bwrap --bind``
    nægter at binde en sti der ikke findes.
    """
    home = Path.home()
    dirs = [home / ".gemini", home / ".cache"]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    return [str(d) for d in dirs]


def agy_command(executable: str, model: str, root: str, prompt: str, *,
                writes: bool, bwrap: str | None = None,
                resume_id: str = "") -> list[str]:
    """Kommandolinjen for én ``agy``-session i ``root``.

    ``writes=False`` kræver ``bwrap``; kaldet fejler højt uden, så en læsende
    opgave aldrig kører ubeskyttet.

    ``resume_id`` er AGY's EGEN samtalidentitet fra en tidligere kørsel. Målt
    6/12-2026 mod agy 1.5.25: ``--conversation <id>`` (alias ``--resume``/``-r``)
    genoptager den samtale i stedet for at starte en ny.
    """
    cmd = [executable, "-p", prompt, "--output-format", "stream-json",
           "--mode", "accept-edits",
           "--settings", json.dumps(_ALLOW_SHELL)]
    resumed = str(resume_id or "").strip()
    if resumed:
        cmd += ["--conversation", resumed]
    selected = str(model or "").strip()
    if selected and selected != "default":
        cmd += ["--model", selected]
    if writes:
        return cmd
    if not bwrap:
        raise AgyOutputError("læsende agy-opgave kræver bwrap (kernehåndhævet read-only)")
    wrapped = [bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
               "--tmpfs", "/tmp"]
    for d in _writable_state_dirs():
        wrapped += ["--bind", d, d]
    # Arbejdsmappen (og en eksekverbar under /tmp) bindes read-only EFTER tmpfs, som ellers skjuler dem.
    for path in dict.fromkeys([root, *([executable] if executable.startswith("/tmp/") else [])]):
        wrapped += ["--ro-bind", path, path]
    return [*wrapped, "--chdir", root, *cmd]


def parse_stream(stdout: str, *, conversation_hint: str = "") -> dict[str, Any]:
    """``agy``-stream -> ``{text, input_tokens, output_tokens, tool_uses, tool_results, session_id}``.

    Kaster ``AgyOutputError`` hvis der ingen ``result``-hændelse er, hvis status
    ikke er ``SUCCESS``, eller hvis leverancen er tom.
    """
    result: dict[str, Any] | None = None
    tool_uses: list[dict[str, Any]] = []
    tool_results: list[dict[str, Any]] = []
    seen: set[str] = set()
    saw_event = False
    # ``session_id`` er AGY's EGEN samtalidentitet, målt i ``init``-hændelsen
    # (6/12-2026 mod agy 1.5.25: ``{"event":"init","conversation_id":"…"}``,
    # og fixturen ``tests/fixtures/agy_stream_success.ndjson`` er den rå optagelse).
    # Før blev den kun brugt til at bygge ``call_id`` og derefter kastet væk, så
    # en afbrudt kørsel havde intet håndtag at genoptage på — ``--conversation``
    # findes i binæren, men der var ingen ID at give den. Fase C/F kræver den.
    session_id = ""
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except (TypeError, ValueError):  # CLI'ens egne advarsler på stdout er ikke JSON — ikke en hændelse
            continue
        if not isinstance(event, dict) or not isinstance(event.get("event"), str):
            continue
        saw_event = True
        if event["event"] == "init":
            session_id = str(event.get("conversation_id") or "")
            continue
        if event["event"] == "result" and isinstance(event.get("result"), dict):
            result = event["result"]
            continue
        step = event.get("step_update")
        if event["event"] != "step_update" or not isinstance(step, dict):
            continue
        if step.get("step_type") != "tool" or step.get("state") != "DONE":
            continue
        info = step.get("tool_info") if isinstance(step.get("tool_info"), dict) else {}
        call_id = f"{step.get('conversation_id') or conversation_hint}:{step.get('step_index')}"
        if call_id in seen:
            continue
        seen.add(call_id)
        parametre = info.get("parameters") if isinstance(info.get("parameters"), dict) else {}
        canonical_input = dict(parametre)
        kommando = canonical_input.get("command") or canonical_input.get("CommandLine")
        if kommando:
            canonical_input["command"] = kommando
        tool_uses.append({"id": call_id, "name": str(step.get("tool_name") or info.get("name") or ""),
                          "input": canonical_input})
        # ``state: DONE`` er LIVSCYKLUS, ikke succes: et værktøj kan afslutte med fejl.
        # Fejlen bæres i ``tool_info.error`` (type + message). Blev den kastet væk, blev
        # et fejlet kald bogført som "ok" (agent_cli_backend:634) og en defekt agent så
        # ud som en der virkede. Målt 6/12-2026: her stod hardcodet ``False``.
        #
        # FRAVÆR AF ``error`` ER SUCCES — nu MÅLT, ikke antaget (6/12-2026, én
        # capture inden for Bjørns kvotemandat: ``agy -p … --output-format
        # stream-json``). Versionen er registreret med ``agy --version`` =
        # 1.5.25. (Jeg skrev først 0.166.0 her; det er CODEX' version, ikke
        # agy's — de to blev blandet sammen i samme runde.)
        # Et vellykket værktøjskald bærer PRÆCIS:
        #   {"name": "run_command", "parameters": {"CommandLine": "echo TEST123"},
        #    "output": "Command exited with code 0.\n\nCommand output:\nTEST123"}
        # Der findes INTET success-felt i ``tool_info`` — kun ``error`` når noget
        # gik galt. Exit-koden ligger som TEKST inde i ``output``, ikke som felt.
        # Derfor er ``False`` den native måde at sige «ingen fejl», og det er
        # ikke en hardcodet påstand som den gamle kode lavede.
        #
        # IKKE MÅLT: fejl-stien. Jeg har ikke set om et fejlende kald sætter
        # ``error``, eller kun skriver en ikke-nul exit-kode i ``output``. Er det
        # sidste tilfældet, fanger denne gren det ikke — se ``outcome`` nedenfor.
        #
        # ``bool(fejl)`` kunne ikke skelne «ingen fejl» fra «et error-felt vi
        # ikke kan læse»: begge blev ``False`` = observeret succes. Nu er
        # ``None`` svaret når feltet findes men er tomt/ulæseligt, og kun et
        # faktisk error-objekt med indhold giver ``True``.
        raa_fejl = info.get("error")
        fejl: bool | None
        if isinstance(raa_fejl, dict):
            slags = str(raa_fejl.get("type") or "").strip()
            detalje = str(raa_fejl.get("message") or "").strip()
            fejl = True if (slags or detalje) else None
        elif raa_fejl is None:
            # MÅLT 6/12-2026 (agy 1.5.25, rå stream optaget uafhængigt af denne
            # parser — se ``tests/fixtures/agy_stream_command_fejl.ndjson``):
            # fravær af ``error`` er IKKE succes. Et fejlende værktøjskald
            # sætter INTET error-felt; det skriver kun exit-koden som tekst i
            # ``output``, og ``result.status`` er ``SUCCESS`` for både det
            # vellykkede og det fejlende kald. Exit-koden er altså den eneste
            # fejl-evidens der findes, og den skal læses ud af teksten.
            # Kan den ikke læses, er udfaldet ``None`` = uafgjort, aldrig False.
            # Målt 6/12-2026 (Bjørns forbehold): statuslinjen står FØRST i
            # ``output``. Søger man i hele teksten, kan kommandoens eget output
            # — fx en test der printer «Command exited with code 1» — blive
            # læst som statusmetadata og vende udfaldet. Derfor er mønstret
            # bundet til begyndelsen: står linjen ikke der, er udfaldet
            # ``None`` = uafgjort, ikke en gættet succes eller fejl.
            _m = re.match(r"Command exited with code (-?\d+)", str(info.get("output") or ""))
            fejl = (int(_m.group(1)) != 0) if _m else None
        else:
            fejl = None
        forside = str(info.get("output") or "")
        if fejl and isinstance(raa_fejl, dict):
            slags = str(raa_fejl.get("type") or "").strip()
            detalje = str(raa_fejl.get("message") or "").strip()
            forside = f"{slags}: {detalje}".strip(": ").strip() or forside
        tool_results.append({"tool_use_id": call_id, "preview": forside[:400],
                             "content": forside,
                             "is_error": fejl,
                             "outcome": {"status": str(step.get("state") or ""),
                                         "error": raa_fejl if isinstance(raa_fejl, dict) else None}})
    if not saw_event:
        raise AgyOutputError("agy gav ikke stream-json")
    if result is None:
        raise AgyOutputError("agy-strømmen sluttede uden result")
    status = str(result.get("status") or "")
    text = str(result.get("response") or "").strip()
    if status != "SUCCESS":
        raise AgyOutputError(f"agy rapporterede status {status or 'ukendt'}: {text[:200] or 'uden tekst'}")
    if not text:
        raise AgyOutputError("agy returnerede ingen leverance (status SUCCESS, tomt svar)")
    usage = result.get("usage") if isinstance(result.get("usage"), dict) else {}
    return {"text": text,
            "input_tokens": int(usage.get("input_tokens") or 0),
            "output_tokens": int(usage.get("output_tokens") or 0),
            "tool_uses": tool_uses, "tool_results": tool_results,
            "session_id": session_id}
