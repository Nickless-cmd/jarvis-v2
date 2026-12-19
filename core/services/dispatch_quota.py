"""Kvote for de to dispatch-CLI'er — målt, aldrig gættet.

## Hvorfor det ikke kan være et CLI-kald

Ingen af CLI'erne har en kvote-kommando. `claude usage` behandler «usage» som
en prompt og fejler med 401; `codex debug` har models/app-server/prompt-input
og intet om forbrug. Kilden er derfor HTTP for Claude og en fil for Codex —
målt 4/11-2026 med ægte kald, ikke antaget.

    Claude  GET https://api.anthropic.com/api/oauth/usage
            Authorization: Bearer <CLAUDE_CODE_OAUTH_TOKEN>
            anthropic-beta: oauth-2025-04-20   ← UDEN den er svaret ikke til at stole på
            → five_hour.utilization / .resets_at, seven_day.utilization / .resets_at

    Codex   ~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl, hver token_count-event:
            primary   {used_percent, window_minutes: 300,   resets_at <epoch>}  ← 5 timer
            secondary {used_percent, window_minutes: 10080, resets_at <epoch>}  ← 7 dage

## Kontrakten

En læsning er enten `ok=True` med tal, eller `ok=False` med en grund. Der
findes ingen tredje tilstand og ingen standardværdi der ligner et svar. Et
gæt om kvoten er værre end ingen kvote, fordi det ser ud som om nogen har
målt.

## Preflight-beslutningen (skrevet ned, ikke underforstået)

`quota_preflight()` er BLOKERENDE ved ≥100 % af 5-timers-vinduet og kun
ADVARENDE ved ≥90 %. Ved målefejl går den igennem (fail-open).

Begrundelsen er den billigste der faktisk fanger problemet: ved 100 % er
dispatchen dødsdømt — den ville oprette et worktree, spawn'e, og dø efter
sekunder med en fejl der ligner en kodefejl. At blokere der sparer worktreet
og forvirringen. Men en netværksfejl må ikke blokere alt arbejde, for så
bliver preflighten selv den ting der holder systemet nede — og en preflight
der aldrig kaldes er teater. Derfor: bloker på viden, fortsæt på uvidenhed.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

_CLAUDE_USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
_CLAUDE_BETA = "oauth-2025-04-20"
_CLAUDE_ENV_FILE = "~/.jarvis-v2/config/claude_dispatch.env"
_CLAUDE_CREDENTIALS_FILE = "~/.claude/.credentials.json"
_CODEX_SESSIONS = "~/.codex/sessions"

CACHE_TTL_SECONDS = 60.0
HTTP_TIMEOUT_SECONDS = 5.0

# Tærskler for preflight. 100 = «der er intet tilbage»; 90 = «næste opgave
# kan meget vel være den der rammer loftet».
WARN_PCT = 90.0
BLOCK_PCT = 100.0

# Hvor gammel en måling må være før den ikke længere er et svar.
#
# MÅLT 27/11-2026: codex' nyeste rollout-fil var fra 24/11 22:45 — 68 timer
# gammel — og læseren svarede «0 % brugt, hard_block=False». Preflighten slap
# en dispatch igennem, CLI'en døde efter 48 sekunder, og worktreet var spildt.
# `stale_hours` blev beregnet hele tiden, men blev kun SKREVET i begrundelsen;
# det påvirkede aldrig `severity`. Et gammelt tal blev altså læst som et frisk.
#
# Grænsen er 6 timer, ikke 24: codex' 5-timers-vindue kan nå at løbe tør og
# nulstille inden for et døgn, så en dag-gammel måling kan pege på det stik
# modsatte af sandheden. Claude måles over HTTP ved hvert kald og rammer
# aldrig grænsen i praksis — den er her for fils-kilden.
STALE_LIMIT_HOURS = 6.0


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _epoch_iso(value: float) -> str:
    if not value:
        return ""
    return datetime.fromtimestamp(value, tz=timezone.utc).isoformat()


@dataclass(frozen=True)
class QuotaReading:
    """Én måling. `ok=False` betyder «jeg ved det ikke», ikke «nul brugt»."""

    ok: bool
    backend: str
    values: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    observed_at: str = ""
    cached: bool = False
    # True = «jeg VED den er doed» (udloebet token, usage limit), ikke
    # «jeg ved det ikke». Preflight blokerer paa den foerste.
    hard_block: bool = False
    # Timer siden filen maalingen kommer fra sidst blev skrevet. Uden den ser
    # en 13 timer gammel maaling frisk ud. -1.0 = ukendt/ingen maaling.
    stale_hours: float = -1.0

    def get(self, key: str, default: Any = None) -> Any:
        return self.values.get(key, default)


_CACHE: dict[str, tuple[float, QuotaReading]] = {}

# Kilder der er MÅLT døde (HTTP 401 fra usage-endpointet). Fingerprint -> tid.
#
# Uden denne faldt kæden tilbage til den samme døde kilde ved næste kald:
# prioriteringen er statisk, mens gyldigheden er flygtig. MÅLT 6/12-2026:
# miljøets token var udløbet (401), env-filen revoked (401), credentials-filen
# levende (200) — og den gamle kæde returnerede miljøet straks uden at spørge.
_DEAD_TOKENS: dict[str, float] = {}

#: (7/12-2026, review R2) Hvor længe en FEJLET fornyelse af et udløbet
#: credentials-token afskærmes, før den prøves igen. Fornyelsen er et rigtigt
#: `claude -p ok`-kald (betalt, op til 90 s). Før denne afskærmning ramte
#: `claude_quota()` den FØR cachen og op til to gange pr. token-opslag: målt
#: 4 kørsler på første kald og 2 på hvert kald derefter, også med cached=True.
RENEWAL_BACKOFF_SECONDS = 600.0
_RENEWAL_FAILED: dict[str, tuple[float, str]] = {}
DEAD_TOKEN_TTL_SECONDS = 1800.0


def _fingerprint(token: str) -> str:
    """Kort, stabil identitet for et token — aldrig selve værdien."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:16]


