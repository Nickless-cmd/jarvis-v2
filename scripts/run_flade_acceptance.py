#!/usr/bin/env python3
"""Reproducerbar klientaccept for flade-revisioner (G5).

Hvorfor dette script findes
--------------------------
Browser-harnessen ``proeve-flade-browser.mjs`` måler den faktiske flade i en
rigtig browser. Målt 9/12-2026 fejlede to kørsler i træk med 8/10, fordi
flade A allerede var gemt til 55 fra den forrige kørsel — accepten målte sin
egen historik. Samtidig delte den isolerede API produktionens
signeringshemmelighed og brugerregister, så et «test-token» var et gyldigt
produktionstoken.

Denne orkestrator giver hver kørsel et fuldstændigt adskilt miljø:

- ``HOME`` peger på en frisk temp-mappe, så ``JARVIS_HOME`` og ``CONFIG_DIR``
  flytter sig: runtime.json, users.json og state er ikke produktionens.
- ``runtime.json`` får en tilfældig ``jarvisx_auth_secret`` pr. kørsel, så et
  token herfra ikke kan verificeres af produktionen — og produktionens token
  ikke her.
- ``users.json`` får én syntetisk principal (``probe-owner``) med workspace
  ``bjorn`` — den workspace harnessen sender. Ingen produktionsidentitet.
- Tokenet er kortlivet (10 min) og signeret med testhemmeligheden.
- Databasen er ny pr. kørsel, så starttilstanden er kendt: ingen revisioner,
  fladerne står på 10/70/40. Det verificeres før browseren startes.

To på hinanden følgende kørsler skal give 10/10 uden manuel oprydning.

Brug:
    python scripts/run_flade_acceptance.py            # to runder
    python scripts/run_flade_acceptance.py --runder 1
"""

from __future__ import annotations

import argparse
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
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
_DESK = _REPO / "apps" / "jarvis-desk"
_TOKEN_TTL_SECONDS = 600


def _ledig_port(undgaa: int | None = None) -> int:
    """En ledig TCP-port på loopback. Undgår en allerede valgt port."""
    for _ in range(20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = int(s.getsockname()[1])
        if port != undgaa:
            return port
    raise SystemExit("kunne ikke finde en ledig port")


def _skriv_home(home: Path) -> None:
    """Skriv den isolerede runtime.json og users.json.

    Hemmeligheden genereres pr. kørsel og skrives kun her. Produktionen læser
    sin egen ``~/.jarvis-v2/config/runtime.json`` og kender ikke denne.
    """
    cfg = home / ".jarvis-v2" / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    secret = os.urandom(48).hex()  # 96 hex-tegn; separat fra produktion
    (cfg / "runtime.json").write_text(
        json.dumps(
            {"jarvisx_auth_required": True, "jarvisx_auth_secret": secret},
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


def _udsted_token(home: Path) -> str:
    """Udsted et kortlivet token med testhemmeligheden (HOME=temp)."""
    kode = (
        "from core.runtime.jarvisx_auth import issue_token\n"
        "print(issue_token(user_id='probe-owner', role='owner', "
        f"ttl_seconds={_TOKEN_TTL_SECONDS})['token'])\n"
    )
    env = {**os.environ, "HOME": str(home)}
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


def _vent_paa(url: str, timeout: float = 90.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as svar:
                if svar.status == 200:
                    return
        except Exception:
            time.sleep(0.3)
    raise SystemExit(f"{url} svarede ikke inden {timeout:.0f}s")


def _start(cmd: list[str], cwd: Path, env: dict[str, str]) -> subprocess.Popen:
    return subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )


def _stop(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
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


def _kendt_starttilstand(api: str, token: str) -> None:
    """Verificér at flade A ikke har historik endnu.

    Uden dette ville en gammel revision fra en tidligere kørsel kunne ligge i
    basen, og accepten ville måle sin egen fortid i stedet for systemet.
    """
    q = urllib.parse.urlencode(
        {
            "typ": "control",
            "binds": "antal",
            "workspace": "bjorn",
            "session_id": "s1",
            "besked_id": "m1",
            "instans": "0",
        }
    )
    req = urllib.request.Request(
        f"{api}/flade/revision?{q}",
        headers={"Authorization": f"Bearer {token}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as svar:
            body = svar.read().decode("utf-8").strip()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return  # ingen revision = kendt starttilstand
        raise
    if body not in ("", "null"):
        raise SystemExit(
            f"starttilstanden er ikke kendt: flade A har allerede {body[:160]}"
        )


def _koer_en_runde(n: int) -> bool:
    base = Path(tempfile.mkdtemp(prefix=f"flade-accept-{n}-"))
    home = base / "home"
    db = base / "db" / "jarvis.db"
    _skriv_home(home)

    api_port = _ledig_port()
    vite_port = _ledig_port(undgaa=api_port)
    api_url = f"http://127.0.0.1:{api_port}"
    api_env = {**os.environ, "HOME": str(home)}

    api = _start(
        [
            sys.executable,
            str(_REPO / "scripts" / "run_isolated_api.py"),
            "--port",
            str(api_port),
            "--db",
            str(db),
        ],
        cwd=_REPO,
        env=api_env,
    )
    vite: subprocess.Popen | None = None
    try:
        _vent_paa(f"{api_url}/health", timeout=120)
        # Tokenet udstedes EFTER API'et har initialiseret databasen, så
        # jti-skrivningen rammer en tabel der findes.
        token = _udsted_token(home)
        _kendt_starttilstand(api_url, token)

        vite_bin = _DESK / "node_modules" / ".bin" / "vite"
        vite = _start(
            [str(vite_bin), "--port", str(vite_port), "--strictPort"],
            cwd=_DESK,
            env={
                **os.environ,
                "VITE_PROBE_TOKEN": token,
                "VITE_PROBE_API": api_url,
            },
        )
        _vent_paa(f"http://127.0.0.1:{vite_port}/flade-proeve.html", timeout=120)

        res = subprocess.run(
            ["node", str(_DESK / "proeve-flade-browser.mjs")],
            cwd=str(_DESK),
            env={
                **os.environ,
                "PROBE_URL": f"http://127.0.0.1:{vite_port}/flade-proeve.html",
            },
            capture_output=True,
            text=True,
            timeout=180,
        )
        print(res.stdout.rstrip())
        if res.returncode != 0 and res.stderr.strip():
            print(res.stderr.rstrip(), file=sys.stderr)
        return res.returncode == 0
    finally:
        _stop(vite)
        _stop(api)
        shutil.rmtree(base, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runder", type=int, default=2)
    args = parser.parse_args(argv)

    resultater: list[bool] = []
    for n in range(1, args.runder + 1):
        print(f"\n=== runde {n}/{args.runder} ===", flush=True)
        ok = _koer_en_runde(n)
        resultater.append(ok)
        print(f"runde {n}: {'10/10' if ok else 'FEJLEDE'}", flush=True)

    fejlede = resultater.count(False)
    print(f"\n{len(resultater) - fejlede}/{len(resultater)} runder bestået")
    return 0 if fejlede == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
