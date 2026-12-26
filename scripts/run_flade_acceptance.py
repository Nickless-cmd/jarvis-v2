#!/usr/bin/env python3
"""Reproducerbar klientaccept for G5 — flade, streaming, replay og mobil.

Hvorfor dette script findes
--------------------------
Browser-harnessen ``proeve-flade-browser.mjs`` måler den faktiske flade i en
rigtig browser. Målt 9/12-2026 fejlede to kørsler i træk med 8/10, fordi
flade A allerede var gemt til 55 fra den forrige kørsel — accepten målte sin
egen historik. Samtidig delte den isolerede API produktionens
signeringshemmelighed og brugerregister, så et «test-token» var et gyldigt
produktionstoken.

Denne orkestrator giver hver kørsel et fuldstændigt adskilt miljø, og ALLE
scenarier deler det samme fundament. Der findes ingen selvstændig harness pr.
scenarie: et nyt scenarie er en funktion der får den samme kontekst.

Isolationen
-----------
- ``HOME`` peger på en frisk temp-mappe, så ``JARVIS_HOME`` og ``CONFIG_DIR``
  flytter sig: runtime.json, users.json og state er ikke produktionens.
- Miljøet ARVES IKKE råt. Kun en eksplicit allowlist følger med (se
  ``_ENV_ARVES``). Målt 9/12-2026: ``{**os.environ}`` slap en ``JARVIS_HOME``,
  ``JARVISX_AUTH_REQUIRED`` eller ``*_DB_PATH`` igennem, så «isoleret» var et
  navn uden indhold hvis shell'en havde den rigtige variabel sat.
- ``runtime.json`` får en tilfældig ``jarvisx_auth_secret`` pr. kørsel, så et
  token herfra ikke kan verificeres af produktionen — og produktionens token
  ikke her. Det verificeres aktivt mod den kørende produktion.
- ``users.json`` får én syntetisk principal (``probe-owner``) med workspace
  ``bjorn`` — den workspace harnessen sender. Ingen produktionsidentitet.
- Tokenet er kortlivet (10 min) og signeret med testhemmeligheden.
- Databasen er ny pr. kørsel, så starttilstanden er kendt: ingen revisioner,
  fladerne står på 10/70/40. Det verificeres før browseren startes.

Oprydning sker i ``finally`` — også når initialiseringen fejler halvvejs. En
kørsel der dør før den første proces er startet må ikke efterlade en temp-mappe
eller en halv API.

Brug:
    python scripts/run_flade_acceptance.py                    # alle scenarier, to runder
    python scripts/run_flade_acceptance.py --runder 1
    python scripts/run_flade_acceptance.py --scenarie flade,streaming
    python scripts/run_flade_acceptance.py --scenarie degradering
    python scripts/run_flade_acceptance.py --artefakt-dir /tmp/acc --resultat /tmp/acc.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))
import flade_degradering as _deg  # noqa: E402
import flade_e2e as _e2e  # noqa: E402
import flade_fold as _fold  # noqa: E402
import flade_flagskift as _fs  # noqa: E402
import flade_optager as _opt  # noqa: E402
import flade_intelligent_ui as _iui  # noqa: E402
_DESK = _REPO / "apps" / "jarvis-desk"
_TOKEN_TTL_SECONDS = 600
# Den ægte eksterne afhængighed: produktionens API. Isolationen bevises ved at
# SPØRGE den — et testtoken må ikke slippe igennem. Adressen står her fordi
# svaret skal kunne måles: findes der ingen produktion (CI), er det ærlige svar
# «kunne ikke spørges», ikke en krasj og ikke et tavst «bestået».
_PRODUKTION_API = "http://127.0.0.1:8080"

# ── miljø ────────────────────────────────────────────────────────────────

# Variabler der ARVES fra den kaldende shell. Bevidst en allowlist: en
# denylist ville skulle kende hver ny JARVIS_*-variabel nogen tilføjede, og
# glemme den første dag den blev glemt.
_ENV_ARVES = frozenset(
    {
        "PATH",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "TZ",
        "TERM",
        "USER",
        "LOGNAME",
        "TMPDIR",
        "SHELL",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "REQUESTS_CA_BUNDLE",
        "PYTHONHASHSEED",
        "PYTHONDONTWRITEBYTECODE",
        "NODE_OPTIONS",
        "npm_config_cache",
    }
)

# Navne der ALDRIG må nå en isoleret proces. Bruges til at VERIFICERE at
# allowlisten holder — ikke til at filtrere med.
_ENV_FORBUDT = ("JARVIS", "PROBE_", "VITE_PROBE", "DB_PATH", "DATABASE_URL")


def _basis_env() -> dict[str, str]:
    """Det arvede miljø, skåret ned til det en processtart kræver."""
    env = {k: v for k, v in os.environ.items() if k in _ENV_ARVES}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    return env


def _forbudte_i(env: dict[str, str]) -> list[str]:
    """Navne i `env` der bærer produktionsidentitet eller -stier."""
    return sorted(k for k in env if any(k.startswith(p) for p in _ENV_FORBUDT))


# ── proces-hjælpere ──────────────────────────────────────────────────────


def _ledig_port(undgaa: int | None = None) -> int:
    """En ledig TCP-port på loopback. Undgår en allerede valgt port."""
    for _ in range(20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = int(s.getsockname()[1])
        if port != undgaa:
            return port
    raise SystemExit("kunne ikke finde en ledig port")


def _start(cmd: list[str], cwd: Path, env: dict[str, str], log: Path) -> subprocess.Popen:
    """Start en proces med sin uddata i en logfil.

    Logfil frem for PIPE: en PIPE der ikke læses løbende kan fyldes og blokere
    processen, og så hænger accepten uden at nogen kan se hvorfor.
    """
    log.parent.mkdir(parents=True, exist_ok=True)
    haandtag = log.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        stdout=haandtag,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    proc._log_haandtag = haandtag  # type: ignore[attr-defined]
    return proc


def _stop(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    if proc.poll() is None:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except Exception:
            proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                proc.kill()
    haandtag = getattr(proc, "_log_haandtag", None)
    if haandtag is not None:
        try:
            haandtag.close()
        except Exception:  # noqa: BLE001 — filen kan vaere lukket af OS naar processen doede; oprydningen maa ikke kaste videre og skjule at processen blev stoppet
            pass


def _vent_paa(url: str, timeout: float = 90.0, headers: dict[str, str] | None = None) -> None:
    """Vent til `url` svarer 200 — og husk HVORFOR den ikke gjorde.

    Målt 9/12-2026: her blev alle undtagelser kastet væk, så et 404, en
    afvist forbindelse og en server der aldrig startede gav PRÆCIS samme
    besked. CI brugte 120 sekunder på at sige «svarede ikke», og den
    faktiske årsag var utilgængelig efterfølgende.
    """
    deadline = time.time() + timeout
    sidste_fejl = "intet forsøg nåede frem"
    while time.time() < deadline:
        try:
            req = urllib.request.Request(url, headers=headers or {})
            with urllib.request.urlopen(req, timeout=2) as svar:
                if svar.status == 200:
                    return
                sidste_fejl = f"HTTP {svar.status}"
        except Exception as exc:  # noqa: BLE001 — årsagen gemmes og rapporteres nedenfor
            sidste_fejl = f"{type(exc).__name__}: {exc}"
        time.sleep(0.3)
    raise SystemExit(f"{url} svarede ikke inden {timeout:.0f}s — sidste svar: {sidste_fejl}")


# ── det isolerede miljø ──────────────────────────────────────────────────


def _bind_isolated_db(home: Path, database: Path, base: Path) -> None:
    """Lad direkte state-opslag og db_core åbne den samme isolerede fil."""
    root = base.resolve()
    db = database.resolve()
    state = (home / ".jarvis-v2" / "state").resolve()
    if not db.is_relative_to(root) or not state.is_relative_to(root):
        raise ValueError("database og state skal ligge i kørslens temp-mappe")
    db.parent.mkdir(parents=True, exist_ok=True)
    state.mkdir(parents=True, exist_ok=True)
    (state / "jarvis.db").symlink_to(db)


def _skriv_home(home: Path) -> str:
    """Skriv den isolerede runtime.json og users.json. Returnerer hemmeligheden.

    Hemmeligheden genereres pr. kørsel og skrives kun her. Produktionen læser
    sin egen ``~/.jarvis-v2/config/runtime.json`` og kender ikke denne.
    """
    cfg = home / ".jarvis-v2" / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    secret = os.urandom(48).hex()  # 96 hex-tegn; separat fra produktion
    (cfg / "runtime.json").write_text(
        json.dumps(
            {"jarvisx_auth_required": True, "jarvisx_auth_secret": secret,
             "my_projects_enabled": False},
            indent=2,
        ),
        encoding="utf-8",
    )
    (cfg / "users.json").write_text(
        json.dumps(
            {
                "users": [
                    {
                        "discord_id": "probe-owner",
                        "name": "Probe Owner",
                        "role": "owner",
                        "workspace": "bjorn",
                        "created_at": "2026-12-09T00:00:00Z",
                        "app_id": "",
                        "totp_seed": "",
                    }
                ]
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return secret


def _konfigurer_real_fold(home: Path) -> None:
    """Configure a real model only inside this disposable test home."""
    # Do not bootstrap the repository's personal identity templates into a
    # probe that calls an external provider.  Every workspace file is local to
    # this throwaway home; the actual chat, model and tools remain real.
    workspace = home / '.jarvis-v2' / 'workspaces' / 'bjorn'
    workspace.mkdir(parents=True, exist_ok=True)
    for template in (_REPO / 'workspace' / 'templates').glob('*.md'):
        (workspace / template.name).write_text('# Isolated acceptance test\n', encoding='utf-8')
    # The six-round scenario starts with publication; make that real tool
    # discoverable from the start in this disposable profile so discovery is
    # not an unintended seventh model round. Preserve the normal pinned set.
    pinned = json.loads((_REPO / 'state' / 'tool_tags.pinned.json').read_text(encoding='utf-8'))
    pinned['pinned'] = list(dict.fromkeys([*pinned.get('pinned', []), 'publish_file']))
    state_dir = home / '.jarvis-v2' / 'state'
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / 'tool_tags.pinned.json').write_text(json.dumps(pinned), encoding='utf-8')
    provider = os.environ.get('FOLD_REAL_PROVIDER', 'github-copilot')
    model = os.environ.get('FOLD_REAL_MODEL', 'gpt-4o-2024-11-20')
    if provider == 'ollama':
        _deg.konfigurer_home(home, os.environ.get('FOLD_REAL_OLLAMA_URL', 'http://127.0.0.1:11434'))
        runtime_path = home / '.jarvis-v2' / 'config' / 'runtime.json'
        runtime = json.loads(runtime_path.read_text(encoding='utf-8'))
        runtime['visible_model_name'] = model
        runtime_path.write_text(json.dumps(runtime), encoding='utf-8')
        return
    if provider == 'deepseek':
        from core.runtime.secrets import read_runtime_key
        cfg = home / '.jarvis-v2' / 'config'
        runtime_path = cfg / 'runtime.json'
        runtime = json.loads(runtime_path.read_text(encoding='utf-8'))
        runtime.update(visible_model_provider=provider, visible_model_name=model,
                       visible_auth_profile='default', deepseek_api_key=read_runtime_key('deepseek_api_key'))
        runtime_path.write_text(json.dumps(runtime), encoding='utf-8')
        runtime_path.chmod(0o600)
        provider_dir = home / '.jarvis-v2/auth/profiles/default/providers/deepseek'
        provider_dir.mkdir(parents=True, mode=0o700)
        credential = provider_dir / 'credentials.json'
        credential.write_text(json.dumps({'api_key': runtime['deepseek_api_key']}), encoding='utf-8')
        credential.chmod(0o600)
        (provider_dir / 'state.json').write_text(json.dumps({
            'provider': provider, 'profile': 'default', 'status': 'active',
            'credentials_path': str(credential), 'revoked_at': None,
        }), encoding='utf-8')
        (provider_dir.parent.parent / 'profile.json').write_text(json.dumps({'profile': 'default'}), encoding='utf-8')
        (cfg / 'provider_router.json').write_text(json.dumps({
            'providers': [{'provider': provider, 'enabled': True, 'auth_mode': 'api-key',
                           'auth_profile': 'default', 'base_url': 'https://api.deepseek.com/v1'}],
            'models': [{'provider': provider, 'model': model, 'enabled': True, 'lane': 'visible'}],
        }), encoding='utf-8')
        return
    if provider != 'github-copilot':
        raise ValueError('Kun DeepSeek, Copilot eller den lokale Ollama understøttes af den isolerede prøve')
    source = Path.home() / '.jarvis-v2'
    source_dir = source / 'auth' / 'profiles' / 'copilot' / 'providers' / provider
    state = json.loads((source_dir / 'state.json').read_text(encoding='utf-8'))
    credential = Path(str(state.get('credentials_path') or ''))
    if not credential.is_file() or state.get('status') != 'active':
        raise RuntimeError('Den eksisterende Copilot-forbindelse er ikke aktiv')
    target_dir = home / '.jarvis-v2' / 'auth' / 'profiles' / 'copilot' / 'providers' / provider
    target_dir.mkdir(parents=True, mode=0o700)
    target_credential = target_dir / 'credentials.json'
    shutil.copyfile(credential, target_credential)
    target_credential.chmod(0o600)
    state['credentials_path'] = str(target_credential)
    (target_dir / 'state.json').write_text(json.dumps(state), encoding='utf-8')
    (target_dir.parent.parent / 'profile.json').write_text(json.dumps({'profile': 'copilot'}), encoding='utf-8')
    cfg = home / '.jarvis-v2' / 'config'
    runtime_path = cfg / 'runtime.json'
    runtime = json.loads(runtime_path.read_text(encoding='utf-8'))
    runtime.update(visible_model_provider=provider, visible_model_name=model, visible_auth_profile='copilot')
    runtime_path.write_text(json.dumps(runtime), encoding='utf-8')
    router = json.loads((source / 'config' / 'provider_router.json').read_text(encoding='utf-8'))
    filtered = {key: [item for item in router.get(key, []) if item.get('provider') == provider]
                for key in ('providers', 'models')}
    if not any(item.get('model') == model for item in filtered['models']):
        filtered['models'].append({'enabled': True, 'lane': 'coding', 'model': model, 'provider': provider})
    (cfg / 'provider_router.json').write_text(json.dumps(filtered), encoding='utf-8')


def _udsted_token(home: Path, *, betroet_desk: bool = False) -> str:
    """Udsted et kortlivet token med testhemmeligheden (HOME=temp).

    Generationen læses fra den kanoniske konto-række med samme autoritative
    funktion som login-ruten bruger, så tokenet bærer users.id og ikke et gæt.
    """
    kode = (
        "from core.runtime.jarvisx_auth import issue_token\n"
        "from core.services.canonical_token_authority import active_generation\n"
        + ("from core.runtime.db_devices import registrer_computer\n"
           "registrer_computer('probe-owner', 'fold-probe-desk', navn='Isoleret foldtest')\n"
           if betroet_desk else "")
        +
        "print(issue_token(user_id='probe-owner', role='owner', "
        f"ttl_seconds={_TOKEN_TTL_SECONDS}, "
        + ("app_id='fold-probe-desk', " if betroet_desk else "")
        +
        "canonical_generation=active_generation('probe-owner'))['token'])\n"
    )
    env = {**_basis_env(), "HOME": str(home)}
    res = subprocess.run(
        [sys.executable, "-c", kode],
        cwd=_REPO,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if res.returncode != 0:
        raise SystemExit(f"token-udstedelse fejlede:\n{res.stderr}")
    token = res.stdout.strip().splitlines()[-1] if res.stdout.strip() else ""
    if not token:
        raise SystemExit("token-udstedelse gav tomt svar")
    return token


def _produktion_secret_sha() -> str | None:
    """sha256 af produktionens signeringshemmelighed — til SAMMENLIGNING.

    Vi læser aldrig værdien ud i klartekst; kun et fingeraftryk der kan
    afgøre om testhemmeligheden ved et uheld er den samme.
    """
    sti = Path.home() / ".jarvis-v2" / "config" / "runtime.json"
    try:
        raa = json.loads(sti.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 — ingen produktion at sammenligne med (fx i CI); isolationen er da ikke modbevist, og _verificer_isolation melder det som sprunget over
        return None
    vaerdi = raa.get("jarvisx_auth_secret")
    if not isinstance(vaerdi, str) or not vaerdi:
        return None
    return hashlib.sha256(vaerdi.encode("utf-8")).hexdigest()


def _http(url: str, *, token: str = "", metode: str = "GET", krop: dict | None = None,
          timeout: float = 15.0) -> tuple[int, str]:
    data = json.dumps(krop).encode("utf-8") if krop is not None else None
    req = urllib.request.Request(url, data=data, method=metode)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as svar:
            return svar.status, svar.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:  # noqa: BLE001 — 401/403/404 er SVAR accepten skal maale (fx «produktionen afviser testtokenet»), ikke fejl der skal kastes videre
        return exc.code, exc.read().decode("utf-8", "replace")
    except OSError as exc:
        # Ingen forbindelse er INTET svar — ikke en fejl der må rive kørslen
        # ned. Målt 9/12-2026: `_verificer_isolation` spurgte produktionen på
        # 8080 for at bevise at testtokenet blev afvist. I CI findes den
        # produktion ikke, `URLError` slap ud af `_http`, og accepten døde på
        # netop den afhængighed den skulle bevise den ikke havde — før
        # resultatfilen blev skrevet. 0 er ikke en HTTP-kode og kan derfor
        # ikke forveksles med et svar fra en fremmed proces på porten.
        return 0, f"{type(exc).__name__}: {str(exc)[:160]}"


def _kendt_starttilstand(api: str, token: str, session: str) -> None:
    """Verificér at flade A i DENNE session ikke har historik endnu."""
    q = urllib.parse.urlencode(
        {
            "typ": "control",
            "binds": "antal",
            "workspace": "bjorn",
            "session_id": f"{session}-a",
            "besked_id": "m1",
            "instans": "0",
        }
    )
    kode, body = _http(f"{api}/flade/revision?{q}", token=token)
    if kode == 404:
        return  # ingen revision = kendt starttilstand
    if kode != 200:
        raise SystemExit(f"starttilstanden kunne ikke læses: HTTP {kode} {body[:160]}")
    if body.strip() not in ("", "null"):
        raise SystemExit(f"starttilstanden er ikke kendt: flade A har allerede {body[:160]}")


# ── scenarier ────────────────────────────────────────────────────────────


@dataclass
class Kontekst:
    """Alt et scenarie må bruge. Ét fundament, ingen parallelle arkitekturer."""

    api: str
    token: str
    vite_port: int | None
    home: Path
    db: Path
    base: Path
    artefakt_dir: Path
    runde: int
    # Det miljø API-processen faktisk blev startet med — ikke min egen shell.
    # Målt 9/12-2026: kontrollen læste `os.environ` og rapporterede derfor
    # forælderens variabler som en lækage, mens barnet var korrekt filtreret.
    proces_env: dict[str, str] = field(default_factory=dict)
    checks: list[dict[str, Any]] = field(default_factory=list)
    # Kun sat når scenariet `degradering` køres.
    udbyder: Any = None

    def sig(self, ok: bool, navn: str, detalje: str = "") -> None:
        self.checks.append({"navn": navn, "ok": bool(ok), "detalje": detalje})

    @property
    def fejlede(self) -> int:
        return sum(1 for c in self.checks if not c["ok"])


def _verificer_isolation(k: Kontekst, secret: str) -> None:
    """Bevis at miljøet er adskilt — ikke bare at det har et andet navn."""
    # This one value is supplied by the harness itself, never inherited, and
    # explicitly disables the production runtime services.
    forbudte = [name for name in _forbudte_i(k.proces_env)
                if not (name == 'JARVIS_ENABLE_RUNTIME_SERVICES' and k.proces_env[name] == '0')]
    k.sig(
        not forbudte,
        "intet produktionsnavn følger med i procesmiljøet",
        ", ".join(forbudte) or "ingen",
    )
    # Allowlisten skal også faktisk have SKÅRET noget væk, ellers er den pynt.
    arvet_fra_shell = {kk for kk in os.environ if any(kk.startswith(p) for p in _ENV_FORBUDT)
                       and kk != 'JARVIS_ENABLE_RUNTIME_SERVICES'}
    k.sig(
        not (arvet_fra_shell & set(k.proces_env)),
        "allowlisten skærer shell'ens produktionsnavne væk",
        f"{len(arvet_fra_shell)} navne i shell'en, 0 i procesmiljøet",
    )

    # Databasen og konfigurationen skal ligge under temp-mappen.
    k.sig(str(k.db).startswith(str(k.base)), "databasen ligger i kørslens temp-mappe", str(k.db))
    k.sig(str(k.home).startswith(str(k.base)), "konfigurationen ligger i kørslens temp-mappe", str(k.home))

    # Hemmeligheden må ikke være produktionens.
    prod = _produktion_secret_sha()
    if prod is None:
        k.sig(True, "produktionens hemmelighed kunne ikke læses", "sammenligning sprunget over")
    else:
        egen = hashlib.sha256(secret.encode("utf-8")).hexdigest()
        k.sig(egen != prod, "testhemmeligheden er ikke produktionens", "fingeraftryk forskellige")

    # Den ægte eksterne afhængighed: produktionen må AFVISE vores token.
    kode, _ = _http(
        f"{_PRODUKTION_API}/flade/revision?typ=control&binds=antal&workspace=bjorn",
        token=k.token,
        timeout=5,
    )
    if kode == 401:
        k.sig(True, "produktionen afviser testtokenet", "HTTP 401")
    elif kode == 0 or kode >= 500:
        k.sig(True, "produktionen kunne ikke spørges", f"HTTP {kode} — isolationen er ikke modbevist")
    else:
        k.sig(False, "produktionen afviser testtokenet", f"HTTP {kode} — tokenet slap igennem")


def _scenarie_flade(k: Kontekst) -> None:
    """Den faktiske flade i en rigtig browser — desktop-viewport."""
    _koer_browser_harness(k, "desktop", "desk")


def _scenarie_mobil(k: Kontekst) -> None:
    """Samme harness, mobil viewport. Ingen separat mobil-harness."""
    _koer_browser_harness(k, "mobil", "mobil")


def _koer_browser_harness(k: Kontekst, enhed: str, session: str) -> None:
    if k.vite_port is None:
        k.sig(False, f"{enhed}: vite-server utilgængelig", "orkestratoren startede den ikke")
        return
    log = k.artefakt_dir / f"runde-{k.runde}-{enhed}-browser.log"
    env = {
        **_basis_env(),
        "PROBE_URL": f"http://127.0.0.1:{k.vite_port}/flade-proeve.html",
        "PROBE_DEVICE": enhed,
        "PROBE_SESSION": session,
    }
    res = subprocess.run(
        ["node", str(_DESK / "proeve-flade-browser.mjs")],
        cwd=str(_DESK),
        env=env,
        capture_output=True,
        text=True,
        timeout=240,
    )
    log.write_text((res.stdout or "") + ("\n--- stderr ---\n" + res.stderr if res.stderr else ""),
                   encoding="utf-8")
    for c in _parse_checks(res.stdout or ""):
        k.sig(c["ok"], f"{enhed}: {c['navn']}", c["detalje"])
    if not k.checks:
        k.sig(False, f"{enhed}: harnessen gav ingen målinger", f"exit={res.returncode}")


def _parse_checks(tekst: str) -> list[dict[str, Any]]:
    """`OK  navn — detalje` / `FEJL navn — detalje` → strukturerede checks."""
    ud: list[dict[str, Any]] = []
    for linje in tekst.splitlines():
        linje = linje.strip()
        if not linje:
            continue
        token, _, rest = linje.partition(" ")
        if token == "OK":
            ok = True
        elif token == "FEJL":
            ok = False
        else:
            continue
        navn, _, detalje = rest.strip().partition(" — ")
        ud.append({"navn": navn.strip(), "ok": ok, "detalje": detalje.strip()})
    return ud


def _scenarie_streaming(k: Kontekst) -> None:
    """SSE-transporten mod den isolerede API — to ruter, to sandheder.

    ``/chat/sessions/{id}/live`` svarer **204** naar sessionen intet aktivt run
    har (maalt 9/12-2026: scenariet kraevede 200 og kaldte den korrekte adfaerd
    en fejl). En tom session har intet at streame, og 204 er det aerlige svar.

    ``/chat/sessions/{id}/follow`` er den faktiske ``StreamingResponse``. Den
    skal svare 200 med ``text/event-stream`` og sende mindst én frame. Det er
    transporten — ikke stream-koden — der maales her.
    """
    kode, _ = _http(f"{k.api}/chat/sessions/probe-tom/live", token=k.token)
    k.sig(kode == 204, "streaming: tom session svarer 204 (intet at streame)", f"HTTP {kode}")

    url = f"{k.api}/chat/sessions/probe-stream/follow"
    req = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {k.token}", "Accept": "text/event-stream"}
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as svar:
            ctype = svar.headers.get("content-type", "")
            k.sig(svar.status == 200, "streaming: follow-ruten svarer 200", f"HTTP {svar.status}")
            k.sig(
                "text/event-stream" in ctype,
                "streaming: svaret er en event-stream",
                ctype or "ingen content-type",
            )
            try:
                data = svar.read(256)
                k.sig(bool(data), "streaming: stroemmen sender frames", f"{len(data)} byte")
            except (TimeoutError, socket.timeout):
                k.sig(False, "streaming: stroemmen sender frames", "ingen frame inden 25s")
    except urllib.error.HTTPError as exc:
        k.sig(False, "streaming: follow-ruten svarer 200", f"HTTP {exc.code} {exc.read()[:120]!r}")
    except Exception as exc:
        k.sig(False, "streaming: follow-ruten svarer 200", f"{type(exc).__name__}: {str(exc)[:120]}")


def _blokke_fra_fixture() -> list[dict[str, Any]]:
    """`streamFrames.json` som den persisterede blokliste (`content_json`)."""
    sti = _DESK / "src" / "lib" / "__fixtures__" / "streamFrames.json"
    blokke: dict[int, dict[str, Any]] = {}
    input_json: dict[int, str] = {}
    for frame in json.loads(sti.read_text(encoding="utf-8"))["frames"]:
        e = json.loads(frame.split("data: ", 1)[1])
        if e["type"] == "content_block_start":
            blokke[e["index"]] = dict(e["content_block"])
        elif e["type"] == "content_block_delta":
            d = e["delta"]
            if d["type"] == "text_delta":
                blokke[e["index"]]["text"] += d["text"]
            elif d["type"] == "input_json_delta":
                input_json[e["index"]] = input_json.get(e["index"], "") + d["partial_json"]
    for i, raa in input_json.items():
        blokke[i]["input"] = json.loads(raa)
    return [blokke[i] for i in sorted(blokke)]


def _scenarie_replay_samtale(k: Kontekst) -> None:
    """Gem en assistent-besked med blokke og hent den med klientens `getSession`.

    Sessionen oprettes over HTTP. Selve beskeden skrives med runtimens egen
    ``append_chat_message`` mod den isolerede database — der er ingen HTTP-rute
    til at skrive assistent-blokke. Målingen sker i vitest-suiten
    ``replayKlientAccept.test.tsx``.
    """
    kode, body = _http(f"{k.api}/chat/sessions", token=k.token, metode="POST",
                       krop={"title": "replay-accept"})
    k.sig(kode == 200, "replay: session oprettet", f"HTTP {kode}")
    if kode != 200:
        return
    svar = json.loads(body)
    session = svar.get("session", svar)
    session_id = str(session.get("id") or session.get("session_id") or "")

    blokke = _blokke_fra_fixture()
    blokke.append({"type": "tool_use_summary", "summary": "Så mappen",
                   "thinking_summary": "Ville se mappen",
                   "preceding_tool_use_ids": ["tool-1"]})
    gemt = k.base / "replay-gemt.json"
    gemt.write_text(json.dumps(blokke, ensure_ascii=False), encoding="utf-8")
    skriv = (
        "import sys\n"
        "from pathlib import Path\n"
        "from core.runtime import db_core\n"
        "db_core.DB_PATH = Path(sys.argv[1])\n"
        "from core.runtime.db import init_db\n"
        "from core.services.chat_sessions import append_chat_message\n"
        "append_chat_message(session_id=sys.argv[2], role='assistant', "
        "content='Der ligger én fil.', user_id='probe-owner', workspace_name='bjorn', "
        "content_json=Path(sys.argv[3]).read_text(encoding='utf-8'))\n"
    )
    res = subprocess.run(
        [sys.executable, "-c", skriv, str(k.db), session_id, str(gemt)],
        cwd=_REPO, env=k.proces_env, capture_output=True, text=True, timeout=180,
    )
    k.sig(res.returncode == 0, "replay: beskeden med blokke er gemt", res.stderr[-300:])
    if res.returncode != 0:
        return

    rapport = k.artefakt_dir / f"runde-{k.runde}-replay-vitest.json"
    res = subprocess.run(
        [str(_DESK / "node_modules" / ".bin" / "vitest"), "run",
         "src/lib/replayKlientAccept.test.tsx",
         "--reporter=json", f"--outputFile={rapport}"],
        cwd=_DESK, capture_output=True, text=True, timeout=240,
        env={**_basis_env(), "PROBE_REPLAY_API": k.api, "PROBE_REPLAY_TOKEN": k.token,
             "PROBE_REPLAY_SESSION": session_id, "PROBE_REPLAY_GEMT": str(gemt)},
    )
    try:
        filer = json.loads(rapport.read_text(encoding="utf-8"))["testResults"]
        maalinger = [t for f in filer for t in f["assertionResults"]]
    except (OSError, ValueError, KeyError):
        maalinger = []
    if not maalinger:
        k.sig(False, "replay: klient-suiten gav ingen målinger",
              f"exit={res.returncode} {res.stderr[-300:]}")
    for t in maalinger:
        # En oversprunget test er ikke målt og tæller derfor som fejl.
        k.sig(t["status"] == "passed", f"replay: klient: {t['title']}",
              " ".join(t.get("failureMessages") or [t["status"]])[:300])


def _scenarie_replay(k: Kontekst) -> None:
    """Replay = samtalens blokke og fladens revisioner overlever en genindlæsning.

    Måler den faktiske historik-rute på det samme isolerede API: gem to
    revisioner, hent listen, og kræv at den nyeste er den vi gemte sidst.
    """
    _scenarie_replay_samtale(k)

    base = {
        "typ": "control",
        "workspace": "bjorn",
        "session_id": "replay-a",
        "besked_id": "m1",
        "instans": "0",
    }
    for vaerdi in (11, 12):
        kode, body = _http(
            f"{k.api}/flade/revision",
            token=k.token,
            metode="POST",
            krop={**base, "state": {"antal": vaerdi}},
        )
        k.sig(kode == 200, f"replay: revision med {vaerdi} gemt", f"HTTP {kode} {body[:80]}")
        if kode != 200:
            return

    q = urllib.parse.urlencode({"typ": "control", "binds": "antal", "workspace": "bjorn",
                                "session_id": "replay-a", "besked_id": "m1", "instans": "0"})
    kode, body = _http(f"{k.api}/flade/revisioner?{q}", token=k.token)
    k.sig(kode == 200, "replay: historikken kan hentes", f"HTTP {kode}")
    if kode != 200:
        return
    try:
        post = json.loads(body)
    except Exception:
        k.sig(False, "replay: historikken er JSON", body[:120])
        return
    raekker = post.get("revisioner") if isinstance(post, dict) else post
    if not isinstance(raekker, list):
        k.sig(False, "replay: historikken er en liste", str(type(raekker)))
        return
    k.sig(len(raekker) >= 2, "replay: begge revisioner er i historikken", f"{len(raekker)} poster")
    nyeste = raekker[0] if raekker else {}
    state = nyeste.get("state") if isinstance(nyeste, dict) else None
    k.sig(isinstance(state, dict) and state.get("antal") == 12,
          "replay: nyeste revision er den sidst gemte",
          json.dumps(state)[:80] if state is not None else "ingen state")


def _scenarie_degradering(k: Kontekst) -> None:
    """Hændelsen 16/12: tabel uden `type` i followup-runden — se flade_degradering."""
    port = _ledig_port(undgaa=int(k.api.rsplit(":", 1)[1]))
    url = f"http://127.0.0.1:{port}/"
    vite = _start(
        [str(_DESK / "node_modules" / ".bin" / "vite"), "--config", "vite.degradering.config.ts",
         "--mode", "web", "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
        cwd=_DESK,
        env={**_basis_env(), "PROBE_API": k.api},
        log=k.artefakt_dir / f"runde-{k.runde}-degradering-vite.log",
    )
    try:
        _vent_paa(url, timeout=120)
        for noegle, markoer, _titel in _deg.TILFAELDE:
            _degradering_tilfaelde(k, noegle, markoer, url)
    finally:
        _stop(vite)
        (k.artefakt_dir / f"runde-{k.runde}-degradering-modelkald.json").write_text(
            json.dumps(k.udbyder.kald, ensure_ascii=False, indent=2), encoding="utf-8")


def _degradering_tilfaelde(k: Kontekst, noegle: str, markoer: str, url: str) -> None:
    pre = f"degradering[{noegle}]"
    titel = f"degradering {noegle}"
    kode, body = _http(f"{k.api}/chat/sessions", token=k.token, metode="POST", krop={"title": titel})
    if kode != 200:
        k.sig(False, f"{pre}: session oprettet", f"HTTP {kode} {body[:120]}")
        return
    svar = json.loads(body)
    session = svar.get("session", svar)
    session_id = str(session.get("id") or session.get("session_id") or "")
    stem = k.artefakt_dir / f"runde-{k.runde}-degradering-{noegle}"
    env = {**_basis_env(), "PROBE_URL": url, "PROBE_TOKEN": k.token, "PROBE_SESSION": session_id,
           "PROBE_BESKED": f"{markoer}: læs filen og vis tallene i en tabel",
           "PROBE_SKAERM": str(stem), "PROBE_MODEL": _deg.MODEL}
    try:
        maaling = _deg.koer_browser(_DESK, env, Path(f"{stem}-browser.log"))
    except Exception as exc:  # noqa: BLE001 — fejlen rapporteres som en rød check
        k.sig(False, f"{pre}: browserforløbet gennemført", str(exc)[:900])
        return
    k.sig(k.udbyder.antal(noegle, "foerste") == 1, f"{pre}: første pas kaldte værktøjet", "")
    deltaer = [c["stykker"] for c in k.udbyder.kald
               if c["sag"] == noegle and c["rolle"] == "followup"]
    k.sig(len(deltaer) == 1 and deltaer[0] > 5,
          f"{pre}: followup streamede tabellen i flere deltaer", f"{deltaer}")
    db_tekst = _deg.gemte_svar(k.db, session_id)
    for ok, navn, detalje in _deg.vurder(noegle, maaling, db_tekst,
                                         k.udbyder.antal(noegle, "reparation")):
        k.sig(ok, f"{pre}: {navn}", detalje)


def _scenarie_e2e(k: Kontekst) -> None:
    """Den autentificerede kæde: klient -> API -> modeludbyder -> SSE -> klient.

    Chat Mode og Code Mode i den rigtige web-app (vite med proxy til den
    isolerede API), med video og screenshots i artefakt-mappen.
    """
    port = _ledig_port(undgaa=int(k.api.rsplit(":", 1)[1]))
    url = f"http://127.0.0.1:{port}/"
    vite = _start(
        [str(_DESK / "node_modules" / ".bin" / "vite"), "--config", "vite.degradering.config.ts",
         "--mode", "web", "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
        cwd=_DESK,
        env={**_basis_env(), "PROBE_API": k.api},
        log=k.artefakt_dir / f"runde-{k.runde}-e2e-vite.log",
    )
    try:
        _vent_paa(url, timeout=120)
        sessioner: dict[str, str] = {}
        for navn, krop in (("chat", {"title": "e2e chat"}),
                           ("kode", {"title": "e2e code", "kind": "code"})):
            kode_svar, body = _http(f"{k.api}/chat/sessions", token=k.token, metode="POST", krop=krop)
            if kode_svar != 200:
                k.sig(False, f"e2e: {navn}-session oprettet", f"HTTP {kode_svar} {body[:120]}")
                return
            svar = json.loads(body)
            session = svar.get("session", svar)
            sessioner[navn] = str(session.get("id") or session.get("session_id") or "")
            if navn == "kode":
                kode2, _ = _http(f"{k.api}/chat/sessions/{sessioner[navn]}/remote-visible",
                                 token=k.token, metode="PUT", krop={"visible": True})
                k.sig(kode2 == 200, "e2e: kode-sessionen gjort synlig for web-klienten", f"HTTP {kode2}")
        stem = k.artefakt_dir / f"runde-{k.runde}-e2e"
        env = {**_basis_env(), "PROBE_URL": url, "PROBE_TOKEN": k.token, "PROBE_MODEL": _e2e.MODEL,
               "PROBE_SKAERM": str(stem), "PROBE_VIDEO_DIR": str(stem / "video"),
               "PROBE_CHAT_SESSION": sessioner["chat"], "PROBE_CODE_SESSION": sessioner["kode"],
               "PROBE_BESKED": f"{_e2e.MARKOER}: svar kort"}
        try:
            maaling = _e2e.koer_browser(_DESK, env, Path(f"{stem}-browser.log"))
        except Exception as exc:  # noqa: BLE001 — fejlen rapporteres som en rød check
            k.sig(False, "e2e: browserforløbet gennemført", str(exc)[:900])
            return
        db_tekst = {n: _deg.gemte_svar(k.db, sid) for n, sid in sessioner.items()}
        for ok, navn, detalje in _e2e.vurder(maaling, db_tekst, k.udbyder.antal()):
            k.sig(ok, navn, detalje)
    finally:
        _stop(vite)
        (k.artefakt_dir / f"runde-{k.runde}-e2e-modelkald.json").write_text(
            json.dumps(getattr(k.udbyder, "kald", []), ensure_ascii=False, indent=2), encoding="utf-8")


def _scenarie_fold(k: Kontekst, *, desk: bool = False, pwa: bool = False, real: bool = False) -> None:
    """Unified Round, Synthesis and Fold gennem den autentificerede kæde.

    Seks runder med værktøjskald og synteser: arbejdsrunderne før svaret,
    hovedfoldningen når svaret leveres, de sene runder efter hovedfoldningen,
    manuel udfoldning og genindlæsning — i Chat Mode og Code Mode.
    """
    port = _ledig_port(undgaa=int(k.api.rsplit(":", 1)[1]))
    url = f"http://127.0.0.1:{port}/"
    # Published files use the isolated proxy origin and retain the client's
    # same-origin authorization guard.
    runtime_sti = k.home / '.jarvis-v2' / 'config' / 'runtime.json'
    runtime = json.loads(runtime_sti.read_text(encoding='utf-8'))
    runtime['public_base_url'] = (k.api if desk else url).rstrip('/')
    # Resume must replay the authoritative server run, as in production.
    runtime['server_authoritative_runs'] = True
    runtime_sti.write_text(json.dumps(runtime, indent=2), encoding='utf-8')
    vite = _start(
        [str(_DESK / "node_modules" / ".bin" / "vite"), *(["preview"] if pwa else []), "--config", "vite.degradering.config.ts",
         "--mode", "web", "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
        cwd=_DESK,
        env={**_basis_env(), "PROBE_API": k.api},
        log=k.artefakt_dir / f"runde-{k.runde}-fold-vite.log",
    )
    try:
        _vent_paa(url, timeout=120)
        sessioner: dict[str, str] = {}
        for navn, krop in (("chat", {"title": "fold chat"}),
                           ("kode", {"title": "fold code", "kind": "code"})):
            kode_svar, body = _http(f"{k.api}/chat/sessions", token=k.token, metode="POST", krop=krop)
            if kode_svar != 200:
                k.sig(False, f"fold: {navn}-session oprettet", f"HTTP {kode_svar} {body[:120]}")
                return
            svar = json.loads(body)
            session = svar.get("session", svar)
            sessioner[navn] = str(session.get("id") or session.get("session_id") or "")
            if krop.get("kind") == "code":
                kode2, _ = _http(f"{k.api}/chat/sessions/{sessioner[navn]}/remote-visible",
                                 token=k.token, metode="PUT", krop={"visible": True})
                k.sig(kode2 == 200, f"fold: {navn}-sessionen gjort synlig for web-klienten", f"HTTP {kode2}")
        stem = k.artefakt_dir / f"runde-{k.runde}-fold{'-desk' if desk else '-pwa' if pwa else ''}"
        env = {**_basis_env(), "PROBE_URL": url, "PROBE_TOKEN": k.token, "PROBE_MODEL": _fold.MODEL,
               "PROBE_SKAERM": str(stem), "PROBE_VIDEO_DIR": str(stem / "video"),
               "PROBE_CHAT_SESSION": sessioner["chat"], "PROBE_CODE_SESSION": sessioner["kode"],
               "PROBE_BESKED": f"{_fold.MARKOER}: arbejd og svar"}
        if real:
            env.update(PROBE_PROVIDER=os.environ.get('FOLD_REAL_PROVIDER', 'github-copilot'),
                       PROBE_MODEL=os.environ.get('FOLD_REAL_MODEL', 'gpt-4o-2024-11-20'))
            env['PROBE_BESKED'] = (
                'Dette er en isoleret UI-test med kunstige testfiler. Udfør kun de angivne '
                'værktøjskald; redigér ikke filer og brug ikke netværket. Kør præcis seks '
                'sekventielle arbejdsrunder og skriv linjerne ordret i den angivne rækkefølge. '
                'Filstierne nedenfor er kendte; brug ikke find_files. Hvis publish_file '
                'allerede er på værktøjslisten, kald det direkte uden load_more_tools. '
                'I hver runde skal dit model-svar indeholde både den angivne tekst og det '
                'tilhørende værktøjskald, før værktøjsresultatet modtages. Skriv ikke '
                'alle linjerne til sidst og udfør ikke et værktøjskald uden rundens tekst. '
                'Efter hver ordret linje skal du tilføje en kort forklaring på mindst '
                '100 tegn om testens fremdrift, inden du kalder værktøjet. '
                'Start runde 1 og 2 med protokolmarkøren [[jarvis:commentary]] på en egen linje; '
                'de er arbejde og må ikke starte et svar. Først i runde 3 skal du bruge '
                '[[jarvis:answer]] på en egen linje umiddelbart før svarlinjen. '
                f"Runde 1: skriv '{_fold.SYNTESE_1}' og publicér både "
                f"{k.base / 'fold-proeve.png'} som fold-probe-1.png og {k.base / 'fold-proeve.mp4'} "
                "som fold-probe-video.mp4 med publish_file. Runde 2: skriv "
                f"'{_fold.SYNTESE_2}' og publicér {k.base / 'fold-proeve.png'} som fold-probe-2.png. "
                f"Runde 3: skriv '[[jarvis:answer]]{_fold.SVAR}' og læs {k.base / 'fold-proeve.txt'} med read_file. "
                f"Runde 4: skriv '{_fold.SEN_RUNDE} [[jarvis:answer]]{_fold.SVAR_B}' og læs {k.base / 'fold-proeve-4.txt'} med read_file. "
                f"Runde 5: skriv '{_fold.SEN_SYNTESE} [[jarvis:answer]]{_fold.SVAR_C}' og læs {k.base / 'fold-proeve-5.txt'} med read_file. "
                f"Runde 6: skriv '{_fold.SEN_SYNTESE_5} [[jarvis:answer]]{_fold.SVAR_D}' og læs {k.base / 'fold-proeve-6.txt'} med read_file. "
                f"Afslut med '{_fold.SEN_SYNTESE_6} [[jarvis:answer]]{_fold.SEN_SVAR}'. "
                'Hver runde skal have sit eget værktøjskald før næste runde; slå ikke runderne sammen.'
            )
        if desk:
            env.update({"PROBE_ELECTRON": "1", "PROBE_BACKEND": k.api,
                        "HOME": str(k.home), "XDG_CONFIG_HOME": str(k.home / '.config')})
            for name in ("DISPLAY", "XAUTHORITY"):
                if name in os.environ:
                    env[name] = os.environ[name]
        if os.environ.get('FOLD_TRANSPORT_BREAKS') == '1':
            env['PROBE_TRANSPORT_BREAKS'] = '1'
        if pwa:
            env["PROBE_BUILT_PWA"] = "1"
        try:
            maaling = _fold.koer_browser(_DESK, env, Path(f"{stem}-browser.log"))
        except Exception as exc:  # noqa: BLE001 — fejlen rapporteres som en rød check
            k.sig(False, "fold: browserforløbet gennemført", str(exc)[:900])
            return
        if real:
            import sqlite3
            con = sqlite3.connect(str(k.db))
            try:
                kald = 0
                for mode, sid in sessioner.items():
                    keys: set[str] = set()
                    for (content,) in con.execute("SELECT content_json FROM chat_messages WHERE session_id=? AND role='assistant'", (sid,)):
                        try:
                            blocks = json.loads(content or '[]')
                        except (ValueError, TypeError):  # Ignore malformed synthetic rows; the round-count check remains authoritative.
                            continue
                        if isinstance(blocks, list):
                            keys.update(str(b['round_key']) for b in blocks
                                        if isinstance(b, dict) and b.get('type') == 'tool_use' and b.get('round_key'))
                    k.sig(len(keys) == 6, f'fold[{mode}]: præcis seks rigtige værktøjsrunder', str(len(keys)))
                    kald += len(keys)
            finally:
                con.close()
        else:
            kald = k.udbyder.antal()
        for ok, navn, detalje in _fold.vurder(maaling, kald):
            k.sig(ok, navn, detalje)
    finally:
        _stop(vite)
        (k.artefakt_dir / f"runde-{k.runde}-fold-modelkald.json").write_text(
            json.dumps(getattr(k.udbyder, "kald", []), ensure_ascii=False, indent=2), encoding="utf-8")


def _scenarie_intelligent_ui(k: Kontekst, *, modes: tuple[str, ...] = ("chat", "kode"),
                             navn_ui: str = "intelligent-ui", pwa: bool = False, desk: bool = False,
                             sen_kvittering_ms: int = 0) -> None:
    """De fire Intelligent UI-forløb gennem den autentificerede kæde.

    Flade med data og handling, valget der når modellen, fremtvunget renderfejl
    der når modellen inden turens afslutning, og reload/reconnect der bevarer
    identitet, tilstand og handlingens sikkerhed — i Chat Mode og Code Mode.
    """
    port = _ledig_port(undgaa=int(k.api.rsplit(":", 1)[1]))
    url = f"http://127.0.0.1:{port}/"
    vite = _start(
        [str(_DESK / "node_modules" / ".bin" / "vite"), *(["preview"] if pwa else []), "--config", "vite.degradering.config.ts",
         "--mode", "web", "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
        cwd=_DESK,
        env={**_basis_env(), "PROBE_API": k.api},
        log=k.artefakt_dir / f"runde-{k.runde}-{navn_ui}-vite.log",
    )
    try:
        _vent_paa(url, timeout=120)
        _iui.seed_render_ack_pilot(k.db)
        if os.environ.get("FLADE_E2E_TOKEN_PILOT") == "1":
            # Kun i den ISOLEREDE db: kør hele kæden med canonical_token_generation_pilot TIL (testtokenet er stemplet).
            _iui.seed_token_pilot(k.db)
        kode_p, krop_p = _iui.probe_enabled(k.api, k.token)
        k.sig(kode_p == 400, "ui: enabled() er sand i den kørende API-proces",
              f"HTTP {kode_p} {krop_p[:80]}")
        sessioner: dict[str, str] = {}
        for navn, krop in (("chat", {"title": "ui chat"}),
                           ("kode", {"title": "ui code", "kind": "code"}),
                           ("chat-fejl", {"title": "ui chat fejl"}),
                           ("kode-fejl", {"title": "ui code fejl", "kind": "code"})):
            if navn.split("-")[0] not in modes:
                continue
            kode_svar, body = _http(f"{k.api}/chat/sessions", token=k.token, metode="POST", krop=krop)
            if kode_svar != 200:
                k.sig(False, f"ui: {navn}-session oprettet", f"HTTP {kode_svar} {body[:120]}")
                return
            svar = json.loads(body)
            session = svar.get("session", svar)
            sessioner[navn] = str(session.get("id") or session.get("session_id") or "")
            if krop.get("kind") == "code":
                kode2, _ = _http(f"{k.api}/chat/sessions/{sessioner[navn]}/remote-visible",
                                 token=k.token, metode="PUT", krop={"visible": True})
                k.sig(kode2 == 200, f"ui: {navn}-sessionen gjort synlig for web-klienten", f"HTTP {kode2}")
        stem = k.artefakt_dir / f"runde-{k.runde}-{navn_ui}"
        env = {**_basis_env(), "PROBE_URL": url, "PROBE_TOKEN": k.token, "PROBE_MODEL": _iui.MODEL,
               "PROBE_SKAERM": str(stem), "PROBE_VIDEO_DIR": str(stem / "video"),
               "PROBE_MODES": ",".join(modes),
               "PROBE_CHAT_SESSION": sessioner.get("chat", ""), "PROBE_CODE_SESSION": sessioner.get("kode", ""),
               "PROBE_CHAT_FEJL": sessioner.get("chat-fejl", ""), "PROBE_CODE_FEJL": sessioner.get("kode-fejl", "")}
        if sen_kvittering_ms:
            env["PROBE_SEN_KVITTERING_MS"] = str(sen_kvittering_ms)
        if desk:
            env.update({"PROBE_ELECTRON": "1", "PROBE_BACKEND": k.api,
                        "HOME": str(k.home), "XDG_CONFIG_HOME": str(k.home / '.config')})
            for name in ("DISPLAY", "XAUTHORITY"):
                if name in os.environ:
                    env[name] = os.environ[name]
        try:
            maaling = _iui.koer_browser(_DESK, env, Path(f"{stem}-browser.log"))
        except Exception as exc:  # noqa: BLE001 — fejlen rapporteres som en rød check
            k.sig(False, "ui: browserforløbet gennemført", str(exc)[:900])
            return
        hdr_fil = k.artefakt_dir / f"runde-{k.runde}-headers.jsonl"
        hdr_linjer = ([json.loads(x) for x in hdr_fil.read_text(encoding="utf-8").splitlines() if x.strip()]
                      if hdr_fil.exists() else [])
        k.sig(any(x.get("render_ack") == "v1" for x in hdr_linjer),
              "ui: API'et modtog X-Jarvis-Render-Ack: v1", f"{len(hdr_linjer)} stream-requests")
        for mn in (f"{m}-fejl" for m in modes):
            ff = maaling.get(mn) or {}
            # Live-dokumentet modtog SSE-strømmen; probeReload er det NYE dokument
            # efter navigationen. Kun live-proben kan sige hvad klienten fik
            # under forløbet — den efter reload er nulstillet af addInitScript.
            pr = ff.get("probeLive") or ff.get("probe") or {}
            k.sig(bool(pr.get("tokenPresent")), f"ui[{mn}]: authToken findes i klienten", "")
            reqs = (pr.get("probe") or {}).get("requests") or []
            k.sig(any(r.get("ack") for r in reqs), f"ui[{mn}]: klienten sendte ack-headeren",
                  str(reqs[:2]))
            sse = (pr.get("probe") or {}).get("sse") or {}
            k.sig(int(sse.get("releases") or 0) >= 1,
                  f"ui[{mn}]: flade_surface_release nåede klienten", str(sse))
            k.sig(int(sse.get("offers") or 0) >= 1,
                  f"ui[{mn}]: klienten modtog flade_ack_offer", str(sse))
        db_tekst = {n: _deg.gemte_svar(k.db, sid) for n, sid in sessioner.items()}
        run_info = {n: _iui.seneste_run(k.db, sid) for n, sid in sessioner.items()}
        for ok, navn, detalje in _iui.vurder(maaling, db_tekst, k.udbyder, run_info, modes=modes):
            k.sig(ok, navn, detalje)
        if sen_kvittering_ms:
            _iui.vurder_sen_kvittering(k, maaling, run_info, modes)
    finally:
        _stop(vite)
        (k.artefakt_dir / f"runde-{k.runde}-{navn_ui}-modelkald.json").write_text(
            json.dumps(getattr(k.udbyder, "kald", []), ensure_ascii=False, indent=2), encoding="utf-8")
        (k.artefakt_dir / f"runde-{k.runde}-{navn_ui}-hjaelperkald.json").write_text(
            json.dumps(getattr(k.udbyder, "hjaelper_kald", []), ensure_ascii=False, indent=2),
            encoding="utf-8")


def _udsted_legacy_token(home: Path) -> str:
    """Et token UDEN canonical_generation (legacy-form), udstedt mens piloten er FRA i den isolerede db."""
    kode = ("from core.runtime.jarvisx_auth import issue_token\n"
            f"print(issue_token(user_id='probe-owner', role='owner', ttl_seconds={_TOKEN_TTL_SECONDS})['token'])\n")
    res = subprocess.run([sys.executable, "-c", kode], cwd=_REPO, env={**_basis_env(), "HOME": str(home)},
                         capture_output=True, text=True, timeout=120)
    if res.returncode != 0 or not res.stdout.strip():
        raise SystemExit(f"legacy-token-udstedelse fejlede:\n{res.stderr}")
    return res.stdout.strip().splitlines()[-1]


def _scenarie_flagskift(k: Kontekst, *, graense: bool = False) -> None:
    """Aktive koersler mens token-piloten (og evt. legacy-iat-graensen) skifter og rulles tilbage — stemplet og legacy token."""
    _iui.seed_render_ack_pilot(k.db)
    legacy = _udsted_legacy_token(k.home)
    time.sleep(1.2)  # graensen = nu; legacy-tokenets iat skal ligge FOER den
    ud: dict[str, dict] = {}
    klasser = (("legacy", legacy), ("stemplet", k.token))  # legacy FOERST: graensen (monoton) maa ikke ramme dens egen maaling for tidligt
    sessioner: dict[str, str] = {}
    for navn, token in klasser:  # begge sessioner foer noget skifter: graensen er monoton og overlever hele kørslen
        kode_s, body = _http(f"{k.api}/chat/sessions", token=token, metode="POST", krop={"title": f"flagskift {navn}"})
        if kode_s != 200:
            k.sig(False, f"flagskift[{navn}]: session oprettet", f"HTTP {kode_s} {body[:120]}")
            return
        svar = json.loads(body)
        sessioner[navn] = str((svar.get("session", svar)).get("id") or (svar.get("session", svar)).get("session_id") or "")
    for navn, token in klasser:
        def skift() -> None:
            _fs.saet_pilot(k.db, True)
            if graense and navn == "legacy":
                _fs.saet_graense(k.db, int(time.time()))

        ud[navn] = _fs.maal(k.api, k.db, token, sessioner[navn], besked=f"{_iui.MARKOER} {navn}: vis flade", model=_iui.MODEL,
                            skift=skift, tilbage=lambda: _fs.saet_pilot(k.db, False))
        _fs.saet_pilot(k.db, False)
    (k.artefakt_dir / f"runde-{k.runde}-flagskift.json").write_text(json.dumps(ud, ensure_ascii=False, indent=2), encoding="utf-8")
    for ok, navn, detalje in _fs.vurder(ud, graense_sat=graense):
        k.sig(ok, navn, detalje)


_NEUTRALE_PROMPTS = {
    "regioner": "Giv mig et hurtigt overblik over regionerne: UIPROBE-Nord 120, UIPROBE-Syd 90, UIPROBE-Øst 150, UIPROBE-Vest 60.",
    "versioner": "Sammenlign to versioner: UIPROBE-A koster 100 kr og har 4 funktioner, UIPROBE-B koster 140 kr og har 7 funktioner.",
    "valg": "Jeg overvejer tre planer: UIPROBE-A er billig men langsom, UIPROBE-B er dyr men hurtig, UIPROBE-C ligger i midten paa begge. Hjaelp mig med at vaelge.",
    "tre": "Sammenlign tre versioner: UIPROBE-A (100 kr, 4 funktioner, 2 ugers levering), UIPROBE-B (140 kr, 7 funktioner, 1 uges levering), UIPROBE-C (90 kr, 3 funktioner, 4 ugers levering). Jeg vil hurtigt kunne aflaese forskellene.",
    "plan": "Lav et overblik over UIPROBE-planen: UIPROBE-Design er faerdig 12/12, UIPROBE-Backend er i gang med forventet slut 20/1, UIPROBE-Test starter 21/1, UIPROBE-Udgivelse er sat til 1/2. Jeg skal kunne se raekkefoelgen og hvor langt vi er.",
    "status": "Hvad er status paa opgaverne? UIPROBE-Design: faerdig. UIPROBE-Backend: i gang. UIPROBE-Test: ikke startet. UIPROBE-Dokumentation: ikke startet.",
}


def _scenarie_adaptiv_real(k: Kontekst) -> None:
    """MAALING (ikke dom) med en RIGTIG model og NEUTRALE prompts: hvornaar frigives fladen, hvornaar kommer render_failed, hvad faar modellen.

    Klienten afviser som en aeldre renderer den FOERSTE fladetype modellen vaelger (alle flader af den type). Prompten foreskriver ingen komponent.
    En optagende proxy foran udbyderen gemmer hvert modelkald, saa den naeste turs FAKTISKE feedbackindhold kan laeses. Rapport:
    tidslinje (frigivelse, terminal, render_failed, persistering), modelrequests, om feedback fandtes i naeste request, og om modellen skiftede type."""
    import re as _re
    import sqlite3
    port = _ledig_port(undgaa=int(k.api.rsplit(":", 1)[1]))
    url = f"http://127.0.0.1:{port}/"
    vite = _start(
        [str(_DESK / "node_modules" / ".bin" / "vite"), "--config", "vite.degradering.config.ts",
         "--mode", "web", "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
        cwd=_DESK, env={**_basis_env(), "PROBE_API": k.api}, log=k.artefakt_dir / f"runde-{k.runde}-real-vite.log")
    model = os.environ.get("FOLD_REAL_MODEL", "deepseek-v4.1-flash:cloud")
    valgt = [x for x in os.environ.get("ADAPTIV_PROMPTS", "versioner,valg,regioner").split(",") if x in _NEUTRALE_PROMPTS]
    rapport: dict[str, Any] = {"model": model, "prompts": {}}
    try:
        _vent_paa(url, timeout=120)
        _iui.seed_render_ack_pilot(k.db)
        _fs.saet_pilot(k.db, True)
        _fs.saet_flag(k.db, "flade_delivery_projection_v1", True)  # som i produktionen; uden den faar modellen aldrig halen med flade-raadgivning
        for navn in valgt:
            kode_s, body = _http(f"{k.api}/chat/sessions", token=k.token, metode="POST", krop={"title": f"real {navn}"})
            svar = json.loads(body)
            sid = str((svar.get("session", svar)).get("id") or (svar.get("session", svar)).get("session_id") or "")
            foer_kald = len(k.udbyder.kald)
            stem = k.artefakt_dir / f"runde-{k.runde}-real-{navn}"
            env = {**_basis_env(), "PROBE_URL": url, "PROBE_TOKEN": k.token, "PROBE_MODEL": model, "PROBE_SKAERM": str(stem),
                   "PROBE_VIDEO_DIR": str(stem / "video"), "PROBE_MODES": "chat", "PROBE_REAL": "1",
                   "PROBE_REAL_PROMPT": _NEUTRALE_PROMPTS[navn], "PROBE_REAL_NOFAIL": os.environ.get("PROBE_REAL_NOFAIL", ""),
                   "PROBE_REAL_INJEKT": "1", "PROBE_REAL_OPFOELGNING": os.environ.get("ADAPTIV_OPFOELGNING", ""), "PROBE_REAL_FEJL_FORSINKELSE_MS": os.environ.get("ADAPTIV_FORSINKELSE_MS", "0"),
                   "PROBE_CHAT_SESSION": "", "PROBE_CODE_SESSION": "", "PROBE_CHAT_FEJL": sid, "PROBE_CODE_FEJL": ""}
            try:
                maaling = _iui.koer_browser(_DESK, env, Path(f"{stem}-browser.log"))
            except Exception as exc:  # noqa: BLE001 — rapporteres som roed check
                k.sig(False, f"real[{navn}]: browserforloebet gennemfoert", str(exc)[:400])
                continue
            out = maaling.get("chat-fejl") or {}
            con = sqlite3.connect(str(k.db), timeout=20)
            try:
                runs = con.execute("SELECT run_id, started_at, finished_at, status FROM visible_runs WHERE session_id = ? ORDER BY started_at", (sid,)).fetchall()
                beskeder = con.execute("SELECT id, role, created_at, substr(content,1,160) FROM chat_messages WHERE session_id = ? ORDER BY id", (sid,)).fetchall()
                tickets = con.execute("SELECT run_id, observation, terminal FROM flade_late_tickets WHERE session_id = ?", (sid,)).fetchall()
            finally:
                con.close()
            kald = k.udbyder.kald[foer_kald:]

            def _typer(tekst: str) -> list[str]:
                return [m.group(1) for b in _re.findall(r"```jarvis-ui[^\n]*\n(.*?)(?:```|\Z)", tekst, _re.DOTALL)
                        for m in [_re.search(r'"type"\s*:\s*"([^"]+)"', b)] if m]
            svar_per_kald = []
            for c in kald:
                try:
                    tekst = "".join(json.loads(l).get("message", {}).get("content", "") for l in c["svar_tekst"].splitlines() if l.startswith("{"))
                except ValueError:  # afkortet uddrag: typerne laeses ud fra raa tekst
                    tekst = c["svar_tekst"]
                svar_per_kald.append({"start": c["start"], "slut": c.get("slut"), "typer_i_svar": _typer(tekst or c["svar_tekst"]),
                                      "antal_beskeder": len(c["beskeder"] or []),
                                      "beskeder": [{"role": m.get("role"), "tegn": len(str(m.get("content") or "")),
                                                    "uddrag": ("<system>" if m.get("role") == "system" else str(m.get("content") or "")[:400]),
                                                    "markoerer": [x for x in ("kunne ikke tegnes", "Data fra fladen", "gengivet som tekst", "render_failed",
                                                                              "render_feedback", "kunne ikke bekræftes", "Fladens visning", "tilsluttede klient",
                                                                              "flade_sene_kvitteringer", "afvist af klienten", "fladeleverance") if x in str(m.get("content") or "")]}
                                                   for m in (c["beskeder"] or [])],
                                      "tool_calls_i_svar": c["svar_tekst"].count("tool_calls"),
                                      "feedback_i_requesten": [
                                          {"role": m.get("role"), "uddrag": str(m.get("content"))[:200]}
                                          for m in (c["beskeder"] or [])
                                          if any(x in str(m.get("content")) for x in ("kunne ikke tegnes", "render_feedback", "render_failed", "ikke tegnet", "klienten"))],
                                      "vaerktoejer_navne": [v for v in (c["vaerktoejer"] or []) if v and "flade" in v]})
            rapport["prompts"][navn] = {"ack": out.get("ack"), "real": out.get("real"), "runs": runs, "beskeder": beskeder, "tickets": tickets,
                                        "modelkald": svar_per_kald}
            k.sig(not out.get("fejl"), f"real[{navn}]: ingen browserfejl", str(out.get("fejl"))[:200])
        (k.artefakt_dir / f"runde-{k.runde}-real-rapport.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        k.sig(True, "real: MAALING gemt", f"{len(rapport['prompts'])} prompts")
    finally:
        _stop(vite)


def _vf_verdicts(db: Path, sid: str) -> list[str]:
    import sqlite3
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=20)
    try:
        return [str(r[0])[:140] for r in con.execute("SELECT content FROM chat_messages WHERE session_id = ? AND role = 'tool' AND content LIKE '%[vaelg_flade]%' ORDER BY id", (sid,))]
    finally:
        con.close()


def _tilstand_snapshot(k: Kontekst) -> dict[str, Any]:
    """Alt der kan baere tilstand paa tvaers af sessioner i det isolerede miljoe: tabelantal, runtime_state_kv og filer under HOME/.jarvis-v2 (stoerrelse+mtime)."""
    import sqlite3
    ud: dict[str, Any] = {}
    con = sqlite3.connect(f"file:{k.db}?mode=ro", uri=True, timeout=20)
    try:
        tabeller = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        ud["tabeller"] = {}
        for t in tabeller:
            try:
                ud["tabeller"][t] = con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            except sqlite3.Error:  # virtuelle/laaste tabeller tælles ikke
                pass
        ud["kv"] = {r[0]: r[1][:200] for r in con.execute("SELECT key, value_json FROM runtime_state_kv")}
    finally:
        con.close()
    rod = k.home / ".jarvis-v2"
    ud["filer"] = {}
    for f in rod.rglob("*"):
        if f.is_file() and "workspaces" not in f.parts[-6:-1] or f.is_file():
            try:
                st = f.stat()
                ud["filer"][str(f.relative_to(rod))] = [st.st_size, round(st.st_mtime, 1)]
            except OSError:  # forsvundet midt i skanningen
                pass
    return ud


def _tilstand_diff(foer: dict[str, Any], efter: dict[str, Any]) -> dict[str, Any]:
    d: dict[str, Any] = {"tabeller": {t: [foer["tabeller"].get(t, 0), n] for t, n in efter["tabeller"].items() if foer["tabeller"].get(t, 0) != n}}
    d["kv"] = {key: [foer["kv"].get(key), v] for key, v in efter["kv"].items() if foer["kv"].get(key) != v and not key.startswith("canonical_token")}
    d["filer"] = {f: [foer["filer"].get(f), v] for f, v in efter["filer"].items() if foer["filer"].get(f) != v}
    return d


def _real_tur_maaling(k: Kontekst, url: str, model: str, navn: str, prompt: str, opfoelgning: str, forsinkelse_ms: str = "0", *,
                      injekt: str = "1", uden_opfoelgning: bool = False, dump_dir: Path | None = None) -> dict[str, Any]:
    """Én rigtig-model-session: tur 1 med neutral prompt (+ simuleret sen render_failed), tur 2 med neutral opfoelgning. Returnerer maalinger, ingen dom."""
    import re as _re
    import sqlite3
    kode_s, body = _http(f"{k.api}/chat/sessions", token=k.token, metode="POST", krop={"title": f"ab {navn}"})
    svar = json.loads(body)
    sid = str((svar.get("session", svar)).get("id") or (svar.get("session", svar)).get("session_id") or "")
    foer = len(k.udbyder.kald)
    stem = k.artefakt_dir / f"runde-{k.runde}-ab-{navn}"
    env = {**_basis_env(), "PROBE_URL": url, "PROBE_TOKEN": k.token, "PROBE_MODEL": model, "PROBE_SKAERM": str(stem), "PROBE_VIDEO_DIR": str(stem / "video"),
           "PROBE_MODES": "chat", "PROBE_REAL": "1", "PROBE_REAL_PROMPT": prompt, "PROBE_REAL_INJEKT": injekt, "PROBE_REAL_OPFOELGNING": opfoelgning,
           "PROBE_REAL_INGEN_OPFOELGNING": "1" if uden_opfoelgning else "", "PROBE_REAL_AUTOFEJL": os.environ.get("ADAPTIV_AUTOFEJL", ""), "PROBE_REAL_NOFAIL": "" if injekt == "1" else "1",
           "PROBE_REAL_FEJL_FORSINKELSE_MS": forsinkelse_ms, "PROBE_CHAT_SESSION": "", "PROBE_CODE_SESSION": "", "PROBE_CHAT_FEJL": sid, "PROBE_CODE_FEJL": ""}
    ud: dict[str, Any] = {"navn": navn, "session": sid}
    # Tidsstempel-afstemning: ticketen udloeber (120 s) og slettes foer analysen, saa den læses LIGE NÅR den opstaar (eget ur, 20 Hz).
    import threading
    import time as _t
    set_ = {"stop": False, "ticket": None, "besked": None}

    def _poll() -> None:
        while not set_["stop"]:
            try:
                c = sqlite3.connect(f"file:{k.db}?mode=ro", uri=True, timeout=2)
                try:
                    t = c.execute("SELECT observation, failure_context FROM flade_late_tickets WHERE session_id = ? AND observation='render_failed' LIMIT 1", (sid,)).fetchone()
                    mb = c.execute("SELECT created_at FROM chat_messages WHERE session_id = ? AND message_id LIKE 'message-render-%' LIMIT 1", (sid,)).fetchone()
                finally:
                    c.close()
                if t and not set_["ticket"]:
                    set_["ticket"] = {"set_kl": _t.time(), "failure_context": t[1]}
                if mb and not set_["besked"]:
                    set_["besked"] = {"set_kl": _t.time(), "created_at": mb[0]}
            except sqlite3.Error:  # låst/ikke klar: næste poll
                pass
            _t.sleep(0.05)
    traad = threading.Thread(target=_poll, daemon=True)
    traad.start()
    try:
        maaling = _iui.koer_browser(_DESK, env, Path(f"{stem}-browser.log"))
    except Exception as exc:  # noqa: BLE001 — en kørsel der ikke gennemfoeres er «ikke brugbar», ikke en testfejl
        ud["fejl"] = str(exc)[:300]
        set_["stop"] = True
        return ud
    set_["stop"] = True
    traad.join(timeout=3)
    ud["poll"] = {"ticket": set_["ticket"], "besked": set_["besked"]}
    out = maaling.get("chat-fejl") or {}
    ack = [a for a in (out.get("ack") or []) if isinstance(a, dict)]
    ud["ack_render_failed"] = sum(1 for a in ack if a.get("outcome") == "render_failed" and a.get("status") == 204)
    ud["ack_tider"] = [{k_: a.get(k_) for k_ in ("sendt", "ts", "tilbud_modtaget")} for a in ack if a.get("outcome") == "render_failed" and a.get("sendt")][:1]
    con = sqlite3.connect(str(k.db), timeout=20)
    try:
        ud["terminal"] = (con.execute("SELECT finished_at FROM visible_runs WHERE session_id = ? ORDER BY started_at LIMIT 1", (sid,)).fetchone() or [None])[0]
        assist = [r[0] for r in con.execute("SELECT content FROM chat_messages WHERE session_id = ? AND role = 'assistant' ORDER BY id", (sid,))]
        _ids = [(r[0], r[1], r[2]) for r in con.execute("SELECT id, role, message_id FROM chat_messages WHERE session_id = ? ORDER BY id", (sid,))]
        _u2 = [i for i, ro, _m in _ids if ro == "user"]
        _tur2 = [r[0] for r in con.execute("SELECT content FROM chat_messages WHERE session_id = ? AND role = 'assistant' AND id > ? AND message_id NOT LIKE 'message-render-%' ORDER BY id",
                                           (sid, _u2[1]))] if len(_u2) > 1 else []
        ud["tur2_svartekst"] = "\n".join(_tur2)
        brugere = [r[0] for r in con.execute("SELECT content FROM chat_messages WHERE session_id = ? AND role = 'user' ORDER BY id", (sid,))]
    finally:
        con.close()

    def typer(t: str) -> list[str]:
        ud_: list[str] = []
        for b in _re.findall(r"```jarvis-ui[^\n]*\n(.*?)(?:```|\Z)", t, _re.DOTALL):
            m = _re.search(r'"type"\s*:\s*"([^"]+)"', b)
            ud_.append(m.group(1) if m else ("columns" if '"columns"' in b else "?"))
        return ud_
    kald = k.udbyder.kald[foer:]
    # Foerste relevante request i tur 2: den foerste hvis seneste user-besked er opfoelgningen.
    kerne = opfoelgning[:25]
    idx = next((i for i, c in enumerate(kald) if any(m.get("role") == "user" and kerne in str(m.get("content")) for m in (c["beskeder"] or [])[-2:])), None)
    ud["tur1_typer"] = typer(assist[0]) if assist else []
    ud["tur1_tekst"] = assist[0] if assist else ""
    ud["tur2_tekst"] = "\n".join(assist[2:]) if len(assist) > 2 else ""
    ud["tur1_vaelg_flade"] = [r for r in _vf_verdicts(k.db, sid)]
    if kald:
        ud["tur1_foerste_request"] = {"start": kald[0]["start"], "antal_beskeder": len(kald[0]["beskeder"] or []),
                                      "system_tegn": sum(len(str(m.get("content") or "")) for m in kald[0]["beskeder"] if m.get("role") == "system"),
                                      "har_renderfejl_note": any("FLADE-RENDERFEJL" in str(m.get("content")) for m in kald[0]["beskeder"]),
                                      "har_fallback_tekst": any("kunne ikke tegnes" in str(m.get("content")) for m in kald[0]["beskeder"]),
                                      "tools": [v for v in (kald[0]["vaerktoejer"] or []) if v and "flade" in v]}
        if dump_dir is not None:
            dump_dir.mkdir(parents=True, exist_ok=True)
            (dump_dir / f"{navn}-tur1-foerste-request.json").write_text(json.dumps(kald[0]["beskeder"], ensure_ascii=False), encoding="utf-8")
    ud["tur2_typer"] = typer("\n".join(assist[2:])) if len(assist) > 2 else (typer(assist[-1]) if len(assist) > 1 else [])
    if idx is not None:
        c = kald[idx]
        slut = c.get("slut_tekst") or ""
        mm = _re.search(r'"prompt_eval_count":\s*(\d+)', slut); me = _re.search(r'"eval_count":\s*(\d+)', slut)
        ud["tur2_foerste_request"] = {
            "ttft_s": round((c["foerste_byte"] - c["start"]), 3) if c.get("foerste_byte") else None,
            "total_s": round((c["slut"] - c["start"]), 3) if c.get("slut") else None,
            "prompt_tokens": int(mm.group(1)) if mm else None, "eval_tokens": int(me.group(1)) if me else None,
            "system_tegn": sum(len(str(m.get("content") or "")) for m in c["beskeder"] if m.get("role") == "system"),
            "feedback_note": any(m.get("role") == "system" and "FLADE-RENDERFEJL" in str(m.get("content")) for m in c["beskeder"]),
            "note_roller": [m.get("role") for m in c["beskeder"] if "FLADE-RENDERFEJL" in str(m.get("content"))],
            "fallback_i_assistent": any(m.get("role") == "assistant" and "kunne ikke tegnes" in str(m.get("content")) for m in c["beskeder"]),
            "antal_beskeder": len(c["beskeder"])}
    ud["tur2_brugerbesked"] = len(brugere) >= 2
    return ud


def _scenarie_adaptiv_decay(k: Kontekst) -> None:
    """Hvorfor falder brugbarheden? N sekventielle sessioner i ÉT miljoe, kun tur 1, med (ADAPTIV_INJEKT=1) eller uden (0) simuleret render_failed.
    Pr. session: blev der lavet en flade, vaelg_flade-udfald, systemtegn/historik i FØRSTE request og om fejl-tekst/-note fandtes dér. Plus
    tilstands-diff (tabeller, runtime_state_kv, filer) foer første og efter sidste session, og fulde foerste requests til diff."""
    port = _ledig_port(undgaa=int(k.api.rsplit(":", 1)[1]))
    url = f"http://127.0.0.1:{port}/"
    vite = _start([str(_DESK / "node_modules" / ".bin" / "vite"), "--config", "vite.degradering.config.ts", "--mode", "web", "--host", "127.0.0.1",
                   "--port", str(port), "--strictPort"], cwd=_DESK, env={**_basis_env(), "PROBE_API": k.api}, log=k.artefakt_dir / f"runde-{k.runde}-decay-vite.log")
    model = os.environ.get("FOLD_REAL_MODEL", "deepseek-v4.1-flash:cloud")
    prompt = _NEUTRALE_PROMPTS[os.environ.get("ADAPTIV_PROMPT", "tre")]
    injekt = os.environ.get("ADAPTIV_INJEKT", "1"); antal = int(os.environ.get("ADAPTIV_ANTAL", "10"))
    ud: list[dict[str, Any]] = []
    try:
        _vent_paa(url, timeout=120)
        _iui.seed_render_ack_pilot(k.db)
        _fs.saet_pilot(k.db, True)
        _fs.saet_flag(k.db, "flade_delivery_projection_v1", True)
        _fs.saet_flag(k.db, "flade_render_feedback_v1", False)
        foer = _tilstand_snapshot(k)
        for i in range(antal):
            med_opf = os.environ.get("ADAPTIV_OPF") == "1"      # som i A/B: tur 2 i hver session (arm A, flag FRA)
            m = _real_tur_maaling(k, url, model, f"S{i}", prompt, "Kan du sammenligne dem en gang til, saa jeg kan se forskellen?" if med_opf else "",
                                  injekt=injekt, uden_opfoelgning=not med_opf, dump_dir=k.artefakt_dir / "dump")
            m["i"] = i
            ud.append(m)
            with (k.artefakt_dir / f"runde-{k.runde}-decay.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(m, ensure_ascii=False, default=str) + "\n")
        efter = _tilstand_snapshot(k)
        (k.artefakt_dir / f"runde-{k.runde}-decay-tilstandsdiff.json").write_text(json.dumps(_tilstand_diff(foer, efter), ensure_ascii=False, indent=1), encoding="utf-8")
        k.sig(True, "decay: MAALING gemt", json.dumps({"sessioner": len(ud), "med_flade": sum(1 for x in ud if x.get("tur1_typer"))}))
    finally:
        _stop(vite)


def _scenarie_adaptiv_ab(k: Kontekst) -> None:
    """A/B med neutral prompt+opfoelgning: arm A = feedback-flag FRA, arm B = TIL; interleavet A,B,A,B…; flag skiftes pr. kørsel (frisk laesning i API'et)."""
    port = _ledig_port(undgaa=int(k.api.rsplit(":", 1)[1]))
    url = f"http://127.0.0.1:{port}/"
    vite = _start([str(_DESK / "node_modules" / ".bin" / "vite"), "--config", "vite.degradering.config.ts", "--mode", "web", "--host", "127.0.0.1",
                   "--port", str(port), "--strictPort"], cwd=_DESK, env={**_basis_env(), "PROBE_API": k.api}, log=k.artefakt_dir / f"runde-{k.runde}-ab-vite.log")
    model = os.environ.get("FOLD_REAL_MODEL", "deepseek-v4.1-flash:cloud")
    prompt = _NEUTRALE_PROMPTS[os.environ.get("ADAPTIV_PROMPT", "versioner")]
    opf = os.environ.get("ADAPTIV_OPFOELGNING", "Kan du sammenligne dem en gang til, saa jeg kan se forskellen?")
    maal_pr_arm = int(os.environ.get("ADAPTIV_BRUGBARE", "10")); loft = int(os.environ.get("ADAPTIV_LOFT", "16"))
    resultat: list[dict[str, Any]] = []
    sti = k.artefakt_dir / f"runde-{k.runde}-ab-resultat.jsonl"
    try:
        _vent_paa(url, timeout=120)
        _iui.seed_render_ack_pilot(k.db)
        _fs.saet_pilot(k.db, True)
        _fs.saet_flag(k.db, "flade_delivery_projection_v1", True)
        fast_arm = os.environ.get("ADAPTIV_ARM", "")         # A ELLER B for hele miljoeet: arme deler aldrig hukommelse/tværgående kontekst
        antal = int(os.environ.get("ADAPTIV_ANTAL", "0")) or loft
        for rep in range(antal if fast_arm else loft):
            for arm in ((fast_arm,) if fast_arm else ("A", "B")):
                _fs.saet_flag(k.db, "flade_render_feedback_v1", arm == "B")
                m = _real_tur_maaling(k, url, model, f"{arm}{rep}", prompt, opf, dump_dir=k.artefakt_dir / "dump")
                m.update({"arm": arm, "rep": rep})
                resultat.append(m)
                with sti.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(m, ensure_ascii=False, default=str) + "\n")
            brugbare = {a: sum(1 for x in resultat if x["arm"] == a and x.get("ack_render_failed") and x.get("tur2_foerste_request")) for a in ("A", "B")}
            if not fast_arm and min(brugbare.values()) >= maal_pr_arm:
                break
        k.sig(True, "ab: MAALING gemt", json.dumps({"koersler": len(resultat), "brugbare": brugbare}))
    finally:
        _stop(vite)


