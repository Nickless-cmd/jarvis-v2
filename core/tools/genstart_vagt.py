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

Vagten sidder i værktøjs-gatewayen, fordi alle tre veje passerer den. Den
gælder kun i code-scope og kun for kald modellen selv har bedt om: systemets
interne kald og et kald Bjørn har godkendt på kortet (ejer-godkendelsen) går
igennem uændret. `bash_session` er ellers gate-fri med vilje; kun genstart af
Jarvis' egne tjenester lukkes her, efter Bjørns udtrykkelige ordre.

Jarvis' review 4/12 (nxm_d93e517e) fandt at `kill $(pgrep -f uvicorn)` slap
igennem, mens `pkill -f uvicorn` blev fanget: samme hensigt, to veje. `kill`
matcher nu samme procesnavne som pkill. `reboot`/`shutdown`/`systemctl reboot`
er med, fordi de skærer turen over lige så sikkert som en tjeneste-genstart.

Vagten værner mod uheld, ikke mod en model der vil udenom: en kommando kan
skrives så intet mønster genkender den. Den fanger de former han faktisk har
brugt, og svaret siger præcis hvilket kald der skal bruges i stedet.
"""
from __future__ import annotations

import re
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
    re.compile(r"(?:^|[;&|\n(`]|\bsudo\s+(?:-\S+\s+)*)\s*(?:reboot|poweroff|halt)\b"),
    re.compile(rf"\bshutdown\b{_SEG}(?:-[rhP]\b|now\b|\+\d)"),
    re.compile(r"\bsystemctl\s+(?:-\S+\s+)*(?:reboot|poweroff|halt|kexec)\b"),
)

RAAD = ("Brug restart_self med defer_until_idle=true. Den venter til INGEN "
        "kørsler lever — heller ikke din egen tur — og genstarter så. En fast "
        "forsinkelse (sleep, systemd-run --on-active, setsid) gætter på hvornår "
        "turen er slut og skærer den over.")


def er_jarvis_genstart(command: str) -> bool:
    """Genstarter, stopper eller dræber kommandoen jarvis-api/jarvis-runtime?"""
    tekst = str(command or "")
    return any(m.search(tekst) for m in _MOENSTRE)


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
    return {
        "status": "gate_blocked",
        "gate": "genstart_kun_udskudt",
        "error": f"{grund}. {RAAD}",
        "remedy": RAAD,
        "brug_i_stedet": forslag,
    }