def _mark_dead(token: str) -> None:
    if token:
        _DEAD_TOKENS[_fingerprint(token)] = time.monotonic()


def _is_dead(token: str) -> bool:
    stamp = _DEAD_TOKENS.get(_fingerprint(token))
    if stamp is None:
        return False
    if (time.monotonic() - stamp) >= DEAD_TOKEN_TTL_SECONDS:
        _DEAD_TOKENS.pop(_fingerprint(token), None)
        return False
    return True


def reset_cache() -> None:
    """Til tests og til når et token er skiftet og cachen lyver."""
    _CACHE.clear()
    _DEAD_TOKENS.clear()
    _RENEWAL_FAILED.clear()


def invalidate_cache(backend: str) -> int:
    """Invalider den cachede kvotemåling for netop én backend.

    Kaldes når en CLI-kørsel observerer 429 / ``CLI_QUOTA_EXHAUSTED``, så næste
    ``quota_preflight`` inden for ``CACHE_TTL_SECONDS`` genmåler den sande
    tilstand i stedet for at returnere et forældet «der er plads»-svar.

    Claude-cachen er nøglet pr. credential (``claude:<fingerprint>``), mens
    Codex og AGY bruger backend-navnet direkte. Begge former ryddes; andre
    backends og ``_DEAD_TOKENS`` røres ikke. Returnerer antal fjernede poster.
    """
    navn = str(backend or "").strip()
    if not navn:
        return 0
    prefix = f"{navn}:"
    to_drop = [key for key in _CACHE if key == navn or key.startswith(prefix)]
    for key in to_drop:
        _CACHE.pop(key, None)
    return len(to_drop)


def _cached(backend: str, loader: Callable[[], QuotaReading]) -> QuotaReading:
    hit = _CACHE.get(backend)
    if hit is not None and (time.monotonic() - hit[0]) < CACHE_TTL_SECONDS:
        prev = hit[1]
        return QuotaReading(
            ok=prev.ok, backend=prev.backend, values=dict(prev.values),
            error=prev.error, observed_at=prev.observed_at, cached=True,
            # Uden denne linje taber et cache-hit «maalt doed»-flaget, og
            # preflighten blokerer kun det FOERSTE kald — derefter siger
            # cachen «tillad» i CACHE_TTL_SECONDS. Maalt 4/11-2026.
            hard_block=prev.hard_block,
            stale_hours=prev.stale_hours,
        )
    reading = loader()
    _CACHE[backend] = (time.monotonic(), reading)
    return reading


# ── Claude ──────────────────────────────────────────────────────────────────

def _claude_env_file_token() -> str:
    """Token fra env-filen, hvis den findes. Tom streng = ingen kilde der."""
    path = Path(os.path.expanduser(_CLAUDE_ENV_FILE))
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:  # env-filen er valgfri — naeste kilde kan baere tokenet
        return ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if line.startswith("CLAUDE_CODE_OAUTH_TOKEN="):
            value = line.split("=", 1)[1].strip().strip('"').strip("'")
            if value:
                return value
    return ""


def _claude_token_sources() -> list[tuple[str, str]]:
    """Alle kilder der findes, i den rækkefølge de skal prøves.

    Rækkefølgen er ikke en statisk prioritering. Credentials-filen kommer
    først når den er LOKALT gyldig, fordi den er den eneste kilde vi kan
    afvise uden et netværkskald (``expiresAt``). Miljøet og env-filen har
    ingen lokal udløbsmetadata — de kan kun bedømmes ved at prøve dem, så
    de kommer bagefter. En kilde der er MÅLT død springes over uanset hvor
    den står; det er ``_DEAD_TOKENS`` der afgør, ikke placeringen.
    """
    sources: list[tuple[str, str]] = []
    # (7/12-2026) Den levende host-session først: den er den eneste kilde der
    # roterer med sessionen, og den koster intet at læse. Målt: kæden kendte
    # den ikke, så en kørende Claude-session blev aldrig spurgt, mens en
    # udløbet filkopi blev erklæret død.
    try:
        from core.tools.claude_dispatch.host_oauth import find_host_oauth_token

        host_token = find_host_oauth_token()
        if host_token:
            sources.append((host_token, "host_session"))
    except (ImportError, OSError):  # host_oauth er valgfri — fil- og env-kilder bærer kæden uden den
        host_token = ""
    credential, _note = _claude_credentials_token()
    if credential:
        sources.append((credential, "credentials_file"))
    env_token = (os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or "").strip()
    if env_token:
        sources.append((env_token, "env"))
    file_token = _claude_env_file_token()
    if file_token:
        sources.append((file_token, "env_file"))
    return sources


