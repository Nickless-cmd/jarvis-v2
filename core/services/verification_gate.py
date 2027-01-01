"""Verification gate — advisory check on destructive/mutation actions.

R2 of the reasoning-layer rollout. Pure observational: reads the eventbus,
classifies recent tool.completed events, and reports two kinds of signals:

1. **Unverified mutations** — files written/edited or commands run, with no
   matching verify_* call afterward. Suggests a verify_* the model could
   make next.
2. **Failed verifications** — recent verify_* calls that returned status
   "failed". Hard evidence the model claimed something that wasn't true.

Does NOT block. Does NOT auto-call verify_* (that would surprise the user
and cost tokens). It surfaces awareness only — the model decides what to
do with it.

Reads eventbus on demand. No daemon, no persistence. Cheap to call.

Promotion path: if telemetry shows the model ignores the warnings while
mutations slip through, R2.5 can flip the gate to blocking for tier=deep
actions. That's a separate decision after we have data.
"""
from __future__ import annotations

import logging
import os
import re
import shlex
from datetime import UTC, datetime, timedelta
from typing import Any

from core.tools.tool_call_telemetry import VERIFY_TEXT_GRAENSE

logger = logging.getLogger(__name__)

# ── Shell-kommando-klassifikator (R2 noise-reduktion, 2026-06-13) ────────
# Problem: hver bash-kald talte som mutation — også read-only (grep/cat/ls/
# git status). Det gav ~45 advarsler/dag → banner blindness → 15% heed-rate.
# Fix: tæl KUN shell-kald der reelt ændrer state. Konservativ: ukendt
# kommando → mutation (misser aldrig reel risiko; skærer kun kendt støj).

# Kommandoer der ALDRIG ændrer state (hele kommandoen er read-only).
_RO_CMDS: frozenset[str] = frozenset({
    "cat", "less", "more", "head", "tail", "bat", "tac", "nl", "zcat",
    "ls", "ll", "dir", "tree", "find", "fd", "stat", "file", "du", "df", "wc",
    "realpath", "readlink", "basename", "dirname", "lsblk", "lsof", "blkid",
    "grep", "rg", "ag", "ack", "egrep", "fgrep", "zgrep",
    "ps", "pgrep", "pidof", "top", "free", "uptime", "whoami", "id", "hostname",
    "uname", "env", "printenv", "which", "type", "pwd", "date", "cal", "nproc",
    "lscpu", "echo", "printf", "jq", "yq", "sort", "uniq", "cut", "tr", "column",
    "comm", "join", "paste", "fold", "diff", "cmp", "md5sum", "sha256sum",
    "sha1sum", "cksum", "test", "true", "false", "seq", "nvidia-smi", "netstat",
    "ss", "ping", "dig", "host", "man", "history", "tldr", "hexdump", "xxd",
    "strings", "od", "tac", "rev", "expr", "bc", "wc",
    # Shell-builtins: muterer kun shellens EGEN tilstand (cwd/env/alias),
    # aldrig filsystemet. `cd` er den vigtigste — den indleder næsten hvert
    # komposit kald, og uden den blev hvert `cd X && grep …` talt som en
    # mutation. Målt 19/9-2026: 5 af 7 kald i én research-tur var read-only
    # bag et indledende `cd`, og de gjorde R2.5's mutations-tal til støj.
    "cd", "pushd", "popd", "export", "unset", "alias", "unalias",
    "sleep", "wait", "jobs", "clear", "reset", "umask",
})
# Kontekst-følsomme: KUN read-only for disse subkommandoer (None = altid RO).
_RO_SUBCMD: dict[str, frozenset[str] | None] = {
    "git": frozenset({
        "status", "log", "diff", "show", "branch", "rev-parse", "ls-files",
        "blame", "describe", "config", "remote", "shortlog", "reflog",
        "cat-file", "rev-list", "name-rev", "whatchanged", "grep", "ls-tree",
        "var", "help", "tag", "stash",  # tag/stash uden args = list (RO nok)
    }),
    "systemctl": frozenset({
        "status", "is-active", "is-enabled", "is-failed", "list-units",
        "list-unit-files", "show", "cat", "get-default", "list-dependencies",
    }),
    "journalctl": None,
    "docker": frozenset({"ps", "images", "logs", "inspect", "stats", "top",
                         "version", "info", "port", "diff", "history"}),
    "kubectl": frozenset({"get", "describe", "logs", "top", "explain",
                          "api-resources", "version", "config"}),
    "ollama": frozenset({"list", "show", "ps"}),
    "npm": frozenset({"list", "ls", "view", "outdated", "audit"}),
    "pip": frozenset({"list", "show", "freeze"}),
    "pip3": frozenset({"list", "show", "freeze"}),
    "conda": frozenset({"list", "info", "env"}),
}

# ── sqlite3: hvad er en læsning, og hvad er en skrivning ────────────────────
#
# 20/9-2026: `sqlite3` blev kontekst-følsom (d83e787d8) fordi læsende queries
# blev talt som mutationer. Den første udgave sagde «starter den med SELECT,
# PRAGMA eller et punktum, er det en læsning» — og det er for løst tre steder:
#
#   .import data.csv t   skriver rækker          → blev talt som læsning
#   .read migrering.sql  kører VILKÅRLIG SQL     → blev talt som læsning
#   sqlite3 db "select 1" "delete from t"        → første ord afgjorde alt
#   PRAGMA journal_mode=WAL                      → sætter, ændrer basen
#
# Det er ikke kun et tal: `r2_5_haandhaevelse.er_mutation` klassificerer med
# samme funktion, og den BLOKERER. En skrivning der ser ud som en læsning,
# slipper forbi en aktiv blok.
#
# Nu: en allowlist, og ALLE sætninger i kaldet skal bestå. Tvivl er en mutation.

#: Punkt-kommandoer der kun LÆSER. Alt udenfor listen er en mutation — blandt
#: andet `.import`, `.read`, `.restore`, `.clone`, `.backup`, `.save`,
#: `.output`, `.once`, `.log` (skriver filer) og `.shell`, `.system`, `.excel`
#: (kører kommandoer udenfor basen).
_SQLITE_RO_DOT: frozenset[str] = frozenset({
    ".schema", ".tables", ".databases", ".indexes", ".indices", ".fullschema",
    ".dump", ".show", ".headers", ".mode", ".stats", ".help", ".changes",
    ".width", ".echo", ".eqp", ".nullvalue", ".separator", ".timer", ".version",
})
#: Læsende SQL. `WITH` står bevidst IKKE her: SQLite tillader
#: `WITH x AS (...) DELETE FROM ...`, så et ja på første ord ville være et ja
#: til en sletning.
_SQLITE_RO_SQL = re.compile(r"(?i)^(SELECT|EXPLAIN|VALUES)\b")
#: `PRAGMA foo` og `PRAGMA foo(bar)` læser. `PRAGMA foo = bar` SÆTTER.
_SQLITE_PRAGMA = re.compile(r"(?i)^PRAGMA\b")


