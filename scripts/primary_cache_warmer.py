#!/usr/bin/env python3
"""Primary lane cache warmer.

Holder DeepSeek V4 Flash prompt-cachen varm på primary lane
ved at lave et minimalt API-kald hvert N. minut med kun
system prompt + time pin.

DeepSeek's prompt-cache er prefix-baseret. System promptet
er ~100K+ tokens og identisk på tværs af kald. Men hvis der
går timer mellem kald, udløber cachen (TTL = hours to days).

Warmeren holder prefix'et varmt så næste rigtige kald rammer
cache i stedet for at betale fuld pris.

Cost: ~10 output tokens × $0.28/1M = $0.0000028 per kald.
6 kald/timen × 24 timer = ~$0.0004/dag.

Setup som cron-job hver 10. minut (på Jarvis-host):
  */10 * * * * /opt/conda/envs/ai/bin/python3 \\
    /media/projects/jarvis-v2/scripts/primary_cache_warmer.py

Brug:
  python3 scripts/primary_cache_warmer.py           # normalt
  python3 scripts/primary_cache_warmer.py --dry-run  # log uden at kalde API
  python3 scripts/primary_cache_warmer.py --force    # ignorér dedup

Afhængigheder: ingen ud over stdlib + core (valgfri til prompt-hentning).
"""
# STARTLINJE: skriv ALTID en linje ved opstart, saa en tom log betyder praecis én ting —
# aldrig startet. Uden den kan 0 bytes ikke skelnes fra «draebt undervejs» eller «venter stadig».
from __future__ import annotations

import json
import logging
import os
import sqlite3
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib import error as urllib_error
from urllib import request as urllib_request

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S%z",
)
logger = logging.getLogger("cache_warmer")

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
HOME_DIR = Path(os.environ.get("HOME", "/root")) / ".jarvis-v2"
DB_PATH = HOME_DIR / "state" / "jarvis.db"
LOG_PATH = HOME_DIR / "logs" / "cache_warmer.jsonl"
LAST_RUN_PATH = HOME_DIR / "state" / "cache_warmer_last_run.txt"
PROMPT_FILE = HOME_DIR / "config" / "primary_system_prompt.txt"

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
def _konfigureret_model() -> str:
    """Den model den SYNLIGE lane bruger lige nu.

    En cache-warmer der varmer en anden model end den der faktisk svarer,
    varmer ingenting. Indtil 1/10-2026 stod navnet haardkodet her OG i
    `settings.visible_model_name`, og de holdt kun sammen ved tilfaelde: da
    konfigurationen blev skiftet til DeepSeeks kanoniske navn `deepseek-flash`,
    blev warmeren staaende paa legacy-navnet. Maalt elleve minutter efter
    skiftet — den varmede stadig det gamle navn.

    Hvert tilbagefald peger paa det KANONISKE navn, ikke legacy-navnet: en fejl
    her maa ikke foere os tilbage dertil hvor vi kom fra.
    """
    try:
        from core.services.deepseek_modelnavne import KANONISK_FLASH
    except Exception:  # scriptet kan koere uden repoets core paa sys.path
        return "deepseek-flash"
    try:
        from core.runtime.settings import load_settings
    except Exception:  # samme grund — uden settings er det kanoniske navn det sikre valg
        return KANONISK_FLASH
    try:
        navn = str(load_settings().visible_model_name or "").strip()
    except Exception:  # ulaeselig runtime.json; hellere kanonisk end legacy
        return KANONISK_FLASH
    return navn or KANONISK_FLASH


DEFAULT_MODEL = _konfigureret_model()

#: De tool-scopes der faktisk forekommer i drift, og som derfor hver især har
#: sit eget cachede præfiks. Prompten indledes med en mode-orientering der
#: skifter med scopet, så varianterne deler IKKE præfiks — hver skal varmes
#: for sig.
#:
#: ``""`` (klient uden mode-signal) er UDELADT — og det er nu målt, ikke
#: antaget. Den blev tilføjet 14/11-2026 på en hypotese om at 15 % af turene
#: kørte iskolde fordi varianten ikke blev varmet. Målingen viste det modsatte:
#:
#:   tom  : 145 ture, 7 kolde (4,8 %), median 99,1 % hit
#:   chat : 723 ture, 37 kolde (5,1 %), median 99,5 % hit
#:
#: De tomme ture rammer altså deres EGEN cache lige så godt som chat-turene,
#: fordi de kommer i klumper inden for samme session. Varmeren derimod fik
#: 3,4 % hit til $0,0025 pr. kald — den bygger prefixet 10 minutter før nogen
#: tur bruger det, og så er netop dét prefix udløbet. Målt pris: ~$3,24/dag
#: for nul gavn. Varianten kan bygges byte-identisk (se vagten), men der er
#: intet at hente ved at varme den.
_WARM_SCOPES: tuple[str, ...] = ("chat", "code")
DEFAULT_MAX_TOKENS = 10
DEFAULT_TEMPERATURE = 0.0
MIN_INTERVAL_SECONDS = 60  # mindst 1 minut mellem kald

