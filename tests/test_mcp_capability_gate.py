"""A1 — negative kontroller af MCP-autorisationsgrænsen.

Formålet er at MÅLE, ikke at ønske. Testene her beskriver den tilstand der
faktisk gælder i dag, og de skal vendes i A2 når capability-gaten bygges.

Det målte hul har to lag, og det andet er det afgørende:

  Lag 1 — middleware'en (`jarvisx_user_routing_middleware`) afviser kun
  kald UDEN et gyldigt token. Den læser `sub` og `role` fra tokenet, men
  bruger `role` til intet. Et `guest`-token og et `owner`-token passerer
  samme dør.

  Lag 2 — MCP-værktøjerne i `apps/api/jarvis_api/mcp_server.py` modtager
  ingen identitet overhovedet. `jarvis_central_command(line: str)` kan
  ikke afvise nogen, fordi den ikke ved hvem der kalder. Selv hvis
  middleware'en begyndte at sende rollen videre, ville der ikke være en
  parameter at sende den i.

Lag 2 er grunden til at «vi skjuler værktøjet i klientens liste» ikke er
en sikkerhedsforanstaltning: et direkte kald rammer funktionen.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

MCP_SERVER = Path(__file__).resolve().parents[1] / "apps/api/jarvis_api/mcp_server.py"


@pytest.fixture
def _isolated_auth(tmp_path, monkeypatch):
    """Isolér auth-secret og settings-fil til tmp — samme mønster som
    `tests/test_jarvisx_auth.py`."""
    monkeypatch.setenv("JARVISX_AUTH_SECRET", "x" * 48)
    monkeypatch.setattr("core.runtime.jarvisx_auth.CONFIG_DIR", tmp_path)
    monkeypatch.setattr("core.runtime.jarvisx_auth._SETTINGS_FILE", tmp_path / "runtime.json")
    yield tmp_path


def _app_med_rigtig_middleware():
    """Minimal ASGI-app der bruger den ÆGTE middleware.

    Vi tester middleware'en selv, ikke en efterligning: den er den komponent
    der afgør om et kald lukkes ind.
    """
    from fastapi import FastAPI, Request
    from fastapi.testclient import TestClient

    from apps.api.jarvis_api.middleware.jarvisx_user_routing import (
        jarvisx_user_routing_middleware,
    )

    app = FastAPI()

    @app.middleware("http")
    async def _mw(request, call_next):
        return await jarvisx_user_routing_middleware(request, call_next)

    @app.post("/mcp")
    def _probe(request: Request):
        # Svarer kun hvis middleware'en lukkede kaldet ind.
        return {
            "reached": True,
            "user": getattr(request.state, "jarvis_user_id", None),
        }

    return TestClient(app)


def _token(role: str, sub: str = "someone"):
    from core.runtime.jarvisx_auth import issue_token

    return issue_token(user_id=sub, role=role)["token"]


def test_uden_token_afvises_mcp(_isolated_auth, monkeypatch):
    """Den ydre port virker: intet token → 401."""
    monkeypatch.setattr("core.runtime.jarvisx_auth.auth_required", lambda: True)
    klient = _app_med_rigtig_middleware()
    r = klient.post("/mcp", json={})
    assert r.status_code == 401, r.text


@pytest.mark.parametrize("role", ["owner", "partner", "member", "guest"])
def test_alle_roller_slipper_gennem_mcp_porten(_isolated_auth, monkeypatch, role):
    """MÅLT TILSTAND: middleware'en skelner ikke mellem roller.

    Dette er hullet. En `guest` får samme adgang som `owner`, fordi `role`
    læses men aldrig håndhæves på `/mcp`.

    Testen skal VENDES i A2: når capability-gaten findes, skal `guest` og
    `member` afvises på de skrivende værktøjer — og denne test skal kræve
    403 i stedet for 200.
    """
    monkeypatch.setattr("core.runtime.jarvisx_auth.auth_required", lambda: True)
    klient = _app_med_rigtig_middleware()
    r = klient.post("/mcp", json={}, headers={"Authorization": f"Bearer {_token(role)}"})
    assert r.status_code == 200, (
        f"{role}-token blev afvist med {r.status_code} — hullet er lukket, "
        f"så vend testen til den nye kontrakt. body={r.text[:300]}"
    )
    assert r.json()["reached"] is True


def test_mcp_vaerktoejerne_modtager_ingen_identitet():
    """Lag 2: værktøjerne kan ikke afvise nogen — de ved ikke hvem der kalder.

    Målt maskinelt over alle `@mcp.tool`-funktioner: ingen af dem har en
    parameter der bærer identitet, rolle eller claims.
    """
    trae = ast.parse(MCP_SERVER.read_text(encoding="utf-8"))
    identitets_parametre = {"identity", "claims", "role", "user", "user_id", "principal", "request"}
    fund = []
    for node in ast.walk(trae):
        if not isinstance(node, ast.FunctionDef):
            continue
        dek = [ast.unparse(d) for d in node.decorator_list]
        if not any("mcp.tool" in d for d in dek):
            continue
        args = {a.arg for a in node.args.args}
        if args & identitets_parametre:
            fund.append((node.name, sorted(args)))
    assert fund == [], f"værktøjer med identitets-parameter (gate mulig): {fund}"


def test_der_findes_ingen_peer_rolle():
    """`peer` er ikke en gyldig rolle — identiteten skal bygges i A4, ikke genbruges."""
    from core.identity.household import VALID_ROLES

    assert "peer" not in VALID_ROLES
    # `external_peer` is the Nexus role (2/12-2026): it grants ZERO capabilities by itself, every call is judged from the
    # principal's mandate. It is not a "peer" in the sense the assertion above rules out (a trusted, house-internal one).
    assert VALID_ROLES == {"owner", "partner", "member", "guest", "external_peer"}


def test_require_owner_findes_men_bruges_ikke_paa_mcp():
    """Capability-mekanismen EKSISTERER — den er bare ikke koblet på MCP.

    Det er hele A3's udgangspunkt: vi skal ikke opfinde et autorisationsbegreb,
    vi skal koble det der findes (`require_owner`, `require_household`) til
    værktøjsfladen.
    """
    from core.runtime.jarvisx_auth import require_household, require_owner

    assert callable(require_owner) and callable(require_household)
    kilde = MCP_SERVER.read_text(encoding="utf-8")
    assert "require_owner" not in kilde, (
        "require_owner er nu brugt i mcp_server.py — så er A2 i gang, og denne "
        "test skal erstattes af de faktiske capability-kontroller"
    )