def _claude_token() -> tuple[str, str]:
    """Første kilde der ikke er MÅLT død. Lokalt gyldige kilder først.

    Roterer med CheifOnes Claude Desktop-session, så det må aldrig antages
    evigt. Kilden returneres, så en død kandidat kan måles i stedet for at
    blive formodet.

    MÅLT 6/12-2026 — den gamle kæde (miljø -> env-fil -> credentials) svarede
    forkert på alle tre kilder: miljøet var udløbet, env-filen revoked,
    credentials-filen levende. Fordi den returnerede miljøet STRAKS og uden
    validering, blev den levende kilde aldrig spurgt. En statisk prioritering
    af en flygtig ressource peger altid på det der virkede sidst nogen kiggede.
    """
    grunde: list[str] = []
    for token, source in _claude_token_sources():
        if _is_dead(token):
            grunde.append(f"{source}: målt død (HTTP 401)")
            continue
        return token, source
    # Ingen brugbar kilde. Navngiv hvad der blev prøvet, så en død kæde kan
    # diagnosticeres uden at nogen skal gætte hvilken kilde der svigtede.
    credential_token, credential_note = _claude_credentials_token()
    if not credential_token and credential_note:
        grunde.append(credential_note)
    if grunde:
        return "", "ingen levende Claude-token — " + "; ".join(grunde)
    return "", (
        "CLAUDE_CODE_OAUTH_TOKEN mangler i miljøet, i "
        f"{_CLAUDE_ENV_FILE} og i {_CLAUDE_CREDENTIALS_FILE}"
    )


def _claude_credentials_token() -> tuple[str, str]:
    """Claude Codes egen credentials-fil — den kilde CLI'en selv bruger.

    Målt 4/11-2026 på CheifOne: `claudeAiOauth.accessToken` + `expiresAt`
    (ms). Et udløbet token giver 401 fra både usage-endpointet og
    `claude -p`, så tilstanden rapporteres som MÅLT død med udløbstidspunktet
    i stedet for at ligne «kvoten kunne ikke måles».
    """
    path = Path(os.path.expanduser(_CLAUDE_CREDENTIALS_FILE))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError:  # filen findes ikke — saa er der ingen kilde tilbage
        return "", (
            "CLAUDE_CODE_OAUTH_TOKEN mangler i miljøet, i "
            f"{_CLAUDE_ENV_FILE} og i {path}"
        )
    except ValueError:  # filen er ikke JSON — behandl som ingen kilde
        return "", f"{path} kunne ikke parses som JSON"
    oauth = data.get("claudeAiOauth") if isinstance(data, dict) else None
    if not isinstance(oauth, dict):
        return "", f"{path} havde ingen claudeAiOauth-sektion"
    value = str(oauth.get("accessToken") or "").strip()
    if not value:
        return "", f"{path} havde intet accessToken"
    expires_ms = float(oauth.get("expiresAt") or 0.0)
    if expires_ms and expires_ms / 1000.0 <= time.time():
        # (7/12-2026) Et udløbet accessToken er ikke en død kilde når filen
        # bærer en ``refreshToken``: ``claude`` fornyer den selv ved næste
        # kald. Målt: preflighten erklærede ruten død og blokerede den, mens
        # `claude -p` svarede OK, skrev et nyt accessToken i samme fil og
        # gav HTTP 200 fra API'et. At kaste en fornyelig kilde væk er dyrere
        # end at lade dens ejer forny den.
        #
        # Uden en refreshToken findes der ingen fornyelsesvej, og så ER
        # udløbet en død kilde — vi må ikke starte et subprocess-kald for at
        # opdage det.
        if str(oauth.get("refreshToken") or "").strip():
            # Nøglen er credentials-IDENTITETEN (sti + udløbstid): en ny fil eller
            # et nyt udløb er ikke den gamle fejl og må forsøges.
            noegle = f"{path}:{int(expires_ms)}"
            afvist = _RENEWAL_FAILED.get(noegle)
            if afvist is not None and (time.monotonic() - afvist[0]) < RENEWAL_BACKOFF_SECONDS:
                note = afvist[1]
            else:
                fornyet, note = _forny_claude_credentials(path)
                if fornyet:
                    _RENEWAL_FAILED.pop(noegle, None)
                    return fornyet, "credentials_file (fornyet)"
                _RENEWAL_FAILED[noegle] = (time.monotonic(), note)
            return "", (
                f"Claude-tokenet i {path} er udløbet "
                f"({_epoch_iso(expires_ms / 1000.0)}) og kunne ikke fornyes: {note}"
            )
        return "", (
            f"Claude-tokenet i {path} er udløbet "
            f"({_epoch_iso(expires_ms / 1000.0)}) og har ingen refresh-token "
            "— log ind med `claude` igen"
        )
    return value, "credentials_file"


