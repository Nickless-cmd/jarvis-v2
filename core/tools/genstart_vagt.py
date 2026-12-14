"""I code mode genstarter Jarvis kun sig selv via `restart_self(defer_until_idle=true)`.

Bjørn 4/12-2026: «jarvis i code mode skal ikke have anden restart-adgang end
defer_until_idle. Han er begyndt at cutte sig selv i et run. defer_until_idle
respekterer aktive runs.»

Målt i events på CT105 fra 3/12 til 4/12: mindst ti genstarter af jarvis-api
eller jarvis-runtime UDEN om `restart_self` — `sudo systemctl restart`,
`systemd-run --on-active=N … systemctl restart` og
`setsid bash -c 'sleep 100; systemctl restart jarvis-api'` — gennem både `bash`
og `bash_session_run`, inde i synlige runs. En fast forsinkelse gætter på
hvornår turen er slut og rammer den. `scripts/deferred_restart.py` venter i
stedet på et faktum: at INGEN kørsler lever.

## Hvorfor den læser kommando-positioner og ikke rå tekst

Den første version matchede mønstre i hele kommando-strengen. Det gjorde den
til en falsk positiv-maskine: `echo "reboot"`, `grep -E 'reboot|poweroff'`,
en commit-besked der *nævner* `kill $(pgrep -f uvicorn)` og en `#`-kommentar
blev alle afvist som genstart af Jarvis' egne tjenester. Målt 4/12-2026: jeg
kunne hverken dokumentere eller verificere vagten gennem bash, og måtte skrive
en commit-besked gennem `write_file` for at komme udenom min egen vagt
(side-e2fa275ade). Det ramte chat-oplevelsen, ikke sikkerheden.

En genstart skal stå hvor en kommando kan stå. `echo reboot` nævner ordet;
`reboot` udfører det. Derfor:

* kommandoen deles i segmenter på `;`, `&&`, `||`, `|`, `&` og linjeskift —
  uden at røre citater,
* argumenter til data-kommandoer (`echo`, `grep`, `git`, `journalctl`, `cat` …)
  er data og ignoreres,
* indholdet af `$(…)` og `` `…` `` er kommandoer og scannes rekursivt — også
  når det står inde i et data-argument, fordi `echo $(reboot)` udfører reboot,
* `bash -c '…'`, `sh -c '…'` og `eval` scannes som kommando,
* heredoc-bodies og `#`-kommentarer er data.

Vagten værner mod uheld, ikke mod en model der vil udenom: en kommando kan
skrives så intet mønster genkender den. Den fanger de former han faktisk har
brugt, og svaret siger præcis hvilket kald der skal bruges i stedet.
"""
from __future__ import annotations

import re
import shlex
from typing import Any

SHELL_VAERKTOEJER = frozenset({"bash", "bash_session_run"})

_TJENESTE = r"jarvis-(?:api|runtime)(?:\.service)?\b"
_VERBUM = (r"(?:restart|stop|kill|try-restart|reload-or-restart|"
           r"try-reload-or-restart|condrestart|force-reload)")
# Et segment er kommandoen mellem ; & | og linjeskift, så `systemctl show
# jarvis-api; echo restart` ikke tæller. Inde i `bash -c '…'` og
# `systemd-run … systemctl restart …` står verbum og tjeneste i samme segment.
_SEG = r"[^;&|\n]*"
# Procesnavne for pkill/killall/kill $(pgrep …). jarvis_api er modulnavnet
# uvicorn starter (apps.api.jarvis_api.app).
_PROCES = r"(?:uvicorn|jarvis[-_](?:api|runtime))\b"
_MOENSTRE = (
    re.compile(rf"\bsystemctl\b{_SEG}\b{_VERBUM}\b{_SEG}\b{_TJENESTE}"),
    re.compile(rf"\bservice\s+{_TJENESTE}\s+{_VERBUM}\b"),
    re.compile(rf"\b(?:pkill|killall)\b{_SEG}\b{_PROCES}"),
    # `kill $(systemctl show -p MainPID --value jarvis-api)` og
    # `kill -9 $(pgrep -f uvicorn)`: samme hensigt som pkill, så samme navne.
    re.compile(rf"\bkill\b{_SEG}(?:\b{_TJENESTE}|\b{_PROCES})"),
    # Hele maskinen: dræber turen lige så sikkert som en tjeneste-genstart.
    re.compile(r"(?:^|[;&|\n(`])\s*(?:reboot|poweroff|halt)\b"),
    re.compile(rf"\bshutdown\b{_SEG}(?:-[rhP]\b|now\b|\+\d)"),
    re.compile(r"\bsystemctl\s+(?:-\S+\s+)*(?:reboot|poweroff|halt|kexec)\b"),
)

