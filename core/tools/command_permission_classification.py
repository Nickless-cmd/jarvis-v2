"""Shell command classification, re-exported by simple_tools."""
from __future__ import annotations

import re

from core.tools.git_command_classification import is_read_only_git_command

# ── Permission classification ──────────────────────────────────────────

_READ_ONLY_COMMAND_PREFIXES = [
    "cat ", "head ", "tail ", "less ", "more ",
    "ls", "ll ", "la ", "dir ",
    "find ", "locate ",
    "grep ", "rg ", "ag ", "ack ",
    "wc ", "sort ", "uniq ", "diff ", "comm ",
    "file ", "stat ", "du ", "df ",
    "git status", "git log", "git diff", "git show", "git rev-parse",
    "git blame", "git shortlog", "git describe",
    "pwd", "whoami", "hostname", "uname", "id ",
    "lscpu", "lshw", "lsblk", "lspci", "lsusb", "lsmod",
    "free ", "uptime", "nproc", "hostnamectl",
    "nvidia-smi", "sensors",
    "ps ", "top -bn1", "pgrep ", "ss ", "netstat ",
    "ip addr", "ip route", "ifconfig",
    "systemctl status", "journalctl",
    "which ", "whereis ", "type ",
    "python -c ", "python3 -c ",
    "echo ", "date", "cal ",
    "env", "printenv",
    "tree ",
    # 2026-05-22 (Claude): network diagnostic read-only tools. Without
    # these, every factual question that triggers Jarvis's hallucination-
    # guard tool-call ("let me verify with dig") hit the approval-card
    # flow and hung for up to 240s waiting for confirmation. The hang
    # was the dominant component of the "Jarvis is slow" complaint.
    # All listed tools are query-only: dig/host/nslookup look up DNS,
    # traceroute prints route info, getent reads name databases, arp -a
    # reads ARP table. They modify nothing.
    "dig ", "dig\n", "host ", "nslookup ",
    "traceroute ", "tracepath ", "mtr -r ", "mtr --report",
    "getent ",
    "arp -a", "arp -n",
    # ping bounded by -c flag is also read-only. Bare "ping <host>"
    # would run forever, so we only whitelist when count is explicit.
    # (Pattern handling for this lives in classify_command below.)
    #
    # 8/10-2026: læse-kommandoer der manglede. Målt den dag: tolv «Vil du tillade
    # bash?»-kort til Bjørn på tre dage, alle for rene læsninger — samme fejlklasse
    # som agent-gaten havde, hvor ``bash`` stod på en fast liste og kommandoen aldrig
    # blev vurderet. Tilføjelserne er alle rene læsninger (som ``echo`` og ``cat``
    # allerede var): de ændrer intet på disken og starter intet. ``sed`` og ``awk``
    # staar med vilje IKKE her — begge kan skrive til filer (``-i``/redirect), og en
    # fejl i den vurdering er dyrere end et unødigt kort.
    "jq ", "cut ", "tr ", "base64 ", "sha256sum ", "sha1sum ", "md5sum ", "b2sum ",
    "xxd ", "od ", "nl ", "tac ", "fold ", "column ", "paste ", "join ", "cmp ",
    "seq ", "printf ", "test ", "true", "false", "sleep ",
    "readlink ", "realpath ", "basename ", "dirname ", "lsattr ", "getfacl ",
    "lsof ", "fuser ", "mount", "findmnt", "blkid",
    "systemctl show", "systemctl is-active", "systemctl is-enabled",
    "systemctl list-units", "systemctl list-unit-files",
    "docker ps", "docker images", "docker inspect",
    "pip list", "pip show", "pip3 list", "pip3 show", "npm ls", "npm list",
    "git config --get", "git ls-remote", "git fetch --dry-run", "git worktree list",
    "git for-each-ref", "git count-objects", "git check-ignore", "git ls-files",
    "dpkg -l", "apt list", "apt-cache ",
    "nmcli ", "timedatectl", "localectl", "loginctl",
    "zcat ", "zgrep ", "python3 -m json.tool", "python -m json.tool",
]

# Bounded network commands: prefix + required-flag check.
# 2026-05-22 (Claude): allow `ping -c <N>` and `ping6 -c <N>` as auto-
# approved since the -c flag bounds the run. Bare `ping host` would
# loop forever and stays at "approval". The regex requires the literal
# token `-c <digits>` to appear somewhere in a ping/ping6 invocation;
# additional flags (-W timeout, -i interval, -s size, etc.) are fine.
_BOUNDED_READ_ONLY_REGEX: list[re.Pattern[str]] = [
    re.compile(r"^ping6?\b(?=.*\s-c\s+\d+)", re.IGNORECASE),
]