def _forny_claude_credentials(path: Path) -> tuple[str, str]:
    """Forny et udløbet accessToken gennem den kilde der ejer rotationen.

    ``refreshToken`` er en del af samme fil, og ``claude`` fornyer selv ved
    næste autentificerede kald. Vi kalder den derfor med den billigst mulige
    prompt og læser filen igen — i stedet for at erklære ruten død og bede
    brugeren logge ind på ny.

    Returnerer ``(token, "")`` ved succes og ``("", grund)`` ellers. Grunden
    skal kunne læses af en menneske uden at nogen gætter på hvad der gik galt.
    """
    import shutil
    import subprocess

    # Absolut sti: et PATH-opslag på «claude» i en tjenestes miljø er et
    # kodeudførelses-spørgsmål, og en manglende binær skal fejle HURTIGT i stedet
    # for at ramme timeouten (review 7/12-2026, R2).
    binaer = shutil.which("claude")
    if not binaer:
        return "", "claude findes ikke på PATH — kan ikke forny tokenet"
    logger.info("dispatch_quota: fornyer udløbet Claude-token med `claude -p ok` "
                "(et betalt kald; afskærmet i %.0f s ved fejl)", RENEWAL_BACKOFF_SECONDS)
    try:
        proc = subprocess.run(
            [binaer, "-p", "ok"],
            capture_output=True, text=True, timeout=90,
        )
    except (OSError, subprocess.SubprocessError) as exc:  # claude utilgængelig eller timede ud — grunden bæres videre i returværdien
        return "", f"kunne ikke kalde claude ({type(exc).__name__}): {exc}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:  # filen kan være væk eller ikke-JSON — begge er «ingen fornyelse», ikke en krasch
        return "", f"kunne ikke genlæse credentials efter fornyelse: {exc}"
    oauth = data.get("claudeAiOauth") if isinstance(data, dict) else None
    nyt = str((oauth or {}).get("accessToken") or "").strip()
    ny_expires_ms = float((oauth or {}).get("expiresAt") or 0.0)
    if nyt and (not ny_expires_ms or ny_expires_ms / 1000.0 > time.time()):
        return nyt, ""
    return "", f"claude svarede exit {proc.returncode} uden at forny tokenet"


def _probe_claude_usage(token: str) -> tuple[str, str, dict[str, Any] | None]:
    """Ét kald mod usage-endpointet. Returnerer (status, detail, data).

    ``status``: ``ok`` · ``dead`` (HTTP 401 — tokenet er afvist, det ER viden)
    · ``scope`` (403 fordi tokenet mangler ``user:profile``; det kan stadig
    kalde inference, så det må aldrig blive et dødt token) · ``error`` (alt
    andet — vi ved det ikke, og uvidenhed må ikke ligne et brugt kvote).
    """
    request = urllib.request.Request(_CLAUDE_USAGE_URL, headers={
        "Authorization": f"Bearer {token}",
        "anthropic-beta": _CLAUDE_BETA,
        "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            body = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", errors="replace")[:300]
        except Exception:  # body er kun ekstra kontekst — HTTP-koden baerer aarsagen
            pass
        # 2026-11-05, maalt med et `claude setup-token`-token: det giver kun
        # inference-scopes. Det KAN koere `claude -p` (verificeret: svar OK,
        # exit 0), men kvote-endpointet kraever `user:profile` og svarer 403
        # `oauth_scope_insufficient`. Det er hverken et doedt token eller en
        # netvaerksfejl — og det maa ALDRIG blive hard_block, for saa blokerer
        # preflighten en backend der virker. Beskeden skal navngive det der
        # mangler, saa den ikke bliver jagtet som et netvaerksproblem.
        if "oauth_scope_insufficient" in detail or "required_scopes" in detail:
            return "scope", (
                "tokenet mangler scopet user:profile "
                "(et `claude setup-token` har kun inference — kald virker)"
            ), None
        if e.code == 401:
            return "dead", detail.strip(), None
        return "error", f"HTTP {e.code} fra kvote-endpointet: {detail.strip()}", None
    except Exception as e:  # netvaerksfejl maa ikke blive et falsk «kvoten er brugt»
        return "error", f"kvote-endpointet kunne ikke nås ({type(e).__name__}: {e})", None

    try:
        data = json.loads(body)
    except ValueError as e:  # endpointet kan svare HTML ved proxy-fejl
        return "error", f"svaret fra kvote-endpointet var ikke JSON: {e}", None
    if not isinstance(data, dict):
        return "error", "svaret var ikke et objekt", None
    return "ok", "", data


def _load_claude_quota() -> QuotaReading:
    """Kvote for Claude, målt med første LEVENDE token.

    Et 401 markerer kilden som målt død og den næste kilde prøves i SAMME
    kald. Det er den del der gør kæden selvhelbredende: uden den ville et
    dødt token i miljøet blokere preflighten hver gang, også når en levende
    credentials-fil lå lige ved siden af (målt 6/12-2026).
    """
    proevet: set[str] = set()
    sidste_401 = ""
    while True:
        token, source = _claude_token()
        if not token:
            return QuotaReading(
                ok=False, backend="claude", error=source,
                hard_block="målt død" in source or "udløbet" in source,
            )
        fp = _fingerprint(token)
        if fp in proevet:
            return QuotaReading(
                ok=False, backend="claude", hard_block=True,
                error=sidste_401 or "alle Claude-token-kilder blev afvist (HTTP 401)",
            )
        proevet.add(fp)

        status, detail, data = _probe_claude_usage(token)
        if status == "dead":
            _mark_dead(token)
            sidste_401 = (
                f"tokenet fra {source} blev afvist (HTTP 401) — forny "
                f"CLAUDE_CODE_OAUTH_TOKEN i {_CLAUDE_ENV_FILE}: {detail}"
            )
            continue
        if status in ("scope", "error"):
            return QuotaReading(ok=False, backend="claude", error=detail)

        five = data.get("five_hour") or {}
        week = data.get("seven_day") or {}
        if not five and not week:
            return QuotaReading(
                ok=False, backend="claude",
                error="svaret havde hverken five_hour eller seven_day",
            )

        values = {
            "five_hour_pct": float(five.get("utilization") or 0.0),
            "five_hour_resets_at": str(five.get("resets_at") or ""),
            "seven_day_pct": float(week.get("utilization") or 0.0),
            "seven_day_resets_at": str(week.get("resets_at") or ""),
            "token_source": source,
        }
        return QuotaReading(
            ok=True, backend="claude", values=values, observed_at=_now_iso(),
        )


def claude_quota() -> QuotaReading:
    """5-timers og ugentlig kvote for Claude. Cachet i 60 s PR. credential.

    MÅLT 6/12-2026: cachen var keyed på backend alene. Et token der blev målt
    dødt lagde sin ``hard_block`` i ``_CACHE["claude"]``, og et roteret,
    levende token fik den dom serveret i op til ``CACHE_TTL_SECONDS`` —
    preflighten blokerede altså en backend der virkede, fordi cachen talte om
    et token der ikke længere var i brug. Målt: efter rotation svarede kaldet
    ``hard_block=True, cached=True`` uden ét HTTP-kald.

    ``_DEAD_TOKENS`` var allerede fingerprint-baseret og ramte derfor ikke det
    nye token; det var udelukkende cache-nøglen der var for grov. Nøglen bærer
    nu credential-identiteten, så en rotation giver et koldt hit i stedet for
    en genbrugt dom om et token der er skiftet.
    """
    token, _source = _claude_token()
    return _cached(
        f"claude:{_fingerprint(token) if token else 'ingen-levende'}",
        _load_claude_quota,
    )


# ── Codex ───────────────────────────────────────────────────────────────────

_MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}

