"""401'erne sagde ikke hvorfor.

Mikkels telefon gav **927 afvisninger på seks timer** fra 87.52.110.16 — og
intet i serverloggen kunne skelne «udløbet» fra «forkert signatur» fra «ingen
token». Grunden stod kun i svaret til klienten. Diagnosen krævede derfor ti
målinger i stedet for ét opslag.
"""

from __future__ import annotations

import logging
from unittest.mock import Mock
from types import SimpleNamespace

import pytest

import apps.api.jarvis_api.middleware.jarvisx_user_routing as M


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/chat/stream", "/chat/stream/v2"])
async def test_medlemschat_slippes_igennem(monkeypatch, path):
    """Medlemskørsler skal nå frem — spærringen fra 8/10 er løftet.

    Her stod en 503 for ikke-ejere. Den blev lagt ind mod en ægte prompt-læk,
    men den ramte ALLE medlemskørsler bredt og kunne ikke skelne en læk fra et
    rent kald — Michelle fik «Forbindelse afbrudt» i stedet for svar.

    Værnet bor nu ved læsestedet: `_resolve_with_shared_fallback` returnerer
    kun `shared/` når stien ligger i ejerens workspace, og det testes i
    tests/test_workspace_files.py.

    Denne test holder på at ruten IKKE blokeres igen: en fremtidig
    «sikkerheds»-blokade her ville tage stemmen fra et medlem uden at lukke
    noget hul.
    """
    from core.runtime import jarvisx_auth
    from core.identity import users

    monkeypatch.setattr(jarvisx_auth, "verify_token", lambda token: {"sub": "member-1", "role": "partner"})
    monkeypatch.setattr(users, "find_user_by_discord_id", lambda uid: SimpleNamespace(
        discord_id=uid, workspace="michelle", name="Michelle", role="partner",
    ))
    req = Mock()
    req.method = "POST"
    req.url = Mock(path=path)
    req.headers = {"authorization": "Bearer valid-test-token"}
    req.client = Mock(host="8.8.8.8")

    naaet = {"frem": False}

    async def _next(_req):
        naaet["frem"] = True
        return Mock(status_code=200)

    response = await M.jarvisx_user_routing_middleware(req, _next)
    assert naaet["frem"], "medlemskørslen blev blokeret i middleware'en"
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_kanonisk_login_bindes_til_medlemmets_discord_historik(monkeypatch):
    """Email-loginets konto-id må ikke sende Michelle i public-workspace."""
    from core.identity import user_db, users
    from core.identity.workspace_context import current_context_snapshot
    from core.runtime import jarvisx_auth

    monkeypatch.setattr(
        jarvisx_auth, "verify_token",
        lambda _token: {"sub": "canonical-michelle", "role": "partner"},
    )
    legacy = SimpleNamespace(
        discord_id="discord-michelle", workspace="michelle",
        name="Michelle", role="partner",
    )
    monkeypatch.setattr(
        users, "find_user_by_discord_id",
        lambda uid: legacy if uid == "discord-michelle" else None,
    )
    monkeypatch.setattr(
        user_db, "get_user",
        lambda uid: {
            "user_id": uid, "discord_id": "discord-michelle",
            "workspace": "michelle", "name": "Michelle", "deleted_at": None,
        },
    )
    req = Mock()
    req.method = "GET"
    req.url = Mock(path="/chat/sessions")
    req.headers = {"authorization": "Bearer valid-test-token"}
    req.client = Mock(host="8.8.8.8")
    req.state = Mock()
    seen = {}

    async def _next(_req):
        seen.update(current_context_snapshot())
        return Mock(status_code=200)

    response = await M.jarvisx_user_routing_middleware(req, _next)

    assert response.status_code == 200
    assert seen["workspace"] == "michelle"
    assert seen["user_id"] == "discord-michelle"


def _request(host="1.2.3.4", path="/presence/ping"):
    r = Mock()
    r.client = Mock(host=host)
    r.url = Mock(path=path)
    return r


def _nulstil():
    M._AFVIS_SIDST.clear()


def test_grunden_logges(caplog):
    _nulstil()
    with caplog.at_level(logging.WARNING):
        M._log_auth_afvisning("token expired", _request())
    assert "token expired" in caplog.text


def test_klient_og_sti_kommer_med(caplog):
    """Uden dem kan man ikke se HVEM der hamrer — det var hele problemet."""
    _nulstil()
    with caplog.at_level(logging.WARNING):
        M._log_auth_afvisning("token expired", _request("87.52.110.16", "/mobile/latest"))
    assert "87.52.110.16" in caplog.text and "/mobile/latest" in caplog.text