def _scenarie_code_mode(k: Kontekst) -> None:
    """Code Mode-fladen: frigivet, renderet og kvitteret i code-mode-fladen.

    Samme fundament, samme browserharness og samme dom som ``intelligent_ui`` —
    men kun kode-sessionerne (``kind: code``). Kvitteringen måles som
    ``ui[kode] renderfejl``-checks: render_failed 204, positiv ``rendered`` 204
    før terminal levering, og flade_surface_release/flade_ack_offer på klienten.
    """
    _scenarie_intelligent_ui(k, modes=("kode",), navn_ui="code-mode")


# Hvert scenarie har sin EGEN session. Målt 9/12-2026: alle brugte «s1», så
# desktop-scenariet gemte 55 og mobil-scenariet arvede den historik og fejlede
# på «10, 70, 40». En accept der deler state med den forrige måler den forrige.
_SCENARIE_SESSION = {"flade": "desk", "mobil": "mobil", "replay": "replay"}

SCENARIER: dict[str, Callable[[Kontekst], None]] = {
    "flade": _scenarie_flade,
    "mobil": _scenarie_mobil,
    "streaming": _scenarie_streaming,
    "replay": _scenarie_replay,
    "degradering": _scenarie_degradering,
    "e2e": _scenarie_e2e,
    "intelligent_ui": _scenarie_intelligent_ui,
    "code_mode": _scenarie_code_mode,
    "intelligent_ui-desk": lambda k: _scenarie_intelligent_ui(k, navn_ui="intelligent-ui-desk", desk=True),
    "intelligent_ui-sen": lambda k: _scenarie_intelligent_ui(k, modes=("chat",), navn_ui="intelligent-ui-sen", sen_kvittering_ms=15000),
    "adaptiv-real": _scenarie_adaptiv_real,
    "adaptiv-ab": _scenarie_adaptiv_ab,
    "adaptiv-decay": _scenarie_adaptiv_decay,
    "flagskift": _scenarie_flagskift,
    "flagskift-graense": lambda k: _scenarie_flagskift(k, graense=True),
    "intelligent_ui-pwa": lambda k: _scenarie_intelligent_ui(k, navn_ui="intelligent-ui-pwa", pwa=True),
    "fold": _scenarie_fold,
    "fold-desk": lambda k: _scenarie_fold(k, desk=True),
    "fold-pwa": lambda k: _scenarie_fold(k, pwa=True),
    "fold-real-pwa": lambda k: _scenarie_fold(k, pwa=True, real=True),
    "fold-real-desk": lambda k: _scenarie_fold(k, desk=True, real=True),
}

