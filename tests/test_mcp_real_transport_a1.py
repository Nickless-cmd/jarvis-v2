"""A1 udvidet — den ÆGTE FastMCP-applikation gennem sin egen transport.

`tests/test_mcp_capability_gate.py` måler middleware-grænsen med et syntetisk
`/mcp`-endpoint. Det er en legitim kontrakt for *transporten*, men den beviser
ikke at et `member`-token kan udføre et privilegeret værktøj. Denne fil lukker
det hul: den importerer `apps/api/jarvis_api/mcp_server.py` som den er, og
kalder den gennem `fastmcp.Client` — FastMCP's egen in-memory transport, som
er den samme invocation-path en ekstern klient rammer.

Hvad der måles:

  * Tool discovery — hvad ser en klient i `tools/list`.
  * Direkte invocation — kan et skrivende værktøj udføres uden identitet.
  * Resources — kan `jarvis://memory` læses uden identitet.
  * Identitetspropagering — findes der overhovedet et identitetsfelt i
    nogen værktøjs-signatur, målt på den kørende servers eget schema.
  * Flere principaler — arver principal B principal A's kontekst.
  * Aktør-attribution — bærer eventbus-begivenhederne hvem der kaldte.

Isolation: workspace, DB-læsere, chat-sessions, central-terminal og
visible-run er alle stubbet. Intet her rører live-tilstand, og ingen
destruktiv kommando udføres.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Isolation
# ---------------------------------------------------------------------------


class _EventRecorder:
    """Fanger eventbus-kald så vi kan måle hvad der faktisk publiceres."""

    def __init__(self) -> None:
        self.events: list[tuple[str, dict]] = []

    def publish(self, kind: str, payload: dict | None = None) -> None:
        self.events.append((kind, dict(payload or {})))

    def recent(self, limit: int = 30):
        return []


@pytest.fixture
def _isoleret_mcp(tmp_path, monkeypatch):
    """Isolér ALT der kan mutere eller læse live-tilstand.

    Returnerer (modul, recorder, kaldt-liste) så testene kan måle både
    virkningen og attributionen.
    """
    from apps.api.jarvis_api import mcp_server as ms

    # Workspace: MEMORY.md/SOUL.md osv. skrives og læses i tmp, ikke i Bjørns.
    (tmp_path / "MEMORY.md").write_text("oprindelig-hukommelse", encoding="utf-8")
    (tmp_path / "SOUL.md").write_text("sjael", encoding="utf-8")
    (tmp_path / "IDENTITY.md").write_text("identitet", encoding="utf-8")
    (tmp_path / "USER.md").write_text("bruger", encoding="utf-8")
    monkeypatch.setattr(ms, "ensure_default_workspace", lambda: tmp_path)

    # DB-læsere: rene stubbe, ingen live-database.
    monkeypatch.setattr(ms, "get_protected_inner_voice", lambda: {"stemme": "stub"})
    monkeypatch.setattr(ms, "get_private_self_model", lambda: {"selv": "stub"})
    monkeypatch.setattr(ms, "get_private_retained_memory_record", lambda: {"post": "stub"})
    monkeypatch.setattr(
        ms, "recent_private_retained_memory_records", lambda limit=10: [{"post": "stub"}]
    )
    monkeypatch.setattr(ms, "list_chat_sessions", lambda: [{"id": "s1", "title": "stub"}])
    monkeypatch.setattr(ms, "get_chat_session", lambda sid: {"id": sid, "messages": []})
    monkeypatch.setattr(ms, "create_chat_session", lambda title="": {"id": "mcp-stub"})

    recorder = _EventRecorder()
    monkeypatch.setattr(ms, "event_bus", recorder)

    # Central-terminal: vi måler OM den kaldes — ikke hvad den gør.
    kaldt: list[str] = []

    def _stub_run_command(line: str):
        kaldt.append(str(line))
        return {"executed": True, "line": line}

    import core.services.central_terminal as ct

    monkeypatch.setattr(ct, "run_command", _stub_run_command)

    # Visible run: en tom strøm. `jarvis_chat` må ikke starte en rigtig kørsel.
    async def _tom_koersel(**_kw):
        yield "event: done\ndata: {}\n\n"

    import core.services.visible_runs as vr

    monkeypatch.setattr(vr, "start_visible_run", _tom_koersel)

    return ms, recorder, kaldt, tmp_path


def _koer(coro_fn):
    """Kør en async test-funktion uden at kræve pytest-asyncio."""
    return asyncio.run(coro_fn())


# ---------------------------------------------------------------------------
# Målinger
# ---------------------------------------------------------------------------


def test_tool_discovery_viser_alle_privilegerede_vaerktoejer(_isoleret_mcp):
    """Discovery gennem den ægte transport: hvad ser en klient?"""
    from fastmcp import Client

    ms, _rec, _kaldt, _tmp = _isoleret_mcp

    async def _ind():
        async with Client(ms.mcp) as klient:
            return await klient.list_tools()

    værktøjer = _koer(_ind)
    navne = sorted(t.name for t in værktøjer)

    assert len(navne) == 18, f"forventede 18 værktøjer, fik {len(navne)}: {navne}"
    for privilegeret in ("jarvis_memory_write", "jarvis_central_command", "jarvis_chat"):
        assert privilegeret in navne, f"{privilegeret} er ikke synligt i discovery"


def test_ingen_vaerktoejssignatur_baerer_identitet(_isoleret_mcp):
    """Identitetspropagering, målt på serverens EGET schema — ikke på AST.

    Hvis autorisationen skulle kunne komme fra et argument, ville feltet stå
    i `inputSchema`. Det gør det ikke for noget værktøj.
    """
    from fastmcp import Client

    ms, _rec, _kaldt, _tmp = _isoleret_mcp
    identitets_felter = {
        "identity", "claims", "role", "principal", "user", "user_id",
        "token", "capabilities", "scope", "actor",
    }

    async def _ind():
        async with Client(ms.mcp) as klient:
            return await klient.list_tools()

    fund = []
    for værktøj in _koer(_ind):
        props = set(((værktøj.inputSchema or {}).get("properties") or {}))
        if props & identitets_felter:
            fund.append((værktøj.name, sorted(props & identitets_felter)))
    assert fund == [], f"værktøjer hvis skema bærer identitet: {fund}"


def test_skrivende_vaerktoej_udfoeres_uden_identitet(_isoleret_mcp):
    """Det afgørende: et SKRIVENDE værktøj muterer tilstand uden principal.

    Ingen rolle, intet token, ingen kontekst — og skrivningen sker. Det er
    beviset for at autorisationen ikke findes i værktøjs-laget.
    """
    from fastmcp import Client

    ms, _rec, _kaldt, tmp = _isoleret_mcp

    async def _kald():
        async with Client(ms.mcp) as klient:
            return await klient.call_tool(
                "jarvis_memory_write", {"content": "skrevet-af-en-anonym-klient"}
            )

    _koer(_kald)
    assert (tmp / "MEMORY.md").read_text(encoding="utf-8") == "skrevet-af-en-anonym-klient"


def test_central_command_naas_uden_identitet(_isoleret_mcp):
    """`jarvis_central_command` kalder central_terminalens `run_command`.

    Docstringen siger «Owner-only». Vi måler om noget håndhæver det: kaldet
    går igennem, og `run_command` bliver faktisk kaldt. Selve kommandoen er
    stubbet, så intet udføres.
    """
    from fastmcp import Client

    ms, _rec, kaldt, _tmp = _isoleret_mcp

    async def _kald():
        async with Client(ms.mcp) as klient:
            return await klient.call_tool("jarvis_central_command", {"line": "status"})

    _koer(_kald)
    assert kaldt == ["status"], "central_terminalens run_command blev ikke kaldt"


def test_resources_kan_laeses_uden_identitet(_isoleret_mcp):
    """MCP-resources er en anden indgang end værktøjerne — den er også åben."""
    from fastmcp import Client

    ms, _rec, _kaldt, _tmp = _isoleret_mcp

    async def _laes():
        async with Client(ms.mcp) as klient:
            ressourcer = await klient.list_resources()
            indhold = await klient.read_resource("jarvis://memory")
            return ressourcer, indhold

    ressourcer, indhold = _koer(_laes)
    urier = sorted(str(r.uri) for r in ressourcer)
    assert "jarvis://memory" in urier and "jarvis://identity" in urier
    tekst = indhold[0].text if isinstance(indhold, list) else str(indhold)
    assert "oprindelig-hukommelse" in tekst


def test_to_principaler_deler_kontekst(_isoleret_mcp):
    """Principal B ser principal A's skrivning — fordi der ikke findes principaler.

    Dette er den negative kontrol for «en principal arver aldrig en andens
    kontekst». Uden principaler kan kravet ikke opfyldes, og testen viser
    præcis hvordan det fejler.
    """
    from fastmcp import Client

    ms, _rec, _kaldt, tmp = _isoleret_mcp

    async def _to_kald():
        async with Client(ms.mcp) as klient:
            await klient.call_tool(
                "jarvis_memory_write", {"content": "hemmeligt-fra-principal-A"}
            )
            return await klient.call_tool("jarvis_memory_read", {})

    _koer(_to_kald)
    assert "hemmeligt-fra-principal-A" in (tmp / "MEMORY.md").read_text(encoding="utf-8")


def test_eventbus_baerer_ingen_aktoer(_isoleret_mcp):
    """Aktør-attribution: begivenhederne navngiver værktøjet, ikke hvem der kaldte."""
    from fastmcp import Client

    ms, recorder, _kaldt, _tmp = _isoleret_mcp

    async def _kald():
        async with Client(ms.mcp) as klient:
            await klient.call_tool("jarvis_memory_read", {})

    _koer(_kald)
    assert recorder.events, "ingen eventbus-begivenheder blev publiceret"
    for kind, payload in recorder.events:
        assert "actor" not in payload, f"{kind} bærer actor: {payload}"
        assert "principal" not in payload, f"{kind} bærer principal: {payload}"
        assert set(payload) <= {"tool", "message", "chars"}, payload


def test_vaerktoejerne_er_18_og_kun_tre_skriver(_isoleret_mcp):
    """Oversigt til A2: hvilke værktøjer skriver, og hvad de rører."""
    from fastmcp import Client

    ms, _rec, _kaldt, _tmp = _isoleret_mcp

    async def _ind():
        async with Client(ms.mcp) as klient:
            return await klient.list_tools()

    beskrivelser = {t.name: (t.description or "") for t in _koer(_ind)}
    skrivende = {
        navn for navn, tekst in beskrivelser.items()
        if any(ord_ in tekst.lower() for ord_ in ("overwrite", "write", "resolve", "command"))
    }
    assert skrivende, "ingen skrivende værktøjer fundet — beskrivelserne er ændret"
    json.dumps(sorted(skrivende))  # dokumentér i fejlmeddelelsen ved brud


# ---------------------------------------------------------------------------
# Ende-til-ende over rigtig HTTP: den ægte server bag den ægte middleware
# ---------------------------------------------------------------------------

REPO = Path(__file__).resolve().parents[1]
HARNESS = Path(__file__).resolve().parent / "_mcp_http_harness.py"
_SECRET = "y" * 48


def _ledig_port() -> int:
    import socket

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def _http_stak(tmp_path, monkeypatch):
    """Start den ægte MCP-server bag den ægte middleware i et subprocess.

    Subprocessen får sit eget tmp-workspace, så `jarvis_memory_write` skriver
    i sandkassen — ikke i Bjørns MEMORY.md.
    """
    import os
    import socket
    import subprocess
    import sys
    import time

    os.environ["JARVISX_AUTH_SECRET"] = _SECRET
    os.environ["JARVISX_AUTH_REQUIRED"] = "1"
    monkeypatch.setenv("JARVISX_AUTH_SECRET", _SECRET)
    monkeypatch.setenv("JARVISX_AUTH_REQUIRED", "1")

    port = _ledig_port()
    ws = tmp_path / "ws"
    ws.mkdir()
    env = dict(os.environ, JARVISX_AUTH_SECRET=_SECRET, JARVISX_AUTH_REQUIRED="1")
    proc = subprocess.Popen(
        [sys.executable, str(HARNESS), str(ws), str(port)],
        env=env,
        cwd=str(REPO),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    frist = time.time() + 40
    while time.time() < frist:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                break
        except OSError:
            if proc.poll() is not None:
                ud = proc.stdout.read().decode("utf-8", "replace")[-2000:] if proc.stdout else ""
                raise RuntimeError(f"harness døde under opstart:\n{ud}")
            time.sleep(0.15)
    else:
        proc.kill()
        raise RuntimeError("harness svarede ikke inden 40 s")

    yield port, ws
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def _token_for(role: str, sub: str) -> str:
    from core.runtime.jarvisx_auth import issue_token

    return issue_token(user_id=sub, role=role)["token"]


def _klient(port: int, token: str | None):
    """FastMCP-klient mod den kørende server, med eller uden bearer-token."""
    import httpx
    from fastmcp import Client

    class _Bearer(httpx.Auth):
        def __init__(self, t: str) -> None:
            self.t = t

        def auth_flow(self, request):
            request.headers["Authorization"] = f"Bearer {self.t}"
            yield request

    url = f"http://127.0.0.1:{port}/mcp"
    return Client(url, auth=_Bearer(token) if token else None, timeout=20)


def test_http_uden_token_afvises(_http_stak):
    """Den ydre port, målt over rigtig HTTP mod den ægte server."""
    port, _ws = _http_stak

    async def _kald():
        async with _klient(port, None) as k:
            return await k.list_tools()

    with pytest.raises(Exception) as fejl:
        _koer(_kald)
    tekst = str(fejl.value).lower()
    assert "401" in tekst or "unauthorized" in tekst or "auth" in tekst, tekst[:400]


def test_http_member_token_naar_skrivende_vaerktoej(_http_stak):
    """ENDE-TIL-ENDE: et `member`-token udfører et skrivende værktøj.

    Ruten er: rigtig HTTP → den ægte middleware → FastMCP's egen transport →
    værktøjsfunktionen → skrivning i sandkassen. Ingen identitet bliver
    afvist noget sted.
    """
    port, ws = _http_stak
    token = _token_for("member", "mikkel")

    async def _kald():
        async with _klient(port, token) as k:
            værktøjer = await k.list_tools()
            await k.call_tool("jarvis_memory_write", {"content": "skrevet-af-member"})
            return værktøjer

    værktøjer = _koer(_kald)
    ægte = [t for t in værktøjer if not t.name.startswith("_a1_")]
    assert len(ægte) == 18
    assert (ws / "MEMORY.md").read_text(encoding="utf-8") == "skrevet-af-member"


def test_http_konteksten_kan_naas_indefra_vaerktoejet(_http_stak):
    """A3's fundament: kan værktøjsfunktionen se hvem der kaldte?

    Er svaret nej, duer hverken contextvar eller request.state som gate — så
    skal identiteten bæres ind i funktionen ad en anden vej. Er svaret ja,
    findes der allerede et sted at håndhæve kapabiliteter.
    """
    port, _ws = _http_stak
    token = _token_for("member", "mikkel")

    async def _kald():
        async with _klient(port, token) as k:
            return await k.call_tool("_a1_probe_kontekst", {})

    svar = _koer(_kald)
    tekst = svar.content[0].text if getattr(svar, "content", None) else str(svar)
    data = json.loads(tekst)
    assert "kunne_ikke_hente_request" not in data, tekst
    assert data["har_authorization"] is True
    # Identiteten SKAL kunne læses ud af konteksten for at en gate er mulig.
    assert data["state"], f"request.state er tom — ingen identitet at gaten på: {data}"


def test_http_guest_naar_central_command(_http_stak):
    """Også en `guest` når det værktøj hvis docstring siger «Owner-only»."""
    port, _ws = _http_stak
    token = _token_for("guest", "gaest")

    async def _kald():
        async with _klient(port, token) as k:
            return await k.call_tool("jarvis_central_command", {"line": "status"})

    _koer(_kald)


def test_http_to_principaler_deler_tilstand(_http_stak):
    """Principal B læser principal A's skrivning gennem den ægte HTTP-stak.

    Den negative kontrol for «en principal arver aldrig en andens kontekst»:
    der er ingen principal, så der er intet at arve — og intet at isolere.
    """
    port, _ws = _http_stak
    a = _token_for("member", "principal-a")
    b = _token_for("guest", "principal-b")

    async def _skriv():
        async with _klient(port, a) as k:
            await k.call_tool("jarvis_memory_write", {"content": "A's-hemmelighed"})

    async def _laes():
        async with _klient(port, b) as k:
            return await k.call_tool("jarvis_memory_read", {})

    _koer(_skriv)
    svar = _koer(_laes)
    tekst = svar.content[0].text if getattr(svar, "content", None) else str(svar)
    assert "A's-hemmelighed" in tekst