def sqlite_kald_er_laesning(sql: str) -> bool:
    """Er hele `sqlite3`-kaldets SQL en ren læsning?

    Konservativ: tom streng, ukendt punkt-kommando, en sættende PRAGMA eller
    bare ÉN skrivende sætning blandt flere gør hele kaldet til en mutation.
    """
    tekst = (sql or "").strip()
    if not tekst:
        return False
    for saetning in tekst.split(";"):
        s = saetning.strip().strip("\"'").strip()
        if not s:
            continue
        if s.startswith("."):
            if s.split()[0].lower() not in _SQLITE_RO_DOT:
                return False
            continue
        if _SQLITE_PRAGMA.match(s):
            # En sætter har et lighedstegn: «PRAGMA journal_mode = WAL».
            if "=" in s:
                return False
            continue
        if not _SQLITE_RO_SQL.match(s):
            return False
    return True


# Write-redirect til en rigtig fil (ikke /dev/null eller fd-dup) → mutation.
_WRITE_REDIRECT = re.compile(r">>?\s*(?!/dev/null|&)\S")


def _uden_anfoersel(tekst: str) -> str:
    """Erstat hvert anførselstegns-span med `Q`.

    Målt 12/10-2026: `grep "a\\|b" fil` blev delt ved `\\|` INDE i
    anførselstegnene, så andet segment hed `b" fil` — en ukendt kommando, og
    hele kaldet blev talt som mutation. To læsende grep-kald blev nægtet af
    den grund. Samme blindhed ramte redirect-tjekket: `grep "a > b" fil` så
    ud som en skrivning.

    Masken bevarer token-strukturen, så `.split()` og subkommando-detektion
    virker uændret: `grep "a\\|b" fil` bliver `grep Q fil`.
    """
    ud: list[str] = []
    i = 0
    n = len(tekst)
    while i < n:
        ch = tekst[i]
        if ch in ("'", '"'):
            quote = ch
            i += 1
            while i < n and tekst[i] != quote:
                if tekst[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                i += 1
            i += 1  # den afsluttende quote
            ud.append("Q")
            continue
        ud.append(ch)
        i += 1
    return "".join(ud)


def _opdel_segmenter(c: str) -> list[str]:
    """Opdel på shell-separatorer UDEN FOR anførselstegn.

    `&&`, `||`, `;` og `|` skiller kun når de står uden for quotes. Den RÅ
    tekst bevares i segmenterne, så `shlex.split` i sqlite3-grenen fortsat
    ser de rigtige anførselstegn.
    """
    ud: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(c)
    while i < n:
        ch = c[i]
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            while i < n and c[i] != quote:
                if c[i] == "\\" and i + 1 < n:
                    buf.append(c[i])
                    buf.append(c[i + 1])
                    i += 2
                    continue
                buf.append(c[i])
                i += 1
            if i < n:
                buf.append(c[i])
                i += 1
            continue
        if ch == "\\" and i + 1 < n:
            # Escaped separator uden for quotes: `\\|` er en LITERAL pipe.
            buf.append(ch)
            buf.append(c[i + 1])
            i += 2
            continue
        if ch in ("&", "|", ";"):
            if ch in ("&", "|") and i + 1 < n and c[i + 1] == ch:
                i += 2
            else:
                i += 1
            ud.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
        i += 1
    ud.append("".join(buf))
    return ud


# ── ssh: hvad er en fjern-læsning? ──────────────────────────────────────────
#
# 24/10-2026: `ssh` blev kontekst-følsom som `sed` og `sqlite3`. Før stod den
# hverken i `_RO_CMDS` eller i `_RO_SUBCMD`, så enhver værtsinspektion
# (`ssh root@10.0.0.36 'cat /etc/pve/lxc/105.conf'`) blev talt som mutation —
# og brændte R2.5-loftet midt i en måling, hvorefter bash blev blokeret.
#
# Retningen er den samme som de to andre: kun en fjernkommando der SELV er
# ren læsning slipper igennem. Alt andet er en mutation.

#: Flag der gør kaldet til noget andet end en fjernkommando: port- og
#: socket-forwarding, agent-forwarding, kontrol-sockets, baggrundskørsel og
#: spring af fjernkommandoen helt over.
_SSH_FORBUDTE_FLAG: frozenset[str] = frozenset({
    "-L", "-R", "-D", "-W", "-O", "-S", "-M", "-A", "-f", "-N",
})

#: Flag der tager et argument, så argumentet ikke må læses som vært.
_SSH_FLAG_MED_ARG: frozenset[str] = frozenset({
    "-b", "-c", "-E", "-e", "-F", "-I", "-i", "-J", "-l", "-m",
    "-o", "-P", "-p", "-Q", "-w",
})


def _ssh_remote_kommando(seg: str) -> list[str] | None:
    """Udtræk fjernkommandoen fra et ssh-kald — eller `None` hvis kaldet ikke
    entydigt er en læsning.

    `None` betyder ALTID «behandl som mutation». Det er den konservative vej:
    en fjernkommando vi ikke kan læse, en interaktiv shell, eller et
    forwarding-flag må ikke kunne snige sig ind bag en læsning.
    """
    try:
        stykker = shlex.split(seg)
    except ValueError:
        return None  # uafbalancerede anførselstegn → tvivl er en mutation
    navne = [t.rsplit("/", 1)[-1] for t in stykker]
    if "ssh" not in navne:
        return None
    rest = stykker[navne.index("ssh") + 1:]
    j = 0
    vaert_fundet = False
    while j < len(rest):
        t = rest[j]
        if t == "--":
            # `--` betyder «slut på flag»: næste token er VÆRTEN, ikke en
            # fjernkommando. Uden dette sprang `ssh -- host` vært-tokenet over
            # og læste `host` som fjernkommando — og da `host` selv er en
            # read-only DNS-kommando, blev en interaktiv shell talt som læsning.
            # Målt 24/10-2026; det er den farlige retning (falsk negativ).
            j += 1
            vaert_fundet = j < len(rest)
            j += 1
            break
        if t.startswith("-"):
            # Forwarding, agent-forwarding, kontrol-sockets og baggrunds-
            # kørsel gør kaldet til noget andet end en fjernkommando.
            if any(t == f or t.startswith(f) for f in _SSH_FORBUDTE_FLAG):
                return None
            if t in _SSH_FLAG_MED_ARG:
                # `-o LocalForward=...` bærer forwarding som et direktiv, ikke
                # som et flag — den skal fanges på værdien.
                if t == "-o" and j + 1 < len(rest):
                    opt = rest[j + 1].lower()
                    if any(k in opt for k in (
                        "forward", "proxycommand", "localcommand",
                        "permitlocalcommand", "controlmaster", "controlpath",
                    )):
                        return None
                j += 2
                continue
            j += 1
            continue
        vaert_fundet = True
        j += 1
        break
    if not vaert_fundet:
        return None
    fjern = rest[j:]
    return fjern or None


def _ssh_er_laesning(seg: str, dybde: int) -> bool:
    """Er ssh-kaldet en ren læsning? Kun hvis fjernkommandoen selv er det."""
    if dybde >= 4:
        return False  # for dyb indpakning → konservativt en mutation
    fjern = _ssh_remote_kommando(seg)
    if not fjern:
        # Interaktiv shell eller kun en vært: man kan gøre hvad som helst der.
        return False
    return not shell_command_is_mutating(" ".join(fjern), _dybde=dybde + 1)


# ── python / pytest / curl: læsning eller mutation? ─────────────────────────
#
# 26/10-2026. Målt mod de faktiske kommandoer fra en arbejdsrunde: FEM slags
# beviseligt læsende arbejde blev talt som mutation og brændte R2.5-loftet —
# så `bash` blev blokeret midt i en måling, netop fordi jeg verificerede.
#
#   python3 - <<'PY' … SELECT … PY     → MUT   (ren DB-læsning)
#   python3 -c "…print(1)"             → MUT   (ren læsning)
#   pytest tests/ -q                   → MUT   (den ULTIMATIVE verifikation!)
#   python3 -m pytest …                → MUT
#   curl -s http://localhost/health    → MUT   (GET)
#
# Retningen er den samme som for `sed`, `sqlite3` og `ssh`: kun det der SELV er
# beviseligt læsning slipper igennem. Alt andet er fortsat en mutation.
_PY_SKRIVE_RE = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|VACUUM|ATTACH)\b"
    r"|\bcommit\s*\(\s*\)"
    r"|\.write\s*\(|\bos\.remove\b|\bos\.unlink\b|\bshutil\.\w+"
    r"|\bopen\s*\([^)]*['\"][wa]\+?['\"]"
    r"|\bsubprocess\b|\bgit\s+(?:commit|push|reset|checkout|add)\b"
    r"|\bshutil\.rmtree\b|\bPath\([^)]*\)\.write_text\b",
    re.IGNORECASE,
)