def test_en_hamrende_klient_giver_ET_signal_ikke_tusind(caplog):
    """927 linjer er ikke et bedre signal end én."""
    _nulstil()
    with caplog.at_level(logging.WARNING):
        for _ in range(50):
            M._log_auth_afvisning("token expired", _request())
    assert caplog.text.count("auth-afvist") == 1


def test_forskellige_grunde_logges_hver_for_sig(caplog):
    _nulstil()
    with caplog.at_level(logging.WARNING):
        M._log_auth_afvisning("token expired", _request())
        M._log_auth_afvisning("invalid token: bad signature", _request())
    assert caplog.text.count("auth-afvist") == 2


def test_forskellige_klienter_logges_hver_for_sig(caplog):
    _nulstil()
    with caplog.at_level(logging.WARNING):
        M._log_auth_afvisning("token expired", _request("1.1.1.1"))
        M._log_auth_afvisning("token expired", _request("2.2.2.2"))
    assert caplog.text.count("auth-afvist") == 2


def test_token_logges_ALDRIG(caplog):
    """Grunden må siges højt; legitimationen må ikke.

    Testen læste før KILDEN og krævede at ordet «raw_auth» ikke stod der. Det
    holdt kun så længe funktionen ikke havde tokenet i hånden — og den har den
    nu, fordi udløbsalderen skal beregnes. En kilde-test ville have tvunget
    valget mellem at droppe alderen eller at sløre variabelnavnet.
    Kontrakten er «tokenet må ikke stå i loggen», så det er dét der måles.
    """
    _nulstil()
    hemmelig = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1IiwiZXhwIjoxfQ.HEMMELIG-SIGNATUR"  # pragma: allowlist secret (lokkemad — testen tjekker at den IKKE logges)
    with caplog.at_level(logging.WARNING):
        M._log_auth_afvisning("token expired", _request(), "Bearer " + hemmelig)
    assert caplog.text, "der skulle være logget noget"
    assert hemmelig not in caplog.text
    assert "HEMMELIG" not in caplog.text
    assert "udloebet-for=" in caplog.text  # alderen ER med — det er hele nytten


def test_logningen_kan_ikke_vaelte_en_request(caplog):
    _nulstil()
    daarlig = Mock()
    daarlig.client = None
    daarlig.url = None
    M._log_auth_afvisning("token expired", daarlig)  # må ikke kaste


# ── fornyelse skal kunne nås af netop den klient der er låst ude ──────────

def test_fornyelse_er_public():
    """Kræver /auth/renew et gyldigt token, kan den klient der har brug for den
    per definition ikke nå den. Udstedelse er stadig ejer-beskyttet."""
    assert M._is_public_path("/api/auth/renew") is True
    assert M._is_public_path("/api/auth/issue") is False


def _svar_paa(token: str) -> dict:
    """Kør middlewaren med et ægte token og læs 401-kroppen."""
    import asyncio, json
    from unittest.mock import patch

    req = Mock()
    req.method = "GET"
    req.url = Mock(path="/api/chat")
    req.client = Mock(host="9.9.9.9")
    req.state = Mock()
    req.headers = {"authorization": "Bearer " + token}

    async def _next(_r):  # pragma: no cover — nås ikke ved 401
        raise AssertionError("burde have været afvist")

    _nulstil()
    with patch("core.runtime.jarvisx_auth.auth_required", return_value=True):
        svar = asyncio.run(M.jarvisx_user_routing_middleware(req, _next))
    assert svar.status_code == 401
    return json.loads(bytes(svar.body).decode("utf-8"))


def test_401_fortaeller_om_der_er_en_vej_tilbage():
    """`can_renew` er forskellen på «vent, jeg forny'r» og «hent ejeren».

    Et udløbet token kan veksles. En forkert signatur kan ikke — der er intet
    at forny, og en klient der prøver alligevel hamrer bare et nyt sted.
    """
    import os
    os.environ["JARVISX_AUTH_SECRET"] = "m" * 64
    import jwt
    from datetime import UTC, datetime, timedelta

    nu = datetime.now(UTC)
    krav = {"sub": "u-mikkel", "role": "member", "iss": "jarvisx",
            "iat": int((nu - timedelta(days=40)).timestamp()),
            "exp": int((nu - timedelta(days=10)).timestamp())}

    udloebet = jwt.encode(krav, "m" * 64, algorithm="HS256")
    forfalsket = jwt.encode({**krav, "exp": int((nu + timedelta(days=1)).timestamp())},
                            "en-helt-anden-hemmelighed", algorithm="HS256")

    assert _svar_paa(udloebet)["can_renew"] is True
    assert _svar_paa(forfalsket)["can_renew"] is False