# ---------------------------------------------------------------------------
# System prompt — forsøg core, fald tilbage til fil
# ---------------------------------------------------------------------------


def _discover_active_workspaces() -> list[str]:
    """Find aktive bruger-workspaces der skal cache-warmes.

    2026-06-10 (Claude): heuristik — workspace tæller som "aktiv bruger"
    hvis dir indeholder både SOUL.md OG USER.md. Det filtrerer
    backup-dirs, projekt-workspaces (freelance, tiktok_videos, ...) og
    andre ikke-bruger-mapper væk. Returnerer sorteret liste så cron
    output er deterministisk.

    Fallback: hvis discovery fejler, returnér ["bjorn"] så vi i det
    mindste varmer den primære bruger.
    """
    try:
        _repo_root = Path(__file__).resolve().parents[1]
        if str(_repo_root) not in sys.path:
            sys.path.insert(0, str(_repo_root))
        from core.runtime.config import WORKSPACES_DIR
        workspaces_root = Path(WORKSPACES_DIR)
        if not workspaces_root.exists():
            return ["bjorn"]
        active: list[str] = []
        for entry in sorted(workspaces_root.iterdir()):
            if not entry.is_dir():
                continue
            name = entry.name
            # Skip backup-dirs og andre special-mapper
            if name.startswith("default-backup-") or name.startswith("."):
                continue
            # Heuristik for "user workspace"
            if (entry / "SOUL.md").is_file() and (entry / "USER.md").is_file():
                active.append(name)
        return active or ["bjorn"]
    except Exception as exc:
        logger.debug("discover_active_workspaces fejlede: %s — bruger bjorn-fallback", exc)
        return ["bjorn"]


def _fetch_system_prompt(
    workspace_name: str = "bjorn", *, tool_scope: str = "chat"
) -> str | None:
    """Hent primary lane system prompt.

    2026-06-10 (Claude): rewritten til at bruge build_visible_stable_prefix()
    der returnerer NØJAGTIG samme stable prefix som live visible-runs.
    Tidligere snapshot-fil (48K chars) matchede kun 15% af live-prompt.
    Den nye stable-prefix (~4K chars) matcher 100% — DeepSeek cachen
    der varmes op er præcis den cachen Bjørns chat hitter.

    ``tool_scope`` (22/10-2026): prompten indledes nu med en mode-orientering
    der SKIFTER med scope. Uden at sætte scopet eksplicit ville warmeren bygge
    ``""``-varianten («ældre klient uden mode-signal») — en variant ingen rigtig
    desk-tur bruger, så den varmede cache ville aldrig blive ramt. Kalderen
    varmer derfor de scopes der faktisk forekommer (se ``_WARM_SCOPES``).

    Rækkefølge:
      1. build_visible_stable_prefix() — kanonisk live-matching kilde
      2. Pre-konfigureret fil (legacy fallback hvis core-import fejler)
    """
    # Kanonisk sti: build samme stable prefix som live visible bruger.
    # 2026-06-10: sys.path skal pege på repo-root så core.* kan importeres
    # når warmer kører som standalone cron-script.
    _repo_root = Path(__file__).resolve().parents[1]
    if str(_repo_root) not in sys.path:
        sys.path.insert(0, str(_repo_root))
    try:
        from core.services.prompt_contract import build_visible_stable_prefix
        # 2026-06-10 (Claude): workspace_name styres af caller (default
        # "bjorn"). Multi-user warmer kalder denne én gang per aktiv
        # bruger så hver brugers cache-prefix holdes varm. Tidligere
        # "default" workspace cachede en tom template som ikke matchede
        # nogen ægte bruger.
        #
        # 22/10-2026: scopet SÆTTES eksplicit. Prompten indledes med en
        # mode-orientering der skifter med scope, så et implicit ""-scope
        # byggede en variant ingen desk-tur bruger — og den varmede cache
        # ville aldrig blive ramt. Sæt og nulstil i samme åndedrag.
        _scope_token = None
        try:
            from core.tools.tool_scoping import set_tool_scope

            _scope_token = set_tool_scope(tool_scope)
        except Exception as exc:  # noqa: BLE001 — en warmer må ikke vælte af det
            logger.debug("kunne ikke sætte tool-scope %r: %s", tool_scope, exc)
        try:
            prefix = build_visible_stable_prefix(
                provider="deepseek",
                model=DEFAULT_MODEL,
                name=workspace_name,
                compact=False,
            )
        finally:
            if _scope_token is not None:
                try:
                    from core.tools.tool_scoping import reset_tool_scope

                    reset_tool_scope(_scope_token)
                except Exception:  # noqa: BLE001
                    pass
        if prefix:
            logger.debug(
                "Stable prefix bygget via build_visible_stable_prefix (%d bytes)",
                len(prefix),
            )
            # Save snapshot så vi har visibility ift. hvad der bliver warmed
            try:
                _save_prompt_to_file(prefix)
            except Exception:
                pass
            return prefix
    except Exception as exc:
        logger.debug("build_visible_stable_prefix fejlede: %s", exc)

    # Legacy fallback: pre-konfigureret fil
    if PROMPT_FILE.exists():
        content = PROMPT_FILE.read_text(encoding="utf-8").strip()
        if content:
            logger.warning(
                "Falder tilbage til stale prompt-fil (%d bytes) — "
                "build_visible_stable_prefix fejlede",
                len(content),
            )
            return content

    logger.warning("Ingen system prompt tilgængelig")
    return None