def _python_er_laesning(args: list[str], hel_segment: str) -> bool:
    """Er dette python-kald beviseligt en læsning?

    `-m pytest` er en testkørsel og tæller ALTID som læsning — den er selve
    verifikationen. Alt andet (`-c`, heredoc, script-sti) kræver at indholdet
    er fri for skrive-mønstre; i tvivl er svaret nej.
    """
    if "-m" in args:
        i = args.index("-m")
        modul = args[i + 1] if i + 1 < len(args) else ""
        return modul in {"pytest", "unittest", "py.test"}
    if "-c" in args or "<<" in hel_segment or "-" in args:
        return not _PY_SKRIVE_RE.search(hel_segment)
    # `python3 script.py` — scriptet kan gøre hvad som helst. Konservativt nej.
    return False


def _curl_er_laesning(args: list[str]) -> bool:
    """Kun en ren GET uden data-, upload- eller output-flag er en læsning."""
    skrivende = {"-d", "--data", "--data-raw", "--data-binary", "--data-urlencode",
                 "-F", "--form", "-T", "--upload-file", "-o", "--output",
                 "-X", "--request", "-O", "--remote-name"}
    for i, a in enumerate(args):
        if a in skrivende:
            # -X GET er stadig en læsning; -X POST er ikke.
            if a in {"-X", "--request"}:
                metode = args[i + 1].upper() if i + 1 < len(args) else ""
                if metode in {"GET", "HEAD", "OPTIONS"}:
                    continue
            return False
        if a.startswith("-d") or a.startswith("--data"):
            return False
    return True


def shell_command_is_mutating(command: str, *, _dybde: int = 0) -> bool:
    """True hvis et shell-kald reelt ændrer state; False for read-only.

    Konservativ: ukendt kommando → True (mutation). Skærer kun kendt read-only
    støj (grep/cat/ls/git status/...) fra R2-gatens mutations-tælling."""
    c = (command or "").strip()
    if not c:
        return False
    for seg in _opdel_segmenter(c):
        # Redirect-tjekket er ogsaa anfoerselstegns-foelsomt: `grep "a > b" fil`
        # skriver intet, og foer ramte den gren den som en mutation.
        maske = _uden_anfoersel(seg)
        if _WRITE_REDIRECT.search(maske):
            return True
        toks = maske.split()
        i = 0
        # spring env-assignments + wrappere over (FOO=bar sudo nohup time exec)
        while i < len(toks) and (
            ("=" in toks[i] and not toks[i].startswith("-"))
            or toks[i] in ("sudo", "nohup", "time", "exec", "env", "command", "stdbuf")
        ):
            i += 1
        if i >= len(toks):
            continue
        cmd = toks[i].rsplit("/", 1)[-1]
        sub = toks[i + 1] if i + 1 < len(toks) else ""
        if cmd in _RO_SUBCMD:
            allowed = _RO_SUBCMD[cmd]
            if allowed is None or sub in allowed:
                continue
            return True
        if cmd == "sed":
            if "-i" in toks:
                return True
            continue
        if cmd == "sqlite3":
            # Kontekst-følsom som `sed` (19/9-mønsteret): en læsende SQL er et
            # kig tilbage — den må ikke tælle som mutation. En skrivende SQL er
            # en ægte mutation. Konservativt: alt der ikke tydeligt ER en
            # læsning tælles som mutation. Målt 20/9-2026: DB-research-queries
            # (SELECT ...) blev talt som mutationer og forurenede netop den
            # heed-rate vi brugte til at dømme R2.5.
            #
            # Hver SQL-argument tæller: `sqlite3 db "select 1" "delete from t"`
            # er en sletning, uanset hvad det første argument siger.
            # shlex, ikke split(): «sqlite3 db "SELECT 1"» bliver til fire
            # tokens med en naiv opdeling, og så falder SQL'en fra hinanden
            # midt i en anførselstegns-gruppe.
            try:
                stykker = shlex.split(seg)
            except ValueError:
                return True  # uafbalancerede anførselstegn → tvivl er mutation
            if "sqlite3" in [t.rsplit("/", 1)[-1] for t in stykker]:
                efter = stykker[[t.rsplit("/", 1)[-1] for t in stykker].index("sqlite3") + 1:]
            else:
                return True
            argumenter = [a for a in efter if not a.startswith("-")]
            if len(argumenter) > 1 and all(
                    sqlite_kald_er_laesning(a) for a in argumenter[1:]):
                continue
            return True
        if cmd == "ssh":
            # Kontekst-følsom som `sed` og `sqlite3` (24/10-2026): en LÆSENDE
            # host-undersøgelse (`ssh host 'grep …'`) tæller ikke som mutation.
            # Før faldt ssh til «ukendt kommando → mutation», så hver
            # værtsinspektion brændte R2.5-loftet og blokerede bash midt i en
            # måling. Forwarding, interaktiv shell og sammensatte
            # fjernkommandoer er fortsat mutationer — `_ssh_er_laesning`
            # returnerer kun True når fjernkommandoen selv er ren læsning.
            #
            # `seg` gives videre MED citationstegn: shlex skal kunne se dem.
            if _ssh_er_laesning(seg, _dybde):
                continue
            return True
        if cmd in {"pytest", "py.test"}:
            # En testkørsel ER verifikationen. At tælle den som mutation gjorde
            # det umuligt at verificere uden at brænde loftet (målt 26/10-2026).
            continue
        if cmd in {"python", "python3"}:
            if _python_er_laesning(toks[i + 1:], seg):
                continue
            return True
        if cmd == "curl":
            if _curl_er_laesning(toks[i + 1:]):
                continue
            return True
        if cmd in _RO_CMDS:
            continue
        return True  # ukendt kommando → konservativt en mutation
    return False