_CODEX_RESET_RE = re.compile(
    r"try again at ([A-Z][a-z]{2}) (\d{1,2})(?:st|nd|rd|th)?,? (\d{4}) (\d{1,2}):(\d{2}) (AM|PM)"
)


def _codex_usage_limit_reset(tail: str) -> float | None:
    """Epoch for «try again at …» naar den seneste rollout doede paa usage limit.

    Tiden i beskeden er LOKAL (målt 4/11-2026: «2:09 AM» svarede til 01:09 UTC
    i rate_limits), så den parses som naiv lokal tid og konverteres af
    `timestamp()`.
    """
    if "usage limit" not in tail:
        return None
    matches = _CODEX_RESET_RE.findall(tail)
    if not matches:
        return None
    mon, day, year, hour, minute, ampm = matches[-1]
    # Maaneden mappes eksplicit: `%b` er LOCALE-afhaengig, og paa en dansk
    # LC_TIME fejler strptime paa «Nov». Det ville goere vagten tavst
    # inaktiv paa netop den maskine den skal vogte.
    month = _MONTHS.get(mon)
    if month is None:
        return None
    try:
        parsed = datetime(
            int(year), month, int(day),
            int(hour) % 12 + (12 if ampm == "PM" else 0),
            int(minute),
        )
    except ValueError:  # ugyldig dato i beskeden — ingen paalidelig reset-tid
        return None
    return parsed.timestamp()


_ROLLOUT_LOOKBACK = 10


def _recent_rollouts(limit: int = _ROLLOUT_LOOKBACK) -> list[Path]:
    """De `limit` nyeste rollout-filer, nyeste foerst."""
    root = Path(os.path.expanduser(_CODEX_SESSIONS))
    if not root.is_dir():
        return []
    dated: list[tuple[float, Path]] = []
    for candidate in root.glob("*/*/*/rollout-*.jsonl"):
        try:
            dated.append((candidate.stat().st_mtime, candidate))
        except OSError:  # filen kan vaere slettet midt i glob — spring over
            continue
    dated.sort(key=lambda item: item[0], reverse=True)
    return [path for _, path in dated[:limit]]


def _rate_limits_in(tail: str) -> dict[str, Any] | None:
    for line in reversed(tail.splitlines()):
        if '"rate_limits"' not in line:
            continue
        try:
            event = json.loads(line)
        except ValueError:  # ikke-JSON-linje i rollout — spring over
            continue
        limits = _find_key(event, "rate_limits")
        if limits:
            return limits
    return None


def _tail_text(path: Path, limit: int = 200_000) -> str:
    """Rollout-filer kan være store; rate_limits står i den nyeste hale."""
    size = path.stat().st_size
    with path.open("rb") as handle:
        if size > limit:
            handle.seek(size - limit)
        return handle.read().decode("utf-8", errors="replace")


def _find_key(node: Any, key: str) -> dict[str, Any] | None:
    """Event-strukturen er pakket ind; vi leder efter nøglen, ikke efter en sti."""
    if isinstance(node, dict):
        value = node.get(key)
        if isinstance(value, dict):
            return value
        for child in node.values():
            found = _find_key(child, key)
            if found is not None:
                return found
    elif isinstance(node, list):
        for child in node:
            found = _find_key(child, key)
            if found is not None:
                return found
    return None