def _save_prompt_to_file(content: str) -> None:
    """Gem prompt til fil så standalone kald kan bruge det senere."""
    PROMPT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with PROMPT_FILE.open("w", encoding="utf-8") as f:
        f.write(content)
    logger.debug("Prompt gemt til %s", PROMPT_FILE)


# ---------------------------------------------------------------------------
# Dedup — forhindr for hyppige kald
# ---------------------------------------------------------------------------


def _check_dedup(*, force: bool = False) -> bool:
    """Tjek om et kald er for nyligt.

    Returnerer True hvis kaldet bør **springes over** (dedup activeret).
    """
    if force:
        return False
    if not LAST_RUN_PATH.exists():
        return False
    try:
        last = float(LAST_RUN_PATH.read_text(encoding="utf-8").strip())
        elapsed = time.time() - last
        if elapsed < MIN_INTERVAL_SECONDS:
            logger.info(
                "Dedup: sidste kald var for %.0f sekunder siden (< %s) — springer over",
                elapsed,
                MIN_INTERVAL_SECONDS,
            )
            return True
    except (ValueError, OSError):
        pass
    return False


def _touch_last_run() -> None:
    LAST_RUN_PATH.parent.mkdir(parents=True, exist_ok=True)
    LAST_RUN_PATH.write_text(str(time.time()), encoding="utf-8")


# ---------------------------------------------------------------------------
# API kald
# ---------------------------------------------------------------------------


def _nyeste_session_id(*, workspace_name: str, user_id: str,
                       tool_scope: str) -> str | None:
    """Select an active session belonging to this user/workspace and mode.

    Never borrow another user's pin or fabricate session affordances.
    Membership follows the chat-message ownership relation used by sessions.
    """
    if not user_id or not workspace_name:
        return None
    try:
        from core.runtime.db import connect
        with connect() as c:
            row = c.execute(
                "SELECT s.session_id FROM chat_sessions s "
                "WHERE s.archived = 0 AND s.kind = ? AND EXISTS ("
                "SELECT 1 FROM chat_messages m WHERE m.session_id = s.session_id "
                "AND m.user_id = ? AND m.workspace_name = ?) "
                "ORDER BY s.updated_at DESC, s.id DESC LIMIT 1",
                (tool_scope, user_id, workspace_name),
            ).fetchone()
        return str(row[0]) if row and row[0] else None
    except Exception as exc:
        logger.debug("could not find owned warmer session: %s", exc)
        return None