# Tools that *change state* (file/repo/system/config/memory/comms) and should
# ideally be paired with a verify before the model claims success.
_MUTATION_TOOLS_FILE: frozenset[str] = frozenset({
    # Staging is a proposal, not a write to the target file. Applying a batch
    # is a separate operation; do not report the proposal as a file mutation.
    "write_file", "edit_file", "publish_file", "commit_staged_edits",
})
_MUTATION_TOOLS_SHELL: frozenset[str] = frozenset({
    "bash", "bash_session_run",
})

#: Exit-koder der betyder at kommandoen ALDRIG kørte færdig: den blev ikke
#: fundet, kunne ikke startes, nåede sin tidsgrænse eller blev dræbt.
#:
#: Målt 17/11-2026 på 25.921 bash-events: 3.005 kald havde exit != 0, men kun
#: 70 af dem var denne slags. Resten var 1 og 2, og DE ER TVETYDIGE: `grep` og
#: `rg` returnerer 1 når de ikke finder noget, `diff` når filerne er forskellige
#: — det er et gyldigt svar, ikke en fejl. Præcis samme kode kommer fra en
#: python-heredoc der rejser, og fra pytest der fejler. Ét tal kan ikke skelne
#: dem, så en advarsel der tæller alle 3.005 ville være støj der druknede de 70
#: der faktisk betyder «målingen blev aldrig lavet».
_SHELL_EXIT_KUNNE_IKKE_KOERE: frozenset[int] = frozenset({
    124,  # timeout(1) nåede sin grænse
    125,  # selve timeout(1) fejlede
    126,  # filen kunne ikke eksekveres
    127,  # kommandoen findes ikke
    130,  # dræbt med SIGINT
    137,  # dræbt med SIGKILL
    143,  # dræbt med SIGTERM
    255,  # ssh/remote-fejl — exit uden for 0-254
})
_MUTATION_TOOLS_SERVICE: frozenset[str] = frozenset({
    "control_daemon", "restart_overdue_daemons",
})
_MUTATION_TOOLS_CONFIG: frozenset[str] = frozenset({
    "update_setting", "approve_proposal", "approve_plan",
    "propose_git_commit",
})
# Phase 1 expansion (2026-05-14): memory writes and outbound communication
# are mutations too — Jarvis was treating these as "free" because they
# weren't in the gate's awareness.
_MUTATION_TOOLS_MEMORY: frozenset[str] = frozenset({
    "memory_upsert_section",
})
_MUTATION_TOOLS_COMMS: frozenset[str] = frozenset({
    "send_discord_dm",
})
_MUTATION_TOOLS_TODO: frozenset[str] = frozenset({
    "todo_set", "todo_update_status",
})

_MUTATION_TOOLS: frozenset[str] = (
    _MUTATION_TOOLS_FILE
    | _MUTATION_TOOLS_SHELL
    | _MUTATION_TOOLS_SERVICE
    | _MUTATION_TOOLS_CONFIG
    | _MUTATION_TOOLS_MEMORY
    | _MUTATION_TOOLS_COMMS
    | _MUTATION_TOOLS_TODO
)

# Strict verifies — explicit verify_* tools designed for the purpose.
# When Jarvis calls one of these, it's a strong signal of "I checked".
_VERIFY_TOOLS: frozenset[str] = frozenset({
    "verify_file_contains", "verify_service_active", "verify_endpoint_responds",
})

# Light verifies (Phase 1 addition, 2026-05-14) — tools that read back
# state without claiming it. When Jarvis reads a file he just edited, or
# queries db_query / process_list / git_log right after a mutation,
# that's evidence he at least glanced back. Weaker signal than a strict
# verify_*, but a much better proxy for "did you look?" than nothing.
#
# Counted toward "effective heeding" in telemetry; reported separately
# from strict_heeded so the difference is visible.
_LIGHT_VERIFY_TOOLS: frozenset[str] = frozenset({
    "read_file",
    "db_query",
    "process_list", "process_tail",
    "git_log",
    "find_files",
    "smart_outline",
    "search", "search_memory", "search_sessions", "search_chat_history",
    "semantic_search_code",
    "verification_status",
})

ALL_VERIFY_TOOLS: frozenset[str] = _VERIFY_TOOLS | _LIGHT_VERIFY_TOOLS

_LOOKBACK_MINUTES = 10
_MAX_WARNINGS_SURFACED = 4


def _suggested_verify(tool: str) -> str | None:
    if tool in _MUTATION_TOOLS_FILE:
        return "verify_file_contains"
    if tool in _MUTATION_TOOLS_SERVICE:
        return "verify_service_active"
    return None  # bash / config: no automatic suggestion


def _recent_events(minutes: int = _LOOKBACK_MINUTES) -> list[dict[str, Any]]:
    """De seneste ``tool.completed``-events inden for vinduet.

    Tidsgrænsen og kind anvendes i SQL. Et fast antal ville forkorte vinduet
    under høj belastning, selv når kind filtreres først.
    """
    try:
        from core.eventbus.bus import event_bus
        cutoff = (datetime.now(UTC) - timedelta(minutes=minutes)).isoformat()
        return event_bus.by_kind_since("tool.completed", since=cutoff)
    except Exception:
        return []


def _paastand(item: dict[str, Any]) -> tuple[str, str, str] | None:
    """Hvad en verify påstod: (værktøj, mål, forventning). ``None`` = ukendt.

    Uden mål, eller med en forventning der kan være klippet i eventet, kan to
    verifies ikke bevises at gælde det samme.
    """
    payload = item["payload"]
    maal = str(payload.get("path") or payload.get("verify_target") or "")
    forventet = str(payload.get("verify_expected") or "")
    if not maal or len(forventet) >= VERIFY_TEXT_GRAENSE:
        return None
    return (item["tool"], maal, forventet)


