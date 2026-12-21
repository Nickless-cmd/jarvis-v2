"""Claude Code, Codex CLI og Antigravity CLI (``agy``) som eksekveringsbackends for ``Task``.

CLI'erne er ikke endnu et model-API. De er komplette kodeagenter, saa en
``Task`` der vaelger dem koerer én afgraenset CLI-session i assignmentets
egen arbejdsrod. En skrivende Task bruger altid det allerede reserverede
agent-worktree; en laesende Task bruger repository-roden i read-only mode.

Ruten er kun en eksplicit ejer-rute. Admission bruger den faelles
``dispatch_quota``-preflight, og execution gentager kontrollen umiddelbart
foer processen startes. Intet worktree oprettes her, og intet integreres i
main: den eksisterende Task-livscyklus ejer begge dele.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.runtime.config import PROJECT_ROOT

logger = logging.getLogger(__name__)


CLI_PROVIDERS = frozenset({"claude-cli", "codex-cli", "agy-cli"})
DEFAULT_MODELS = {"claude-cli": "default", "codex-cli": "default", "agy-cli": "default"}
ALIASES = {
    "claude": ("claude-cli", "default"),
    "claude-code": ("claude-cli", "default"),
    "claude-cli": ("claude-cli", "default"),
    "codex": ("codex-cli", "default"),
    "codex-cli": ("codex-cli", "default"),
    "agy": ("agy-cli", "default"),
    "agy-cli": ("agy-cli", "default"),
    "antigravity": ("agy-cli", "default"),
    "antigravity-cli": ("agy-cli", "default"),
}

#: Bare modelnavne der entydigt peger på ÉN CLI-provider.
#:
#: (10/12-2026) MÅLT: ``Task(model="sonnet")`` — den dokumenterede måde at vælge
#: sonnet på claude-ruten — blev afvist som ``ukendt_model`` i ``decide_route``.
#: Fordi ``agent_task_facade`` udleder ``model_required`` af ``_cli_rute(model)``,
#: blev kravet heller ikke sat, og ruten faldt TAVST tilbage til agent-puljen
#: (``chinaapi-premium/claude-opus-5``). Syv agenter i træk døde dér med
#: ``MODEL_FAILOVER``/``read operation timed out`` mens claude-cli leverede samme
#: nat — ca. 400.000 tokens på døde forsøg.
#:
#: Navnene her er ikke nye ruter: de er de modelnavne CLI'en selv kender, og som
#: kalderen allerede skrev. Kuren hører HER og ikke i policyen, fordi
#: ``parse_preference`` er den ene resolver facade, policy og dispatch læser —
#: to parsere af samme streng er to sandheder (målt 6/12-2026).
_BARE_CLI_MODELS: dict[str, str] = {
    "sonnet": "claude-cli",
    "opus": "claude-cli",
    "haiku": "claude-cli",
}

#: Provider -> navnet på den eksekverbare og på kvote-backenden i ``dispatch_quota``.
_EXECUTABLE = {"claude-cli": "claude", "codex-cli": "codex", "agy-cli": "agy"}
_QUOTA_BACKEND = {"claude-cli": "claude", "codex-cli": "codex", "agy-cli": "agy"}


class CliBackendError(RuntimeError):
    def __init__(self, message: str, *, error_code: str = "CLI_BACKEND_FAILED",
                 error_phase: str = "execution", provider_status: str = "failed") -> None:
        super().__init__(message)
        self.error_code = error_code
        self.error_phase = error_phase
        self.provider_status = provider_status


_QUOTA_FAILURE_MARKERS = (
    "429", "credit balance", "credits exhausted", "limit reached", "quota",
    "rate limit", "rate_limit", "too many requests", "usage limit",
    "you've hit your limit", "you have hit your limit",
)


_QUOTA_FAILURE_RE = re.compile(
    r"you(?:'ve| have) hit your (?:[a-z0-9-]+ )*limit"
)


def _is_quota_failure_text(text: str) -> bool:
    normalized = " ".join(str(text or "").lower().split())
    return (
        any(marker in normalized for marker in _QUOTA_FAILURE_MARKERS)
        or bool(_QUOTA_FAILURE_RE.search(normalized))
    )


def _invalidate_quota_cache(provider: str) -> None:
    """Ryd preflight-cachen for backenden efter et observeret 429/kvote-afslag."""
    backend = _QUOTA_BACKEND.get(str(provider or "").strip())
    if not backend:
        return
    from core.services.dispatch_quota import invalidate_cache

    invalidate_cache(backend)


def _cli_failure(provider: str, returncode: int, stdout: str, stderr: str) -> CliBackendError:
    detail = (stderr or stdout or "ukendt CLI-fejl").strip()[-2000:]
    if _is_quota_failure_text(detail):
        return CliBackendError(
            f"{provider} har opbrugt eller ramt sin kvote: {detail}",
            error_code="CLI_QUOTA_EXHAUSTED",
            error_phase="provider",
            provider_status="quota_exhausted",
        )
    if stderr and stdout and _is_quota_failure_text(stdout[-2000:]):
        stdout_detail = stdout.strip()[-2000:]
        return CliBackendError(
            f"{provider} har opbrugt eller ramt sin kvote: {stdout_detail}",
            error_code="CLI_QUOTA_EXHAUSTED",
            error_phase="provider",
            provider_status="quota_exhausted",
        )
    return CliBackendError(f"{provider} sluttede med {returncode}: {detail}")


def _changed_files(root: str, *, writes: bool) -> tuple[list[str], bool]:
    """Mål worktreens ændrede filer. Returnerer ``(filer, målt)``.

    ``målt=False`` betyder «kunne ikke måles» — ikke «ingen ændringer». Et
    læsende run (``writes=False``) har intet worktree at måle i, og en git-fejl
    er heller ikke et nul. Forskellen skal bæres ud, ellers læses en umålt
    tilstand som et rent træ.
    """
    if not writes or not str(root or "").strip():
        return [], False
    try:
        res = subprocess.run(
            # ``core.quotePath=false`` er ikke kosmetik: uden den quoter git
            # filnavne med ikke-ASCII tegn som octal-escapes, så «ændret.py»
            # blev gemt som «"\303\246ndret.py"». Checkpointet ville da pege på
            # en sti der ikke findes, og næste run kunne ikke bruge det.
            # Filnavne med indlejrede newlines kan linjeformatet ikke bære —
            # det er en kendt grænse, ikke en påstand om fuld dækning.
            ["git", "-c", "core.quotePath=false", "status", "--porcelain"],
            cwd=str(root), capture_output=True, text=True, timeout=5,
        )
    except Exception:  # git findes ikke, stien er væk, eller den hænger
        logger.debug("kunne ikke maale worktreets aendrede filer", exc_info=True)
        return [], False
    if res.returncode != 0:
        return [], False
    filer: list[str] = []
    for linje in res.stdout.splitlines():
        if len(linje) < 4:
            continue
        filer.append(linje[3:].strip())
    return filer, True


# Kommandoer der ER en testkørsel. Listen er bevidst snæver: et forkert match
# gør et checkpoint der påstår at testene blev kørt, hvilket er præcis den
# form for arvelig overtro posten skal forhindre.
_TEST_KOMANDO_MARKOER = (
    "pytest", "py.test", "unittest", "npm test", "npm run test", "yarn test",
    "pnpm test", "cargo test", "go test", "tox", "nox", "make test",
)


#: Værktøjsnavne der ÆNDRER kode. Bruges til at tælle kode-revisionen et
#: testkald blev kørt mod. Mutationer via shell (sed -i, git apply) ses ikke —
#: det er en kendt grænse; revisionen er en nedre grænse, ikke et git-hash.
_SKRIVE_VAERKTOEJER = ("edit", "write", "patch", "replace", "create", "change")
_TEST_OUTPUT_CHARS = 300


def _aendrer_kode(kall: dict[str, Any]) -> bool:
    navn = str(kall.get("name") or "").lower()
    return any(m in navn for m in _SKRIVE_VAERKTOEJER)


def _test_identitet(kommando: str) -> str:
    """Testens identitet: de mål (fil::test / fil) kommandoen peger på.

    Samme test kørt med forskellige flag skal have samme identitet, ellers kan
    dommen ikke se at en senere grøn kørsel hører til en tidligere rød. Uden
    eksplicitte mål er identiteten den normaliserede kommando.
    """
    dele = kommando.split()
    maal = sorted({
        d.strip("\"'") for d in dele
        if "::" in d or re.search(r"\.(py|js|ts|tsx|jsx|rs|go)$", d.strip("\"'"))
    })
    return " ".join(maal) if maal else " ".join(dele)


def _test_udfald(
    uses: list[dict[str, Any]], results: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Udled testkald og deres udfald fra strømmens værktøjsspor.

    Udfaldet kommer fra resultatets ``is_error`` — adapterens dom. Er den
    ``None``, er udfaldet ``unknown`` og ikke ``ok``: manglende evidens er
    hverken succes eller fiasko.

    Hvert kald bærer TIDSLIG PROVENIENS (6/12-2026): ``seq`` (rækkefølge i
    sporet), ``identity`` (hvilken test), ``code_rev`` (antal kode-ændrende
    kald FØR testen — «hvilken kode blev den kørt mod») og ``output``. Uden
    dem kunne dommen ikke skelne en rød reproduktion FØR fix fra en regression
    EFTER en grøn kørsel.
    """
    svar = {str(r.get("tool_use_id") or ""): r for r in results if isinstance(r, dict)}
    fundet: list[dict[str, Any]] = []
    kode_rev = 0
    for pos, kall in enumerate(uses):
        if not isinstance(kall, dict):
            continue
        if _aendrer_kode(kall):
            kode_rev += 1
            continue
        ind = kall.get("input")
        kommando = str((ind or {}).get("command") or "") if isinstance(ind, dict) else ""
        if not kommando:
            continue
        # Semantisk, ikke substring: kun et shell-værktøj hvis kommando har en
        # testkørsel som KOMMANDOSTART tæller. «echo pytest» er ingen test.
        from core.services.agent_cli_evidence import classify_tool_call, command_runs_tests

        if classify_tool_call(kall.get("name"), ind)["provenance"] != "shell_command":
            continue
        if not command_runs_tests(kommando):
            continue
        r = svar.get(str(kall.get("id") or ""))
        if r is None:
            udfald = "unknown"
        elif r.get("is_error") is True:
            udfald = "error"
        elif r.get("is_error") is False:
            udfald = "ok"
        else:
            udfald = "unknown"
        uddrag = ""
        if r is not None:
            c = r.get("content")
            uddrag = (c if isinstance(c, str) else str(c or ""))[-_TEST_OUTPUT_CHARS:]
        fundet.append({
            "command": kommando,
            "outcome": udfald,
            "seq": len(fundet),
            "trace_pos": pos,
            "identity": _test_identitet(kommando),
            "code_rev": kode_rev,
            "output": uddrag,
        })
    return fundet


