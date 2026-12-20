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
import sqlite3
from pathlib import Path

import jwt
import pytest

from scripts.run_flade_acceptance import (
    _basis_env,
    _forbudte_i,
    _http,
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


def _skriv_konto_db(home: Path) -> None:
    """Den isolerede state-db med probe-owner-rækken.

    `_udsted_token` signerer generationen fra den kanoniske konto-række
    (`active_generation`), så uden rækken findes ingen generation at bære.
    """
    state = home / ".jarvis-v2" / "state"
    state.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(state / "jarvis.db")
    conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, user_id TEXT, deleted_at TEXT)")
    conn.execute("CREATE TABLE runtime_state_kv (key TEXT, value_json TEXT)")
    conn.execute("INSERT INTO users (id, user_id, deleted_at) VALUES (1, 'probe-owner', NULL)")
    conn.commit()
    conn.close()


def test_token_verifies_with_its_own_secret_only(tmp_path: Path) -> None:
    home = tmp_path / "home"
    _skriv_home(home)
    _skriv_konto_db(home)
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


# ── netværksfejl er et svar, ikke en krasj ──────────────────────────────


def test_http_melder_intet_svar_naar_forbindelsen_naegtes() -> None:
    """Målt 9/12-2026: `_http` fangede kun `HTTPError`.

    `_verificer_isolation` spørger produktionen på 8080 for at bevise at
    testtokenet afvises. I CI findes den produktion ikke, `URLError` slap ud af
    `_http` og rev hele kørslen ned — accepten døde på netop den eksterne
    afhængighed den skulle bevise den ikke havde. Port 1 er pr. definition
    lukket, så testen kræver intet netværk.
    """
    kode, forklaring = _http("http://127.0.0.1:1/flade/revision", timeout=2)

    assert kode == 0, f"nægtet forbindelse gav HTTP {kode} — den skal give 0"
    assert forklaring, "en fejl uden forklaring kan ikke diagnosticeres i CI"


def test_vent_paa_baerer_aarsagen_naar_den_giver_op() -> None:
    """Et timeout må ikke være tavst — årsagen skal stå i beskeden.

    Målt 9/12-2026: `_vent_paa` kastede alle undtagelser væk. CI brugte 120
    sekunder på «/flade-proeve.html svarede ikke», og bagefter var det
    umuligt at afgøre om siden gav 404, om forbindelsen blev afvist, eller om
    serveren aldrig startede. Port 1 er pr. definition lukket, så testen
    kræver intet netværk.
    """
    from scripts.run_flade_acceptance import _vent_paa

    with pytest.raises(SystemExit) as fejl:
        _vent_paa("http://127.0.0.1:1/flade-proeve.html", timeout=0.5)

    besked = str(fejl.value)
    assert "svarede ikke" in besked
    assert "sidste svar:" in besked, "en timeout uden årsag kan ikke diagnosticeres i CI"
    assert "Connection" in besked or "URLError" in besked, (
        f"den afviste forbindelse skal navngives, ikke skjules: {besked}"
    )


def test_krasj_i_en_runde_efterlader_stadig_resultatfilen(tmp_path, monkeypatch) -> None:
    """En runde der kaster må give et maskinlæsbart «nej».

    `_koer_en_runde` rydder op i `finally`, men fejlen slap tidligere ud af
    `main` fordi kun `SystemExit` blev fanget. Så blev resultatfilen aldrig
    skrevet: CI stod med en tom artefakt-mappe og en stacktrace i stedet for et
    svar den kunne læse.
    """
    from scripts import run_flade_acceptance as mod

    def braekker(*_a, **_k):
        raise RuntimeError("initialiseringen faldt om")

    monkeypatch.setattr(mod, "_koer_en_runde", braekker)
    artefakt = tmp_path / "artefakter"
    resultat = tmp_path / "resultat.json"

    kode = mod.main(["--runder", "1", "--artefakt-dir", str(artefakt),
                     "--resultat", str(resultat)])

    assert kode == 1, "en krasjet runde må ikke give exit 0"
    assert resultat.exists(), "resultatfilen blev ikke skrevet efter et krasj"
    data = json.loads(resultat.read_text())
    assert data["ok"] is False
    assert data["runder_ialt"] == 1
    assert "RuntimeError" in data["runder"][0]["fejl"]