def _staaende_fejl(
    failed: list[dict[str, Any]], strict: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Fejlede verifies der IKKE siden er bestået på samme påstand.

    Før talte hver fejl i hele vinduet, også når den var rettet og bekræftet:
    én rød verify holdt R2.5 blokeret med nul uverificerede mutationer. Samme
    regel som ``delivery_verdict.assess_test_state``: det seneste udfald pr.
    identitet afgør. En «filen mangler som ventet» (``verify_exists`` False)
    er en anden påstand og afløser intet.
    """
    bestaaet: dict[tuple[str, str, str], str] = {}
    for v in strict:
        noegle = _paastand(v)
        if v["status"] != "ok" or noegle is None:
            continue
        if v["payload"].get("verify_exists") is False:
            continue
        bestaaet[noegle] = max(v["ts"], bestaaet.get(noegle, ""))
    # En ukendt påstand (None) findes aldrig i `bestaaet` og bliver stående.
    return [f for f in failed if bestaaet.get(_paastand(f), "") <= f["ts"]]


def _scan(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify events into mutations / strict-verifies / light-verifies.

    Strict verifies = explicit verify_* tools.
    Light verifies = read-back tools (read_file, db_query, process_list, ...).
    Both count toward "effective" heeding; only strict counts as a strong signal.
    """
    mutations: list[dict[str, Any]] = []
    strict_verifies: list[dict[str, Any]] = []
    light_verifies: list[dict[str, Any]] = []
    failed_verifies: list[dict[str, Any]] = []
    failed_shell: list[dict[str, Any]] = []
    #: Shell-kald med exit != 0 hvor koden er TVETYDIG (`grep` uden match er et
    #: svar, ikke en fejl). Tælles for at kunne ses — advares der ikke om.
    nonzero_shell: list[dict[str, Any]] = []

    from core.services.verification_gate_denominators import expand_staged_commits

    for e in expand_staged_commits(events):
        if str(e.get("kind", "")) != "tool.completed":
            continue
        payload = e.get("payload") or {}
        if not isinstance(payload, dict):
            continue
        tool = str(payload.get("tool", ""))
        status = str(payload.get("status", ""))
        ts = str(e.get("created_at", ""))
        item = {"tool": tool, "status": status, "ts": ts, "payload": payload}
        if tool in _VERIFY_TOOLS:
            strict_verifies.append(item)
            if status == "failed":
                failed_verifies.append(item)
        elif tool in _LIGHT_VERIFY_TOOLS and status == "ok":
            light_verifies.append(item)
        elif tool in _MUTATION_TOOLS and status == "ok":
            # Shell-kald: tæl kun hvis det reelt ændrer state. Emit-siden
            # sætter "mutating" på payloaden; default True (gamle events +
            # sikkerhed). Skærer read-only støj (grep/cat/git status/...).
            if tool in _MUTATION_TOOLS_SHELL and not payload.get("mutating", True):
                # Et read-only shell-kald (systemctl status, git status, ps,
                # ls ...) ER et kig tilbage — det er præcis hvad R2.5's
                # næste-move-tekst beder om efter en bash. Før talte det som
                # ingenting, så han kunne følge rådet og stå lige så blokeret
                # (19/9-2026, da R2.5 begyndte at håndhæve).
                light_verifies.append(item)
                continue
            # Shell-mutationer bærer deres eget bevis i `exit_code` (17/11-2026).
            # `bash` er ugens største mutationstype (24.504 kald) og den eneste
            # uden et verify_*-værktøj: `_suggested_verify("bash")` returnerer
            # None, så advarslen kunne sige «12× bash» uden at tilbyde en vej
            # ud. Målt: 10.174 af 12.895 shell-mutationer havde exit_code=0 —
            # kommandoen kørte og rapporterede succes — men gaten havde NUL
            # referencer til feltet og talte dem alle som uverificerede.
            #
            # Det er en LIGHT-verifikation, ikke en strict: exit 0 beviser at
            # kommandoen ikke fejlede, ikke at udfaldet er det rigtige. En
            # `sed -i` kan returnere 0 og skrive noget forkert. Derfor tælles
            # den som «kiggede tilbage», aldrig som «verificeret».
            if tool in _MUTATION_TOOLS_SHELL:
                kode = payload.get("exit_code")
                if kode == 0:
                    light_verifies.append(item)
                    continue
                if isinstance(kode, int) and kode != 0:
                    # Kommandoen FEJLEDE, men `status` er 'ok' fordi værktøjet
                    # selv kørte fint. Målt 17/11-2026: 1.872 shell-mutationer
                    # med exit != 0 blev talt som vellykkede mutationer, og
                    # ingen test dækkede det.
                    #
                    # MEN ikke alle ikke-nul-koder er fejl (målt samme dag på
                    # 25.921 events): `grep` uden match og `diff` med forskel
                    # returnerer 1 som et gyldigt svar. Kun de koder hvor
                    # kommandoen aldrig kørte færdig advares der om; resten
                    # tælles, så de kan ses, uden at fylde advarslen.
                    if kode in _SHELL_EXIT_KUNNE_IKKE_KOERE:
                        failed_shell.append(item)
                    else:
                        nonzero_shell.append(item)
            # Fil-mutationer der SELV bærer et readback fra disken er
            # verificeret i samme kald. Siden cf2f6b3f8 (10/9-2026) læser
            # edit_file/write_file filen tilbage og lægger resultatet i sit
            # eget svar — beviset ligger altså allerede i hånden, men uden
            # denne gren blev mutationen alligevel talt som uverificeret,
            # fordi gaten kun kiggede efter SEPARATE verify_*-kald. Det var
            # den vigtigste grund til at heed-raten stod stille: metrikken
            # målte en adfærd vi med vilje havde fjernet (målt 19/9-2026).
            if tool in _MUTATION_TOOLS_FILE:
                # Feltet hedder `readback` og ligger paa payloaden — ikke i
                # en `result`-noegle. Frem til 17/11-2026 laeste denne gren
                # `payload["result"]`, som `byg_completed_payload` aldrig
                # saetter, saa grenen var doed: 2.186 skrivninger bar et
                # readback i deres svar, nul naaede hertil, og hver eneste
                # blev talt som uverificeret. En vagt hvis betingelse intet
                # kan opfylde maaler ingenting — den skal pege paa det felt
                # producenten faktisk udgiver.
                if payload.get("readback") is True:
                    light_verifies.append(item)
                    continue
            mutations.append(item)

    return {
        "mutations": mutations,
        "verifies": strict_verifies,           # back-compat key
        "strict_verifies": strict_verifies,
        "light_verifies": light_verifies,
        "failed_verifies": _staaende_fejl(failed_verifies, strict_verifies),
        "failed_shell": failed_shell,
        "nonzero_shell": nonzero_shell,
    }


#: Kommandoer hvor ALLE ikke-flag-argumenter er stier. Bevidst konservativ:
#: en kommando vi ikke kender her giver ingen target — ikke et gæt.
_PATH_ARG_COMMANDS: frozenset[str] = frozenset({"mv", "cp", "rm", "tee", "touch"})

#: Redirect og ``sed -i`` er de to former der skriver til en fil uden at
#: kommandoen selv står i listen ovenfor.
_REDIRECT_RE = re.compile(r">>?\s*([^\s;&|<>]+)")
_SED_INPLACE_RE = re.compile(r"\bsed\s+(?:-[a-zA-Z]*i[a-zA-Z]*)\b(.*)")

#: Heredoc-kroppe er KODE, ikke kommando (12/12-2026). ``cat > fil <<'EOF'``
#: med JS/Python i kroppen gav falske targets: ``_REDIRECT_RE`` læste kroppens
#: ``>`` som en shell-redirect. Målt over 2.221 fejlende bash-kald: tokens som
#: ``x``, ``=``, ``str:`` og ``b.type`` pegede på filer der ikke findes.
_HEREDOC_RE = re.compile(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?")

#: Targets en senere readback ALDRIG kan ramme: enheder og proc.
_NON_FILE_PREFIXES: tuple[str, ...] = ("/dev/", "/proc/")

#: Tegn der beviser at token ikke er en sti — shell-syntaks eller redirect-rester.
#: ``2>/dev/null`` nåede tidligere igennem som target fra ``rm -f x 2>/dev/null``.
_SHELL_SYNTAX: frozenset[str] = frozenset('(){}`$"\'><|&;\\')

#: Glob-tegn. Et mønster er ikke en fil: ``apps/jarvis-desk/dist-web.bak-*``
#: kan pr. konstruktion aldrig læses tilbage, så advarslen pegede på et mål
#: ingen readback kan ramme (målt 1/1-2027 blandt de døde targets i vinduet).
_GLOB_CHARS: frozenset[str] = frozenset("*?[]")


def _strip_heredoc_bodies(command: str) -> str:
    """Fjern heredoc-kroppe; behold kommandolinjen der bærer redirectet."""
    lines = (command or "").splitlines()
    kept: list[str] = []
    i = 0
    while i < len(lines):
        kept.append(lines[i])
        m = _HEREDOC_RE.search(lines[i])
        if m:
            tag = m.group(1)
            i += 1
            while i < len(lines) and lines[i].strip() != tag:
                i += 1
        i += 1
    return "\n".join(kept)


def _is_file_target(token: str) -> bool:
    """Kan dette token være en fil et senere kald kan læse tilbage?

    Målt 12/12-2026: af 998 udledte targets var 535 ``/dev/null`` og 58
    shell-syntaks. 67 % af målene kunne pr. konstruktion ikke matches, så
    advarslen pegede på noget andet end det den advarede om.
    """
    if not token or token in {"&1", "&2", "&0"}:
        return False
    if token.startswith("-"):
        return False
    if token.startswith(_NON_FILE_PREFIXES):
        return False
    if any(ch in _GLOB_CHARS for ch in token):
        return False
    return ("/" in token or "." in token) and not any(ch in _SHELL_SYNTAX for ch in token)



def _shell_targets(command: str) -> list[str]:
    """Stier en shell-kommando skriver til — udledt af kommandoen selv.

    HVORFOR (12/12-2026): ``bash`` bærer ALDRIG ``payload.path`` (målt: 0 af
    14.148 kald over syv døgn), og efter readback- og exit_code-grenene er
    shell-mutationer den ENESTE klasse der når ``mutations``. Uden et mål her
    var ``warned_targets`` tom pr. konstruktion, ``measurable_total`` altid 0,
    og R2-raten kunne ikke antage en værdi. Kommandoen bærer stien — den skal
    blot læses. Konservativ med vilje: hellere tom end et gæt. Citater omkring
    en sti fjernes ikke; en quoted sti giver derfor ingen target, hvilket er
    den sikre fejlretning.
    """
    from core.tools.tool_call_telemetry import COMMAND_GRAENSE

    command = command or ""
    # Kommandoen gemmes KLIPPET ved COMMAND_GRAENSE (målt 1/1-2027: 2.983 af
    # 10.815 bash-kommandoer i syv døgn er præcis 400 tegn). Det sidste token i
    # en klippet kommando kan være skåret midt over, og resten bliver så et
    # target der aldrig kan læses tilbage — målt som ``n``, ``t``, ``c``, ``a``,
    # ``/``. Alle fem ikke-eksisterende targets i vinduet kom fra netop det.
    # Sidste token droppes: hellere ét mål for lidt end et mål der ikke findes.
    if len(command) >= COMMAND_GRAENSE:
        dele = command.rsplit(None, 1)
        command = dele[0] if len(dele) == 2 else ""
    command = _strip_heredoc_bodies(command)
    stier: list[str] = []
    for raw in _REDIRECT_RE.findall(command):
        stier.append(raw)
    m = _SED_INPLACE_RE.search(command)
    if m:
        tokens = [t for t in m.group(1).split() if not t.startswith(("-", "+"))]
        # sidste token er filen; udtrykket kommer før den
        if len(tokens) >= 2:
            stier.append(tokens[-1])
    for segment in re.split(r"[;&|]+", command or ""):
        tokens = segment.strip().split()
        if not tokens:
            continue
        base = tokens[0].rsplit("/", 1)[-1]
        if base in _PATH_ARG_COMMANDS:
            for t in tokens[1:]:
                if not t.startswith(("-", "+")):
                    stier.append(t)
    rene = {
        os.path.normpath(x) if x.startswith("/") else x
        for x in stier
        if _is_file_target(x)
    }
    return sorted(rene)


def _item_targets(item: dict[str, Any]) -> set[str]:
    """Stier et event peger på — samme udledning for mutation og readback.

    Uden dette kunne parringen kun sammenligne tid, og tid alene kan ikke
    afgøre om en readback ramte den fil mutationen skrev.
    """
    pl = item.get("payload") or {}
    ud: set[str] = set()
    for noegle in ("path", "verify_target"):
        vaerdi = str(pl.get(noegle) or "").strip()
        if vaerdi:
            ud.add(os.path.normpath(vaerdi))
    kommando = str(pl.get("command") or "")
    if kommando:
        ud.update(_shell_targets(kommando))
    return ud


def _pair_unverified(
    mutations: list[dict[str, Any]],
    strict_verifies: list[dict[str, Any]],
    light_verifies: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Mutationer uden en SENERE readback der rammer samme mål.

    Baggrund (målt 13/12-2026 på 26.998 events over syv døgn): tallet var
    ``max(0, mutationer - strict - light)`` — en GLOBAL pulje uden hensyn til
    rækkefølge eller mål. Med 1.475 mutationer mod 18.320 readbacks kunne
    subtraktionen aldrig blive positiv: én readback af fil A ophævede en
    uskrevet skrivning til fil B. Resultatet var ``unverified_effective = 0``
    i hvert eneste vindue, gaten der aldrig fyrede, og en dækningsrate der pr.
    konstruktion ikke kunne antage en værdi (``measurable_total = 0``).

    Målt hvad politikkerne giver på de samme syv døgn (27.021 events,
    1.475 mutationer, 18.340 light):

    - global subtraktion: 0
    - ordens-parring:     0
    - mål-parring:        0   (125 af 125 mål-bærende mutationer parret)
    - mål-parring med skriveværktøjerne (edit_file, write_file, bash,
      bash_session_run) fjernet fra læse-puljen: 0

    Ingen af dem flytter tallet, og årsagen er ikke puljens størrelse: over et
    syv-døgns vindue bliver hver fil der skrives OGSÅ læst senere, så parringen
    finder altid en readback. Gaten kan derfor ikke fyre i et langt vindue — og
    i det korte (200 events ≈ 6-16 min) er der ingen mutationer at vurdere. Der
    findes ikke et vindue hvor begge betingelser er opfyldt samtidig.

    Formen her er stadig den rigtige — pr. mutation frem for én global pulje —
    men den er IKKE det der låser dækningskriteriet. Det gør vinduet.

    Uden et mål kan en vilkårlig senere læsning ikke bevise opfølgning.
    En indbygget positiv readback er derimod evidens på selve mutationseventet.

    ``>=`` og ikke ``>``: et verify-event og et mutation-event kan bære samme
    tidsstempel (begge stammer fra samme tur), og så er rækkefølgen ikke
    afgjort af tiden. Vi vælger den milde læsning — en tvetydig rækkefølge må
    ikke give en advarsel.
    """
    readbacks = strict_verifies + light_verifies
    pr_maal: dict[str, str] = {}
    for v in readbacks:
        if v.get("status") != "ok":
            continue
        ts = str(v.get("ts") or "")
        for t in _item_targets(v):
            if ts > pr_maal.get(t, ""):
                pr_maal[t] = ts

    uverificeret: list[dict[str, Any]] = []
    for m in mutations:
        if (m.get("payload") or {}).get("readback") is True:
            continue
        ts = str(m.get("ts") or "")
        maal = _item_targets(m)
        ramt = bool(maal) and any(pr_maal.get(t, "") >= ts for t in maal)
        if not ramt:
            uverificeret.append(m)
    return uverificeret


def evaluate_verification_gate(*, minutes: int = _LOOKBACK_MINUTES) -> dict[str, Any]:
    """Return verification-gate signals for the recent window."""
    events = _recent_events(minutes=minutes)
    scan = _scan(events)
    from core.services.verification_gate_denominators import classify_denominators

    file_mutations, shell_actions = classify_denominators(
        events, file_tools=_MUTATION_TOOLS_FILE | _MUTATION_TOOLS_MEMORY,
        shell_tools=_MUTATION_TOOLS_SHELL,
    )
    mutations = scan["mutations"]
    strict_verifies = scan["strict_verifies"]
    light_verifies = scan["light_verifies"]
    failed = scan["failed_verifies"]
    failed_shell = scan.get("failed_shell") or []
    nonzero_shell = scan.get("nonzero_shell") or []

    by_tool: dict[str, int] = {}
    for m in mutations:
        by_tool[m["tool"]] = by_tool.get(m["tool"], 0) + 1

    # Strict-only count: mutations without an explicit verify_* call
    unverified_strict = max(0, len(mutations) - len(strict_verifies))
    # Effective count: mutationer uden en senere readback PÅ SAMME MÅL.
    # Se `_pair_unverified` for hvorfor en global subtraktion gjorde tallet
    # strukturelt nul.
    # En shellhandling uden identificerbart mål er ukendt, ikke et match og
    # heller ikke bevis for en uverificeret fil. Hold den separat fra gaten.
    unknown_shell = [m for m in shell_actions if not _item_targets(m)]
    comparable = [m for m in mutations
                  if m["tool"] not in _MUTATION_TOOLS_SHELL or _item_targets(m)]
    unverified_mutations = _pair_unverified(comparable, strict_verifies, light_verifies)
    unverified_effective = len(unverified_mutations)
    file_unverified = _pair_unverified(file_mutations, strict_verifies, light_verifies)

    suggestions: list[str] = []
    for tool, count in sorted(by_tool.items(), key=lambda kv: -kv[1]):
        verify = _suggested_verify(tool)
        if verify and count > 0:
            suggestions.append(f"{count}× {tool} → overvej {verify}")

    # Konkrete stier til de uverificerede mutationer (10/12-2026).
    # HVORFOR: `suggestions` sagde «4× write_file → overvej verify_file_contains»,
    # men verify_file_contains KRÆVER `path` — og gaten udtrak aldrig stien, selv
    # om mutationseventet bærer den (målt: 400 af 400 write_file-events havde
    # `path`). Anbefalingen pegede altså på et værktøj hvis påkrævede argument
    # jeg ikke fik oplyst. Målt effekt: strict_heed_rate = 0,0 over 72 timer —
    # nul strict-verifies efter en advarsel, nogensinde. En anbefaling man ikke
    # kan udføre ud fra det man får at vide, bliver ikke fulgt.
    # `mutations` indeholder KUN de uverificerede, så stierne her er præcis dem
    # advarslen handler om. Nyeste først, dedupliceret.
    unverified_paths: list[str] = []
    _seen_paths: set[str] = set()
    for m in sorted(unverified_mutations, key=lambda x: str(x.get("ts") or ""), reverse=True):
        p = str((m.get("payload") or {}).get("path") or "").strip()
        if p and p not in _seen_paths:
            _seen_paths.add(p)
            unverified_paths.append(p)
    unverified_paths = unverified_paths[:_MAX_WARNINGS_SURFACED]

    # Alle mål advarslen handler om (ucappet) — R2-telemetrien kræver at et
    # senere kald rammer et af dem, før advarslen tæller som fulgt.
    # Shell-mutationer bærer ingen `path` (målt 12/12-2026: 0 af 14.148
    # bash-kald over syv døgn). Efter readback- og exit_code-grenene er de
    # den ENESTE klasse der når `mutations` — så uden en udledt sti ville
    # `warned_targets` være tom pr. konstruktion, `measurable_total` altid 0,
    # og R2-raten kunne ikke antage en værdi.
    _shell_target_set: set[str] = set()
    for i in unverified_mutations:
        pl = i.get("payload") or {}
        if str(pl.get("tool") or "") in _MUTATION_TOOLS_SHELL:
            _shell_target_set.update(_shell_targets(str(pl.get("command") or "")))
    warned_targets = sorted({
        str(p.get("path") or p.get("verify_target"))
        for p in ((i.get("payload") or {}) for i in unverified_mutations + failed)
        if p.get("path") or p.get("verify_target")
    } | _shell_target_set)

    return {
        "status": "ok",
        "window_minutes": minutes,
        "unverified_paths": unverified_paths,
        "warned_targets": warned_targets,
        "mutation_count": len(mutations),
        "file_mutation_count": len(file_mutations),
        "file_heeded_count": len(file_mutations) - len(file_unverified),
        "file_unverified_count": len(file_unverified),
        "shell_action_count": len(shell_actions),
        "shell_unmeasurable_count": len(unknown_shell),
        "verify_count": len(strict_verifies),               # back-compat
        "strict_verify_count": len(strict_verifies),
        "light_verify_count": len(light_verifies),
        "failed_verify_count": len(failed),
        "failed_shell_count": len(failed_shell),
        "nonzero_shell_count": len(nonzero_shell),
        "unverified_count": unverified_strict,              # back-compat
        "unverified_strict": unverified_strict,
        "unverified_effective": unverified_effective,
        "by_tool": by_tool,
        "suggestions": suggestions,
        "failed_verifies": [
            {
                "tool": f["tool"],
                "reason": str((f.get("payload") or {}).get("result", {}).get("reason"))
                if isinstance((f.get("payload") or {}).get("result"), dict)
                else "",
                "ts": f["ts"],
            }
            for f in failed[:_MAX_WARNINGS_SURFACED]
        ],
    }


def _observe_verification_decision(*, passed: bool, failed: int, unverified: int) -> None:
    """Egress-frit Central-observe af verifikations-gatens beslutning (§7.2).

    Denne gate når kun Centralen INDIREKTE (via proactivity_gate → decide) i den
    konsoliderede prompt-sti; men den har flere STANDALONE-konsumenter (heartbeat,
    reasoning_escalation, r2_5_blocking_gate, verification_status-tool) hvor dens
    egen pass/surface-beslutning ellers er usynlig. Ét observe HER gør hver
    gate-beslutning synlig for Centralen uden at lække indhold.

    value=1.0 = ren pass (intet at overflade) · 0.0 = gaten overfladede (uverificerede
    mutationer/fejlede verifies). Kun skalarer i meta — aldrig tekst/tool-payloads.
    Går via den kanoniske egress-fri sink-kontrakt (record_private) → cluster="review".
    Self-safe: enhver observe-fejl sluges (må aldrig påvirke gaten)."""
    try:
        from core.services.central_private_observe import record_private
        record_private(
            "review", "verification_gate",
            value=(1.0 if passed else 0.0),
            meta={"decision": "pass" if passed else "surface",
                  "failed": int(failed), "unverified": int(unverified)},
            reason="clean" if passed else "unverified_mutations",
        )
    except Exception:
        pass


def verification_gate_section(
    *,
    record: bool = False,
    actor: str | None = None,
    session_id: str | None = None,
    origin: str | None = None,
    run_id: str | None = None,
) -> str | None:
    """Format gate signals as a prompt-awareness section, or None.

    Uses "effective" unverified count (no strict verify AND no light readback)
    to decide whether to surface. This avoids nagging when Jarvis has already
    glanced back at what he mutated.

    `record` styrer om denne surface skrives til R2-telemetrien (heed-tracking).
    Den er bevidst OPT-IN, og grunden er målt: funktionen har fire kaldere, men
    kun ÉN af dem viser teksten — prompt_contract (awareness-slot 23/95). Både
    gate_shadow (post_output) og reasoning_detectors (reasoning-stadiet) kalder
    gaten og KASSERER verdict'et; deres surface blev aldrig vist for nogen, men
    talte alligevel som «ignored» i heed-raten. Målt 10. sep 2026: 56 af 133
    surfaces i døgnet kom fra shadow-stien alene (42 %), så den rapporterede
    rate på 12 % var i virkeligheden 23 % af de advarsler der FAKTISK blev vist.

    En metric der puster sig selv op er den farligste slags: støj er synlig,
    inflation er ikke. Derfor default False — et nyt kaldested der glemmer at
    sætte flaget under-rapporterer (opdages som nul) frem for at forurene.
    """
    result = evaluate_verification_gate()
    failed = result.get("failed_verifies") or []
    failed_shell = result.get("failed_shell") or []
    unverified_effective = int(result.get("unverified_effective") or 0)
    unverified_strict = int(result.get("unverified_strict") or 0)
    suggestions = result.get("suggestions") or []

    if not failed and not failed_shell and unverified_effective <= 0:
        _observe_verification_decision(passed=True, failed=0, unverified=0)
        return None

    _observe_verification_decision(
        passed=False, failed=len(failed), unverified=unverified_effective
    )

    # Record this surface for R2 telemetry — we want to know whether this
    # warning gets heeded (followed by a strict OR light readback). KUN naar
    # kalderen faktisk viser teksten (se docstring): en surface der aldrig
    # blev injiceret i en prompt kan ikke heedes og maa ikke taelle som glemt.
    if record:
        try:
            from core.services.verification_gate_telemetry import record_surface
            record_surface(
                failed_verify_count=int(result.get("failed_verify_count") or 0),
                unverified_count=unverified_effective,
                mutation_count=int(result.get("mutation_count") or 0),
                verify_count=int(result.get("strict_verify_count") or 0),
                targets=result.get("warned_targets") or [],
                actor=actor,
                session_id=session_id,
                origin=origin,
                run_id=run_id,
            )
        except Exception as exc:  # telemetri-fejl må aldrig blokere prompt-sektionen
            logger.debug("verification_gate: record_surface fejlede: %s", exc)

    lines: list[str] = []
    if failed:
        lines.append(
            f"❌ {len(failed)} verify_* fejlede i sidste {result['window_minutes']} min "
            f"— hård evidens for at du har påstået noget der ikke holder:"
        )
        for f in failed:
            reason = f.get("reason") or "se eventbus for detaljer"
            lines.append(f"  - {f['tool']}: {reason}")
    if failed_shell:
        # En kommando der aldrig kørte færdig er ikke en vellykket mutation.
        # Frem til 17/11-2026 blev den talt som `status='ok'` og forsvandt i
        # mutations-tallet. Kun de koder hvor kommandoen ikke kunne gennemføres
        # (ikke fundet, dræbt, timeout) står her — `exit 1` fra `grep` uden
        # match er et svar, ikke en fejl, og hører ikke i en advarsel.
        lines.append(
            f"❌ {len(failed_shell)} shell-kommando(er) kunne ikke køre færdig "
            f"i sidste {result['window_minutes']} min — de blev ikke fundet, "
            f"nåede en tidsgrænse eller blev dræbt:"
        )
        for s in failed_shell[:_MAX_WARNINGS_SURFACED]:
            kode = (s.get("payload") or {}).get("exit_code")
            cmd = str((s.get("payload") or {}).get("command") or "")[:80]
            lines.append(f"  - {s['tool']} (exit {kode}): {cmd}")
    if unverified_effective > 0:
        strict = int(result.get("strict_verify_count") or 0)
        light = int(result.get("light_verify_count") or 0)
        lines.append(
            f"⚠ {result['mutation_count']} mutations / {strict} strict-verifies "
            f"/ {light} read-backs i sidste {result['window_minutes']} min — "
            f"{unverified_effective} mutation(er) uden nogen form for kig tilbage:"
        )
        if suggestions:
            for s in suggestions[:_MAX_WARNINGS_SURFACED]:
                lines.append(f"  - {s}")
        else:
            # No suggested verify_* for these mutation kinds, but still
            # surface the count by tool — Jarvis can decide if a readback
            # (read_file / db_query / process_list / ...) is warranted.
            by_tool = result.get("by_tool") or {}
            top_tools = sorted(by_tool.items(), key=lambda kv: -kv[1])[:_MAX_WARNINGS_SURFACED]
            for tool, count in top_tools:
                lines.append(f"  - {count}× {tool}")

        # Den konkrete vej ud (10/12-2026). Uden en sti er «overvej
        # verify_file_contains» ikke eksekverbar: værktøjet kræver `path`, og
        # parameteren hedder `expected_substring` — ikke `expected`. Skriver jeg
        # det forkerte navn, falder den ærligt tilbage til «exists check only»,
        # altså et svagere bevis end advarslen bad om. Derfor står både sti og
        # parameter-navn ordret her, så anbefalingen kan kopieres uden gæt.
        for p in (result.get("unverified_paths") or [])[:_MAX_WARNINGS_SURFACED]:
            lines.append(
                f"  - konkret: verify_file_contains(path='{p}', "
                f"expected_substring='<en linje du netop skrev>')"
            )

    return "Verification gate:\n" + "\n".join(lines)


def _exec_verification_status(args: dict[str, Any]) -> dict[str, Any]:
    minutes = int(args.get("minutes") or _LOOKBACK_MINUTES)
    minutes = max(1, min(120, minutes))
    return evaluate_verification_gate(minutes=minutes)


VERIFICATION_GATE_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "verification_status",
            "description": (
                "Read the verification gate: how many mutations vs verifies "
                "in the recent window, plus any failed verify_* calls. "
                "Returns suggestions for which verify_* to run next. "
                "Advisory only — does not block or auto-call anything."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "minutes": {
                        "type": "integer",
                        "description": "Lookback window (default 10, max 120).",
                    },
                },
                "required": [],
            },
        },
    },
]