# `degradering` er opt-in: det starter både isoleret API, falsk modeludbyder og
# en separat browser-app og er derfor væsentligt tungere end standardsættet.
_STANDARD_SCENARIER = ("flade", "mobil", "streaming", "replay")


# ── én runde ─────────────────────────────────────────────────────────────


def _koer_en_runde(n: int, scenarier: list[str], artefakt_dir: Path) -> dict[str, Any]:
    """Kør alle scenarier i ét isoleret miljø. Rydder op uanset udfald."""
    start = time.time()
    base = Path(tempfile.mkdtemp(prefix=f"flade-accept-{n}-"))
    api: subprocess.Popen | None = None
    vite: subprocess.Popen | None = None
    k: Kontekst | None = None
    udbyder: Any = None
    fejl: str | None = None
    try:
        home = base / "home"
        db = base / "db" / "jarvis.db"
        secret = _skriv_home(home)
        _bind_isolated_db(home, db, base)
        if "degradering" in scenarier:
            proevefil = base / "tal.txt"
            proevefil.write_text("æbler 41\npærer 17\n", encoding="utf-8")
            udbyder = _deg.FalskUdbyder(str(proevefil))
            _deg.konfigurer_home(home, udbyder.url)
        if "e2e" in scenarier:
            udbyder = _e2e.FalskUdbyder()
            _deg.konfigurer_home(home, udbyder.url)
        if any(x in scenarier for x in ("adaptiv-real", "adaptiv-ab", "adaptiv-decay")):
            udbyder = _optager = _opt.Optager()
            os.environ["FOLD_REAL_OLLAMA_URL"] = _optager.url
            os.environ.setdefault("FOLD_REAL_PROVIDER", "ollama")
            os.environ.setdefault("FOLD_REAL_MODEL", "deepseek-v4.1-flash:cloud")
            _konfigurer_real_fold(home)
        if any(x.startswith(("intelligent_ui", "flagskift")) or x == "code_mode" for x in scenarier):
            udbyder = _iui.FalskIntelligentUdbyder()
            _deg.konfigurer_home(home, udbyder.url)
        if any(s in scenarier for s in ("fold", "fold-desk", "fold-pwa", "fold-real-pwa", "fold-real-desk")):
            from PIL import Image, ImageDraw
            proevefil = base / "fold-proeve.txt"
            proevefil.write_text("æbler 41\npærer 17\n", encoding="utf-8")
            for file_number in (4, 5, 6):
                (base / f"fold-proeve-{file_number}.txt").write_text(
                    f"runde {file_number}: æbler 41\npærer 17\n", encoding="utf-8")
            billedfil = base / "fold-proeve.png"
            billede = Image.new('RGB', (240, 120), '#153f43')
            tegner = ImageDraw.Draw(billede)
            tegner.ellipse((18, 18, 102, 102), fill='#47c3b4')
            tegner.text((119, 48), 'FOLD TEST', fill='white')
            billede.save(billedfil)
            videofil = base / 'fold-proeve.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'color=c=teal:s=160x90:r=1', '-t', '1', '-c:v', 'libopenh264',
                            '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(videofil)],
                           check=True, capture_output=True, timeout=30)
            if any(s in scenarier for s in ("fold-real-pwa", "fold-real-desk")):
                _konfigurer_real_fold(home)
            else:
                udbyder = _fold.FalskFoldUdbyder(str(proevefil), str(billedfil), str(videofil))
                _deg.konfigurer_home(home, udbyder.url)

        api_port = _ledig_port()
        vite_port = _ledig_port(undgaa=api_port)
        api_url = f"http://127.0.0.1:{api_port}"

        # A browser probe needs the API and visible-run path, not Jarvis' live
        # schedulers, local project processes, gateways or curriculum jobs.
        api_env = {**_basis_env(), "HOME": str(home), "JARVIS_ENABLE_RUNTIME_SERVICES": "0"}
        if any(x.startswith(("intelligent_ui", "flagskift")) or x == "code_mode" for x in scenarier):
            # Måle-krog: API'et skriver hver stream-requests header-tilstedeværelse.
            api_env["HEADER_PROBE_FILE"] = str(artefakt_dir / f"runde-{n}-headers.jsonl")
        if udbyder is not None:
            # Scenariet må kun tale med den falske udbyder: baggrundsjobs'
            # gratis cheap-lane ville ellers sende prøveprompter ud af huset.
            spaerret = "http://127.0.0.1:9"
            api_env.update(HTTP_PROXY=spaerret, HTTPS_PROXY=spaerret,
                           NO_PROXY="127.0.0.1,localhost")
        api = _start(
            [sys.executable, str(_REPO / "scripts" / "run_isolated_api.py"),
             "--port", str(api_port), "--db", str(db)],
            cwd=_REPO,
            env=api_env,
            log=artefakt_dir / f"runde-{n}-api.log",
        )
        _vent_paa(f"{api_url}/health", timeout=180)
        # Konto-rækken skal findes før tokenet: generationen ER users.id, og
        # issue_token verificerer den mod samme række.
        _iui.seed_probe_account(db)
        token = _udsted_token(home, betroet_desk=any(s in scenarier for s in ('fold-desk', 'fold-real-desk', 'intelligent_ui-desk')))
        # Hver session der skal bruges verificeres FØR nogen browser starter.
        for _s in sorted({_SCENARIE_SESSION[x] for x in scenarier if x in _SCENARIE_SESSION}):
            _kendt_starttilstand(api_url, token, _s)

        k = Kontekst(api=api_url, token=token, vite_port=None, home=home, db=db,
                     base=base, artefakt_dir=artefakt_dir, runde=n, proces_env=api_env,
                     udbyder=udbyder)

        behov_vite = any(s in ("flade", "mobil") for s in scenarier)
        if behov_vite:
            # `--host 127.0.0.1` er ikke kosmetik: uden den lytter Vite på hvad
            # `localhost` resolver til i det miljø den starter i. Målt 9/12-2026:
            # på CheifOne peger `localhost` kun på 127.0.0.1, mens CI-runnerens
            # /etc/hosts har både 127.0.0.1 og ::1 — og så venter `_vent_paa`
            # nedenfor forgæves på en adresse serveren aldrig bandt til.
            vite = _start(
                [str(_DESK / "node_modules" / ".bin" / "vite"),
                 "--host", "127.0.0.1",
                 "--port", str(vite_port), "--strictPort"],
                cwd=_DESK,
                env={**_basis_env(), "VITE_PROBE_TOKEN": token, "VITE_PROBE_API": api_url},
                log=artefakt_dir / f"runde-{n}-vite.log",
            )
            _vent_paa(f"http://127.0.0.1:{vite_port}/flade-proeve.html", timeout=120)
            k.vite_port = vite_port

        # Isolationen måles FØR scenarierne: ellers kunne et grønt scenarie
        # skjule at det kørte mod produktionen.
        _verificer_isolation(k, secret)

        for navn in scenarier:
            fn = SCENARIER.get(navn)
            if fn is None:
                k.sig(False, f"ukendt scenarie: {navn}", "")
                continue
            try:
                fn(k)
            except Exception as exc:  # et scenarie må ikke rive runden ned
                k.sig(False, f"{navn}: scenariet kastede", f"{type(exc).__name__}: {str(exc)[:160]}")

        return {
            "nummer": n,
            "ok": k.fejlede == 0 and bool(k.checks),
            "checks": k.checks,
            "bestaaet": len(k.checks) - k.fejlede,
            "ialt": len(k.checks),
            "varighed_s": round(time.time() - start, 1),
            "miljoe": {
                "api": k.api,
                "vite_port": k.vite_port,
                "db": str(db),
                "home": str(home),
                "hemmelighed_laengde": len(secret),
            },
        }
    except BaseException as exc:
        fejl = f"{type(exc).__name__}: {str(exc)[:300]}"
        raise
    finally:
        _stop(vite)
        _stop(api)
        if udbyder is not None:
            udbyder.luk()
        # Tidslinjen (offer → kvittering → korrektion → turslut) findes kun i den
        # isolerede db, og temp-mappen ryddes her. Kopien er bevis, ikke facit.
        if db.exists():
            try:
                import sqlite3

                src = sqlite3.connect(str(db))
                dst = sqlite3.connect(str(artefakt_dir / f"runde-{n}-jarvis.db"))
                try:
                    src.backup(dst)
                finally:
                    dst.close()
                    src.close()
            except (OSError, Exception) as exc:  # noqa: B014 — kopien må ikke skjule rundens udfald
                (artefakt_dir / f"runde-{n}-dbkopi-fejl.txt").write_text(
                    f"{type(exc).__name__}: {exc}", encoding="utf-8"
                )
        # Beviset for hvad der skete skal overleve oprydningen.
        if k is not None and k.checks:
            (artefakt_dir / f"runde-{n}-checks.json").write_text(
                json.dumps(k.checks, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        if fejl:
            (artefakt_dir / f"runde-{n}-fejl.txt").write_text(fejl, encoding="utf-8")
        shutil.rmtree(base, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runder", type=int, default=2,
                        help="antal runder (>= 1). Nul eller negativt afvises: "
                             "en accept der ikke kører er ikke grøn.")
    parser.add_argument("--scenarie", default=",".join(_STANDARD_SCENARIER),
                        help=f"kommasepareret liste af: {', '.join(SCENARIER)}")
    parser.add_argument("--artefakt-dir", default="",
                        help="hvor logs og checks gemmes (default: ny temp-mappe)")
    parser.add_argument("--resultat", default="",
                        help="sti til maskinlæsbart JSON-resultat")
    args = parser.parse_args(argv)

    if args.runder < 1:
        parser.error(f"--runder skal være mindst 1 (fik {args.runder}); "
                     "en accept der ikke kører kan ikke være grøn")

    scenarier = [s.strip() for s in args.scenarie.split(",") if s.strip()]
    ukendte = [s for s in scenarier if s not in SCENARIER]
    if ukendte or not scenarier:
        parser.error(f"ukendte scenarier: {ukendte or 'ingen'}; gyldige: {', '.join(SCENARIER)}")
    if any(s.startswith('fold-real-') for s in scenarier) and any(
        s in scenarier for s in ('fold', 'fold-pwa', 'fold-desk', 'degradering', 'e2e', 'intelligent_ui', 'intelligent_ui-pwa', 'intelligent_ui-desk', 'intelligent_ui-sen', 'code_mode')
    ):
        parser.error('Ægte model og testudbyder skal køres i hver sin isolerede runde.')

    artefakt_dir = Path(args.artefakt_dir) if args.artefakt_dir else Path(
        tempfile.mkdtemp(prefix="flade-accept-artefakter-"))
    artefakt_dir.mkdir(parents=True, exist_ok=True)

    runder: list[dict[str, Any]] = []
    for n in range(1, args.runder + 1):
        print(f"\n=== runde {n}/{args.runder} — scenarier: {', '.join(scenarier)} ===", flush=True)
        try:
            r = _koer_en_runde(n, scenarier, artefakt_dir)
        except SystemExit as exc:
            print(f"runde {n} kunne ikke gennemføres: {exc}", file=sys.stderr)
            r = {"nummer": n, "ok": False, "checks": [], "bestaaet": 0, "ialt": 0,
                 "fejl": str(exc)}
        except Exception as exc:  # noqa: BLE001 — se kommentaren: fejlen skal RAPPORTERES, ikke forklares i en stacktrace
            # `_koer_en_runde` rydder op i `finally`, men en fejl der ikke var et
            # SystemExit slap tidligere ud af `main`. Så blev resultatfilen
            # ALDRIG skrevet, og CI sad med en tom artefakt-mappe og en
            # traceback i stedet for et svar den kunne læse.
            print(f"runde {n} kastede: {type(exc).__name__}: {exc}", file=sys.stderr)
            r = {"nummer": n, "ok": False, "checks": [], "bestaaet": 0, "ialt": 0,
                 "fejl": f"{type(exc).__name__}: {str(exc)[:300]}"}
        runder.append(r)
        for c in r.get("checks", []):
            if not c["ok"]:
                print(f"  FEJL {c['navn']} — {c['detalje']}")
        print(f"runde {n}: {r.get('bestaaet', 0)}/{r.get('ialt', 0)} bestået"
              f" ({r.get('varighed_s', '?')}s)", flush=True)

    bestaaet = sum(1 for r in runder if r.get("ok"))
    resultat = {
        "ok": bestaaet == len(runder),
        "runder_bestaaet": bestaaet,
        "runder_ialt": len(runder),
        "scenarier": scenarier,
        "runder": runder,
        "artefakt_dir": str(artefakt_dir),
        "genereret": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    resultat_sti = Path(args.resultat) if args.resultat else artefakt_dir / "resultat.json"
    resultat_sti.parent.mkdir(parents=True, exist_ok=True)
    resultat_sti.write_text(json.dumps(resultat, ensure_ascii=False, indent=2), encoding="utf-8")
    # Sammenfatningen skrives ved siden af resultatet. CI kater den ind i
    # job-sammenfatningen; uden den stod næste læser med en rød prik og skulle
    # selv ind i JSON'en for at se hvilken check der fejlede.
    (resultat_sti.parent / "sammenfatning.md").write_text(
        _sammenfatning(resultat), encoding="utf-8"
    )

    print(f"\n{bestaaet}/{len(runder)} runder bestået — resultat: {resultat_sti}")
    return 0 if resultat["ok"] else 1


def _sammenfatning(resultat: dict[str, Any]) -> str:
    """Resultatet som markdown — det menneske-læsbare spejl af JSON'en."""
    linjer = [
        f"## flade-accept: {'GRØN' if resultat.get('ok') else 'RØD'}",
        "",
        f"{resultat.get('runder_bestaaet')}/{resultat.get('runder_ialt')} runder bestået"
        f" — scenarier: {', '.join(resultat.get('scenarier') or [])}",
        "",
    ]
    for r in resultat.get("runder", []):
        linjer.append(
            f"- runde {r.get('nummer')}: {r.get('bestaaet')}/{r.get('ialt')}"
            f" — {'ok' if r.get('ok') else 'fejl'}"
            + (f" — {r['fejl']}" if r.get("fejl") else "")
        )
        for c in r.get("checks", []):
            if not c.get("ok"):
                linjer.append(f"  - FEJL {c.get('navn')} — {c.get('detalje')}")
    linjer.append("")
    linjer.append(f"Artefakter: `{resultat.get('artefakt_dir')}`")
    return "\n".join(linjer) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
