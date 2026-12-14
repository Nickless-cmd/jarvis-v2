"""Claude-token-kæden: vælg på MÅLT gyldighed, ikke på statisk rækkefølge.

MÅLT 6/12-2026 — de tre kilder pegede hver sin vej:

    miljø (CLAUDE_CODE_OAUTH_TOKEN)  → HTTP 401 «has expired»
    ~/.jarvis-v2/config/claude_dispatch.env → HTTP 401 «has been revoked»
    ~/.claude/.credentials.json      → HTTP 200 OK

Den gamle kæde returnerede miljøet STRAKS og uden validering, så den levende
kilde blev aldrig spurgt. Tre Task-executors døde på en API-model fordi
claude-ruten blev korrekt forstået og derefter givet et dødt token.

Disse tests holder den nye kontrakt: en lokal gyldighedsdom går foran, og et
401 markerer kilden som målt død så kæden prøver den næste i samme kald.
"""

from __future__ import annotations

import io
import json
import time
import urllib.error

import pytest

from core.services import dispatch_quota as dq


class _Resp:
    def __init__(self, payload: dict) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_Resp":
        return self

    def __exit__(self, *exc) -> bool:
        return False


def _http_401(detail: str) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        dq._CLAUDE_USAGE_URL, 401, "Unauthorized", {},
        io.BytesIO(json.dumps({"error": {"message": detail}}).encode("utf-8")),
    )


@pytest.fixture()
def kilder(monkeypatch, tmp_path):
    """Isolér de to filkilder og ryd alle caches før hver test."""
    env_file = tmp_path / "claude_dispatch.env"
    cred_file = tmp_path / "credentials.json"
    monkeypatch.setattr(dq, "_CLAUDE_ENV_FILE", str(env_file))
    monkeypatch.setattr(dq, "_CLAUDE_CREDENTIALS_FILE", str(cred_file))
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    # (7/12-2026, review) 86e0a5d32 satte den LEVENDE host-session først i kæden. Uden
    # denne linje læste testene /proc/<pid>/environ på den maskine de kørte på og fandt
    # en rigtig, kørende Claude Code-session som `host_session` — 8 tests røde på
    # CheifOne (hvor en sådan session altid findes), grønne andre steder. En test må ikke
    # afhænge af hvilke processer der tilfældigvis kører.
    monkeypatch.setattr("core.tools.claude_dispatch.host_oauth.find_host_oauth_token", lambda: "")
    dq.reset_cache()
    yield env_file, cred_file
    dq.reset_cache()


def _skriv_credentials(path, token: str, expires_ms: float) -> None:
    path.write_text(json.dumps({
        "claudeAiOauth": {"accessToken": token, "expiresAt": expires_ms},
    }), encoding="utf-8")


def _skriv_env_fil(path, token: str) -> None:
    path.write_text(f'export CLAUDE_CODE_OAUTH_TOKEN="{token}"\n', encoding="utf-8")


def test_lokalt_gyldig_credentials_fil_gaar_foran_miljoeet(kilder, monkeypatch):
    """Den eneste kilde med en lokal udløbsdom skal spørges først.

    Miljøet har ingen udløbsmetadata — det kan kun bedømmes ved at prøve det,
    og et kald der aldrig bliver sendt er billigere end et 401.
    """
    env_file, cred_file = kilder
    _skriv_credentials(cred_file, "sk-ant-oat01-levende", (time.time() + 3600) * 1000)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "sk-ant-oat01-doedt-i-miljoe")

    token, source = dq._claude_token()

    assert source == "credentials_file"
    assert token == "sk-ant-oat01-levende"


def test_udloebet_credentials_fil_afvises_lokalt(kilder, monkeypatch):
    """Et lokalt udløbet token er MÅLT dødt og må ikke vælges."""
    env_file, cred_file = kilder
    _skriv_credentials(cred_file, "sk-ant-oat01-udloebet", (time.time() - 60) * 1000)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "sk-ant-oat01-fra-miljoe")

    token, source = dq._claude_token()

    assert source == "env"
    assert token == "sk-ant-oat01-fra-miljoe"


def test_miljoeet_bruges_naar_det_er_den_eneste_kilde(kilder, monkeypatch):
    """Regression: miljøet er stadig en gyldig kilde — det er kun blind
    prioritering der er væk, ikke miljøet selv."""
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "sk-ant-oat01-kun-miljoe")

    token, source = dq._claude_token()

    assert (token, source) == ("sk-ant-oat01-kun-miljoe", "env")


def test_401_markerer_kilden_doed_og_naeste_proeves(kilder, monkeypatch):
    """Et dødt token må ikke blokere en levende kæde i samme kald.

    Uden dette ville preflighten svare «bloker» på miljøets udløbne token hver
    gang, også når en levende kilde lå lige ved siden af. Her er miljøet den
    første kandidat (ingen lokalt gyldig credentials-fil) og env-filen den
    levende — så failoveren skal ramme præcis to kald.
    """
    env_file, cred_file = kilder
    _skriv_env_fil(env_file, "sk-ant-oat01-levende")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "sk-ant-oat01-udloebet")

    kaldt: list[str] = []

    def fake_urlopen(request, timeout=None):
        auth = request.headers.get("Authorization", "")
        kaldt.append(auth)
        if "udloebet" in auth:
            raise _http_401("OAuth access token has expired.")
        return _Resp({"five_hour": {"utilization": 12.0}, "seven_day": {"utilization": 40.0}})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    reading = dq._load_claude_quota()

    assert reading.ok is True
    assert reading.get("token_source") == "env_file"
    assert len(kaldt) == 2, "det døde token skal være prøvet FØR det levende"


