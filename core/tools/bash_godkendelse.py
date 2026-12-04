"""bash' godkendelsesgate: hvad der stoppes, hvad der kræver kort, og hvad der kører.

Udskilt fra `simple_tools_web._exec_bash` efter Boy Scout-reglen (filen var over
2.000 linjer). Adfærden er den samme, bortset fra én ny regel:

**Sletning i /tmp følger composerens valg (4/12-2026).** Bjørn skulle godkende
hver eneste `rm` i /tmp — også når samtalen stod på trust. `rm` klassificeres
destruktivt, og destruktivt springes aldrig over af trust. Nu gælder: står
samtalen på trust (`_runtime_trust_mode`, sat af runtime og kun af runtime, se
`runtime_argumenter`), og er kommandoen ét rent `rm` hvis stier alle ligger
strengt under /tmp, så kører den. Alt andet destruktivt kræver stadig ejerens
godkendelse. Autonome runs har kun `_runtime_trust_all` og får IKKE reglen.
"""
from __future__ import annotations

import logging
import os
import shlex
from typing import Any

logger = logging.getLogger(__name__)

_TMP = "/tmp"
_RM = frozenset({"rm", "/bin/rm", "/usr/bin/rm"})
# Flag der kun ændrer HVORDAN rm sletter, ikke HVAD. `--no-preserve-root` er
# bevidst ikke med; den har intet at gøre under /tmp.
_RM_FLAG = frozenset({"-r", "-R", "-f", "-v", "-d", "-i", "-I",
                      "--recursive", "--force", "--verbose", "--dir"})
_KORTE_FLAG = frozenset("rRfvdiI")
# Alt der lader shellen gøre mere end at køre ét rm på de skrevne stier:
# kædning, pipes, substitution, omdirigering, variabler, hjemmemappe og
# klammeudvidelse.
_SHELL_TEGN = (";", "&", "|", "$", "`", "<", ">", "\n", "\r", "(", ")",
               "{", "}", "~", "\\")
_GLOB = ("*", "?", "[")


def _er_rm_flag(tok: str) -> bool:
    if tok in _RM_FLAG:
        return True
    return (tok.startswith("-") and not tok.startswith("--") and len(tok) > 1
            and set(tok[1:]) <= _KORTE_FLAG)


def _under_tmp(sti: str) -> bool:
    """Strengt under /tmp efter symlinks er slået op — aldrig /tmp selv."""
    return os.path.realpath(sti).startswith(_TMP + "/")


def _sti_er_i_tmp(sti: str) -> bool:
    # `..` behøver ingen egen regel: realpath nedenfor løser den op.
    if not sti.startswith(_TMP + "/"):
        return False
    mappe, sidste = sti.rstrip("/").rsplit("/", 1)
    if any(g in mappe for g in _GLOB):
        # Et glob i en mellemmappe kan ramme et symlink ud af /tmp.
        return False
    if any(g in sidste for g in _GLOB):
        # Kun sidste led må globbe, og det må ikke ende i `/`: `link/` følger
        # symlinket. Et rent glob (`/tmp/*`) tømmer hele /tmp, også andre
        # processers filer, så leddet skal have mindst ét bogstavligt tegn.
        if sti.endswith("/") or not sidste.strip("*?["):
            return False
        aegte = os.path.realpath(mappe)
        return aegte == _TMP or aegte.startswith(_TMP + "/")
    return _under_tmp(sti)


def er_ren_tmp_sletning(command: str) -> bool:
    """Sandt KUN for ét `rm` hvis stier alle ligger strengt under /tmp."""
    if any(t in command for t in _SHELL_TEGN):
        return False
    try:
        tokens = shlex.split(command)
    except ValueError:
        # Uafsluttet citat: kan ikke læses sikkert, så ingen undtagelse — kortet.
        return False
    if not tokens or tokens[0] not in _RM:
        return False
    stier: list[str] = []
    efter_dobbeltstreg = False
    for tok in tokens[1:]:
        if not efter_dobbeltstreg and tok == "--":
            efter_dobbeltstreg = True
        elif not efter_dobbeltstreg and tok.startswith("-"):
            if not _er_rm_flag(tok):
                return False
        else:
            stier.append(tok)
    return bool(stier) and all(_sti_er_i_tmp(s) for s in stier)