# Præfikser der ikke selv er kommandoen — de står foran den. `nice`/`ionice`
# er bevidst ikke med: de tager et positional argument (`nice -n 10 reboot`),
# og en tabel over hvornår de gør det koster mere end den fanger. Vagten
# værner mod uheld, ikke mod omgåelse.
_PRAEFIKSER = frozenset({
    "sudo", "doas", "env", "nohup", "setsid", "time", "exec", "command",
    "builtin",
})
# Præfiks-flag der tager en værdi (`sudo -u root`). `-n` er IKKE her: det er
# et rent flag (`sudo -n reboot`), og da det stod her, spiste det kommandoen.
_FLAG_MED_ARG = frozenset({"-u", "-g", "-p", "-C", "-h", "-r", "-t", "-U", "-o"})

# Kommandoer hvis argumenter er DATA, ikke kommandoer. `grep 'reboot'` leder
# efter ordet; `git commit -m "…"` skriver det; ingen af dem udfører det.
_DATA_KOMMANDOER = frozenset({
    "echo", "printf", "grep", "egrep", "fgrep", "rg", "ag", "ack",
    "cat", "head", "tail", "wc", "sort", "uniq", "cut", "tr", "nl",
    "journalctl", "less", "more", "strings", "diff", "comm", "last",
    "sed", "awk", "tee", "git", "systemd-analyze",
})
# Kommandoer der udfører deres argument som en kommando.
_EVAL_KOMMANDOER = frozenset({"bash", "sh", "zsh", "dash", "eval", "su", "runuser"})

_HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
_VAR = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*")

RAAD = ("Brug restart_self med defer_until_idle=true. Den venter til INGEN "
        "kørsler lever — heller ikke din egen tur — og genstarter så. En fast "
        "forsinkelse (sleep, systemd-run --on-active, setsid) gætter på hvornår "
        "turen er slut og skærer den over.")


def _fjern_kommentarer(tekst: str) -> str:
    """Fjern `# …` til linjeskift, men ikke inde i citater."""
    ud: list[str] = []
    i, n = 0, len(tekst)
    citat = ""
    while i < n:
        c = tekst[i]
        if citat:
            ud.append(c)
            if c == "\\" and citat == '"' and i + 1 < n:
                ud.append(tekst[i + 1])
                i += 2
                continue
            if c == citat:
                citat = ""
            i += 1
            continue
        if c in "'\"":
            citat = c
            ud.append(c)
            i += 1
            continue
        if c == "#" and (i == 0 or tekst[i - 1] in " \t\n;&|("):
            while i < n and tekst[i] != "\n":
                i += 1
            continue
        ud.append(c)
        i += 1
    return "".join(ud)


def _fjern_heredocs(tekst: str) -> str:
    """Heredoc-bodies er data — kun den indledende linje bevares."""
    linjer = tekst.split("\n")
    ud: list[str] = []
    i = 0
    while i < len(linjer):
        linje = linjer[i]
        ud.append(linje)
        i += 1
        m = _HEREDOC.search(linje)
        if not m:
            continue
        terminator = m.group(2)
        while i < len(linjer) and linjer[i].strip() != terminator:
            i += 1
        if i < len(linjer):
            i += 1
    return "\n".join(ud)


def _udtraek_subshells(tekst: str) -> tuple[list[str], str]:
    """(indre kommandoer, tekst hvor indholdet er sat ind på plads).

    Indholdet sættes ind, så `kill $(systemctl show … jarvis-api)` stadig bærer
    tjenestenavnet i samme segment. Det scannes OGSÅ rekursivt, fordi
    `echo $(reboot)` udfører reboot trods `echo`.
    """
    indre: list[str] = []
    ud: list[str] = []
    i, n = 0, len(tekst)
    while i < n:
        if tekst.startswith("$(", i):
            dybde, j, buf = 1, i + 2, []
            while j < n and dybde:
                c = tekst[j]
                if c == "(":
                    dybde += 1
                elif c == ")":
                    dybde -= 1
                    if dybde == 0:
                        break
                buf.append(c)
                j += 1
            indhold = "".join(buf)
            indre.append(indhold)
            ud.append(indhold)
            i = j + 1
            continue
        if tekst[i] == "`":
            j = tekst.find("`", i + 1)
            if j == -1:
                ud.append(tekst[i])
                i += 1
                continue
            indre.append(tekst[i + 1:j])
            ud.append(tekst[i + 1:j])
            i = j + 1
            continue
        ud.append(tekst[i])
        i += 1
    return indre, "".join(ud)