# ── X-Auth-Token på MCP-fladen (3/12-2026) ───────────────────────────────
# claude.ai's hosted connector kan ikke sende ``Authorization``: dens eneste
# felt er en custom header, og navnet skal forhåndsgodkendes af Anthropic.
# Derfor ``x-auth-token`` med det RÅ token. Disse tests holder på BEGGE
# grænser — at vejen virker for external:claude, og at den ikke åbner noget
# andet. Målt i drift 3/12-2026: connectoren ramte /mcp og /.well-known og
# fik 401, hvilket den tolkede som «couldn't reach».

def _mcp_request(sti: str = "/mcp/", headers: dict | None = None) -> Mock:
    req = Mock()
    req.method = "POST"
    req.url = Mock(path=sti)
    req.headers = dict(headers or {})
    req.client = Mock(host="160.79.106.189")
    return req


async def _koer(monkeypatch, req: Mock, principal: str = "external:claude"):
    from core.runtime import jarvisx_auth
    monkeypatch.setattr(jarvisx_auth, "auth_required", lambda: True)
    monkeypatch.setattr(jarvisx_auth, "verify_token",
                        lambda t: {"sub": principal, "role": "external_peer"})
    naaet = {"frem": False}

    async def _next(_req):
        naaet["frem"] = True
        return Mock(status_code=200)

    svar = await M.jarvisx_user_routing_middleware(req, _next)
    return svar, naaet


@pytest.mark.asyncio
async def test_x_auth_token_slipper_external_claude_ind_paa_mcp(monkeypatch):
    svar, naaet = await _koer(monkeypatch, _mcp_request(
        headers={M.X_AUTH_TOKEN_HEADER: "raat-token-uden-bearer"}))
    assert naaet["frem"], "claude.ai's header blev afvist på /mcp"
    assert svar.status_code == 200


@pytest.mark.asyncio
async def test_mcp_uden_header_afvises_stadig(monkeypatch):
    svar, naaet = await _koer(monkeypatch, _mcp_request())
    assert not naaet["frem"]
    assert svar.status_code == 401


@pytest.mark.asyncio
async def test_x_auth_token_paa_en_anden_sti_aabner_ikke_api(monkeypatch):
    """Grænsen der gør headeren forsvarlig: den er ikke en anden indgang."""
    svar, naaet = await _koer(monkeypatch, _mcp_request(
        sti="/chat/stream", headers={M.X_AUTH_TOKEN_HEADER: "raat-token"}))
    assert not naaet["frem"]
    assert svar.status_code == 401


@pytest.mark.asyncio
async def test_x_auth_token_for_en_anden_principal_afvises(monkeypatch):
    """Et gyldigt token for en ANDEN bruger må ikke kunne bruge denne vej."""
    svar, naaet = await _koer(monkeypatch, _mcp_request(
        headers={M.X_AUTH_TOKEN_HEADER: "raat-token"}), principal="1246415163603816499")
    assert not naaet["frem"]
    assert svar.status_code == 401


@pytest.mark.asyncio
async def test_oauth_discovery_svarer_404_ikke_401(monkeypatch):
    """401 fik connectoren til at melde «couldn't reach». Vi har ingen
    OAuth-server, og 404 er det ærlige svar der får den til at falde
    tilbage til header-vejen."""
    svar, naaet = await _koer(monkeypatch, _mcp_request(
        sti="/.well-known/oauth-protected-resource"))
    assert not naaet["frem"]
    assert svar.status_code == 404


def test_auth_gate_fejler_lukket_naar_auth_required_kaster(monkeypatch):
    """3/12-2026 (external:claude, målt): middlewaren havde `except Exception:
    require = False`, så en import-fejl eller enhver anden exception slog
    auth-kravet FRA — mens `auth_required()` selv fejler bevidst LUKKET ved
    ulæselig config. To lag hvor det ene åbner hvad det andet lukker er værre
    end ét lag, fordi det ser ud som om der er en vagt.

    Testen beviser at et kald uden token afvises, når auth_required() kaster.
    """
    import asyncio

    import core.runtime.jarvisx_auth as auth_mod

    def braender():
        raise RuntimeError("import-sti brudt")

    monkeypatch.setattr(auth_mod, "auth_required", braender)

    req = Mock()
    req.method = "GET"
    req.url.path = "/central/status"
    req.headers = {}
    req.state = SimpleNamespace()
    req.client = SimpleNamespace(host="203.0.113.9")
    req.cookies = {}

    async def _next(r):
        return None

    resp = asyncio.run(M.jarvisx_user_routing_middleware(req, _next))
    assert resp is not None, "kaldet slap igennem uden token — gaten fejlede ÅBENT"
    assert resp.status_code == 401