def _uafklarede_handlinger(
    uses: list[dict[str, Any]], results: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Kald der aldrig fik et resultat — hverken succes eller fiasko."""
    besvaret = {str(r.get("tool_use_id") or "") for r in results if isinstance(r, dict)}
    return [
        {"tool": str(k.get("name") or "tool"), "id": str(k.get("id") or "")}
        for k in uses
        if isinstance(k, dict) and str(k.get("id") or "") not in besvaret
    ]


#: Værktøjer der LÆSER kilde. Deres svar er målte data — ikke agentens
#: påstand — og hører derfor i dommerens evidens.
_LAESE_VAERKTOEJER = (
    "read", "view", "cat", "grep", "glob", "search", "find", "list", "ls",
)

#: Hvor meget af et læst indhold dommeren ser pr. kilde. Nok til at afgøre om
#: indholdet bærer påstanden, ikke nok til at sprænge prompten.
_LAESE_UDDRAG_CHARS = 1200
_LAESE_MAKS = 6


def _laes_evidens(
    uses: list[dict[str, Any]], results: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Kilder der blev LÆST, med et uddrag af hvad værktøjet faktisk svarede.

    (6/12-2026) Dommeren reducerede sporet til testudfald og uafklarede kald;
    alt andet blev kasseret — inklusive det en læseoperation returnerede.
    Konsekvensen var at en korrekt analyse ALTID blev ``unverifiable``: et
    read-only run har intet worktree, så ``files_measured`` er falsk, og
    dommeren havde intet andet at veje end agentens egen tekst.

    Det er en mangel i evidenskontrakten, ikke i opgavetypen: en agent skal
    ikke ændre filer for at bevise at den har læst korrekt. Indholdet her er
    værktøjets svar, ikke agentens gengivelse af det, og det er præcis den
    forskel dommen skal kunne se.
    """
    from core.services.agent_cli_evidence import (
        classify_tool_call,
        tool_line_range,
        tool_path,
    )

    svar = {str(r.get("tool_use_id") or ""): r for r in results if isinstance(r, dict)}
    fundet: list[dict[str, Any]] = []
    for kall in uses:
        if not isinstance(kall, dict):
            continue
        ind = kall.get("input")
        if not isinstance(ind, dict):
            ind = {}
        # Klassifikationen er semantisk: eksakte native læsenavne, eller en
        # parset shell-kommando. ``unknown``/``write``/``mixed``/``other`` er
        # ALDRIG læse-evidens, og et run_command/command_execution er det ikke
        # uden at kommandoen selv er en ren læsning.
        #
        # ``test`` er bevidst UDELUKKET (6/12-2026): en testkørsel viser et
        # testresultat, ikke indholdet af den kode dommen skal vurdere. Tog den
        # plads som en «læst kilde», kunne et run bevise læsning ved at køre
        # tests uden at have læst den kode det udtaler sig om. Kravet er
        # negativt formuleret: pytest tæller IKKE som læsning.
        klasse = classify_tool_call(kall.get("name"), ind)
        if klasse["operation"] not in ("read", "search"):
            continue
        r = svar.get(str(kall.get("id") or ""))
        if r is None or r.get("is_error") is True:
            continue
        tekst = r.get("content")
        if not isinstance(tekst, str):
            tekst = str(tekst or "")
        if not tekst.strip():
            continue
        # ``verified`` er kun sand ved en MÅLT succes (is_error is False).
        # ``None`` er uafgjort og forbliver det: indholdet bæres med, men må
        # ikke give verificeret læse-evidens.
        verificeret = r.get("is_error") is False
        fundet.append(
            {
                "tool": str(kall.get("name") or "tool"),
                "id": str(kall.get("id") or ""),
                "operation": klasse["operation"],
                "provenance": klasse["provenance"],
                "classified_by": klasse["classified_by"],
                "status": "ok" if verificeret else "unmeasured",
                "verified": verificeret,
                "path": tool_path(ind),
                "line_range": tool_line_range(ind),
                "excerpt": tekst[:_LAESE_UDDRAG_CHARS],
                "length": len(tekst),
            }
        )
        if len(fundet) >= _LAESE_MAKS:
            break
    return fundet


def _spor_fra_stdout(
    provider: str, stdout: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    """Værktøjssporet fra en (muligvis afbrudt) strøm. Kaster aldrig.

    ``parsed=False`` er et ærligt «kunne ikke læses»: et afbrudt run har ofte
    en halv linje for enden, og en parser der kaster ville ellers gøre
    checkpointet umuligt netop når det er nødvendigt.
    """
    try:
        if provider == "codex-cli":
            items = _codex_tool_items(stdout)
            if items is None:
                return [], [], False
            return list(items[0]), list(items[1]), True
        if provider == "claude-cli":
            parsed = _claude_parse(stdout)
            return list(parsed["tool_uses"]), list(parsed["tool_results"]), True
        from core.services.agent_cli_agy import parse_stream

        parsed = parse_stream(stdout, conversation_hint="")
        return list(parsed["tool_uses"]), list(parsed["tool_results"]), True
    except Exception:  # halv strøm, ukendt format, eller parser-fejl
        logger.debug("kunne ikke laese vaerktoejssporet fra en afbrudt stroem", exc_info=True)
        return [], [], False


def _skriv_abort_checkpoint(
    *,
    provider: str,
    run_id: str,
    assignment_id: str,
    model: str,
    mandate: str,
    root: str,
    writes: bool,
    stdout: str,
    session_id: str,
    grund: str,
) -> None:
    """Gem det durable spor for et run der afbrydes.

    Kaldes i de grene hvor runnet IKKE bliver færdigt — afbrydelse, tidsloft,
    levende proces efter lukket rør, og fejlet exit. Det er præcis dér et
    genoptag har brug for tilstanden, og det er dér den indtil 6/12-2026 ikke
    blev skrevet: kun de synlige agentic-runs kaldte ``save_checkpoint``, så
    CLI-rutens recovery-læseside altid svarede ``no_checkpoint``.

    En fejl her må ikke erstatte den fejl der standsede runnet — men den må
    heller ikke forsvinde. Derfor logges den på warning og ikke som debug.
    """
    try:
        from core.services.agentic_checkpoints import save_cli_work_checkpoint

        filer, filer_maalt = _changed_files(root, writes=writes)
        uses, results, parsed = _spor_fra_stdout(provider, stdout)
        skrevet = save_cli_work_checkpoint(
            run_id=run_id,
            session_id=session_id,
            assignment_id=assignment_id,
            provider=provider,
            model=model,
            mandate=mandate,
            abort_reason=grund,
            changed_files=filer,
            test_results=_test_udfald(uses, results),
            unresolved_actions=_uafklarede_handlinger(uses, results),
            files_measured=filer_maalt,
            stream_parsed=parsed,
            root=root,
        )
        if not skrevet:
            # Uden en native identitet findes der ingen kæde at genoptage fra.
            # Det er en ægte begrænsning i recovery, ikke en detalje.
            logger.warning(
                "CLI-run %s blev afbrudt (%s) uden en session-identitet — "
                "der blev derfor ikke skrevet et checkpoint der kan genoptages fra",
                run_id, grund,
            )
    except Exception:
        logger.warning(
            "kunne ikke skrive arbejds-checkpoint for afbrudt CLI-run %s", run_id,
            exc_info=True,
        )


def parse_preference(value: str) -> tuple[str, str] | None:
    """Returner en CLI-rute for de dokumenterede aliases, ellers ``None``."""
    raw = str(value or "").strip()
    if not raw:
        return None
    if raw in ALIASES:
        return ALIASES[raw]
    # Bart modelnavn for en CLI-provider: ``sonnet`` -> ``claude-cli/sonnet``.
    # Se ``_BARE_CLI_MODELS`` for det målte forløb der gjorde dette nødvendigt.
    if (provider := _BARE_CLI_MODELS.get(raw.lower())) is not None:
        return provider, raw.lower()
    provider, sep, model = raw.partition("/")
    if sep and provider in CLI_PROVIDERS and model.strip():
        return provider, model.strip()
    return None


def is_cli_provider(provider: str) -> bool:
    return str(provider or "").strip() in CLI_PROVIDERS


def cli_route(value: str) -> tuple[str, str] | None:
    """Den ENESTE fortolkning af en rute-streng — brug denne, ikke en raa sammenligning.

    (6/12-2026) ``agent_task_facade`` sammenlignede den raa modelstreng med
    ``CLI_PROVIDERS``: ``str(model).strip() in CLI_PROVIDERS``. Den afviste fem
    former som ``parse_preference`` accepterer — ``claude``, ``agy``,
    ``antigravity``, ``claude-cli/sonnet`` og ``codex-cli/gpt-5``. Konsekvensen var
    ikke kosmetisk: facaden lod ``wt_*``-vaerktoejerne staa paa listen og annoncerede
    dem for en agent der koerer i en ekstern CLI uden dem — praecis den loegn
    ``_annoncerede_vaerktoejer`` blev skrevet for at fjerne (maalt 14/11-2026:
    asg-dc669ecaebd54825 og asg-f32b7d7f86a940fc ledte forgæves efter ``wt_bash``).

    To parsere af samme streng er to sandheder, og de drev fra hinanden. Denne
    funktion er indgangen: facaden, kapabilitetsvalideringen og dispatch læser alle
    herigennem, saa et alias og en kvalificeret rute giver SAMME svar overalt.

    ``None`` betyder "ikke en CLI-rute" — ikke "ugyldig". En API-model er en
    gyldig rute; den er blot ikke denne.
    """
    route = parse_preference(value)
    if route is None:
        return None
    provider, model = route
    return provider, (model or DEFAULT_MODELS.get(provider, "default"))


def resolve_executable(provider: str) -> str | None:
    name = _EXECUTABLE.get(provider, "")
    if not name:
        return None
    found = shutil.which(name)
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / name
    return str(candidate) if candidate.is_file() and os.access(candidate, os.X_OK) else None


def _claude_spawn_env(provider: str) -> dict[str, str]:
    """Miljoeet CLI-processen startes med. Claude skal have SIT EGET token med.

    MAALT 9/11-2026, to fejl der tilsammen gjorde en levende lane ubrugelig:

    1. Spawn'en arvede ``os.environ`` uden ``CLAUDE_CODE_OAUTH_TOKEN``. Headless
       ``claude -p`` autentificerer via den env-var; uden den falder den tilbage
       paa ``~/.claude/.credentials.json``, hvis token udloeb 20/5-2026 — og
       svarede ``401 OAuth access token is invalid``.
    2. En tidligere kontrol her laeste netop den udloebne fil og erklaerede
       lanen doed. Det levende token ligger i ``claude_dispatch.env`` og virker
       (bevist samme dag: samme kommando svarede ``hej``, exit 0), saa kontrollen
       blokerede en lane der kørte fint.

    ``dispatch_quota._claude_token()`` ejer allerede den korrekte kaede
    (miljoe -> env-fil -> credentials) og genbruges her. To kopier af samme
    opslag drev fra hinanden, og den ene pegede paa en udloebet fil.
    """
    env = os.environ.copy()
    if provider != "claude-cli":
        return env
    from core.services.dispatch_quota import _claude_token

    token, _source = _claude_token()
    if token:
        # Overskriv ALTID det arvede miljø. MAALT 6/12-2026: miljøets token var
        # udløbet (401) mens credentials-filen var levende (200). Den gamle
        # ``if env.get(...): return env`` lod miljøet vinde uden at spørge
        # kæden, så ``claude -p`` fik et dødt token selv om et levende fandtes.
        env["CLAUDE_CODE_OAUTH_TOKEN"] = token
    else:
        # Ingen levende kilde: fjern det arvede token i stedet for at sende
        # et målt dødt token videre. En tom værdi lader CLI'en falde tilbage
        # til sin egen credentials-fil, hvis den er blevet fornyet.
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
    return env


def _codex_git_env(provider: str, root: str, *, writes: bool = True) -> dict[str, str]:
    """Git-variabler for codex-ruten, saa dens git bruger agentens PRIVATE gitdir.

    Worktree'ets ``.git``-fil peger paa hovedrepoets ``.git/worktrees/<asg>``, og codex'
    ``workspace-write`` goer ``.git`` read-only. Uden disse variabler ser codex derfor et
    skrivebeskyttet index og kan ikke committe (maalt 3/12-2026, asg-5bed92df09634fb2:
    13 filer skrevet, 0 commits). Med dem rammer git den private gitdir, som runtimes
    ``writable_roots`` giver skriveadgang til — samme kontrakt som bwrap-ruten bruger via
    ``agent_worktree_gitdir.sandbox_env()``, blot med vaertens stier i stedet for sandboxens.

    Bemærk: ``Popen(env=...)`` alene er ikke nok, fordi ``~/.codex/config.toml`` kan have
    ``shell_environment_policy.inherit = "core"`` (som stripper alle ``GIT_*`` fra
    parent-miljøet). ``_command`` spejler derfor også variablerne via
    ``-c shell_environment_policy.set.<KEY>=<VAL>``.
    """
    if provider != "codex-cli" or not writes:
        return {}
    from core.services import agent_worktree_gitdir as _agd

    gd = _agd.gitdir_path(root)
    if not os.path.isdir(gd):
        return {}
    return {"GIT_DIR": gd, "GIT_WORK_TREE": root, "GIT_INDEX_FILE": os.path.join(gd, "idx", "index"),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": "*"}


def _identitet_til_barn() -> dict[str, str]:
    """Baer foraelderens inferens-identitet ind i CLI-barnets miljoe — fase 3.

    ``_claude_spawn_env`` kopierer ``os.environ``, saa barnet arver alt hvad
    foraelderen HAR i miljoeet. Identiteten staar der ikke: den lever i en
    ContextVar (``inference_identity``), og en ContextVar findes ikke i en ny
    proces. Maalt 7/12-2026 havde ``export_env()`` nul produktions-kaldere —
    broen var bygget og testet, men intet sted kaldt, saa barnets egne kald
    blev bogfoert som koerselsloese. Kaldet her er den kobling.

    Kaster aldrig: en manglende bro maa ikke vaelte en spawn der ellers lykkes.
    """
    try:
        from core.services.inference_identity import _ENV_NAVNE
        from core.services.inference_identity import export_env as _eksport
    except Exception:
        # Importfejl betyder at modulet ikke er indlaest — ikke at spawn'en er
        # ugyldig. Barnet maa hellere starte uden identitet end ikke starte.
        return {}
    try:
        sat = _eksport()
    except Exception:
        # Samme kontrakt som modulet selv lover: broen kaster aldrig.
        return {}
    # ``export_env`` returnerer de INTERNE feltnavne, men skriver miljoe-navnene.
    # Popen-env'en skal have miljoe-navnene — maalt 7/12-2026: uden dette trin
    # fik barnet ``attempt_id`` i stedet for ``JARVIS_ATTEMPT_ID``, altsaa en
    # variabel det aldrig leder efter. Mappingen laanes fra modulet selv, saa
    # der ikke findes to lister der kan drive fra hinanden.
    return {_ENV_NAVNE[felt]: vaerdi for felt, vaerdi in sat.items() if felt in _ENV_NAVNE}


def admission_reason(provider: str, model: str = "") -> str:
    """Tom streng betyder at CLI-ruten kan optages i Task-rutekæden.

    Doed-token-kontrollen ligger bevidst i ``quota_preflight`` og ikke her:
    den bruger ``_claude_token()``s fulde kaede, mens en lokal kopi laeste
    ``.credentials.json`` og erklaerede en virkende lane doed (maalt 9/11-2026).

    ``model`` sendes med fordi agy har TO kvotefamilier (Gemini og Claude/GPT):
    uden modellen maalte preflighten Gemini-vinduerne ogsaa for en dispatch
    der kører en Claude-model — og afviste den paa et vindue den ikke rører.
    """
    if not resolve_executable(provider):
        return "cli_ikke_installeret"
    from core.services.dispatch_quota import quota_preflight

    try:
        preflight = quota_preflight(_QUOTA_BACKEND[provider], model)
    except TypeError:
        # Test-mocks binder ofte quota_preflight med ét argument (samme
        # moenster som admission_reason-mocks). Fald tilbage til provider-only.
        preflight = quota_preflight(_QUOTA_BACKEND[provider])
    if not preflight["allow"]:
        return f"quota:{preflight['reason']}"
    return ""


def _assignment(agent_id: str) -> dict[str, Any]:
    from core.runtime.db_agent_contract import open_assignment_for_agent

    row = open_assignment_for_agent(agent_id)
    if row is None:
        raise CliBackendError("CLI-backenden kraever et aktivt Task-assignment")
    return dict(row)


def reviewed_worktree(reviewer_assignment_id: str, owner_user_id: str) -> str:
    """Absolut sti til den worktree en reviewer skal læse, eller ``""``.

    Opslaget går via den frosne review-basis (reviewer -> builder -> bevaret worktree).
    Intet bevaret worktree på disken giver ``""`` og kalderen falder tilbage til repo-roden.
    """
    try:
        from core.runtime import db_agent_approvals as appr
        from core.runtime import db_agent_contract as c
        from core.services.agent_worktrees import get_for_assignment

        basis = appr.get_review_basis(reviewer_assignment_id=reviewer_assignment_id)
        if not basis:
            return ""
        b = c.get_assignment(assignment_id=str(basis["builder_assignment_id"]),
                             owner_user_id=str(owner_user_id))
        if b is None:
            return ""
        wt = get_for_assignment(owner_user_id=str(b["owner_user_id"]),
                                assignment_id=str(b["assignment_id"])) or {}
        path = os.path.realpath(str(wt.get("path") or "")) if wt.get("path") else ""
        return path if path and os.path.isdir(path) else ""
    except Exception:  # noqa: BLE001 — opslaget må aldrig vælte et run; fallback er repo-roden
        logger.warning("reviewer-worktree kunne ikke opslås for %s", reviewer_assignment_id, exc_info=True)
        return ""


def _working_root(agent: dict[str, Any], assignment: dict[str, Any]) -> tuple[str, bool]:
    writes = str(agent.get("tool_policy") or "") == "worktree-write"
    if not writes:
        # En reviewer læser BUILDERENS bevarede worktree (read-only), ikke hovedrepoet:
        # det er dér diffen findes. Uden dette stod cwd i hovedrepoet og revieweren ledte
        # med `find /` efter koden (målt 14/12-2026, side-4544bc4a20).
        reviewed = reviewed_worktree(str(assignment.get("assignment_id") or ""),
                                    str(assignment.get("owner_user_id") or ""))
        if reviewed:
            return reviewed, False
        return str(PROJECT_ROOT), False
    from core.services.agent_worktrees import get_for_assignment

    wt = get_for_assignment(
        owner_user_id=str(assignment["owner_user_id"]),
        assignment_id=str(assignment["assignment_id"]),
    )
    if not wt or str(wt.get("status") or "") != "active":
        raise CliBackendError("Task-worktree mangler eller er ikke aktivt")
    path = os.path.realpath(str(wt.get("path") or ""))
    if not path or not os.path.isdir(path):
        raise CliBackendError("Task-worktree findes ikke paa disken")
    return path, True


#: CLI-rute → (actor, origin) til commit-attributionen.
#: Hver rute har sin egen post i ``ACTOR_REGISTRY`` med origin ``delegated``
#: (``commit_attribution.py``). Ukendt rute falder tilbage til ``jarvis`` med
#: ``interactive`` — den eneste origin ``jarvis`` må bruge ud over ``autonomous``.
_CLI_COMMIT_ACTORS: dict[str, tuple[str, str]] = {
    "claude-cli": ("claude", "delegated"),
    "codex-cli": ("codex", "delegated"),
    "agy-cli": ("agy", "delegated"),
}


def _prompt(prompt: str, *, writes: bool, provider: str = "") -> str:
    # Taskens normale worker ser worktree'et som /work. CLI-backenden koerer
    # med samme worktree som cwd og maa ikke sendes paa jagt efter en sti der
    # kun findes inde i workerens bubblewrap-namespace.
    prompt = prompt.replace(
        "your workspace root is /work. Use absolute paths inside that root",
        "your workspace root is the current working directory. Use paths inside that root",
    )
    if writes:
        # CLI-ruten har CLI'ens egne vaerktoejer (Read/Glob/Grep/Edit/Write/Bash),
        # ikke Jarvis' `commit_attributed` — den findes kun i Jarvis' egen
        # tool-loop (`worktree-write` i agent_runtime_base.py). Uden denne vej
        # ender agentens arbejde staged i worktree'et: commit-msg-hooken afviser
        # `git commit` fordi de seks attribution-trailere mangler.
        # Maalt 21/12-2026: 261 worktrees med ucommittede aendringer efter
        # boelge 1-10, hvor agenterne meldte «hooken kraever trailere, og jeg
        # har ikke commit_attributed».
        actor, origin = _CLI_COMMIT_ACTORS.get(provider, ("jarvis", "interactive"))
        boundary = (
            "Du arbejder i Task-assignmentets isolerede git-worktree. Udfør ændringer og relevante "
            "verifikationer her; integrer eller push aldrig til main. "
            "For at committe: skriv beskeden til en fil og kør "
            f"`python3 scripts/commit_with_attribution.py --repo . --actor {actor} --origin {origin} "
            "--approved-by bjorn --message-file <fil> --path <sti>` (én --path pr. fil). "
            "Almindelig `git commit` afvises af commit-msg-hooken fordi de seks attribution-trailere "
            "mangler. Kan du ikke committe, så lad arbejdet ligge staged og skriv det i din rapport."
        )
    else:
        boundary = "Opgaven er read-only. Undersøg repository'et, men ændr ingen filer."
    return f"{prompt}\n\nCLI backend boundary: {boundary}\nAfslut med en kompakt, konkret leverance."


def _cli_tools_for_policy(policy: str) -> str:
    """Oversæt en ``tool_policy`` til claude-CLI'ens ``--tools``-liste.

    ## Hvorfor denne findes (maalt 10/11-2026)

    ``_command`` satte værktøjerne ud fra ÉN ting: om policyen var
    ``worktree-write``. Alt andet fik ``Read,Glob,Grep``. Det gjorde
    ``default_tool_policy`` i ``AGENT_ROLE_TEMPLATES`` til **død kode** på
    denne vej — to sandheder om samme agent:

      * ``critic`` og ``planner`` er deklareret med ``"none"`` = nul
        værktøjer, men fik tre. Tabellen loej.
      * ``researcher`` er deklareret med ``read-only-runtime`` = ti værktøjer
        inkl. ``bash``, men fik tre. Tabellen loej den anden vej.

    Det var ikke kosmetik: jeg valgte ``critic`` til en maaleopgave ud fra
    tabellen og fik en agent der ikke kunne maale noget. Den svarede aerligt
    «jeg har ikke maalt noget» — men valget var mit, og det byggede paa en
    tabel der ikke passede med virkeligheden.

    ## Shell: SKRIVENDE ruter faar den, laesende goer ikke

    ``_READ_ONLY_TOOLS`` indeholder ``bash``, saa ``read-only-runtime`` lover
    shell i tabellen. Her foelger vi den kun for ``worktree-write``.

    Historik, fordi den er dyr: indtil 14/11-2026 gav INGEN policy shell, og
    ``dec_6a234cd30460`` (Bjoern, 5/11-2026) blev laest som om den forbød det.
    Konsekvensen var maalt og entydig — to agenter afleverede kode uden at
    koere én test (``asg-dc669ecaebd54825``: «wt_bash findes ikke her»;
    ``asg-f32b7d7f86a940fc``: nul testkald), og en tredje skrev 19 filer med
    typecheck-fejl i baade desk og mobil som ingen kunne se. En skrivende agent
    uden shell kan ikke verificere sit eget arbejde; dens «faerdig» daekker
    kun over at den skrev noget.

    Bjoern ophaevede begraensningen 14/11-2026: «giv claude wt_bash». Maalt
    samme dag, foer aendringen blev skrevet: ``--tools Read,Glob,Grep,Edit,
    Write,Bash`` sammen med ``--restricted`` koerer kommandoen og returnerer
    ``HELLO-FROM-BASH-42`` med ``permission_decision: accept`` — ``--restricted``
    fjerner Bash KUN naar ``--tools`` ikke naevner det.

    ## Shell: ALLE ruter faar den (rettet 24/11-2026)

    Indtil 24/11-2026 fik kun ``worktree-write`` Bash; alle laesende ruter fik
    ``Read,Glob,Grep``. Begrundelsen var at «en researcher skal undersoege,
    ikke mutere». Den holdt ikke, og asymmetrien var maalbar: ``codex-cli``
    faar ``--sandbox read-only``, som ER shell uden mutation — den kan koere
    ``rg``, ``sqlite3`` og ``python3 -c`` men ikke skrive. En codex-researcher
    kunne derfor maale, mens en claude-researcher med samme rolle ikke kunne
    taelte én raekke i databasen. Rute-valget blev dermed et skjult
    funktionsvalg: samme subagent_type gav vidt forskellige evner.

    Maalt 24/11-2026 mod CLI: ``--tools Read,Glob,Grep,Bash`` +
    ``--permission-mode plan`` koerer ``echo HELLO-FROM-BASH-42`` og skrev
    IKKE den fil den blev bedt om at skrive. Shell virker altsaa i plan mode.

    ⚠️ VAERNETS STYRKE ER IKKE DEN SAMME. Codex' read-only er handhaevet af
    kernen — der KAN ikke skrives. Claudes plan mode er en instruks: maalt var
    ``permission_denials`` TOM, fordi agenten selv afstod foer den forsoegte.
    Det er en svagere garanti, og den skal staa her saa ingen laeser plan mode
    som en sandbox. For en laesende rute er ``_working_root`` desuden
    hovedrepoet, ikke et worktree — en agent der trodser instruksen skriver
    altsaa i det levende trae. Det er prisen for at give den shell, og den er
    bevidst valgt: en agent der ikke kan maale leverer «faerdig» uden at have
    maalt noget (se de tre maalte tilfaelde nedenfor).

    Ukendt eller tom policy giver laeseadgang, ikke nul: en CLI der starter
    uden værktøjer kan ikke engang laese den fil den blev bedt om at vurdere,
    og fejlen ville se ud som en tom leverance.
    """
    pol = str(policy or "").strip()
    if pol == "worktree-write":
        # (14/11-2026) `Bash` er med: en skrivende agent der ikke kan koere
        # det den skrev, kan ikke verificere det — se docstringen.
        return "Read,Glob,Grep,Edit,Write,Bash"
    # none, read-only-runtime, read-only-workstation, can-spawn og ukendt:
    # alle er laesende set fra CLI'ens side. `none` er ikke nul her — se
    # docstringen: nul værktøjer gør agenten blind, ikke sikker.
    # (24/11-2026) `Bash` er med ogsaa her; skriveforbuddet baeres af
    # `--permission-mode plan` i `_command`, ikke af en manglende værktøjsliste.
    return "Read,Glob,Grep,Bash"


def _codex_reviewer_options(scratch: str) -> list[str]:
    """Read-only reviewer with one writable scratch directory, including on resume.

    ``workspace-write`` would also permit edits to the reviewed worktree. A named
    profile keeps the root read-only, and shell overrides survive inherit=core.
    """
    profile = "jarvis_reviewer"
    filesystem = f'{{ "/" = "read", {json.dumps(scratch)} = "write" }}'
    options = [
        "-c", f'default_permissions="{profile}"',
        "-c", f"permissions.{profile}.filesystem={filesystem}",
        "-c", f"permissions.{profile}.network.enabled=false",
        "-c", 'approval_policy="never"',
    ]
    env = {"TMPDIR": scratch, "TMP": scratch, "TEMP": scratch,
           "PYTHONDONTWRITEBYTECODE": "1", "PYTEST_ADDOPTS": "-p no:cacheprovider"}
    for key, value in env.items():
        options += ["-c", f"shell_environment_policy.set.{key}={json.dumps(value)}"]
    return options


def _command(provider: str, executable: str, model: str, root: str, prompt: str,
             *, policy: str, output_path: str, resume_id: str = "",
             reviewer_temp: str = "") -> list[str]:
    writes = str(policy or "") == "worktree-write"
    selected = str(model or "").strip()
    resumed = str(resume_id or "").strip()
    if provider == "agy-cli":
        from core.services.agent_cli_agy import AgyOutputError, agy_command, bwrap_executable

        try:
            return agy_command(executable, selected, root, prompt, writes=writes,
                               bwrap=bwrap_executable(), resume_id=resumed)
        except AgyOutputError as exc:
            raise CliBackendError(str(exc), error_code="CLI_SANDBOX_UNAVAILABLE",
                                  error_phase="preflight", provider_status="rejected") from exc
    if provider == "codex-cli":
        reviewer_options = _codex_reviewer_options(reviewer_temp) if reviewer_temp and not writes else []
        if resumed:
            # (6/12-2026) Native genoptag: `codex exec resume <id> <prompt>`.
            # Målt mod codex-cli 0.166.0 findes `--json`, `-o/--output-last-message`,
            # `-m` og `-c`, men subkommandoen har HVERKEN `-C` eller `--sandbox`.
            # Derfor sættes arbejdsmappen af Popen's `cwd` (som kalderen allerede
            # gør), og sandboxen via `-c sandbox_mode=…` — uden den ville resume
            # falde tilbage til brugerens config.toml og måske køre skrivende.
            # `--ephemeral` udelades med vilje: en flygtig session kan ikke
            # genoptages igen, så flaget ville gøre præcis dette kald til det
            # sidste der kunne fortsættes.
            #
            # `--color` er IKKE med her, selv om den første kørsel har den:
            # subkommandoen har sit eget flag-sæt og kender den ikke. Målt
            # 6/12-2026 mod codex-cli 0.166.0 — kaldet døde med «unexpected
            # argument '--color' found», exit 2, og det så ud som en agent-fejl.
            # Flag-kontrakten validerede kun `exec`-niveauet, så den var grøn
            # mens ruten var ubrugelig; den validerer nu begge niveauer.
            cmd = [executable, "exec", "resume", resumed,
                   "--json", "--output-last-message", output_path]
            cmd += reviewer_options or ["-c", f'sandbox_mode="{("workspace-write" if writes else "read-only")}"']
            if writes:
                git_env = _codex_git_env(provider, root, writes=True)
                if git_env:
                    cmd += ["-c", f"sandbox_workspace_write.writable_roots={json.dumps([git_env['GIT_DIR']])}"]
                    for key, val in git_env.items():
                        cmd += ["-c", f"shell_environment_policy.set.{key}={json.dumps(val)}"]
            if selected and selected != "default":
                cmd += ["--model", selected]
            return [*cmd, prompt]
        # (6/12-2026) `--ephemeral` er FJERNET fra første kørsel, ikke kun fra
        # genoptaget. Den sad her og gjorde præcis den første kørsel flygtig —
        # så der fandtes ingen session at genoptage i det øjeblik et run blev
        # afbrudt. Identiteten blev gemt, men pegede på en session der ikke
        # eksisterede bagefter. Resume-flaget alene var derfor virkningsløst:
        # fejlen lå i kørslen FØR den der skulle genoptages.
        # Prisen er at codex nu persisterer sessioner i brugerens hjemmemappe.
        # Det er betingelsen for at kunne genoptage, og den er bevidst.
        cmd = [executable, "exec", "--color", "never", "-C", root,
               "--json", "--output-last-message", output_path]
        cmd += reviewer_options or ["--sandbox", "workspace-write" if writes else "read-only"]
        if writes:
            git_env = _codex_git_env(provider, root, writes=True)
            if git_env:
                # Målt 3/12-2026: to mekanismer blokerede codex-commits i worktrees:
                # 1) codex' `workspace-write` gør `.git` read-only og den private gitdir ligger
                #    uden for worktree'et -> `sandbox_workspace_write.writable_roots` åbner kun
                #    den private gitdir, mens hovedrepoet og hovedrepoets `.git` forbliver RO.
                # 2) `~/.codex/config.toml` har `shell_environment_policy.inherit = "core"`, som
                #    stripper `GIT_*` fra parent-miljøet før shell-kald (målt 3/12-2026 mod
                #    codex-cli 0.166.0: med `Popen(env=...)` alene forsvandt `GIT_DIR`, og git
                #    fejlede på hovedrepoets read-only `worktrees/<asg>/index.lock`).
                #    `-c shell_environment_policy.set.<KEY>=...` injicerer variablerne EFTER
                #    inherit-filtreringen, uanset brugerens lokale config.toml.
                cmd += ["-c", f"sandbox_workspace_write.writable_roots={json.dumps([git_env['GIT_DIR']])}"]
                for key, val in git_env.items():
                    cmd += ["-c", f"shell_environment_policy.set.{key}={json.dumps(val)}"]
        if selected and selected != "default":
            cmd += ["--model", selected]
        return [*cmd, prompt]

    tools = _cli_tools_for_policy(policy)
    # (14/11-2026) `json` giver KUN slutresultatet. Værktøjskaldene sker inde i
    # subprocessen og forlod den aldrig, så `agent_tool_calls` var blind for
    # hele CLI-ruten. `stream-json` leverer `tool_use`-blokke; formen er målt
    # mod CLI 2.1.318, og flagkombinationen er afprøvet med de øvrige
    # sikkerhedsflag intakte.
    cmd = [executable, "--print", prompt, "--restricted",
           "--permission-prompts", "none", "--output-format", "stream-json",
           "--verbose", "--tools", tools]
    if resumed:
        # (6/12-2026) Native genoptag: `--resume <session-id>` (målt mod claude
        # 2.1.337). `--no-session-persistence` UDELADES her med vilje — den
        # ville gøre den fortsatte session flygtig og dermed gøre ENDNU et
        # genoptag umuligt. Netop den kombination var fase C's åbne divergens:
        # vi bad om persistens uden at give CLI'en lov til at persistere.
        cmd += ["--resume", resumed]
    if writes:
        cmd += ["--permission-mode", "acceptEdits",
                # (14/11-2026) `--tools` giver værktøjet, men ikke TILLADELSEN.
                # Med `--permission-prompts none` findes ingen godkendelsesflade,
                # så et Bash-kald der ikke står i CLI'ens egen sikre liste afvises
                # med «ingen godkendelsesflade». Målt: `echo READY` gik igennem,
                # `echo READY && python3 --version` blev nægtet — agenten kunne
                # derfor hverken køre vitest eller en sammensat kommando, og
                # afleverede uden at have målt noget (asg-17fb07b6bf1b4ea9).
                # `--allowedTools Bash` lukker den forskel; målt grøn bagefter.
                #
                # (18/11-2026) Flaget er ikke længere det der AFGØR sagen: målt
                # mod CLI 2.1.9 kører `echo X && python3 --version` også UDEN
                # `--allowedTools`, både med og uden `--restricted`, så længe
                # `Bash` står i `--tools`. Det afgørende er `--tools`: fjernes
                # `Bash` dér, afvises kaldet (`permission_denials` ikke-tom).
                # Flaget bliver stående — det er målt virksomt og harmløst — men
                # en fremtidig oprydning må ikke læse denne linje som om
                # `--tools` kan undvære `Bash`. Det kan den ikke.
                "--allowedTools", "Bash"]
    else:
        # (24/11-2026) Laesende ruter faar ogsaa Bash (se
        # `_cli_tools_for_policy`), men UDEN `acceptEdits` og uden
        # `--allowedTools Bash`. Skriveforbuddet baeres i stedet af `plan`,
        # som er den eneste af CLI'ens seks permission-modes der beskriver
        # "undersoeg, rediger ikke".
        #
        # Maalt 24/11-2026: `echo HELLO-FROM-BASH-42` kørte, og den bad om at
        # skrive /tmp/claude_plan_test.txt — filen fandtes ikke bagefter.
        # `permission_denials` var TOM, saa agenten afstod selv; den blev ikke
        # stoppet af en sandbox. Det er svagere end codex' `--sandbox
        # read-only`, og det er en bevidst afvejning: alternativet var en agent
        # der slet ikke kunne maale (asg-dc669ecaebd54825: «wt_bash findes
        # ikke her»; asg-f32b7d7f86a940fc: nul testkald).
        cmd += ["--permission-mode", "plan"]
    if selected and selected != "default":
        cmd += ["--model", selected]
    return cmd


def _cancelled(agent_id: str) -> bool:
    from core.runtime.db_agent_runtime import get_agent_registry_entry

    status = str((get_agent_registry_entry(agent_id) or {}).get("status") or "")
    if status in {"cancelled", "expired"}:
        return True
    from core.runtime.db_agent_wait import agent_parent_stopped
    return agent_parent_stopped(agent_id)   # workflow-cancel arves af kørende descendants


def _stop(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:  # processen var allerede vaek — intet at draebe
        return
    except Exception:  # processen kan allerede vaere vaek — kill er sidste forsog
        proc.kill()


def _claude_text(stdout: str) -> tuple[str, int, int]:
    """Læs CLI'ens stdout — både `stream-json` (én JSON pr. linje) og `json`.

    (14/11-2026) Funktionen hed det samme før, men antog ÉN JSON-blob. Da
    ``--output-format`` blev skiftet til ``stream-json`` for at få
    værktøjskaldene med, ville ``json.loads(stdout)`` fejle på flerlinjet
    output og gøre hele ruten død. Derfor læses begge former her, så et ældre
    kald (eller et test-fixture skrevet mod det gamle format) ikke brækker.

    Returnerer ``(tekst, input_tokens, output_tokens)``. Værktøjskaldene hentes
    separat med :func:`_claude_tool_calls` — de hører til bogføringen, ikke til
    leverancen.
    """
    parsed = _claude_parse(stdout)
    return parsed["text"], parsed["input_tokens"], parsed["output_tokens"]


_CODEX_TOOL_ITEM_TYPES = frozenset({
    "command_execution",
    "file_change",
    "mcp_tool_call",
    "dynamic_tool_call",
    "collab_tool_call",
    "collab_agent_tool_call",
    "web_search",
    "image_generation",
})


def _codex_tool_items(
    stdout: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | None:
    """Afsluttede værktøjs-items fra ``codex exec --json`` som (tool_uses, tool_results).

    ``None`` betyder «formatet blev ikke genkendt» — så kan versionens måleevne
    ikke bekræftes. Det er ikke det samme som «agenten kaldte intet».

    MÅLT 6/12-2026 mod installeret codex-cli 0.166.0: ``codex exec --json``
    udsender ``item.started``/``item.completed`` med ``item.type`` og ``item.id``.
    ``exit_code`` er ``null`` mens kaldet kører og et heltal når det er slut —
    ``null`` er altså IKKE 0. ``status`` kan være ``failed``/``declined`` selv
    når exit-koden er 0, så begge signaler skal med. Session-rollout-filerne
    bruger derimod ``response_item`` og er en anden strøm; dem tæller vi ikke.
    """
    så_vi_codex_event = False
    afsluttede: dict[str, dict[str, Any]] = {}
    for linje in stdout.splitlines():
        try:
            event = json.loads(linje)
        except (TypeError, ValueError):  # ikke-JSON-linje (Codex' egen stderr/log) — ikke et event
            continue
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            continue
        # (6/12-2026) ``thread.*`` og ``turn.*`` er lige så meget Codex' format
        # som ``item.*`` — de står alle i den målte capture (thread.started,
        # turn.started, turn.completed). Blev kun ``item.*`` talt, blev en ægte
        # Codex-strøm uden værktøjskald meldt som «formatet blev ikke genkendt»:
        # en tur der faktisk kørte blev kaldt umålbar, og dens nul blev kastet
        # væk i stedet for at stå som målt nul.
        if not event["type"].startswith(("item.", "thread.", "turn.")):
            continue
        så_vi_codex_event = True
        if not event["type"].startswith("item."):
            continue
        if event["type"] != "item.completed":
            continue
        item = event.get("item")
        if not isinstance(item, dict) or item.get("type") not in _CODEX_TOOL_ITEM_TYPES:
            continue
        item_id = str(item.get("id") or "")
        if item_id:
            afsluttede[item_id] = item
    if not så_vi_codex_event:
        return None
    tool_uses: list[dict[str, Any]] = []
    tool_results: list[dict[str, Any]] = []
    for item_id, item in afsluttede.items():
        argument = item.get("command") or item.get("path") or item.get("query") or ""
        tool_uses.append({
            "id": item_id,
            "name": str(item.get("type") or ""),
            "input": {"command": argument} if argument else {},
        })
        kode = item.get("exit_code")
        status = str(item.get("status") or "")
        # ``is_error`` er adapterens DOM — og den må kun sættes når der faktisk
        # er evidens. ``exit_code: null`` betyder «koden er ikke sat», ikke
        # «nul». Før 6/12-2026 blev det til ``False``, og et item uden positiv
        # evidens blev dermed bogført som observeret succes. ``None`` bevarer
        # forskellen og lader klassifikatoren afgøre ud fra payloaden.
        # (Review 6/12-2026: dette var resthullet, ikke klassifikatoren.)
        if isinstance(kode, int) and not isinstance(kode, bool) and kode != 0:
            fejl: bool | None = True
        elif status in {"failed", "declined"}:
            fejl = True
        elif isinstance(kode, int) and not isinstance(kode, bool) and kode == 0:
            fejl = False
        else:
            fejl = None
        preview = str(item.get("aggregated_output") or "")
        if fejl and not preview:
            preview = f"{status or 'fejl'}: exit {kode if kode is not None else 'ukendt'}"
        # Den STRUKTUREREDE udfaldspayload følger med, så klassifikatoren ser
        # exit-kode og status — ikke kun den trunkerede tekst. ``preview`` er
        # til mennesker; ``outcome`` er til dommen.
        tool_results.append({
            "tool_use_id": item_id,
            "preview": preview[:400],
            "content": preview,
            "is_error": fejl,
            "outcome": {
                "exit_code": kode,
                "status": status,
                "timed_out": bool(item.get("timed_out")),
            },
        })
    return tool_uses, tool_results


def _codex_terminal_failure(stdout: str) -> str | None:
    """Terminal fejl i ``codex exec --json``, eller ``None``.

    Exit-koden alene er ikke nok. Codex kan afslutte processen med 0 mens turen
    er fejlet i strømmen — det er formen i de offentlige rapporter
    openai/codex#15536 og #63227. De er hypoteser, ikke målt her; grenen fyrer
    derfor kun hvis hændelsen faktisk optræder, og gør den det, er en fejlet tur
    bedre end en tavs «completed».

    ``turn.failed`` er turens egen slutning med fejl og er derfor terminal i sig
    selv. En ``error``-hændelse er det IKKE: den kan være midlertidig og blive
    indhentet, og så er turen leveret alligevel. Den tælles kun som terminal når
    ``turn.completed`` ikke kom efter fejlen. En manglende afslutning er
    også en uafsluttet tur selv uden en eksplicit error-hændelse.
    ``turn.completed`` er målt i den ægte capture; ``turn.failed`` er Codex'
    dokumenterede modstykke, ikke lokalt optaget.
    """
    så_vi_completed = False
    fejl_på_vejen: list[str] = []
    for linje in stdout.splitlines():
        try:
            event = json.loads(linje)
        except (TypeError, ValueError):  # ikke-JSON er Codex' egen stderr/log, ikke et event
            continue
        if not isinstance(event, dict):
            continue
        slags = event.get("type")
        if slags == "turn.started":
            så_vi_completed = False
            continue
        if slags == "turn.completed":
            så_vi_completed = True
            fejl_på_vejen.clear()
            continue
        if slags not in {"turn.failed", "error"}:
            continue
        fejl = event.get("error")
        besked = ""
        if isinstance(fejl, dict):
            besked = str(fejl.get("message") or fejl.get("type") or "")
        elif fejl:
            besked = str(fejl)
        if not besked:
            besked = str(event.get("message") or "")
        tekst = f"{slags}: {besked[:300]}" if besked else str(slags)
        if slags == "turn.failed":
            return tekst
        så_vi_completed = False
        fejl_på_vejen.append(tekst)
    if fejl_på_vejen and not så_vi_completed:
        return f"uafsluttet tur — {fejl_på_vejen[0]}"
    if not så_vi_completed:
        return "uafsluttet tur — mangler turn.completed"
    return None


def _codex_session_id(stdout: str) -> str:
    """Codex' egen tråd-identitet fra ``thread.started``, eller ``""``.

    ``thread_id`` er feltet i OpenAI's ``codex-rs/exec/src/exec_events.rs``
    (DOKUMENTERET af producenten — ingen ægte capture med ``thread.started``
    findes i repoet, så formen er ikke live-verificeret her). Uden den kan
    ``codex exec resume`` ikke bruges, og så har recovery-ruten intet at
    genoptage til.

    ``_codex_tool_items`` returnerer et tuple af kald og resultater, så
    identiteten har sin egen læser i stedet for at ændre den returform.
    """
    for linje in stdout.splitlines():
        try:
            event = json.loads(linje)
        except (TypeError, ValueError):  # ikke-JSON er Codex' egen stderr/log, ikke et event
            continue
        if not isinstance(event, dict) or event.get("type") != "thread.started":
            continue
        # Den dokumenterede form er ``{"type": "thread.started", "thread_id": …}``.
        # ``thread``-indpakningen læses også: Codex har pakket item-data før, og
        # en anden indpakning må ikke gøre identiteten usynlig. Begge veje er
        # billige, og en tom streng er stadig «ikke fundet».
        kilder = [event]
        indpakket = event.get("thread")
        if isinstance(indpakket, dict):
            kilder.append(indpakket)
        for kilde in kilder:
            vaerdi = str(kilde.get("thread_id") or "").strip()
            if vaerdi:
                return vaerdi
    return ""


def _codex_tool_calls(stdout: str) -> int | None:
    """Tæl afsluttede værktøjs-items fra ``codex exec --json``.

    Codex 0.166.0 udsender samme kald som både ``item.started`` og
    ``item.completed``. Kun sidstnævnte tælles, og item-id'et deduplikeres.
    Hvis der slet ikke findes Codex JSON-events, kan versionens måleevne ikke
    bekræftes; ``None`` bevarer forskellen på "ikke målt" og "målt nul".
    """
    items = _codex_tool_items(stdout)
    return None if items is None else len(items[0])


def _claude_parse(stdout: str) -> dict[str, Any]:
    """Normalisér CLI-output til tekst, tokens og værktøjskald.

    Bruger ``result``-hændelsens ``result``-felt som leverance når det findes —
    det er den samlede sluttekst — og falder tilbage til assistant-blokkenes
    tekst. Kaster hvis outputtet hverken er JSON eller stream-json, for et tomt
    svar der ser ud som succes er den fejl funktionen findes for at undgå.
    """
    from core.tools.claude_dispatch.stream import parse_stream_line
    from core.services.agent_cli_claude_result import terminal_failure

    tekst = ""
    input_tokens = 0
    output_tokens = 0
    cost = 0.0
    session_id = ""
    tool_uses: list[dict[str, Any]] = []
    tool_results: list[dict[str, Any]] = []
    så_vi_json = False

    # Form 1: én JSON-blob (det gamle `--output-format json`).
    try:
        blob = json.loads(stdout)
    except ValueError:
        blob = None
    if isinstance(blob, dict):
        så_vi_json = True
        tekst = str(blob.get("result") or "").strip()
        session_id = str(blob.get("session_id") or "")
        usage = blob.get("usage") or {}
        input_tokens = int(usage.get("input_tokens") or 0)
        output_tokens = int(usage.get("output_tokens") or 0)
        cost = float(blob.get("total_cost_usd") or 0.0)
        # En fejlblob er gyldig JSON. Uden dette tjek ville en CLI-fejl blive
        # returneret som en leverance — tavshed af den værste slags.
        failure = terminal_failure(blob)
        if failure:
            raise CliBackendError(f"claude-cli rapporterede en fejl: {failure}")
    else:
        # Form 2: stream-json — én hændelse pr. linje.
        assistant_tekst: list[str] = []
        så_vi_result = False
        for linje in stdout.splitlines():
            ev = parse_stream_line(linje)
            if ev is None:
                continue
            så_vi_json = True
            # (6/12-2026) Claudes session-identitet står i ``system/init`` og
            # gentages i ``result`` (dokumenteret af Anthropic, ikke lokalt
            # optaget). Første forekomst vinder. Uden den kan ``--resume`` ikke
            # bruges, og så har recovery intet at genoptage til.
            if not session_id and isinstance(ev.raw, dict):
                session_id = str(ev.raw.get("session_id") or "")
            tool_uses.extend(ev.tool_uses)
            tool_results.extend(ev.tool_results)
            if ev.kind == "assistant" and ev.text:
                assistant_tekst.append(ev.text)
            elif ev.kind == "result":
                så_vi_result = True
                raw = ev.raw or {}
                tekst = str(raw.get("result") or "").strip()
                usage = raw.get("usage") or {}
                input_tokens = int(usage.get("input_tokens") or 0)
                output_tokens = int(usage.get("output_tokens") or 0)
                cost = float(raw.get("total_cost_usd") or 0.0)
                failure = terminal_failure(raw)
                if failure:
                    raise CliBackendError(f"claude-cli rapporterede en fejl: {failure}")
        # (6/12-2026) En stream uden ``result``-hændelse er en AFBRUDT tur, ikke
        # en leverance. Uden dette tjek faldt vi tilbage til assistant-blokkene
        # og returnerede en halv sætning som «completed» — den tavshed
        # funktionen findes for at undgaa. ``result`` er den samlede sluttekst;
        # kun CLI'en selv kan afslutte en stream uden den, og det gør den naar
        # den dør midt i turen.
        if not så_vi_result:
            raise CliBackendError(
                "claude-cli-strømmen sluttede uden en result-hændelse — "
                "svaret er ufuldstændigt, ikke en leverance"
            )
        if not tekst and assistant_tekst:
            tekst = "\n".join(assistant_tekst).strip()

    if not så_vi_json:
        raise CliBackendError("Claude CLI gav hverken JSON eller stream-json")
    return {
        "text": tekst,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost,
        "session_id": session_id,
        "tool_uses": tool_uses,
        "tool_results": tool_results,
    }


def _bogfoer_cli_vaerktoejskald(
    agent: dict[str, Any],
    run_id: str,
    tool_uses: list[dict[str, Any]],
    tool_results: list[dict[str, Any]],
) -> int:
    """Skriv CLI-agentens værktøjskald til ``agent_tool_calls``. Returnerer antallet.

    (14/11-2026) `create_agent_tool_call` havde NUL kaldere for denne rute: hele
    CLI-vejen kørte uden spor. Målt 13/11-2026 kørte to agenter gennem
    ``claude-cli`` med 10.161 og 22.030 output-tokens, læste filer og kørte
    grep — og efterlod nul rækker. Den tomme tabel blev derefter læst som
    «agenten kan ikke kalde værktøjer», hvilket var en målefejl, ikke et fund.

    Kald og resultat parres på ``tool_use_id``, så ``status`` og
    ``result_preview`` beskriver det der faktisk skete. Fail-safe: en fejl her
    må ikke kunne vælte barnets tur — men den tier heller ikke i loggen.
    """
    if not tool_uses:
        return 0
    aid = str(agent.get("agent_id") or "")
    resultat_for: dict[str, dict[str, Any]] = {
        str(r.get("tool_use_id") or ""): r for r in tool_results
    }
    skrevet = 0
    for kall in tool_uses:
        tc_id = str(kall.get("id") or "")
        if not tc_id:
            continue
        # ``None`` = der kom INTET resultat tilbage for dette kald. Det er ikke
        # det samme som et resultat uden fejl: et kald der aldrig fik svar er
        # ``unknown``, ikke ``ok``. Før 6/12-2026 blev begge dele skrevet som
        # ``ok``, fordi ``{}.get("is_error")`` er falsy — manglende evidens så
        # ud som observeret succes.
        svar = resultat_for.get(tc_id)
        try:
            from core.runtime.db import create_agent_tool_call
            from core.services.tool_call_outcome import classify

            create_agent_tool_call(
                tool_call_id=tc_id,
                run_id=str(run_id or ""),
                agent_id=aid,
                tool_name=str(kall.get("name") or ""),
                arguments_json=json.dumps(
                    kall.get("input") or {}, ensure_ascii=False
                )[:4000],
                result_preview=str((svar or {}).get("preview") or "")[:400],
                status=classify(
                    (svar or {}).get("outcome") or (svar or {}).get("preview"),
                    is_error=None if svar is None else (svar or {}).get("is_error"),
                ),
                finished_at=datetime.now(UTC).isoformat(),
            )
            skrevet += 1
        except Exception:
            logger.debug("kunne ikke bogfoere CLI-vaerktoejskald", exc_info=True)
    return skrevet


def _expired_error(code: str) -> CliBackendError:
    """``write_denial``-koden som CLI-fejl. Fristen faar samme etiket som loekkens deadline-stop."""
    if code == "LEASE_LOST":
        return CliBackendError("CLI-attemptet har tabt sin assignment-lease",
                               error_code="LEASE_LOST", error_phase="lease", provider_status="rejected")
    return CliBackendError("CLI-attemptet har overskredet assignmentets deadline",
                           error_code="AGENT_BUDGET_EXHAUSTED", error_phase="capacity",
                           provider_status="rejected")


def _validate_cli_lease(assignment_id: str) -> dict[str, Any] | None:
    """Reject stale or mismatched authority before preparing a child process.

    This is the admission check; a running process is fenced in ``run_task_cli``.
    Legacy callers without a lease retain their existing contract.
    """
    from core.runtime.db_agent_lease import current_lease, write_denial

    lease = current_lease()
    if lease is not None and (
        not lease.get("current") or lease.get("assignment_id") != assignment_id
    ):
        raise CliBackendError(
            "CLI-processen må ikke starte med en tabt eller forkert assignment-lease",
            error_code="LEASE_LOST", error_phase="lease", provider_status="rejected",
        )
    denial = write_denial()
    if denial:
        raise _expired_error(denial)
    return lease


def run_task_cli(*, agent: dict[str, Any], prompt: str, run_id: str,
                 timeout_s: float = 45 * 60.0) -> dict[str, Any]:
    """Koer den valgte CLI én gang og returner agent-runtimens resultatform."""
    provider = str(agent.get("provider") or "")
    model = str(agent.get("model") or "default")
    executable = resolve_executable(provider)
    if not executable:
        raise CliBackendError(f"{provider} executable mangler")
    try:
        reason = admission_reason(provider, model)
    except TypeError:
        # Test-mocks binder ofte et ét-argument lambda (samme grund som i
        # agent_model_policy): fald tilbage til provider-only.
        reason = admission_reason(provider)
    if reason:
        is_quota = reason.startswith("quota:")
        raise CliBackendError(
            f"{provider} preflight afviste dispatch: {reason}",
            error_code="CLI_QUOTA_BLOCKED" if is_quota else "CLI_PREFLIGHT_REJECTED",
            error_phase="preflight",
            provider_status="quota_blocked" if is_quota else "rejected",
        )

    assignment = _assignment(str(agent.get("agent_id") or ""))
    assignment_id = str(assignment.get("assignment_id") or assignment.get("id") or "")
    _lease_nu = _validate_cli_lease(assignment_id)
    root, writes = _working_root(agent, assignment)
    # Policyen sendes videre, ikke kun `writes`: `_cli_tools_for_policy` skal
    # kunne skelne de laesende policies fra hinanden. Foer 10/11-2026 var
    # `default_tool_policy` død kode her, og tabellen loej begge veje.
    policy = str(agent.get("tool_policy") or "")
    # (6/12-2026) Native genoptag. Assignmentet kan have en native session fra
    # en TIDLIGERE kørsel — samme assignment, nyt run_id — og opslaget sker
    # derfor på assignmentet, ikke på dette run. Findes ingen binding, starter
    # kørslen en frisk session præcis som før; resume er en fortsættelse af
    # noget der faktisk findes, ikke en antagelse om at der gør.
    #
    # (6/12-2026) Opslaget blev erstattet af en DOM. Et opslag svarer «hvilken
    # binding findes der», ikke «må jeg bruge den»: en binding skrevet i et
    # worktree der er væk, eller en session et nyere run ejer, blev tidligere
    # genoptaget uden videre. Dommen afviser de tre former, og grunden bæres ud
    # i resultatet — en frisk session er rigtig, men et run der tavst starter
    # forfra ser ud som et run der fortsatte.
    from core.services.agentic_checkpoints import cli_resume_decision

    resume_decision = cli_resume_decision(
        assignment_id,
        provider=provider,
        root=root,
        fencing_token=int(_lease_nu["token"]) if _lease_nu else None,
    )
    # (6/12-2026) Dommen styrer EKSEKVERINGEN, ikke bare et felt i resultatet.
    # Før kørte ruten friskt videre i både ``refuse`` og ``insufficient`` og
    # satte en note bagefter — så et run der tavst startede forfra så ud som et
    # run der fortsatte, og et afvist genoptag blev til en hemmelig frisk
    # session. Nu er hvert udfald en handling:
    #
    #   resume       -> genoptag den verificerede native session
    #   refuse       -> stop; konflikten kræver en afgørelse, ikke et gæt
    #   insufficient -> checkpoint-recovery under et gyldigt mandat
    #   fresh        -> ny session, præcis som før
    dom = str(resume_decision.get("decision") or "fresh")
    grund = str(resume_decision.get("reason") or "")
    resume_id = ""
    recovery_section = ""
    recovery_fra = ""
    if dom == "resume":
        resume_id = str(resume_decision.get("session_id") or "")
    elif dom == "refuse":
        raise CliBackendError(
            f"{provider}: genoptag afvist ({grund}) — en frisk session ville se ud "
            "som en fortsættelse af noget der ikke blev genoptaget",
            error_code="CLI_RESUME_CONFLICT", error_phase="recovery",
            provider_status="rejected",
        )
    elif dom == "insufficient":
        from core.services.agentic_checkpoints import cli_checkpoint_recovery

        recovery = cli_checkpoint_recovery(assignment_id, provider=provider)
        if not recovery.get("available"):
            raise CliBackendError(
                f"{provider}: genoptag kunne hverken bevises eller afvises ({grund}), og "
                f"der findes ingen checkpoint at genoptage fra ({recovery.get('reason')}) "
                "— runnet må ikke starte forfra i det stille",
                error_code="CLI_RESUME_UNRECOVERABLE", error_phase="recovery",
                provider_status="rejected",
            )
        recovery_section = str(recovery.get("prompt_section") or "")
        recovery_fra = str(recovery.get("checkpoint_run_id") or "")
    prompt_tekst = _prompt(prompt, writes=writes, provider=provider)
    if recovery_section:
        # Recovery er en fortsættelse UDEN en native session: den durable
        # tilstand lægges foran opgaven, så CLI'en ved hvad der allerede skete.
        prompt_tekst = f"{recovery_section}\n\n{prompt_tekst}"
    # Preparation/recovery may outlive the lease; recheck before allocating or spawning.
    _validate_cli_lease(assignment_id)
    fd, output_path = tempfile.mkstemp(prefix="jarvis-task-cli-", suffix=".txt")
    os.close(fd)
    reviewer_scratch = None
    try:
        if provider == "codex-cli" and not writes and agent.get("role") == "reviewer":
            reviewer_scratch = tempfile.TemporaryDirectory(prefix="jarvis-review-", ignore_cleanup_errors=True)
            prompt_tekst += "\nDu må køre tests og skrive midlertidige filer i TMPDIR; repository'et er read-only."
        cmd = _command(provider, executable, model, root, prompt_tekst,
                       policy=policy, output_path=output_path, resume_id=resume_id,
                       reviewer_temp=reviewer_scratch.name if reviewer_scratch else "")
        # (24/11-2026) `stdin=DEVNULL` er ikke kosmetik. Uden den arver CLI'en
        # runtime-processens stdin, som ikke er en TTY. `codex exec` læser da
        # videre fra stdin og hænger til tidsloftet — målt: 25 s hæng og
        # «Reading additional input from stdin...» på stderr, mens den samme
        # kommando med `< /dev/null` svarede med det samme. Prompten gives som
        # argv, så CLI'en har intet at læse på stdin.
        proc = subprocess.Popen(
            cmd, cwd=root, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, start_new_session=True,
            env={**_claude_spawn_env(provider),
                 **_codex_git_env(provider, root, writes=writes),
                 **_identitet_til_barn()},
        )
    except BaseException:
        if reviewer_scratch:
            reviewer_scratch.cleanup()
        try:
            os.unlink(output_path)
        except OSError:  # temp-filen kan allerede vaere fjernet - oprydning er bedst-effort
            pass
        raise
    stdout = stderr = ""
    try:
        # (6/12-2026) Her stod en ``communicate()``-løkke. Den frigør først
        # stdout når processen er død, så en session-identitet der ankom i
        # strømmens anden linje kunne først læses bagefter — og netop i den
        # afbrydelse hvor recovery har brug for den, var den tabt. Strømmen
        # læser nu linje for linje, kalder ``_gem_session`` med det samme og
        # læser stderr i sin egen tråd, så et fyldt rør ikke kan låse.
        from core.services.agentic_checkpoints import bind_cli_session
        from core.services.cli_stream import stream_process

        # (6/12-2026) Bindingen fenc'es af den AUTORITATIVE lease, ikke af en
        # lokal noegle. Foer stod her ``run_id#pid#monotonic_ns()``: en noegle
        # ruten selv opfandt, som hverken kendte assignmentet eller det
        # stigende fencing-token. To systemer afgjorde dermed uafhaengigt hvem
        # der ejede et run. ``agent_lease_scope`` holder allerede leasen mens
        # denne blok koerer (agent_runtime_spawn kalder ruteren indeni den), saa
        # tokenet findes her. Uden et assignment (legacy-rute) findes ingen
        # autoritativ lease, og foerst DER falder vi tilbage til den lokale.
        from core.runtime.db_agent_lease import current_lease

        autoritativ = current_lease()
        fencing_token: int | None = None
        if autoritativ is not None:
            fencing_token = int(autoritativ["token"])
            lease = f"{autoritativ['assignment_id']}#{fencing_token}"
            if not autoritativ["current"]:
                # Leasen er tabt: en anden kørsel ejer assignmentet nu. Så må
                # dette run ikke skrive en binding der peger på dets session.
                raise CliBackendError(
                    f"{provider}: leasen for {autoritativ['assignment_id']} er ikke længere "
                    "gældende — runnet må ikke binde en session"
                )
        else:
            lease = f"{run_id}#{os.getpid()}#{time.monotonic_ns()}"
        lease_started_at = datetime.now(UTC).isoformat()

        def _gem_session(fundet: str) -> bool:
            # Persistér i det øjeblik identiteten er læst. Bindes den først når
            # opgaven er slut, findes den ikke når processen dør undervejs.
            # ``assignment_id`` følger med, så et GENOPTAG — som har et nyt
            # run_id — kan finde identiteten igen.
            return bind_cli_session(
                run_id, provider=provider, session_id=fundet, root=root,
                lease=lease, lease_started_at=lease_started_at,
                fencing_token=fencing_token, assignment_id=assignment_id,
            )

        from core.runtime.db_agent_lease import write_denial

        denied: list[str] = []

        def _skal_stoppes() -> bool:
            code = write_denial()
            if code:
                denied.append(code)
                return True
            return _cancelled(str(agent.get("agent_id") or ""))

        strøm = stream_process(
            proc,
            provider=provider,
            on_session=_gem_session,
            timeout_s=timeout_s,
            cancelled=_skal_stoppes,
        )
        stdout, stderr = str(strøm["stdout"]), str(strøm["stderr"])
        # (6/12-2026) Skrivesiden for arbejdscheckpointet. Læsesiden
        # (``cli_checkpoint_recovery``) har kunnet finde et durable spor siden
        # tidligere i dag, men CLI-ruten skrev aldrig et — så et ``insufficient``
        # genoptag endte i ``no_checkpoint`` og et stop. Sporet skrives her, i
        # de grene hvor runnet IKKE bliver færdigt, fordi det er præcis dér et
        # genoptag har brug for tilstanden.
        def _abort(grund: str) -> None:
            _skriv_abort_checkpoint(
                provider=provider,
                run_id=run_id,
                assignment_id=assignment_id,
                model=model,
                mandate=prompt,
                root=root,
                writes=writes,
                stdout=stdout,
                session_id=str(strøm.get("session_id") or ""),
                grund=grund,
            )

        if denied:
            # Draeb FOER checkpointet, og draeb hele gruppen ogsaa naar lederen allerede er
            # afsluttet (``_stop`` springer over da, og et baggrundsbarn ville skrive videre).
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:  # hele gruppen var allerede vaek
                logger.debug("cli-gruppen %s var allerede vaek", proc.pid)
            proc.wait(timeout=10)
            _abort(denied[0].lower())
            raise _expired_error(denied[0])
        if strøm["cancelled"]:
            _abort("cancelled")
            _stop(proc)
            proc.wait(timeout=10)
            raise CliBackendError("Task blev afbrudt")
        if strøm["timed_out"]:
            _abort("timed_out")
            _stop(proc)
            proc.wait(timeout=10)
            raise CliBackendError(f"{provider} overskred tidsloftet")
        if strøm.get("still_running"):
            # (6/12-2026) Røret lukkede, men processen lever. Uden dette blev en
            # ``None``-returnkode tolket som en fejlet kørsel, og et run der
            # stadig skrev blev frigivet som afsluttet.
            _abort("still_running")
            _stop(proc)
            raise CliBackendError(
                f"{provider} lukkede sit stdout-roer men koerer stadig — runnet er ikke afsluttet"
            )
        if proc.returncode != 0:
            _abort(f"exit_{proc.returncode}")
            err = _cli_failure(provider, proc.returncode, stdout, stderr)
            if err.error_code == "CLI_QUOTA_EXHAUSTED":
                _invalidate_quota_cache(provider)
            raise err
        # (6/12-2026) Hver rute bærer sin EGEN native session-identitet ud, så
        # et afbrudt run kan genoptages i stedet for at starte forfra. Kilden er
        # forskellig pr. CLI (Codex: thread.started.thread_id, Claude:
        # session_id, AGY: init.conversation_id) og læses derfor i hver gren.
        # Streamen fandt den allerede i den linje der bar den, og den er
        # udgangspunktet her; grenene nedenfor må gerne bekræfte den.
        session_id = str(strøm.get("session_id") or "")
        if provider == "claude-cli":
            try:
                parsed = _claude_parse(stdout)
            except CliBackendError as exc:
                _abort("terminal_failure")
                if _is_quota_failure_text(f"{exc} {stderr}"):
                    _invalidate_quota_cache(provider)
                    raise CliBackendError(
                        str(exc),
                        error_code="CLI_QUOTA_EXHAUSTED",
                        error_phase="provider",
                        provider_status="quota_exhausted",
                    ) from exc
                raise
            text = parsed["text"]
            input_tokens = parsed["input_tokens"]
            output_tokens = parsed["output_tokens"]
            session_id = str(parsed.get("session_id") or "")
            # (14/11-2026) Kaldene bogføres HER, fordi de kun findes i denne
            # proces' stdout. Uden dette stod `agent_tool_calls` tom for hele
            # CLI-ruten, og tomheden blev læst som «agenten kalder intet».
            _bogfoer_cli_vaerktoejskald(
                agent, run_id, parsed["tool_uses"], parsed["tool_results"]
            )
            cli_tool_calls = len(parsed["tool_uses"])
        elif provider == "agy-cli":
            from core.services.agent_cli_agy import AgyOutputError, parse_stream

            try:
                parsed = parse_stream(stdout, conversation_hint=run_id)
            except AgyOutputError as exc:
                _abort("terminal_failure")
                # CLI'ens egen forklaring (fx en afvist tilladelse) står paa stderr, ikke i strømmen.
                detail = (stderr or "").strip()[-300:]
                msg = f"agy-cli: {exc}" + (f" — {detail}" if detail else "")
                if _is_quota_failure_text(msg):
                    _invalidate_quota_cache(provider)
                    raise CliBackendError(
                        msg,
                        error_code="CLI_QUOTA_EXHAUSTED",
                        error_phase="provider",
                        provider_status="quota_exhausted",
                    ) from exc
                raise CliBackendError(msg) from exc
            text = parsed["text"]
            input_tokens = parsed["input_tokens"]
            output_tokens = parsed["output_tokens"]
            session_id = str(parsed.get("session_id") or "")
            _bogfoer_cli_vaerktoejskald(agent, run_id, parsed["tool_uses"], parsed["tool_results"])
            cli_tool_calls = len(parsed["tool_uses"])
        else:
            # (6/12-2026) Exit-koden er tjekket ovenfor, men den er ikke nok:
            # Codex kan afslutte processen med 0 mens turen er fejlet i strømmen.
            # Uden dette tjek blev en fejlet tur returneret som ``completed``.
            terminal = _codex_terminal_failure(stdout)
            if terminal:
                _abort("terminal_failure")
                detail = (stderr or "").strip()[-300:]
                msg = (
                    f"{provider} afsluttede turen med en fejl: {terminal}"
                    + (f" — {detail}" if detail else "")
                )
                if _is_quota_failure_text(msg):
                    _invalidate_quota_cache(provider)
                    raise CliBackendError(
                        msg,
                        error_code="CLI_QUOTA_EXHAUSTED",
                        error_phase="provider",
                        provider_status="quota_exhausted",
                    )
                raise CliBackendError(msg)
            try:
                text = Path(output_path).read_text(encoding="utf-8").strip()
            except (OSError, UnicodeError) as exc:
                _abort("no_delivery")
                raise CliBackendError(
                    f"{provider}: slutfil kunne ikke læses ({type(exc).__name__})"
                ) from exc
            input_tokens = max(1, len(prompt) // 4)
            output_tokens = max(1, len(text) // 4)
            # (6/12-2026) Codex-ruten var den ENESTE af de tre der ikke bogførte
            # sine værktøjskald: den gemte kun et antal, så `agent_tool_calls` var
            # tom for hele ruten — samme målefejl Claude-vejen havde indtil 14/11,
            # hvor tomheden blev læst som «agenten kalder intet».
            codex_items = _codex_tool_items(stdout)
            session_id = _codex_session_id(stdout)
            if codex_items is not None:
                # (6/12-2026) Codex' item-id'er er sekventielle PER RUN («item_0»,
                # «item_1» — målt mod codex-cli 0.166.0), mens
                # `agent_tool_calls.tool_call_id` er en GLOBAL primærnøgle med
                # upsert-semantik. Skrives det rå id, rammer to runs samme nøgle,
                # og den anden runs status/resultat overskriver den førstes række,
                # som beholder sit run_id og dermed påstår at tilhøre et run hvis
                # kald det ikke beskriver. Prefix med run_id gør nøglen unik; de
                # to andre backends har allerede globalt unikke id'er.
                uses, results = codex_items
                _bogfoer_cli_vaerktoejskald(
                    agent,
                    run_id,
                    [{**u, "id": f"{run_id}:{u['id']}"} for u in uses],
                    [{**r, "tool_use_id": f"{run_id}:{r['tool_use_id']}"}
                     for r in results],
                )
            cli_tool_calls = None if codex_items is None else len(codex_items[0])
        if not text:
            _skriv_abort_checkpoint(
                provider=provider, run_id=run_id, assignment_id=assignment_id,
                model=model, mandate=prompt, root=root, writes=writes,
                stdout=stdout, session_id=session_id, grund="no_delivery",
            )
            raise CliBackendError(f"{provider} returnerede ingen leverance")
        result = {
            "status": "completed", "text": text, "provider": provider, "model": model,
            "execution_mode": "task-cli-backend", "source": "Task.model",
            "input_tokens": input_tokens, "output_tokens": output_tokens, "cost_usd": 0.0,
            "run_id": run_id,
        }
        if resume_id:
            # Et genoptag er en anden slags kørsel end en frisk: konteksten kom
            # fra en tidligere native session. Det skal kunne ses bagefter —
            # ellers kan ingen afgøre om et svar byggede på noget der skete før.
            result["resumed_from_session"] = resume_id
        elif recovery_fra:
            # (6/12-2026) Recovery er heller ikke en frisk kørsel: konteksten
            # kom fra en durable runde-checkpoint, ikke fra CLI'ens egen
            # session. Det skal kunne ses, så ingen bagefter tror svaret byggede
            # på en native fortsættelse der aldrig fandt sted.
            result["recovered_from_checkpoint"] = recovery_fra
        # Et fraværende felt betyder "ikke målt" for fitness-porten. Den
        # fortolker et tilstedeværende null som nul, så None må ikke serialiseres.
        if cli_tool_calls is not None:
            result["total_tool_calls"] = cli_tool_calls
        # Samme regel for session-identiteten: et fravær er «ikke fundet», ikke
        # en målt tom identitet. Findes den, følger den med ud af adapteren, så
        # et afbrudt run kan genoptages i stedet for at starte forfra.
        # (6/12-2026) Identiteten kan være læst uden at være gemt. Skete det, må
        # resultatet ikke se ud som om runnet kan genoptages: recovery ville så
        # lede efter en session der kun findes i denne proces' hukommelse.
        # Streamen fandt identiteten i den linje der bar den; grenene ovenfor må
        # gerne have fundet en anden form. Kan den ikke gemmes nu heller, bæres
        # fejlen ud i stedet for at blive skjult.
        if session_id and not strøm.get("session_persisted"):
            try:
                if bind_cli_session(
                    run_id, provider=provider, session_id=session_id, root=root,
                    lease=lease, lease_started_at=lease_started_at,
                ):
                    strøm["session_persisted"] = True
            except Exception:
                logger.warning("kunne ikke gemme CLI-session efter koersel", exc_info=True)
        if session_id:
            result["session_id"] = session_id
            if not strøm.get("session_persisted"):
                result["session_persisted"] = False
        # (6/12-2026) Fase E: blev opgaven LØST, ikke bare afsluttet?
        #
        # `status: completed` beskriver PROCESSEN — at den sluttede med en
        # tekst. Det er ikke det samme som at mandatet blev opfyldt, og indtil
        # nu var det den eneste dom ruten afgav. Dommen her bygger på mandatet
        # og den målte evidens; agentens egen tekst følger med som en PÅSTAND
        # dommeren ikke må bygge på.
        #
        # Betingelsen er assignmentet, ikke en indstilling: en leverance kan
        # kun vurderes imod en opgave, og uden et assignment findes der ingen
        # at måle imod. I drift findes det altid — `_assignment` kaster når
        # der ikke er et aktivt Task-assignment — så dommen kører på hver
        # rigtig kørsel. Et kald uden assignment er en legacy- eller testrute,
        # hvor et modelkald ikke ville dømme noget imod noget.
        #
        # Fejler dommeren, bliver feltet `unverifiable` — ikke `solved` og
        # ikke et fravær. Et run uden dom må ikke se ud som et godkendt run.
        if assignment_id:
            try:
                from core.services.delivery_verdict import delivery_verdict_for_cli_run

                _uses, _results, _spor_laest = _spor_fra_stdout(provider, stdout)
                _filer, _filer_maalt = _changed_files(root, writes=writes)
                _dom = delivery_verdict_for_cli_run(
                    mandate=prompt,
                    provider=provider,
                    model=model,
                    delivery_text=text,
                    tool_uses=_uses,
                    tool_results=_results,
                    stream_parsed=_spor_laest,
                    changed_files=_filer,
                    files_measured=_filer_maalt,
                    root=root,
                )
                result["delivery_verdict"] = str(_dom.get("verdict") or "unverifiable")
                # (6/12-2026) Dommen bærer den HANDLING den medfører. Uden den
                # er dommen et felt på et run der går videre uanset hvad —
                # samme fejlform som `resume_deferred` var. Handlingen udføres
                # ikke her: Jarvis er den endelige faglige beslutningstager,
                # og run-closure/læseren skal kunne se hvad dommen kræver.
                result["delivery_action"] = str(_dom.get("action") or "investigate")
                if _dom.get("reason"):
                    result["delivery_reason"] = str(_dom["reason"])[:200]
                # (6/12-2026) Grundlaget dommen byggede på følger med dommen.
                # Uden det kan en dom hverken efterprøves eller revideres
                # bagefter — se `durabel_evidens`.
                if isinstance(_dom.get("evidence"), dict):
                    result["delivery_evidence"] = _dom["evidence"]
            except Exception:
                logger.warning(
                    "leverance-dommeren fejlede for run %s — dommen er ikke afgivet",
                    run_id, exc_info=True,
                )
                result["delivery_verdict"] = "unverifiable"
                result["delivery_action"] = "investigate"
        return result
    finally:
        if reviewer_scratch:
            reviewer_scratch.cleanup()
        try:
            os.unlink(output_path)
        except OSError:  # temp-filen kan vaere ryddet — ikke en fejl der skal kaste
            pass