def godkendelsessvar(_ec: Any, command: str, args: dict[str, Any]) -> dict[str, Any] | None:
    """Gatens svar på en klassificeret kommando, eller None når den må køre."""
    # Gate-domme leveres som IN-LOOP observationer med begrundelse + næste skridt
    # (Bjørns gate-princip, 18. aug 2026). Før returnerede "blocked" kun
    # "Command blocked for safety: <cmd>" og SMED _ec.reason væk — så Jarvis vidste
    # AT han blev stoppet, men ikke HVORFOR eller HVAD han skulle gøre i stedet, og
    # kunne derfor ikke rette sig selv. Gaten dræber stadig ikke runden; den giver nu
    # bare brugbar feedback, er synlig for klienten, og skærper tonen ved gentagelse.
    from core.services.gate_execution import gate_observation

    if _ec.classification == "guard_blocked":
        return gate_observation(
            _ec, gate="exec_command_guard", subject=command,
            status="gate_blocked",   # klient-synlig sti (capability-event m. gate_type)
            remedy="Omformulér kommandoen uden det blokerede mønster, eller brug et "
                   "dedikeret værktøj (read_file/edit_file) i stedet for shell.",
        )

    if _ec.classification == "blocked":
        return gate_observation(
            _ec, gate="exec_command", subject=command, status="gate_blocked",
            remedy="Vælg en ikke-destruktiv variant, indsnævr stien, eller spørg Bjørn "
                   "om lov før du prøver igen — gentag ikke den samme kommando.",
        )

    # `_runtime_trust_all` springer GODKENDELSEN over — og kun den (6/9-2026).
    # Blokerede og guard-blokerede kommandoer stoppes stadig ovenfor, foer vi
    # naar hertil. Flaget er samme konvention som operator-force-handlerne i
    # simple_tools.py bruger, og det findes for at autonome runs kan koere den
    # SAMME bash som synlige ture i stedet for en parallel kopi.
    _spring_godkendelse = bool(args.get("_runtime_trust_all"))

    # DESTRUKTIVT springes ALDRIG over af TRUST. Den gamle `_force_bash`
    # tjekkede kun for klassen "blocked" — men `rm -rf /` klassificeres som
    # "destructive", saa den slap igennem og KOERTE i autonome runs.
    #
    # Den sidste saetning i den gamle kommentar her var forkert, og det kostede
    # Bjoern en dag: der stod at en menneskelig godkendelse «kommer gennem
    # resolve_pending_approval med sin egen godkendelse i ryggen — ikke gennem
    # det her flag». Men resolve_pending_approval kalder execute_tool_force →
    # _force_bash → _exec_bash(_runtime_trust_all=True), altsaa PRAECIS dette
    # flag. En godkendt destruktiv kommando ramte derfor gaten igen og fik
    # approval_needed tilbage — i ring. Maalt 7/9: kortet kom, han godkendte,
    # og runnet ventede videre til det timede ud.
    #
    # Ejer-godkendelsen baeres nu i en ContextVar, ikke i argumenterne — for
    # modellen skriver selv argumenterne og kunne ellers sende sin egen
    # godkendelse med. Se core.tools.owner_approval.
    #
    # Undtagelsen er sletning i /tmp når composeren står på trust; se modulets
    # docstring. `_runtime_trust_mode` kan modellen ikke selv sætte.
    if _ec.classification == "destructive":
        from core.tools.owner_approval import er_ejer_godkendt
        if er_ejer_godkendt():
            logger.warning(
                "bash: destruktiv kommando koert paa EJER-godkendelse: %s", command[:160],
            )
        elif args.get("_runtime_trust_mode") and er_ren_tmp_sletning(command):
            logger.warning(
                "bash: /tmp-sletning koert paa composerens trust: %s", command[:160],
            )
        else:
            return {
                "status": "approval_needed",
                "message": f"Destructive command requires explicit approval: {command}",
                "command": command,
                "classification": "destructive",
            }

    if _ec.classification == "approval" and not _spring_godkendelse:
        return {
            "status": "approval_needed",
            "message": f"This command may modify the system. Please confirm: {command}",
            "command": command,
            "classification": "mutation",
        }
    return None