def _segmenter(tekst: str) -> list[str]:
    """Del på ; && || | & og linjeskift — uden at røre citater."""
    segmenter: list[str] = []
    buf: list[str] = []
    i, n = 0, len(tekst)
    citat = ""
    while i < n:
        c = tekst[i]
        if citat:
            buf.append(c)
            if c == "\\" and citat == '"' and i + 1 < n:
                buf.append(tekst[i + 1])
                i += 2
                continue
            if c == citat:
                citat = ""
            i += 1
            continue
        if c in "'\"":
            citat = c
            buf.append(c)
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            buf.append(c)
            buf.append(tekst[i + 1])
            i += 2
            continue
        næste = tekst[i + 1] if i + 1 < n else ""
        if c == "\n" or c == ";" or (c == "&" and næste == "&") or (c == "|" and næste == "|"):
            segmenter.append("".join(buf))
            buf = []
            i += 2 if næste in ("&", "|") and c in "&|" else 1
            continue
        if c in "|&":
            segmenter.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(c)
        i += 1
    segmenter.append("".join(buf))
    return [s.strip() for s in segmenter if s.strip()]


def _ord(segment: str) -> list[str]:
    try:
        return shlex.split(segment, comments=False, posix=True)
    except ValueError:  # ubalancerede citater: et rå split er stadig et brugbart gæt
        return segment.split()


def _kommando(segment: str) -> tuple[str, list[str]]:
    """(kommandonavn, ord efter præfikserne er strippet)."""
    ord_ = _ord(segment)
    i = 0
    forventer_arg = False
    while i < len(ord_):
        w = ord_[i]
        if forventer_arg:
            forventer_arg = False
            i += 1
            continue
        if w in _PRAEFIKSER:
            i += 1
            continue
        if w in _FLAG_MED_ARG:
            forventer_arg = True
            i += 1
            continue
        if w.startswith("-"):
            i += 1
            continue
        if _VAR.fullmatch(w):
            i += 1
            continue
        return w, ord_[i:]
    return "", []


def _c_argument(ord_: list[str]) -> str:
    """Argumentet til `-c` i `bash -c '…'` / `sh -lc '…'`."""
    for i, w in enumerate(ord_):
        if i + 1 >= len(ord_):
            return ""
        if w == "-c" or (w.startswith("-") and not w.startswith("--") and "c" in w[1:]):
            return ord_[i + 1]
    return ""


def _undersoeg(tekst: str) -> bool:
    tekst = _fjern_kommentarer(tekst)
    tekst = _fjern_heredocs(tekst)
    indre, tekst = _udtraek_subshells(tekst)
    for x in indre:
        if _undersoeg(x):
            return True
    for segment in _segmenter(tekst):
        navn, ord_ = _kommando(segment)
        if not navn:
            continue
        if navn in _DATA_KOMMANDOER:
            continue
        if navn == "eval":
            # `eval` tager sin kommando som argument, uden `-c`.
            if len(ord_) > 1 and _undersoeg(" ".join(ord_[1:])):
                return True
            continue
        if navn in _EVAL_KOMMANDOER:
            arg = _c_argument(ord_)
            if arg and _undersoeg(arg):
                return True
            continue
        renset = " ".join(ord_)
        if any(m.search(renset) for m in _MOENSTRE):
            return True
    return False


def er_jarvis_genstart(command: str) -> bool:
    """Genstarter, stopper eller dræber kommandoen jarvis-api/jarvis-runtime?"""
    return _undersoeg(str(command or ""))


def _i_code_mode() -> bool:
    from core.tools.tool_scoping import current_tool_scope
    return str(current_tool_scope() or "").strip().lower() == "code"


def _ejer_godkendt() -> bool:
    from core.tools.owner_approval import er_ejer_godkendt
    return er_ejer_godkendt()


def afvisning(name: str, arguments: dict[str, Any] | None) -> dict[str, Any] | None:
    """Svaret på et genstartskald der ikke er udskudt — eller None: kør videre."""
    args = arguments or {}
    if name == "restart_self":
        if bool(args.get("defer_until_idle")):
            return None
        grund = "restart_self uden defer_until_idle er lukket i code mode"
        forslag = {"tool": "restart_self",
                   "arguments": {"defer_until_idle": True,
                                 **({"services": args["services"]}
                                    if args.get("services") else {})}}
    elif name in SHELL_VAERKTOEJER and er_jarvis_genstart(str(args.get("command") or "")):
        grund = "genstart af jarvis-api/jarvis-runtime via shell er lukket i code mode"
        forslag = {"tool": "restart_self", "arguments": {"defer_until_idle": True}}
    else:
        return None
    if not _i_code_mode() or _ejer_godkendt():
        return None
    # `gate_type`/`message` er den klient-synlige kontrakt (se gate_execution.py):
    # begge visningsstier (visible_runs, visible_first_pass_results) læser dem og
    # falder ellers tilbage til "[unknown] " med tom besked. Målt 10/12-2026: et
    # afvist genstartskald blev vist som et tomt svar, så hverken model eller ejer
    # kunne se at vagten havde stoppet det, eller hvad den foreslog i stedet.
    _besked = f"{grund}. {RAAD}"
    return {
        "status": "gate_blocked",
        "gate_type": "genstart_kun_udskudt",
        "message": _besked,
        "gate": "genstart_kun_udskudt",
        "error": _besked,
        "remedy": RAAD,
        "brug_i_stedet": forslag,
    }