def _fetch_warmer_tools(
    session_id: str | None = None, *, tool_scope: str = "chat",
) -> list[dict] | None:
    """Hent det tools-array som visible-chats FAKTISK sender.

    DeepSeek's prompt-cache-nøgle inkluderer tools-arrayet, og det ligger lige
    efter systembeskeden. To forskellige arrays er derfor to forskellige
    cache-segmenter — resten af præfikset kan være byte-identisk uden at det
    hjælper.

    ## Hvorfor pruneren ikke er svaret (målt 14/11-2026)

    Indtil nu kaldte denne funktion `select_tools_for_visible` direkte. Målt
    mod virkeligheden: pruneren giver **58** værktøjer, mens hver eneste ægte
    session sender **85-103** — de kommer fra routeren + `session_tool_pin`,
    som pruneren ikke kender. Varmeren har altså aldrig ramt en eneste tur.
    Docstringen herover påstod det modsatte; antagelsen holdt før den forenede
    værktøjssti (30/9-2026) og blev aldrig efterprøvet.

    Nu læses den LÅSTE liste i stedet (`vaerktoejer_for_session` — ren læsning,
    ingen bivirkning). Er intet låst, falder vi tilbage til pruneren, præcis
    som før.
    """
    try:
        from core.tools.simple_tools import get_tool_definitions
        from core.services.cheap_provider_runtime import _normalize_tools_for_openai_chat
        all_tools = get_tool_definitions(scope=str(tool_scope or ""))

        valgt = None
        if session_id:
            from core.services.turens_vaerktoejer import vaerktoejer_for_session
            valgt = vaerktoejer_for_session(all_tools, session_id=str(session_id))

        if valgt is None:
            from core.tools.copilot_tool_pruning import select_tools_for_visible
            # Empty user_message + None session_id giver deterministisk subset
            # (samme tier-1 + tier-2-comfort-defaults uafhængigt af recent
            # tool usage — den dimension er den eneste der reelt varierer
            # mellem chats inden for samme bruger).
            valgt = select_tools_for_visible(
                all_tools, user_message="", session_id=None,
            )
        # KRITISK (2026-06-30): live-lanen sender tools gennem
        # _normalize_tools_for_openai_chat (cheap_provider_runtime:1351/1557) som
        # wrapper hvert tool i {"type":"function","function":{…}}. Warmeren sendte
        # det RÅ subset → (a) DeepSeek 400'ede ("tools[N]: missing field `type`")
        # så warming HELT stoppede (verificeret død siden 09:10 30. jun), og (b)
        # selv uden 400 ville et u-normaliseret tools-array IKKE byte-matche live
        # → warmer + chats i forskellige cache-segmenter. Normalisér med PRÆCIS
        # samme funktion som live → fixer 400 + garanterer byte-match.
        from core.services.cheap_provider_runtime import _normalize_tools_for_openai_chat
        return _normalize_tools_for_openai_chat(valgt)
    except Exception as exc:
        logger.debug("fetch_warmer_tools fejlede: %s", exc)
        return None


def _build_payload(
    system_prompt: str, *, session_id: str | None = None,
    tool_scope: str = "chat",
) -> dict[str, Any]:
    """Byg request body til DeepSeek chat completions.

    System prompt + minimal user message + tools-array (samme som visible
    chats). 2026-06-10: tools-array tilføjet for at warmer og chats deler
    samme cache-segment.
    """
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    payload: dict[str, Any] = {
        "model": DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Cache warmer — {now}"},
        ],
        "max_tokens": DEFAULT_MAX_TOKENS,
        "temperature": DEFAULT_TEMPERATURE,
        "stream": False,
    }
    from core.services.cheap_provider_runtime_adapters import deepseek_request_for_thinking_mode
    payload["model"], extra = deepseek_request_for_thinking_mode(DEFAULT_MODEL, "fast")
    payload.update(extra)
    tools = _fetch_warmer_tools(session_id=session_id, tool_scope=tool_scope)
    if tools:
        payload["tools"] = tools
    return payload


def _build_headers(api_key: str) -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }


def _call_api(
    api_key: str,
    base_url: str,
    payload: dict[str, Any],
    *,
    timeout_s: int = 30,
) -> dict[str, Any]:
    """Kald DeepSeek chat completions API.

    Returnerer en dict med:
      - status: "ok" | "rate_limited" | "error"
      - cache_hit_tokens / cache_miss_tokens / input_tokens / output_tokens
      - cost_usd
      - error (hvis status != "ok")
    """
    url = f"{base_url.rstrip('/')}/chat/completions"
    data = json.dumps(payload).encode("utf-8")
    headers = _build_headers(api_key)

    req = urllib_request.Request(url, data=data, headers=headers, method="POST")

    try:
        with urllib_request.urlopen(req, timeout=timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib_error.HTTPError as exc:
        status = exc.code
        body_text = exc.read().decode("utf-8", errors="replace")
        if status == 429:
            return {"status": "rate_limited", "error": body_text}
        return {
            "status": "error",
            "error": f"HTTP {status}: {body_text[:500]}",
        }
    except urllib_error.URLError as exc:
        return {"status": "error", "error": f"URLError: {exc.reason}"}
    except TimeoutError:
        return {"status": "error", "error": "timeout"}
    except json.JSONDecodeError as exc:
        return {"status": "error", "error": f"JSON decode: {exc}"}

    # Parse usage
    usage = body.get("usage", {})
    if not usage:
        return {"status": "error", "error": "ingen usage i response"}

    cache_hit = int(usage.get("prompt_cache_hit_tokens") or 0)
    cache_miss = int(usage.get("prompt_cache_miss_tokens") or 0)
    input_tokens = int(usage.get("prompt_tokens") or 0)
    output_tokens = int(usage.get("completion_tokens") or 0)

    # DeepSeek V4 Flash pricing (May 2026)
    input_price_per_1m = 0.14
    output_price_per_1m = 0.28
    # Hvis cachen rammer, betaler DeepSeek kun for miss-tokens
    billed_input = max(0, input_tokens - cache_hit)
    cost_usd = (billed_input * input_price_per_1m + output_tokens * output_price_per_1m) / 1_000_000

    return {
        "status": "ok",
        "cache_hit_tokens": cache_hit,
        "cache_miss_tokens": cache_miss,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": round(cost_usd, 8),
    }


# ---------------------------------------------------------------------------
# DB indsættelse
# ---------------------------------------------------------------------------


def _insert_cost_row(result: dict[str, Any]) -> None:
    """Indsæt warmer-kald i costs-tabellen.

    Bruger eksplicit provider='primary_cache_warmer' + model='deepseek-v4-flash'
    så monitoren kan skelne warmer-kald fra rigtige primary-kald.
    """
    if not DB_PATH.exists():
        logger.warning("DB findes ikke: %s", DB_PATH)
        return

    try:
        con = sqlite3.connect(str(DB_PATH))
        con.execute(
            """
            INSERT INTO costs (
                lane, provider, model,
                input_tokens, output_tokens, cost_usd,
                cache_hit_tokens, cache_miss_tokens, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "primary",
                "primary_cache_warmer",
                DEFAULT_MODEL,
                int(result.get("input_tokens", 0)),
                int(result.get("output_tokens", 0)),
                float(result.get("cost_usd", 0.0)),
                int(result.get("cache_hit_tokens", 0)),
                int(result.get("cache_miss_tokens", 0)),
                datetime.now(UTC).isoformat(),
            ),
        )
        con.commit()
        con.close()
    except Exception as exc:
        logger.error("Kunne ikke skrive til costs-tabellen: %s", exc)


# ---------------------------------------------------------------------------
# Logning
# ---------------------------------------------------------------------------


#: Naar en logfil er stoerre end dette, roteres den til `.1`. 8 MB er ca. tre
#: ugers varmer-koersler ved ét slag hvert tiende minut — laenge nok til at
#: undersoege et moenster, lille nok til at kunne aabnes.
LOG_MAKS_BYTES = 8 * 1024 * 1024

#: Cron omdirigerer stdout hertil med `>>`. Den vokser derfor uden for denne
#: fils kontrol, men vi er det eneste der koerer regelmaessigt og kender stien.
CRON_LOG_PATH = HOME_DIR / "logs" / "cache_warmer_cron.log"


def _rotér(sti: Path) -> None:
    """Flyt filen til `.1` naar den bliver for stor. Én generation, ikke fem.

    MAALT 13/9-2026: `cache_warmer.jsonl` var 28,8 MB og
    `cache_warmer_cron.log` 19,3 MB — begge uden nogen form for rotation, skrevet
    hvert tiende minut siden de blev oprettet.

    Én generation er et bevidst valg: formaalet er at kende det seneste moenster,
    ikke at foere arkiv. To filer aa 8 MB er et loft man kan regne med.

    Selv-sikker: en varmer der ikke kan rotere sin log skal stadig varme.
    """
    try:
        if sti.exists() and sti.stat().st_size > LOG_MAKS_BYTES:
            sti.replace(sti.with_suffix(sti.suffix + ".1"))
    except Exception as exc:  # pragma: no cover — logning maa aldrig vaelte varmeren
        logger.warning("kunne ikke rotere %s: %s", sti.name, exc)


def _append_log(entry: dict[str, Any]) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    _rotér(LOG_PATH)
    # Cron-loggen skrives af skallen, ikke af os — men vi er det eneste der
    # koerer regelmaessigt og kender stien. Den koerende invokation skriver
    # videre til den omdoebte fil; den naeste aabner en frisk.
    _rotér(CRON_LOG_PATH)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# Core warmer function (testbar)
# ---------------------------------------------------------------------------


def _read_key_from_runtime_json() -> str | None:
    """Læs deepseek_api_key fra ~/.jarvis-v2/config/runtime.json."""
    path = HOME_DIR / "config" / "runtime.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("deepseek_api_key")
    except Exception:
        return None


def _resolve_api_key(*, override: str | None = None) -> str | None:
    """Resolve DeepSeek API key: override > env > runtime.json.

    Prøver (i rækkefølge):
      1. Eksplicit override (test / programmatisk brug)
      2. DEEPSEEK_API_KEY miljøvariabel
      3. OPENAI_API_KEY miljøvariabel (fallback)
      4. runtime.json → deepseek_api_key
    """
    return (
        override
        or os.environ.get("DEEPSEEK_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or _read_key_from_runtime_json()
    )


def warm_primary_cache(
    *,
    api_key: str | None = None,
    base_url: str | None = None,
    system_prompt: str | None = None,
    force: bool = False,
    workspace_name: str = "bjorn",
) -> dict[str, Any]:
    """Udfør ét cache-warmer kald og returnér resultat.

    Returnerer en dict med:
      - status: "ok" | "dedup_skip" | "error" | "skipped"
      - cache_hit_tokens / cache_miss_tokens / hit_rate_pct
      - reason (hvis status != "ok")
    """
    # Dedup
    if _check_dedup(force=force):
        elapsed = 0
        try:
            last = float(LAST_RUN_PATH.read_text(encoding="utf-8").strip())
            elapsed = time.time() - last
        except (ValueError, OSError):
            pass
        return {
            "status": "dedup_skip",
            "reason": f"too soon — sidste kald var for {elapsed:.0f} sekunder siden",
        }

    # Hent API key
    api_key = _resolve_api_key(override=api_key)
    if not api_key:
        return {"status": "error", "reason": "Ingen API key fundet"}

    base_url = (base_url or os.environ.get("DEEPSEEK_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")

    # Hent system prompt
    if system_prompt is None:
        system_prompt = _fetch_system_prompt(workspace_name=workspace_name)
    if not system_prompt:
        return {"status": "error", "reason": "Kunne ikke hente system prompt"}

    # Byg payload og kald API
    payload = _build_payload(system_prompt)
    result = _call_api(api_key, base_url, payload)

    if result.get("status") == "rate_limited":
        return {
            "status": "skipped",
            "reason": f"rate limit: {result.get('error', 'unknown')}",
        }

    if result.get("status") != "ok":
        return {
            "status": "skipped",
            "reason": result.get("error", "unknown API error"),
        }

    # Persister
    _insert_cost_row(result)
    _touch_last_run()

    total = result.get("cache_hit_tokens", 0) + result.get("cache_miss_tokens", 0)
    hit_rate = 100 * result.get("cache_hit_tokens", 0) / total if total else 0

    return {
        "status": "ok",
        "cache_hit_tokens": result.get("cache_hit_tokens", 0),
        "cache_miss_tokens": result.get("cache_miss_tokens", 0),
        "input_tokens": result.get("input_tokens", 0),
        "output_tokens": result.get("output_tokens", 0),
        "cost_usd": result.get("cost_usd", 0.0),
        "hit_rate_pct": round(hit_rate, 2),
    }


# ---------------------------------------------------------------------------
# Main (CLI entry point → warmer)
# ---------------------------------------------------------------------------


def _brugere_pr_workspace() -> dict[str, str] | None:
    """Map workspace-navn → bruger-id. `None` betyder «ved det ikke».

    Forskellen er hele pointen: en workspace der **bevist** ikke har en bruger
    må ikke varmes, men hvis opslaget selv fejler (DB nede, tom brugerliste i
    et testmiljø) må det ikke slukke varmeren — så falder vi tilbage til den
    gamle adfærd og varmer alle. Kun det sikre svar bruges til at springe over.
    """
    try:
        from core.identity.user_db import list_users

        brugere: dict[str, str] = {}
        for u in list_users() or []:
            ws = str(u.get("workspace") or "")
            if ws:
                brugere[ws] = str(u.get("discord_id") or u.get("user_id") or "")
        if not brugere:
            logger.warning("brugeropslaget gav ingen workspaces — varmer alle (gammel adfærd)")
            return None
        return brugere
    except Exception as exc:  # noqa: BLE001 — en warmer må ikke vælte af et opslag
        logger.warning("kunne ikke læse brugere: %s — varmer alle workspaces", exc)
        return None


def _bruger_id_for_workspace(workspace_name: str) -> str:
    """Slå brugerens id op ud fra workspace-navnet.

    `current_user_id()` — som connector-værktøjerne læses igennem — bærer
    **discord_id**, ikke `user_db`-rækkens interne `user_id`. Målt 25/11-2026:
    Bjørns række har `user_id=cec46ec0…` men `discord_id=1246415163603816499`,
    og det er sidstnævnte der står i `visible_runs.user_id`. At sende det
    forkerte id giver samme tomme kontekst som slet ikke at sætte den.
    """
    try:
        from core.identity.user_db import list_users

        for u in list_users() or []:
            if str(u.get("workspace") or "") == workspace_name:
                return str(u.get("discord_id") or u.get("user_id") or "")
    except Exception as exc:  # noqa: BLE001 — en warmer må ikke vælte af et opslag
        logger.debug("kunne ikke slå bruger op for %r: %s", workspace_name, exc)
    return ""


def _sæt_warmer_kontekst(workspace_name: str, *, user_id: str | None = None,
                         session_id: str | None = None):
    """Sæt BRUGERKONTEKSTEN for én workspace — ikke kun tool-scopet.

    Værktøjslisten indeholder de forbundne apps' værktøjer, og de læses via
    `_forbundne_connector_vaerktoejer()` → `current_user_id()`. Uden kontekst
    er den tom, og listen mister hvert eneste connector-værktøj. Målt
    25/11-2026: 125 værktøjer i code / 106 i chat uden kontekst, mod 141 / 142
    med — forskellen er præcis de 16 connector-værktøjer.

    Konsekvensen var dobbelt: varmeren varmede en prefix-variant **ingen tur
    bruger**, og den skrev samtidig et falsk værktøjsskift til `tools_churn`
    ved hvert kald (15 linjer og 9 forskellige `tools_sha` på én dag), så
    diagnose-signalet pegede på den ægte turs liste i stedet for sin egen.
    """
    try:
        from core.identity.workspace_context import set_context

        uid = user_id if user_id is not None else _bruger_id_for_workspace(workspace_name)
        if not uid:
            logger.debug(
                "ingen discord_id for workspace %r — varmer uden connector-værktøjer",
                workspace_name,
            )
            return None
        from core.identity.users import find_user_by_discord_id
        user = find_user_by_discord_id(uid)
        if user is None or user.workspace != workspace_name:
            return None
        return set_context(workspace_name=workspace_name, user_id=uid,
                           role=user.role, session_id=session_id or "")
    except Exception as exc:  # noqa: BLE001
        logger.debug("kunne ikke sætte brugerkontekst for %r: %s", workspace_name, exc)
        return None


def _nulstil_warmer_kontekst(token) -> None:
    if token is None:
        return
    try:
        from core.identity.workspace_context import reset_context

        reset_context(token)
    except Exception:  # noqa: BLE001
        pass


def _warm_one_workspace(
    workspace_name: str,
    *,
    api_key: str,
    base_url: str,
    dry_run: bool,
    tool_scope: str = "chat",
    session_id: str | None = None,
) -> None:
    """Cache-warm én bestemt workspace i ÉN mode. Logger separat per (workspace, mode)."""
    system_prompt = _fetch_system_prompt(
        workspace_name=workspace_name, tool_scope=tool_scope
    )
    if not system_prompt:
        logger.error("[%s] Kunne ikke hente system prompt — skip", workspace_name)
        return

    payload = _build_payload(
        system_prompt, session_id=session_id, tool_scope=tool_scope,
    )

    log_entry: dict[str, Any] = {
        "ts": datetime.now(UTC).isoformat(),
        "model": DEFAULT_MODEL,
        "provider": "primary_cache_warmer",
        "workspace": workspace_name,
        "tool_scope": tool_scope,
        "dry_run": dry_run,
        "system_prompt_length": len(system_prompt),
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_hit_tokens": 0,
        "cache_miss_tokens": 0,
        "cost_usd": 0.0,
        "status": "dry_run" if dry_run else "pending",
    }

    if dry_run:
        log_entry["status"] = "dry_run"
        log_entry["note"] = (
            f"Ville kalde {base_url}/chat/completions for {workspace_name} "
            f"med {len(payload['messages'][0]['content'])} bytes system prompt"
        )
        _append_log(log_entry)
        logger.info(
            "[%s] Dry-run: %d bytes system prompt",
            workspace_name, len(payload["messages"][0]["content"]),
        )
        return

    result = _call_api(api_key, base_url, payload)
    log_entry["status"] = result.get("status", "error")
    log_entry["cache_hit_tokens"] = result.get("cache_hit_tokens", 0)
    log_entry["cache_miss_tokens"] = result.get("cache_miss_tokens", 0)
    log_entry["input_tokens"] = result.get("input_tokens", 0)
    log_entry["output_tokens"] = result.get("output_tokens", 0)
    log_entry["cost_usd"] = result.get("cost_usd", 0.0)

    if result.get("status") == "ok":
        _insert_cost_row(result)
        total = result.get("cache_hit_tokens", 0) + result.get("cache_miss_tokens", 0)
        hit_rate = 100 * result.get("cache_hit_tokens", 0) / total if total else 0
        logger.info(
            "[%s] OK — hit=%d miss=%d rate=%.1f%% cost=$%.8f",
            workspace_name,
            result.get("cache_hit_tokens", 0),
            result.get("cache_miss_tokens", 0),
            hit_rate,
            result.get("cost_usd", 0),
        )
        log_entry["hit_rate_pct"] = round(hit_rate, 2)
    elif result.get("status") == "rate_limited":
        logger.warning("[%s] Rate limited — springer over", workspace_name)
        log_entry["error"] = result.get("error", "rate_limited")
    else:
        logger.error("[%s] API error: %s", workspace_name, result.get("error"))
        log_entry["error"] = result.get("error", "unknown")

    _append_log(log_entry)


def _try_acquire_run_lock():
    """Tag en eksklusiv, ikke-blokerende flock for hele kørslen.

    `_check_dedup` er check-then-act og `_touch_last_run` først kaldes EFTER
    alle workspaces er varmet. En kørsel der varer > MIN_INTERVAL_SECONDS (eller
    to samtidige instanser) lod derfor en anden kørsel passere dedup og sende
    de samme kald igen (duplikerede primary_cache_warmer-rækker). Låsen frigives
    af OS hvis processen dør, så der kan ikke opstå en forældet lås.

    Returnerer fil-objektet (hold det i live) eller None hvis en anden kørsel
    allerede er i gang.
    """
    import fcntl

    lock_path = LAST_RUN_PATH.with_suffix(".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_path, "a+")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return None
    return fh


def main(argv: list[str] | None = None) -> int:
    args = argv or sys.argv[1:]

    dry_run = "--dry-run" in args
    force = "--force" in args

    # Dedup (medmindre --force)
    if _check_dedup(force=force):
        logger.info("Dedup — afbryder")
        return 0

    # Overlap-lås: en anden kørsel er allerede i gang (også med --force).
    _run_lock = None if dry_run else _try_acquire_run_lock()
    if not dry_run and _run_lock is None:
        logger.info("Anden warmer-kørsel er i gang — afbryder (overlap-lås)")
        return 0

    # Hent API key (env → runtime.json)
    api_key = _resolve_api_key()
    if not api_key:
        logger.error("Ingen DEEPSEEK_API_KEY fundet — prøv runtime.json eller miljøvariabel")
        return 1

    # Hent base URL
    base_url = (os.environ.get("DEEPSEEK_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")

    # 2026-06-10 (Claude): multi-user warmer — én warm-up per aktiv
    # workspace, så Mikkel/Michelle/public også får varm cache, ikke
    # kun Bjørn. Workspaces opdages dynamisk via SOUL.md+USER.md
    # heuristik.
    workspaces = _discover_active_workspaces()
    logger.info("Warmer multi-user run: %d workspaces (%s)",
                len(workspaces), ", ".join(workspaces))

    # Resolve each user/mode session before building either prefix or schemas.
    _brugere = _brugere_pr_workspace()
    for ws in workspaces:
        # Uden en bruger bag workspacet er der ingen tur der kan ramme
        # prefix-varianten, og hvert kald skriver et falsk værktøjsskift til
        # `tools_churn` (se `_sæt_warmer_kontekst`). Målt 25/11-2026: 11 mapper
        # blev varmet, hvoraf 7 var forældreløse — 14 af 22 kald per kørsel
        # gik til en variant ingen samtale bruger.
        _uid = None if _brugere is None else (_brugere.get(ws) or "")
        if _uid == "":
            logger.info("Springer %r over: ingen bruger knyttet til workspacet", ws)
            continue
        uid = _uid or _bruger_id_for_workspace(ws)
        for _scope in _WARM_SCOPES:
            sid = _nyeste_session_id(workspace_name=ws, user_id=uid or "",
                                     tool_scope=_scope)
            if not sid:
                logger.info("[%s/%s] no owned active session; skip speculative warm", ws, _scope)
                continue
            token = _sæt_warmer_kontekst(ws, user_id=uid, session_id=sid)
            if token is None:
                logger.warning("[%s/%s] context unavailable; skip warm", ws, _scope)
                continue
            try:
                _warm_one_workspace(ws, api_key=api_key, base_url=base_url,
                                    dry_run=dry_run, tool_scope=_scope, session_id=sid)
            except Exception as exc:
                logger.error("[%s/%s] warm failed: %s", ws, _scope, exc)
            finally:
                _nulstil_warmer_kontekst(token)

    if not dry_run:
        _touch_last_run()
    if _run_lock is not None:
        _run_lock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