_DESTRUCTIVE_PATTERNS = [
    r"\brm\b", r"\brm\s+-rf\b",
    r"git\s+reset\s+--hard", r"git\s+clean",
    r"git\s+push\s+--force", r"git\s+push\s+-f\b",
    r"\bdrop\s+table\b", r"\bdrop\s+database\b",
    r"\btruncate\b",
    r"mkfs\b", r"dd\s+if=",
    r":(){ :\|:& };:",
    r"\bshutdown\b", r"\breboot\b", r"\bpoweroff\b",
]

_BLOCKED_COMMANDS = [
    r"\bcurl\b.*\|\s*bash",
    r"\bwget\b.*\|\s*bash",
    r"\bsudo\s+rm\b",
]


#: `gh`-underkommandoer der kun LÆSER — samme form som git-sættet ovenfor.
#:
#: Målt 21/10-2026 (Bjørn: «wakeups skal forsætte med sessions permissions»):
#: en vækning skulle verificere en release med `gh release view` og fik
#: `approval_needed` — selv om kommandoen kun læser. `gh` stod ingen steder i
#: klassifikatoren, så ALT fra GitHub-CLI'en blev sendt til godkendelse, og en
#: vækning (hvor ingen kan godkende) måtte falde tilbage til `web_fetch` mod en
#: HTML-side. Det er en svagere måling: draft-releases er usynlige der, så
#: «ikke fundet» kan ikke skelnes fra «ikke klar».
#:
#: Listen er bevidst KONSERVATIV. `gh api` er udeladt — den kan POST'e.
#: `release download` og `repo clone` er udeladt, fordi de skriver til disk.
#: `run watch` er udeladt, fordi den blokerer til runnet slutter.
_READ_ONLY_GH_SUBCOMMANDS = {
    "release view", "release list",
    "pr view", "pr list", "pr diff", "pr checks", "pr status",
    "issue view", "issue list", "issue status",
    "run view", "run list",
    "repo view", "repo list",
    "workflow view", "workflow list",
    "auth status", "label list", "status",
}


def _emit_security_check(hit: dict, *, target: str) -> None:
    """Self-safe audit-emit: et deny/destructive bæres nu med sit nummererede
    check-id (spec E) — 'check #14: dd-disk-write' i stedet for bare 'blocked'."""
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish("tool.security_check", {
            "check_id": hit.get("id"), "check_name": hit.get("name"),
            "decision": hit.get("decision"), "why": hit.get("why"),
            "target": str(target or "")[:200],
        })
    except Exception:
        pass


#: Kommandoer der SKRIVER, uanset at de kan stå som et pipe-segment efter en
#: læsning. ``tee`` var det målte hul 30/10-2026: ``grep -r foo . | tee /tmp/out``
#: blev ``auto`` fordi segmentet før var en læsning og tee aldrig blev vurderet.
_SKRIVENDE_SEGMENT_COMMANDS = frozenset({
    "tee", "sponge", "dd", "truncate", "install", "rsync", "cp", "mv",
    "rm", "rmdir", "mkdir", "touch", "chmod", "chown", "ln", "patch",
    "shred", "unlink", "sed", "awk", "xargs", "sudo", "su",
})

#: ``find``-flag der muterer. ``-exec``/``-execdir``/``-ok``/``-okdir`` kører en
#: vilkårlig kommando; ``-fprint*`` skriver en fil; ``-delete`` sletter.
_FIND_SKRIVENDE_FLAG = re.compile(
    r"\s-(?:delete|exec|execdir|ok|okdir|fprint\w*)\b"
)

_QUOTED_STRENG = re.compile(r"'[^']*'|\"[^\"]*\"")


def _uden_for_quotes(command: str) -> str:
    """Fjern quotede strenge, så en ``>`` inde i en streng ikke tælles som redirect.

    ``echo 'a > b'`` skriver intet — den printer teksten. Uden dette ville
    enhver kommando der nævner ``>`` i en besked blive sendt til godkendelse.
    """
    return _QUOTED_STRENG.sub(" ", command)


def _har_skrivende_redirect(command: str) -> bool:
    """``>`` eller ``>>`` uden for quotes gør kommandoen muterende.

    Målt 30/10-2026: ``echo foo > /tmp/x`` og
    ``echo foo >> /media/projects/jarvis-v2/README.md`` blev begge ``auto``,
    fordi prefix-listen kun ser det forreste ord. Kommentaren ved
    ``_AUTO_APPROVE_WRITE_PREFIXES`` dokumenterede svagheden ordret allerede
    (»no redirect awareness«) — den blev aldrig fulgt op.

    ``>&`` (fd-duplikation, fx ``2>&1``) tælles med. Den skriver godt nok
    ikke en fil, men et unødigt godkendelseskort er billigere end et uønsket
    skriv — og formen er sjælden i rene læsninger.
    """
    return ">" in _uden_for_quotes(command)