def _load_codex_quota() -> QuotaReading:
    candidates = _recent_rollouts()
    if not candidates:
        return QuotaReading(
            ok=False, backend="codex",
            error=f"ingen rollout-fil under {_CODEX_SESSIONS} — codex er ikke kørt her",
        )
    # Den nyeste fil baerer ikke altid rate_limits (maalt 6/11-2026: nyeste
    # var fra 09:44 uden feltet, den seneste MED var 13 timer gammel). Gaa
    # baglaens til den foerste fil der faktisk har tallene.
    path: Path | None = None
    tail = ""
    mtime = 0.0
    limits: dict[str, Any] | None = None
    unreadable: list[str] = []
    for candidate in candidates:
        try:
            cand_tail = _tail_text(candidate)
            cand_mtime = candidate.stat().st_mtime
        except OSError as e:  # filen kan vaere ryddet mellem glob og laesning
            unreadable.append(f"{candidate.name}: {e}")
            continue
        found = _rate_limits_in(cand_tail)
        if found:
            path, tail, mtime, limits = candidate, cand_tail, cand_mtime, found
            break

    if path is None or not limits:
        detail = f" ({len(unreadable)} ulæselige: {unreadable[0]})" if unreadable else ""
        return QuotaReading(
            ok=False, backend="codex",
            error=(
                f"ingen rate_limits i de {len(candidates)} nyeste rollout-filer "
                f"(nyeste: {candidates[0].name}) — prøvede {len(candidates)} filer{detail}"
            ),
        )

    now = time.time()
    # Codex melder «opbrugt» som primary=null/secondary=null PLUS en
    # task_complete med usage-limit-fejl. Uden dette læses null som 0 % —
    # altså «der er masser tilbage» — og preflighten slipper en dispatch
    # igennem der dør efter sekunder. Målt 4/11-2026: kvoten var tør, mens
    # læseren svarede «0 % brugt».
    blocked_until = _codex_usage_limit_reset(tail)
    if blocked_until is not None and blocked_until > now:
        return QuotaReading(
            ok=True, backend="codex",
            values={
                "primary_pct": 100.0,
                "primary_resets_at": _epoch_iso(blocked_until),
                "primary_expired": False,
                "secondary_pct": 0.0,
                "secondary_resets_at": "",
                "secondary_expired": False,
                "plan_type": str(limits.get("plan_type") or ""),
                "rate_limit_reached_type": "usage_limit",
                "age_seconds": round(now - mtime, 1),
                "source_file": str(path),
                "evidence": "task_complete usage limit",
            },
            observed_at=_epoch_iso(mtime),
            hard_block=True,
            stale_hours=round(max(0.0, now - mtime) / 3600, 2),
        )

    primary = limits.get("primary") or {}
    secondary = limits.get("secondary") or {}

    p_reset = float(primary.get("resets_at") or 0.0)
    s_reset = float(secondary.get("resets_at") or 0.0)
    p_pct = float(primary.get("used_percent") or 0.0)
    s_pct = float(secondary.get("used_percent") or 0.0)

    # Et vindue hvis reset-tidspunkt er passeret, er nulstillet. Det er
    # aritmetik på et målt tidspunkt — ikke et gæt på forbruget.
    p_expired = bool(p_reset and p_reset < now)
    s_expired = bool(s_reset and s_reset < now)
    if p_expired:
        p_pct = 0.0
    if s_expired:
        s_pct = 0.0

    values = {
        "primary_pct": p_pct,
        "primary_resets_at": _epoch_iso(p_reset),
        "primary_expired": p_expired,
        "primary_window_minutes": primary.get("window_minutes"),
        "secondary_pct": s_pct,
        "secondary_resets_at": _epoch_iso(s_reset),
        "secondary_expired": s_expired,
        "secondary_window_minutes": secondary.get("window_minutes"),
        "plan_type": str(limits.get("plan_type") or ""),
        "rate_limit_reached_type": limits.get("rate_limit_reached_type"),
        "age_seconds": round(now - mtime, 1),
        "source_file": str(path),
    }
    return QuotaReading(
        ok=True, backend="codex", values=values, observed_at=_epoch_iso(mtime),
        stale_hours=round(max(0.0, now - mtime) / 3600, 2),
    )


def codex_quota() -> QuotaReading:
    """5-timers (300 min) og ugentlig (10080 min) kvote for Codex."""
    return _cached("codex", _load_codex_quota)


def agy_quota() -> QuotaReading:
    """Antigravity CLI'ens kvote, læst fra ``agy usage`` (se ``dispatch_quota_agy``)."""
    from core.services.dispatch_quota_agy import load_agy_quota

    return _cached("agy", load_agy_quota)


def _reading_for(backend: str) -> QuotaReading:
    """Målingen for netop denne backend — eller «jeg ved det ikke».

    (6/12-2026) Her stod ``return codex_quota()`` som sidste gren, så ETHVERT
    ukendt navn blev maalt som Codex uden en advarsel: ``quota_preflight(
    "claude-cli")`` svarede med Codex' 50 % ugentlige vindue og et grønt lys
    der handlede om en anden backend. Det er samme fejlform som den stille
    rute-erstatning: et fald-tilbage der vælger en RETNING i stedet for at
    standse. Produktionskaldestederne mapper korrekt via ``_QUOTA_BACKEND``
    (``claude-cli`` -> ``claude``), så fejlen ramte ikke driften — men en
    forkert måling der ser gyldig ud er ikke en mindre fejl af den grund.

    Ukendt navn giver ``ok=False``: ``quota_preflight`` oversætter det til
    ``severity="unknown"`` og lader dispatchen fortsætte, fordi en målefejl
    ikke er bevis for at kvoten er opbrugt.
    """
    if backend == "claude":
        return claude_quota()
    if backend == "agy":
        return agy_quota()
    if backend == "codex":
        return codex_quota()
    return QuotaReading(
        ok=False,
        backend=str(backend or ""),
        error=f"ukendt kvote-backend {backend!r} — der findes ingen måling for den",
    )


# ── Preflight ──────────────────────────────────────────────────────────────

def _agy_family(model: str) -> str:
    """Hvilken agy-kvotefamilie en model trækker på.

    ``agy usage`` melder to familier: ``Gemini Models`` og ``Claude and GPT
    models``. Uden ``--model`` bruger CLI'en Gemini; et modelnavn der starter
    med ``claude`` eller ``gpt`` hører til den anden familie. Ukendt/tomt
    giver Gemini — det er CLI'ens egen standard, ikke et gæt.
    """
    m = str(model or "").strip().lower()
    if m.startswith("claude") or m.startswith("gpt"):
        return "claude_gpt"
    return "gemini"


