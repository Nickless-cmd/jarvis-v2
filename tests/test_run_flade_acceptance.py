"""Den reproducerbare flade-accept skal isolere identitet, hemmelighed og state.

Målt 9/12-2026: harnessen delte produktionens signeringshemmelighed og
brugerregister, og to kørsler i træk målte hinandens historik. Disse tests
værner den kontrakt orkestratoren bygger på: hver kørsel får sin egen
hemmelighed, sin egen syntetiske principal og en frisk database — og et token
herfra kan ikke accepteres af produktionen.
"""

from __future__ import annotations

import json
import socket
from pathlib import Path

import jwt
import pytest

from scripts.run_flade_acceptance import (
    _basis_env,
    _forbudte_i,
    _ledig_port,
    _skriv_home,
    _udsted_token,
    main,
)


def test_home_has_its_own_secret_and_a_synthetic_principal(tmp_path: Path) -> None:
    home = tmp_path / "home"
    _skriv_home(home)

    runtime = json.loads((home / ".jarvis-v2" / "config" / "runtime.json").read_text())
    assert runtime["jarvisx_auth_required"] is True
    # 48 bytes → 96 hex-tegn. Produktionens er 64 tegn, så de kan ikke være ens
    # ved et tilfælde.
    assert len(runtime["jarvisx_auth_secret"]) == 96

    users = json.loads((home / ".jarvis-v2" / "config" / "users.json").read_text())["users"]
    assert len(users) == 1
    bruger = users[0]
    assert bruger["discord_id"] == "probe-owner"
    assert bruger["workspace"] == "bjorn"
    # Ingen produktionsidentitet: Bjørns rigtige discord-id må ikke optræde.
    assert "1246415163603816499" not in json.dumps(users)


def test_two_runs_get_different_secrets(tmp_path: Path) -> None:
    a = tmp_path / "a"
    b = tmp_path / "b"
    _skriv_home(a)
    _skriv_home(b)
    sa = json.loads((a / ".jarvis-v2" / "config" / "runtime.json").read_text())[
        "jarvisx_auth_secret"
    ]
    sb = json.loads((b / ".jarvis-v2" / "config" / "runtime.json").read_text())[
        "jarvisx_auth_secret"
    ]
    assert sa != sb


def test_token_verifies_with_its_own_secret_only(tmp_path: Path) -> None:
    home = tmp_path / "home"
    _skriv_home(home)
    secret = json.loads((home / ".jarvis-v2" / "config" / "runtime.json").read_text())[
        "jarvisx_auth_secret"
    ]

    token = _udsted_token(home)

    # Verificér med testhemmeligheden → gyldigt, kortlivet, syntetisk sub.
    claims = jwt.decode(token, secret, algorithms=["HS256"], issuer="jarvisx")
    assert claims["sub"] == "probe-owner"
    assert claims["exp"] - claims["iat"] <= 600

    # Verificér med en ANDEN hemmelighed → afvist. Det er præcis den grænse
    # der gør at produktionen ikke kan acceptere testens token.
    with pytest.raises(jwt.InvalidSignatureError):
        jwt.decode(token, "0" * 96, algorithms=["HS256"], issuer="jarvisx")


def test_ledig_port_is_actually_free() -> None:
    port = _ledig_port()
    assert 1024 < port < 65536
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", port))


# ── miljø-isolation: allowlisten, ikke en denylist ──────────────────────


def test_basis_env_slipper_ikke_produktionsnavne_igennem(monkeypatch) -> None:
    """Målt 9/12-2026: miljøet blev arvet med `{**os.environ}`.

    En `JARVIS_HOME`, `JARVISX_AUTH_REQUIRED` eller `*_DB_PATH` sat i shell'en
    pegede den «isolerede» API direkte på produktionen. Allowlisten skal skære
    dem væk — ikke fordi nogen huskede at filtrere, men fordi de aldrig var på
    listen.
    """
    monkeypatch.setenv("JARVIS_HOME", "/home/bs/.jarvis-v2")
    monkeypatch.setenv("JARVISX_AUTH_REQUIRED", "1")
    monkeypatch.setenv("JARVIS_PFSENSE_API_KEY", "hemmelig")
    monkeypatch.setenv("DB_PATH", "/home/bs/.jarvis-v2/state/jarvis.db")
    monkeypatch.setenv("PROBE_URL", "http://127.0.0.1:5174/flade-proeve.html")

    env = _basis_env()

    assert _forbudte_i(env) == [], f"produktionsnavne slap igennem: {_forbudte_i(env)}"
    # Og de var faktisk sat — ellers beviser testen ingenting.
    import os

    assert "JARVIS_HOME" in os.environ
    assert "PATH" in env, "allowlisten må ikke skære så meget at processer ikke kan starte"


def test_basis_env_beholder_det_en_processtart_kraever() -> None:
    env = _basis_env()
    assert env.get("PATH")


# ── --runder: en accept der ikke kører er ikke grøn ─────────────────────


@pytest.mark.parametrize("vaerdi", ["0", "-1", "-7"])
def test_nul_og_negative_runder_afvises(vaerdi: str) -> None:
    """Uden dette ville `--runder 0` køre nul runder og rapportere «0/0
    bestået» — som `fejlede == 0` gør til en grøn udgang. En accept der ikke
    kørte må ikke kunne se bestået ud."""
    with pytest.raises(SystemExit) as exc:
        main(["--runder", vaerdi])
    assert exc.value.code != 0


def test_ukendt_scenarie_afvises() -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--runder", "1", "--scenarie", "findes-ikke"])
    assert exc.value.code != 0