def test_alle_kilder_doede_giver_hard_block_med_navngivne_grunde(kilder, monkeypatch):
    """Når intet lever, skal beskeden navngive hvad der blev prøvet.

    En hard_block på viden er kontrakten; en block uden grund er en gåde.
    """
    env_file, cred_file = kilder
    _skriv_credentials(cred_file, "sk-ant-oat01-revoked", (time.time() + 3600) * 1000)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "sk-ant-oat01-udloebet")

    def fake_urlopen(request, timeout=None):
        raise _http_401("OAuth access token has been revoked.")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    reading = dq._load_claude_quota()

    assert reading.ok is False
    assert reading.hard_block is True
    assert "401" in reading.error
    # Begge kilder skal være nævnt, ikke kun den sidste der blev prøvet.
    assert "env" in reading.error and "credentials_file" in reading.error


def test_doed_markering_overlever_naeste_kald(kilder, monkeypatch):
    """Markeringen skal huskes, så næste kald ikke prøver det døde token igen."""
    env_file, cred_file = kilder
    _skriv_credentials(cred_file, "sk-ant-oat01-levende", (time.time() + 3600) * 1000)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "sk-ant-oat01-udloebet")

    def fake_urlopen(request, timeout=None):
        auth = request.headers.get("Authorization", "")
        if "udloebet" in auth:
            raise _http_401("OAuth access token has expired.")
        return _Resp({"five_hour": {"utilization": 5.0}})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    dq._load_claude_quota()

    token, source = dq._claude_token()

    assert source == "credentials_file", "det døde token skal være sprunget over"
    assert token == "sk-ant-oat01-levende"


def test_reset_cache_rydder_doed_markeringer(kilder, monkeypatch):
    """Et fornyet token må ikke være fanget i en gammel dødsdom."""
    env_file, cred_file = kilder
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "sk-ant-oat01-fornyet")

    dq._mark_dead("sk-ant-oat01-fornyet")
    assert dq._is_dead("sk-ant-oat01-fornyet") is True

    dq.reset_cache()

    assert dq._is_dead("sk-ant-oat01-fornyet") is False
    assert dq._claude_token() == ("sk-ant-oat01-fornyet", "env")


def test_env_filen_laeses_som_sidste_kilde(kilder):
    """Env-filen er stadig en kilde — den er blot ikke længere blindt foran."""
    env_file, cred_file = kilder
    _skriv_env_fil(env_file, "sk-ant-oat01-fra-fil")

    assert dq._claude_token() == ("sk-ant-oat01-fra-fil", "env_file")


def test_roteret_token_arver_ikke_doedsdommen_fra_cachen(kilder, monkeypatch):
    """Cachen skal være bundet til credential-generationen, ikke til backend.

    MÅLT 6/12-2026: efter et 401 blev ``hard_block=True`` lagt i
    ``_CACHE["claude"]``. Et roteret, levende token fik den dom serveret i op
    til ``CACHE_TTL_SECONDS`` — uden ét HTTP-kald — så preflighten blokerede en
    backend der virkede, fordi cachen talte om et token der ikke længere var i
    brug. ``_DEAD_TOKENS`` var allerede fingerprint-baseret og ramte derfor
    ikke det nye token; det var udelukkende cache-nøglen der var for grov.
    """
    env_file, cred_file = kilder
    _skriv_credentials(cred_file, "sk-ant-oat01-doedt", (time.time() + 3600) * 1000)

    kaldt: list[str] = []

    def fake_urlopen(request, timeout=None):
        auth = request.headers.get("Authorization", "")
        kaldt.append(auth)
        if "doedt" in auth:
            raise _http_401("OAuth access token has been revoked.")
        return _Resp({
            "five_hour": {"utilization": 5.0},
            "seven_day": {"utilization": 40.0},
        })

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    foerste = dq.claude_quota()
    assert foerste.ok is False, "et dødt token skal give en blokerende dom"
    assert foerste.hard_block is True
    kald_efter_doedt = len(kaldt)

    # Rotér kilden til et levende token — bevidst UDEN reset_cache().
    _skriv_credentials(cred_file, "sk-ant-oat01-levende", (time.time() + 3600) * 1000)

    anden = dq.claude_quota()

    assert anden.ok is True, (
        "et roteret levende token må ikke arve den døde dom fra cachen"
    )
    assert anden.cached is False
    assert anden.get("token_source") == "credentials_file"
    assert len(kaldt) > kald_efter_doedt, (
        "det nye token skal være PRØVET, ikke dømt på det gamles svar"
    )