def test_isolationen_taaler_at_produktionen_ikke_findes(tmp_path) -> None:
    """Produktions-tjekket må rapportere blindhed, ikke kaste.

    I CI kører ingen produktion på 8080. Svaret skal være «kunne ikke spørges»
    — isolationen er da ikke MODBEVIST, og accepten skal fortsætte.
    """
    from scripts import run_flade_acceptance as mod

    home = tmp_path / "home"
    secret = _skriv_home(home)
    k = mod.Kontekst(
        api="http://127.0.0.1:1",
        token="ikke-et-token",
        vite_port=None,
        home=home,
        db=tmp_path / "db" / "jarvis.db",
        base=tmp_path,
        artefakt_dir=tmp_path,
        runde=1,
        proces_env={"PATH": "/usr/bin"},
    )
    mod._PRODUKTION_API = "http://127.0.0.1:1"  # lukket port = ingen produktion

    mod._verificer_isolation(k, secret)  # må ikke kaste

    navne = {c["navn"]: c for c in k.checks}
    assert navne["produktionen kunne ikke spørges"]["ok"] is True
    assert "produktionen afviser testtokenet" not in navne


def test_real_deepseek_probe_copies_only_required_provider_key(tmp_path, monkeypatch):
    from scripts.run_flade_acceptance import _konfigurer_real_fold
    from core.runtime import secrets
    monkeypatch.setenv('FOLD_REAL_PROVIDER', 'deepseek')
    monkeypatch.setenv('FOLD_REAL_MODEL', 'deepseek-flash')
    monkeypatch.setattr(secrets, 'read_runtime_key', lambda name: 'probe-only-key' if name == 'deepseek_api_key' else '')
    _skriv_home(tmp_path)
    _konfigurer_real_fold(tmp_path)
    config = tmp_path / '.jarvis-v2' / 'config'
    runtime = json.loads((config / 'runtime.json').read_text())
    assert runtime['visible_model_provider'] == 'deepseek'
    assert runtime['visible_model_name'] == 'deepseek-flash'
    assert runtime['deepseek_api_key'] == 'probe-only-key'  # pragma: allowlist secret — synthetic test fixture
    credential = tmp_path / '.jarvis-v2/auth/profiles/default/providers/deepseek/credentials.json'
    assert json.loads(credential.read_text()) == {'api_key': 'probe-only-key'}  # pragma: allowlist secret — synthetic test fixture
    assert credential.stat().st_mode & 0o777 == 0o600
    router = json.loads((config / 'provider_router.json').read_text())
    assert [p['provider'] for p in router['providers']] == ['deepseek']


# ── code_mode: samme fundament, kun kode-sessionerne ────────────────────


def test_code_mode_er_et_registreret_scenarie_og_opt_in() -> None:
    from scripts.run_flade_acceptance import _STANDARD_SCENARIER, SCENARIER

    assert "code_mode" in SCENARIER
    assert "code_mode" not in _STANDARD_SCENARIER  # tungt: starter vite + falsk udbyder


def test_code_mode_kan_ikke_blandes_med_ægte_model() -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--runder", "1", "--scenarie", "fold-real-pwa,code_mode"])
    assert exc.value.code != 0


def _maaling_kode() -> dict:
    flade = {"live": {"tekst": "UIPROBE-total", "flader": 1, "knap": 1, "noder": "n1"},
             "efterValg": {"tekst": "valgt"}, "reload": {"tekst": "UIPROBE-total valgt", "noder": "n1"},
             "reconnect": {"tekst": "UIPROBE-total valgt"}, "nytTryk": {"tekst": "valgt"}}
    return {"kode": flade, "kode-fejl": {"ack": [], "live": {}, "reload": {}}}


def test_vurder_med_modes_kode_dommer_kun_kode() -> None:
    import flade_intelligent_ui as iui

    class U:
        kald: list = []

        def antal(self, *_a):
            return 0

        def antal_hjaelper(self):
            return 0

        hjaelper_kald: list = []

    navne = [n for _ok, n, _d in iui.vurder(_maaling_kode(), {}, U(), None, modes=("kode",))]
    assert any(n.startswith("ui[kode]") for n in navne)
    assert not any(n.startswith("ui[chat]") for n in navne)
    # standard er uændret: begge modes
    alle = [n for _ok, n, _d in iui.vurder(_maaling_kode(), {}, U(), None)]
    assert any(n.startswith("ui[chat]") for n in alle) and any(n.startswith("ui[kode]") for n in alle)


def test_vurder_kode_kan_blive_roed_uden_kvittering() -> None:
    """Negativ kontrol: uden render-kvittering må code_mode ikke være grøn."""
    import flade_intelligent_ui as iui

    class U:
        kald: list = []
        hjaelper_kald: list = []

        def antal(self, *_a):
            return 0

        def antal_hjaelper(self):
            return 0

    dom = {n: ok for ok, n, _d in iui.vurder(_maaling_kode(), {}, U(), None, modes=("kode",))}
    assert dom["ui[kode] renderfejl: den positive render-kvittering blev accepteret (204)"] is False
    assert dom["ui[kode] renderfejl: render_failed-kvitteringen blev accepteret (204)"] is False