def _windows(reading: QuotaReading, model: str = "") -> list[tuple[str, float, str]]:
    """(label, pct, resets_at) for BEGGE vinduer — det korteste først.

    Den ugentlige kvote har ligget i målingen hele tiden (`seven_day_pct` /
    `secondary_pct`), men blev før 24/11-2026 aldrig vist: en dispatch kunne
    ramme det ugentlige loft midt i et 5-timers-vindue der så friskt ud, og
    begrundelsen ville sige «20 % brugt» mens sandheden var «100 % brugt».
    Målt 24/11-2026: codex' `secondary_pct` blev læst og kasseret.
    """
    if reading.backend == "claude":
        return [
            ("5-timers-kvoten", float(reading.get("five_hour_pct") or 0.0),
             str(reading.get("five_hour_resets_at") or "")),
            ("den ugentlige kvote", float(reading.get("seven_day_pct") or 0.0),
             str(reading.get("seven_day_resets_at") or "")),
        ]
    if reading.backend == "agy":
        # (18/12-2026) agy har TO kvotefamilier med hvert sit budget:
        # Gemini og Claude/GPT. Uden et eksplicit --model bruger CLI'en
        # Gemini, og det er den familie preflighten historisk målte. Men en
        # dispatch med --model claude-sonnet-5-5-high bruger Claude/GPT-
        # familiens vinduer — og blev afvist på Gemini-tallene, som den ikke
        # rører. Familien vælges derfor ud fra modellen.
        family = _agy_family(model)
        prefix = "claude_gpt" if family == "claude_gpt" else "gemini"
        label = "Claude/GPT" if family == "claude_gpt" else "Gemini"
        # Et vindue CLI'en selv melder «disabled» findes ikke, og må ikke
        # formateres som «0 % brugt» — det ville være en grøn vi aldrig målte.
        # Målt 12/12-2026: agy 1.5.29 slog Gemini-familiens 5-timers-vindue
        # fra, mens det ugentlige stod på 0 % tilbage (altså 100 % brugt).
        agy_windows: list[tuple[str, float, str]] = []
        if not reading.get(f"{prefix}_five_hour_disabled"):
            agy_windows.append(
                (f"Antigravitys 5-timers-vindue ({label})",
                 float(reading.get(f"{prefix}_five_hour_pct") or 0.0),
                 str(reading.get(f"{prefix}_five_hour_resets_at") or "")))
        agy_windows.append(
            (f"Antigravitys ugentlige vindue ({label})",
             float(reading.get(f"{prefix}_weekly_pct") or 0.0),
             str(reading.get(f"{prefix}_weekly_resets_at") or "")))
        return agy_windows
    # Codex' vinduer har ikke faste pladser: CLI'en kan lægge det KORTE
    # vindue i `primary` og det lange i `secondary` — eller omvendt. Målt
    # 12/12-2026: `primary_window_minutes` var 10080, altså en UGE, men
    # etiketten sagde «5-timers-vindue». Et ugentligt loft på 91 % så dermed
    # ud som noget der nulstiller om fem timer, mens det i virkeligheden
    # først nulstiller 15/12. Det er den forkerte horisont at planlægge efter,
    # og etiketten skal derfor følge tallet — ikke rækkefølgen.
    def _codex_label(prefix: str) -> str:
        fallback = "Codex' 5-timers-vindue" if prefix == "primary" else "Codex' ugentlige vindue"
        try:
            minutes = int(reading.get(f"{prefix}_window_minutes") or 0)
        except (TypeError, ValueError):  # feltet kan mangle eller vaere en streng: etiketten er kosmetisk, saa fald tilbage frem for at kaste
            minutes = 0
        if minutes <= 0:
            return fallback
        if minutes >= 1440:
            return "Codex' ugentlige vindue"
        if minutes % 60 == 0:
            return f"Codex' {minutes // 60}-timers-vindue"
        return f"Codex' {minutes}-minutters vindue"

    return [
        (_codex_label("primary"), float(reading.get("primary_pct") or 0.0),
         str(reading.get("primary_resets_at") or "")),
        (_codex_label("secondary"), float(reading.get("secondary_pct") or 0.0),
         str(reading.get("secondary_resets_at") or "")),
    ]


def _format_windows(windows: list[tuple[str, float, str]], *, peak_label: str,
                    peak_pct: float, peak_reset: str) -> str:
    """Én linje der nævner begge vinduer, med det højeste som det bærende.

    Den bevarer den gamle form («N % af <vindue> er brugt — reset …») for det
    vindue der afgør sagen, så eksisterende læsere og tests ser det samme,
    og tilføjer det andet vindue bagefter i stedet for at erstatte det.
    """
    head = f"{peak_pct:.0f} % af {peak_label} er brugt — reset {peak_reset or 'ukendt'}"
    andre = [
        f"{pct:.0f} % af {label} (reset {reset or 'ukendt'})"
        for label, pct, reset in windows
        if (label, pct, reset) != (peak_label, peak_pct, peak_reset)
    ]
    return head + (" · " + " · ".join(andre) if andre else "")


#: Navne ``_reading_for`` har en måling for. Holdes i takt af en test.
KNOWN_BACKENDS = frozenset({"claude", "codex", "agy"})