def _segment_er_laesende(segment: str) -> bool:
    """Er ÉT pipe-segment en ren læsning? Fail-closed ved tvivl."""
    seg = segment.strip()
    if not seg:
        return True
    if _har_skrivende_redirect(seg):
        return False
    foerste = seg.split()[0]
    if foerste in _SKRIVENDE_SEGMENT_COMMANDS:
        return False
    if _FIND_SKRIVENDE_FLAG.search(seg):
        return False
    for prefix in _READ_ONLY_COMMAND_PREFIXES:
        if seg.startswith(prefix) or seg == prefix.strip():
            return True
    # Ukendt segment må ikke arve «read-only» fra segmentet før det.
    return False


def classify_command(command: str) -> str:
    """Classify a shell command: 'auto', 'approval', 'destructive', or 'blocked'.

    Block/destructive-beslutningen kommer fra den nummererede security-predikat-
    registry (spec E) — DRY: samme mønstre, men nu navngivne+sporbare."""
    from core.tools.security_predicates import evaluate_command
    normalized = command.strip().lower()

    _sec = evaluate_command(normalized)
    if _sec is not None:
        _emit_security_check(_sec, target=command)
        return _sec["decision"]

    # 26/10-2026: en KAEDE maa ikke afgoeres af sit FOERSTE ord.
    #
    # Maalt samme dag: `ls; systemctl stop jarvis-runtime` blev `auto`, fordi
    # prefix-grenen nedenfor returnerede ved `ls` og ignorerede resten af
    # strengen. 10 af 10 testede kaeder slap igennem — ogsaa
    # `ls; cat /etc/shadow` og `ls; chmod 777 /etc/passwd`.
    #
    # Det er samme fejlklasse som `_CONSENT_NEAR_RISK` i veto_gate.py foer den
    # blev forankret: moensteret matcher et STED i strengen, ikke hele strengen.
    #
    # `;` kan ikke segmenteres sikkert — `simple_tools.py:943` udelukker den
    # allerede bevidst fra pipe-grenen, og et forsoeg paa at genbruge
    # `&&`-logikken gjorde gaten utaet (se
    # tests/test_semicolon_er_ikke_en_segmentgraense.py). Derfor er svaret her
    # FAIL-CLOSED: en `;`-kaede gaar til approval, ikke til auto.
    #
    # Prisen er nul for kommandoer uden `;`, og for `;`-kaeder er den den
    # samme som foer (de gik allerede til approval, medmindre de startede med
    # en read-only kommando — hvilket var netop hullet).
    if ";" in normalized and "&&" not in normalized and "|" not in normalized:
        return "approval"

    # 30/10-2026: en kommando må ikke afgøres af sit FORRESTE ord alene.
    #
    # Målt mod den levende funktion: ``echo foo > /tmp/x``,
    # ``cat /etc/passwd > /tmp/x`` og ``find . -name x -delete`` blev alle
    # ``auto``, fordi ``echo``/``cat``/``find`` står i prefix-listen og resten
    # af strengen aldrig blev læst. Samme fejlklasse som ``;``-kæden 26/10:
    # mønsteret matcher et STED, ikke hele kommandoen.
    #
    # Listen selv er rigtig — ``echo``, ``cat`` og ``find`` ER legitime
    # læsninger og bruges hele tiden. Det der manglede var at se redirecten og
    # flaget. Derfor rettes HER og ikke i listen.
    if _har_skrivende_redirect(normalized):
        return "approval"
    if _FIND_SKRIVENDE_FLAG.search(normalized):
        return "approval"

    # Piped commands (|): HVERT segment skal klassificeres — læsende ELLER
    # skrivende — og grenen skal ligge FØR prefix-listen.
    #
    # Målt 30/10-2026 i to omgange: først arvede et ukendt segment «read-only»
    # fra segmentet før det, og ``tee`` blev slet ikke vurderet som skrivende.
    # Dernæst viste det sig at grenen slet ikke blev nået for
    # ``echo hej | tee /tmp/x`` — prefix-loopet nedenfor returnerede ved
    # ``echo `` og resten af strengen blev aldrig læst. Det er præcis den
    # fejlklasse hele rettelsen handler om, bare et lag længere inde.
    #
    # Derfor returnerer grenen EKSPLICIT: en pipe-kommando afgøres af sine
    # segmenter, ikke af sit første ord.
    if "|" in normalized and "&&" not in normalized and ";" not in normalized:
        segments = [s.strip() for s in normalized.split("|")]
        if segments and all(_segment_er_laesende(seg) for seg in segments):
            return "auto"
        return "approval"

    # &&-chained commands must be decided before any prefix can return for the
    # first segment.  Each Git segment uses the same semantic classifier as a
    # standalone invocation.
    if "&&" in normalized:
        def _segment_is_safe(seg: str) -> bool:
            seg = seg.strip()
            if not seg:
                return True
            if re.match(r"^cd(\s+\S+)?$", seg):
                return True
            for pattern in _BLOCKED_COMMANDS:
                if re.search(pattern, seg):
                    return False
            for pattern in _DESTRUCTIVE_PATTERNS:
                if re.search(pattern, seg):
                    return False
            if seg.startswith("git "):
                return is_read_only_git_command(seg)
            for prefix in _READ_ONLY_COMMAND_PREFIXES:
                if seg.startswith(prefix) or seg == prefix.strip():
                    return True
            gh_m = re.match(r"gh\s+(?:-\S+\s+\S+\s+)*(\S+(?:\s+\S+)?)", seg)
            return bool(gh_m and any(
                gh_m.group(1).startswith(s) for s in _READ_ONLY_GH_SUBCOMMANDS
            ))

        segments = [s.strip() for s in normalized.split("&&")]
        if all(_segment_is_safe(s) for s in segments if s):
            return "auto"
        return "approval"

    for prefix in _READ_ONLY_COMMAND_PREFIXES:
        if normalized.startswith(prefix) or normalized == prefix.strip():
            return "auto"

    # Bounded network commands (e.g. ping -c N)
    for pattern in _BOUNDED_READ_ONLY_REGEX:
        if pattern.match(normalized):
            return "auto"

    # `sed` UDEN -i og UDEN omdirigering skriver intet — den er en ren laesning.
    # Maalt 8/10-2026: en agent der ville VISE tre filer (`sed -n '50,100p' …`) blev
    # sendt til Bjørn som en skrivning, fordi `sed` ikke stod nogen steder. `-i`
    # (in-place) og `>` (omdirigering) holder den ude; `awk` er IKKE med, fordi den
    # kan skrive gennem begge dele uden at kommandoen ser anderledes ud.
    if re.match(r"^sed\s", normalized) and not re.search(r"(^|\s)-i", normalized) \
            and ">" not in normalized and ";" not in normalized:
        return "auto"

    # Git is classified by the action selected by its arguments.  The nouns
    # branch/tag/stash/remote/reflog each contain both reads and writes.
    if is_read_only_git_command(normalized):
        return "auto"

    # `gh` — samme form som git ovenfor. Underkommandoen matches som ET PAR
    # («release view»), fordi det er parret der afgør om der læses eller
    # skrives: `gh release view` læser, `gh release create` skriver.
    gh_match = re.match(r"gh\s+(?:-\S+\s+\S+\s+)*(\S+(?:\s+\S+)?)", normalized)
    if gh_match:
        subcmd = gh_match.group(1)
        if any(subcmd.startswith(s) for s in _READ_ONLY_GH_SUBCOMMANDS):
            return "auto"

    # Piped commands er afgjort ovenfor (FØR prefix-listen) — en pipe må ikke
    # nå herned og blive afgjort af sit første ord.

    # Sudo commands with allowlisted subcommands are auto-approved.
    # This mirrors APPROVED_SUDO_EXEC_ALLOWLIST from workspace_capabilities.py.
    _SUDO_AUTO_APPROVE_SUBCOMMANDS = {
        "chmod", "chown", "systemctl", "journalctl", "docker",
        "apt", "apt-get", "dpkg", "pip", "pip3", "npm", "nvm",
        "snap", "flatpak", "dnf", "yum", "brew", "make", "cargo", "go",
        "kubectl", "tee", "cp", "mv", "mkdir", "rmdir", "ln", "tar",
        "curl", "wget", "mount", "umount", "fdisk", "parted", "lsblk",
        "blkid", "cryptsetup", "ufw", "iptables", "ip", "ip6tables",
        "ss", "netstat", "nginx", "apache2", "supervisorctl", "crontab",
        "useradd", "usermod", "userdel", "groupadd", "groupdel", "passwd",
        "visudo", "sed", "awk", "cat", "find", "install", "rsync", "dd",
    }
    sudo_match = re.match(r"sudo\s+(\S+)", normalized)
    if sudo_match:
        subcmd = sudo_match.group(1).lower()
        if subcmd in _SUDO_AUTO_APPROVE_SUBCOMMANDS:
            return "auto"

    return "approval"