def quota_preflight(backend: str, model: str = "") -> dict[str, Any]:
    """Skal denne dispatch startes? Svar FØR worktreet oprettes.

    `severity`: ok · warn · block · unknown. `unknown` betyder at kvoten ikke
    kunne måles — og der fortsættes, fordi en målefejl ikke er et bevis for
    at kvoten er opbrugt.

    Siden 24/11-2026 afgør det HØJESTE af de to vinduer, og begge oplyses.
    Før blev kun 5-timers set; et ugentligt loft på 100 % slap igennem som
    «ok» og dræbte dispatchen sekunder efter worktreet var oprettet — samme
    spild som blokeringen findes for at undgå.

    (6/12-2026) Et UKENDT backend-navn (fx provider-navnet ``agy-cli`` i
    stedet for ``agy``) afvises eksplicit med ``allow=False, severity="block"``.
    Det er en kalderfejl, ikke en målefejl: «kvoten kunne ikke måles» er
    uvidenhed om en kvote der findes, mens et navn uden måling er et
    spørgsmål der aldrig kunne besvares — og «kør bare» på det er en tavs grøn.
    Produktionskaldestederne sender ``_QUOTA_BACKEND[provider]`` (altid
    ``claude``/``codex``/``agy``) og er upåvirkede. Der gættes bevidst ikke på
    en oversættelse af provider-navne her: mappingen ejes af
    ``agent_cli_backend`` og en kopi ville kunne glide fra den.
    """
    if backend not in KNOWN_BACKENDS:
        return {
            "allow": False, "severity": "block",
            "reason": (
                f"ukendt kvote-backend {backend!r} — forventer en af "
                f"{sorted(KNOWN_BACKENDS)} (ikke provider-navnet); "
                "dispatchen afvises i stedet for at fortsætte uden måling"
            ),
            "pct": None, "resets_at": "",
            "reading": _reading_for(backend),
        }
    reading = _reading_for(backend)
    if not reading.ok:
        if reading.hard_block:
            # Maalt doed (fx udloebet token). Det er viden, ikke uvidenhed —
            # og kontrakten siger bloker paa viden.
            return {
                "allow": False, "severity": "block",
                "reason": reading.error,
                "pct": None, "resets_at": "", "reading": reading,
            }
        return {
            "allow": True, "severity": "unknown",
            "reason": f"kvoten kunne ikke måles ({reading.error}) — dispatchen fortsætter",
            "pct": None, "resets_at": "", "reading": reading,
        }

    windows = _windows(reading, model)
    peak_label, peak_pct, peak_reset = max(windows, key=lambda w: w[1])
    reason = _format_windows(
        windows, peak_label=peak_label, peak_pct=peak_pct, peak_reset=peak_reset
    )
    # En måling fra en fil der ikke er rørt i flere timer ser frisk ud uden
    # denne linje. Codex' kvote læses fra en rollout-fil, og 24/11-2026 var
    # den nyeste otte dage gammel — «0 % brugt» var ikke en måling af nu.
    if reading.stale_hours >= 0:
        reason += f" [måling {reading.stale_hours:.1f} t gammel]"

    # Er målingen ældre end friskhedsgrænsen, er den ikke et svar — den er en
    # erindring. Vi ved ikke om kvoten er brugt op siden, og et gammelt «0 %»
    # må ikke læses som «der er masser tilbage»: MÅLT 27/11-2026 slap præcis
    # det en dispatch igennem der døde efter 48 sekunder.
    #
    # Den går til `unknown`, ikke `block`: kontrakten er «bloker på viden,
    # fortsæt på uvidenhed». En gammel fil er uvidenhed, ikke bevis for tørke.
    if reading.stale_hours >= STALE_LIMIT_HOURS:
        return {
            "allow": True,
            "severity": "unknown",
            "reason": (
                f"kvoten er ikke målt i {reading.stale_hours:.1f} t "
                f"(grænse {STALE_LIMIT_HOURS:.0f} t) — dispatchen fortsætter, "
                f"men tallet «{reason}» er ikke et svar om nu"
            ),
            "pct": None,
            "resets_at": "",
            "windows": [
                {"label": label, "pct": pct, "resets_at": reset}
                for label, pct, reset in windows
            ],
            "stale_hours": reading.stale_hours,
            "reading": reading,
        }

    severity = "ok"
    if peak_pct >= BLOCK_PCT:
        severity = "block"
    elif peak_pct >= WARN_PCT:
        severity = "warn"

    return {
        "allow": severity != "block",
        "severity": severity,
        "reason": reason,
        "pct": peak_pct,
        "resets_at": peak_reset,
        "windows": [
            {"label": label, "pct": pct, "resets_at": reset}
            for label, pct, reset in windows
        ],
        "stale_hours": reading.stale_hours,
        "reading": reading,
    }


def quota_advisory(backend: str) -> dict[str, Any]:
    """Kvoten til VISNING ved en bestilling — uanset om den blokerer.

    `quota_preflight` svarer «må jeg starte?» og er tavs når svaret er ja.
    Denne svarer «hvordan ser det ud?», så bestillingen kan bære begge
    vinduer med sig. Uden den er den ugentlige kvote kun synlig i det
    øjeblik den allerede har stoppet arbejdet — altså for sent til at
    vælge en anden rute.
    """
    reading = _reading_for(backend)
    if not reading.ok:
        return {
            "measured": False,
            "backend": backend,
            "reason": reading.error,
            "stale_hours": reading.stale_hours,
        }
    return {
        "measured": True,
        "backend": backend,
        "windows": [
            {"label": label, "pct": pct, "resets_at": reset}
            for label, pct, reset in _windows(reading)
        ],
        "stale_hours": reading.stale_hours,
        "observed_at": reading.observed_at,
    }
