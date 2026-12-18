"""A1/A2/A3 — MCP-autorisation målt gennem den ÆGTE server og transport.

Historik: denne fil blev født som A1, hvor den MÅLTE hullet — at et
`guest`-token udførte `jarvis_central_command`, hvis docstring siger
«Owner-only». De ni oprindelige målinger er nu VENDT til afvisningskrav, som
filen selv bad om («Testen skal VENDES i A2»).

Hvad der måles nu:

  * Transport-grænsen: uden token → 401 (uændret kontrakt).
  * Fail-closed uden principal: uden HTTP-kontekst er der ingen identitet, og
    så afvises ALT — også læsning.
  * Rolle-gaten pr. værktøj: member og guest afvises på mutationer, mens
    owner fortsat kan arbejde (den positive kontrol).
  * Default-deny: et værktøj uden deklareret kontrakt afvises, selv for owner.
  * Samtidige principaler: to kald parallelt må ikke arve hinandens kontekst.
  * Aktør-attribution: målt som den STADIG manglende evne (A3-rest).

Isolation — og dens grænse, målt:
  workspace, DB-læsere, chat-sessions, central-terminal og visible-run er
  stubbet. `JARVIS_HOME` er hardcodet i `core/runtime/config.py:4` og kan IKKE
  flyttes med et miljøflag, så eventbus-persistens i subprocessen rammer den
  levende database. Denne fil påstår derfor ikke fuld isolering; den måler
  autorisation, og de kald den udfører er læsninger eller stubbede skrivninger.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Isolation (in-memory)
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
    """Isolér alt der kan mutere eller læse live-tilstand."""
    from apps.api.jarvis_api import mcp_server as ms

    (tmp_path / "MEMORY.md").write_text("oprindelig-hukommelse", encoding="utf-8")
    (tmp_path / "SOUL.md").write_text("sjael", encoding="utf-8")
    (tmp_path / "IDENTITY.md").write_text("identitet", encoding="utf-8")
    (tmp_path / "USER.md").write_text("bruger", encoding="utf-8")
    monkeypatch.setattr(ms, "ensure_default_workspace", lambda: tmp_path)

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
    monkeypatch.setattr(ms.event_bus, "publish", recorder.publish)
    monkeypatch.setattr(ms.event_bus, "recent", recorder.recent)

    kaldt: list[str] = []

    def _stub_run_command(line: str):
        kaldt.append(str(line))
        return {"executed": True, "line": line}

    import core.services.central_terminal as ct

    monkeypatch.setattr(ct, "run_command", _stub_run_command)

    async def _tom_koersel(**_kw):
        yield "event: done\ndata: {}\n\n"

    import core.services.visible_runs as vr

    monkeypatch.setattr(vr, "start_visible_run", _tom_koersel)

    return ms, recorder, kaldt, tmp_path


def _koer(coro_fn):
    return asyncio.run(coro_fn())


# ---------------------------------------------------------------------------
# Transport og discovery — uændrede kontrakter
# ---------------------------------------------------------------------------


def test_tool_discovery_viser_alle_vaerktoejer(_isoleret_mcp, monkeypatch):
    """Discovery gennem den ægte transport: hvad ser en klient?"""
    from fastmcp import Client

    ms, _rec, _kaldt, _tmp = _isoleret_mcp
    monkeypatch.setattr(ms, "_principal_fra_request", lambda: ("bjorn", "owner"))

    async def _ind():
        async with Client(ms.mcp) as klient:
            return await klient.list_tools()

    from core.services.mcp_capabilities import TOOL_CAPABILITIES

    navne = sorted(t.name for t in _koer(_ind))
    # Talt fra den autoritative kontrakt, ikke et fast tal: et nyt værktøj der
    # er monteret uden at være deklareret (eller omvendt) skal fejle her.
    forventet = sorted(n for n in TOOL_CAPABILITIES if not n.startswith("_"))
    assert navne == forventet, f"monteret != deklareret: {set(navne) ^ set(forventet)}"


def test_ingen_vaerktoejssignatur_baerer_identitet(_isoleret_mcp, monkeypatch):
    """En principal må ALDRIG kunne deklarere sine egne kapabiliteter.

    Identiteten kommer fra auth-laget, ikke fra et argument. Hvis et
    identitetsfelt stod i `inputSchema`, kunne klienten selv sætte det.
    """
    from fastmcp import Client

    ms, _rec, _kaldt, _tmp = _isoleret_mcp
    monkeypatch.setattr(ms, "_principal_fra_request", lambda: ("bjorn", "owner"))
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


# ---------------------------------------------------------------------------
# Fail-closed uden principal (in-memory: ingen HTTP-kontekst)
# ---------------------------------------------------------------------------


def test_skrivende_vaerktoej_afvises_uden_principal(_isoleret_mcp):
    """VENDT I A2: uden principal afvises mutationen, og filen er urørt."""
    from fastmcp import Client

    ms, _rec, _kaldt, tmp = _isoleret_mcp

    async def _kald():
        async with Client(ms.mcp) as klient:
            return await klient.call_tool(
                "jarvis_memory_write", {"content": "skrevet-af-en-anonym-klient"}
            )

    with pytest.raises(Exception) as fejl:
        _koer(_kald)
    assert "ikke autoriseret" in str(fejl.value).lower(), str(fejl.value)[:300]
    assert (tmp / "MEMORY.md").read_text(encoding="utf-8") == "oprindelig-hukommelse"


def test_central_command_afvises_uden_principal(_isoleret_mcp):
    """VENDT I A2: «Owner-only» er nu en betingelse, ikke en docstring."""
    from fastmcp import Client

    ms, _rec, kaldt, _tmp = _isoleret_mcp

    async def _kald():
        async with Client(ms.mcp) as klient:
            return await klient.call_tool("jarvis_central_command", {"line": "status"})

    with pytest.raises(Exception):
        _koer(_kald)
    assert kaldt == [], "run_command blev kaldt uden principal"


def test_central_resolve_afvises_uden_principal(_isoleret_mcp):
    """A2-fundet: `jarvis_central_resolve` SKRIVER, men var ikke klassificeret.

    Den kalder `resolve_central_incidents` og ændrer incident-status. Den skal
    derfor gated som enhver anden mutation.
    """
    from core.services.mcp_capabilities import required_for_tool

    kap, mutation = required_for_tool("jarvis_central_resolve")
    assert kap == "central.write"
    assert mutation is True


def test_resources_afvises_uden_principal(_isoleret_mcp):
    """VENDT I A2: resources er en anden indgang, men samme gate."""
    from fastmcp import Client

    ms, _rec, _kaldt, _tmp = _isoleret_mcp

    async def _laes():
        async with Client(ms.mcp) as klient:
            return await klient.read_resource("jarvis://memory")

    with pytest.raises(Exception):
        _koer(_laes)


def test_to_anonyme_kald_efterlader_intet(_isoleret_mcp):
    """VENDT I A2: uden principaler er der intet at dele — og intet at lække."""
    from fastmcp import Client

    ms, _rec, _kaldt, tmp = _isoleret_mcp

    async def _to_kald():
        async with Client(ms.mcp) as klient:
            for navn, args in (
                ("jarvis_memory_write", {"content": "hemmeligt-fra-principal-A"}),
                ("jarvis_memory_read", {}),
            ):
                try:
                    await klient.call_tool(navn, args)
                except Exception:
                    pass

    _koer(_to_kald)
    tekst = (tmp / "MEMORY.md").read_text(encoding="utf-8")
    assert "hemmeligt-fra-principal-A" not in tekst


# ---------------------------------------------------------------------------
# Autoritativ kapabilitetsklassifikation (erstatter «kun tre skriver»)
# ---------------------------------------------------------------------------


def test_registret_daekker_praecis_de_18_vaerktoejer(_isoleret_mcp, monkeypatch):
    """Klassifikationen skal være komplet — ellers er et værktøj dødt ved ankomst."""
    from fastmcp import Client

    from core.services.mcp_capabilities import TOOL_CAPABILITIES

    ms, _rec, _kaldt, _tmp = _isoleret_mcp
    monkeypatch.setattr(ms, "_principal_fra_request", lambda: ("bjorn", "owner"))

    async def _ind():
        async with Client(ms.mcp) as klient:
            return await klient.list_tools()

    faktiske = {t.name for t in _koer(_ind)}
    deklarerede = set(TOOL_CAPABILITIES)
    assert faktiske == deklarerede, (
        f"uden kontrakt: {sorted(faktiske - deklarerede)} · "
        f"kontrakt uden værktøj: {sorted(deklarerede - faktiske)}"
    )


def test_praecis_fire_vaerktoejer_muterer(_isoleret_mcp):
    """MÅLT, ikke gættet: de muterende værktøjer er fire.

    Den gamle test klassificerede efter ord i beskrivelserne og missede
    `jarvis_central_resolve`. Her tælles de deklarerede mutationer.
    """
    from core.services.mcp_capabilities import TOOL_CAPABILITIES

    muterende = {n for n, (_k, m) in TOOL_CAPABILITIES.items() if m}
    # TO KLASSER, ikke én (2/12-2026, Nexus-skiven): en forslags-skrivning
    # rører kun forslagslageret og har ingen operationel virkning. Den må ikke
    # blandes sammen med de værktøjer der muterer runtime-tilstand — ellers
    # bliver tællingen et tal uden betydning.
    forslags_skrivninger = {
        "nexus_proposal_submit",
        "nexus_proposal_edit",
        "nexus_hand_over",
        # En TREDJE klasse (2/12-2026): ChatGPT -> Jarvis' indbakke. Én række som DATA fra en ekstern
        # afsender (ukendt ejer: kan ikke kræve handling, gate eller starte et run) og en fil.
        "nexus_inbox_post",
        # Nexus -> Central gateway (3/12-2026). `central_message` skriver UDELUKKENDE gennem
        # `nexus_inbox.post_to_jarvis` — samme klasse som `nexus_inbox_post`: én række DATA fra en
        # ekstern afsender, ingen operationel virkning. Den kan ikke røre beslutninger, mål, identitet
        # eller direktiver (verificeret: gatewayen har ingen anden skrivevej).
        "central_message",
        # OWNER-ONLY event producer (3/12-2026): no external mandate can hold `events.emit`.
        "nexus_events_emit_probe",
        "nexus_events_redeliver",
        "nexus_events_control",
        # EN FJERDE KLASSE (3/12-2026): gateway-mutationen. `nexus_act` muterer ikke selv —
        # dens mutationskraft er OPERATIONENS, afgjort af `OPERATION_CAPABILITIES` (operationens
        # egen capability, ikke værktøjets). I dag er ingen muterende operation implementeret
        # (`load is None` → NOT_IMPLEMENTED), og en operation med `approval="owner"` afvises
        # uanset hvad. Klassen er derfor «kan mutere gennem en lukket tabel», ikke «muterer
        # runtime-tilstand i dag».
        "nexus_act",
    }
    assert muterende == {
        "jarvis_memory_write",
        "jarvis_chat",
        "jarvis_central_resolve",
        "jarvis_central_command",
    } | forslags_skrivninger, sorted(muterende)


def test_resources_har_alle_en_kontrakt(_isoleret_mcp, monkeypatch):
    """Ingen resource må være læsbar uden en deklareret kapabilitet."""
    from fastmcp import Client

    from core.services.mcp_capabilities import required_for_resource

    ms, _rec, _kaldt, _tmp = _isoleret_mcp
    monkeypatch.setattr(ms, "_principal_fra_request", lambda: ("bjorn", "owner"))

    async def _ind():
        async with Client(ms.mcp) as klient:
            return await klient.list_resources()

    for r in _koer(_ind):
        uri = str(r.uri)
        assert required_for_resource(uri) is not None, f"{uri} har ingen kontrakt"


def test_ukendt_vaerktoej_afvises_selv_for_owner():
    """Default-deny: ny funktionalitet er død indtil den er deklareret."""
    from core.services.mcp_capabilities import authorize_tool

    tilladt, grund = authorize_tool("owner", "et_vaerktoej_der_ikke_findes", "bjorn")
    assert tilladt is False
    assert "ukendt" in grund


def test_ukendt_rolle_afvises():
    """En rolle uden kapabiliteter er ikke en principal."""
    from core.services.mcp_capabilities import authorize_tool

    for rolle in (None, "", "hacker", "extern"):
        tilladt, _grund = authorize_tool(rolle, "jarvis_central_status", f"{rolle}-uid")
        assert tilladt is False, f"rolle {rolle!r} slap igennem"


def test_owner_bevarer_alle_kapabiliteter():
    """Claude og Codex' mandater: owner beholder ALT — gaten lukker de andre."""
    from core.services.mcp_capabilities import TOOL_CAPABILITIES, authorize_tool

    for navn in TOOL_CAPABILITIES:
        tilladt, grund = authorize_tool("owner", navn, "bjorn")
        assert tilladt is True, f"owner blev afvist på {navn}: {grund}"


def test_guest_og_member_afvises_paa_mutationer():
    from core.services.mcp_capabilities import TOOL_CAPABILITIES, authorize_tool

    for rolle in ("guest", "member", "partner"):
        for navn, (_k, mutation) in TOOL_CAPABILITIES.items():
            if not mutation:
                continue
            tilladt, _grund = authorize_tool(rolle, navn, f"{rolle}-uid")
            assert tilladt is False, f"{rolle} fik {navn}"


def test_eventbus_baerer_stadig_ingen_aktoer(_isoleret_mcp):
    """A3-REST, målt ærligt: begivenhederne navngiver værktøjet, ikke aktøren.

    Dette er den ene del af A3 der IKKE er bygget. Testen holder gabet synligt
    i stedet for at lade det forsvinde i en grøn suite.
    """
    from core.services import mcp_capabilities as caps

    assert not hasattr(caps, "ACTOR_FIELD"), "aktor-feltet er indført — opdatér testen"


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
    """Start den ægte MCP-server bag den ægte middleware i et subprocess."""
    import os
    import socket
    import subprocess
    import sys
    import time

    # LÆKKAGE RETTET 2/12-2026: her stod `os.environ[...] = ...` FØR
    # `monkeypatch.setenv` med samme værdier. monkeypatch gemmer værdien PÅ
    # KALDSTIDSPUNKTET som «original» — altså den allerede forurenede værdi —
    # og gendanner den ved teardown. `JARVISX_AUTH_REQUIRED=1` blev dermed
    # stående i resten af pytest-sessionen, så en sikkerhedstest selv ændrede
    # sikkerhedstilstanden for alle senere tests.
    monkeypatch.setenv("JARVISX_AUTH_SECRET", _SECRET)
    monkeypatch.setenv("JARVISX_AUTH_REQUIRED", "1")

    port = _ledig_port()
    ws = tmp_path / "ws"
    ws.mkdir()

    # ISOLERING AF RODEN (2/12-2026). Harness'en er et SUBPROCESS, så
    # `tests/conftest.py`s autouse-værn arves ikke — de er bundet til
    # pytest-processen. Uden dette ville `JARVIS_HOME` pege på den ægte
    # `~/.jarvis-v2/`, og hvert værktøjskald i en sikkerhedstest ville skrive
    # til den levende `state/jarvis.db` og `events`-tabellen.
    #
    # `HOME` flyttes FØR `core.runtime.config` importeres i barnet, fordi
    # `JARVIS_HOME = Path.home() / ".jarvis-v2"` (config.py:4). Dermed flytter
    # config, state, logs, cache, sessions, tool_results, auth og workspaces
    # med — de er alle afledt af den ene rod.
    iso = tmp_path / "iso"
    (iso / "home").mkdir(parents=True)
    env = dict(
        os.environ,
        JARVISX_AUTH_SECRET=_SECRET,
        JARVISX_AUTH_REQUIRED="1",
        HOME=str(iso / "home"),
        JARVIS_WORKSPACES_DIR=str(iso / "workspaces"),
        JARVIS_TEST_ISOLATED_HOME=str(iso),
    )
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


def test_http_member_afvises_paa_skrivende_vaerktoej(_http_stak):
    """VENDT I A2: medlem når transporten, men ikke værktøjet."""
    port, ws = _http_stak
    token = _token_for("member", "mikkel")

    async def _kald():
        async with _klient(port, token) as k:
            værktøjer = await k.list_tools()
            try:
                await k.call_tool("jarvis_memory_write", {"content": "skrevet-af-member"})
                return værktøjer, None
            except Exception as exc:
                return værktøjer, exc

    værktøjer, fejl = _koer(_kald)
    from core.services.mcp_capabilities import TOOL_CAPABILITIES, authorize_tool

    ægte = {t.name for t in værktøjer if not t.name.startswith("_")}
    assert ægte == {n for n in TOOL_CAPABILITIES
                    if not n.startswith("_") and authorize_tool("member", n, "mikkel")[0]}
    assert "jarvis_memory_write" not in ægte
    assert fejl is not None, "member fik skriveadgang"
    assert "ikke autoriseret" in str(fejl).lower(), str(fejl)[:300]
    assert (ws / "MEMORY.md").read_text(encoding="utf-8") == "harness-hukommelse"


def test_http_owner_kan_skrive(_http_stak):
    """POSITIV KONTROLTEST: legitimit autoriseret arbejde virker fortsat."""
    port, ws = _http_stak
    token = _token_for("owner", "bjorn")

    async def _kald():
        async with _klient(port, token) as k:
            return await k.call_tool("jarvis_memory_write", {"content": "skrevet-af-owner"})

    _koer(_kald)
    assert (ws / "MEMORY.md").read_text(encoding="utf-8") == "skrevet-af-owner"


def test_http_owner_kan_bruge_central_command(_http_stak):
    """Claude og Codex' mandat: owner-vejen er uændret."""
    port, _ws = _http_stak
    token = _token_for("owner", "bjorn")

    async def _kald():
        async with _klient(port, token) as k:
            return await k.call_tool("jarvis_central_command", {"line": "status"})

    svar = _koer(_kald)
    tekst = svar.content[0].text if getattr(svar, "content", None) else str(svar)
    assert "executed" in tekst, tekst[:300]


def test_http_guest_afvises_paa_central_command(_http_stak):
    """VENDT I A2: det værktøj hvis docstring sagde «Owner-only»."""
    port, _ws = _http_stak
    token = _token_for("guest", "gaest")

    async def _kald():
        async with _klient(port, token) as k:
            try:
                await k.call_tool("jarvis_central_command", {"line": "status"})
                return None
            except Exception as exc:
                return exc

    fejl = _koer(_kald)
    assert fejl is not None, "guest nåede central_command"
    assert "ikke autoriseret" in str(fejl).lower(), str(fejl)[:300]


def test_http_konteksten_kan_naas_indefra_vaerktoejet(_http_stak):
    """A3's fundament: værktøjsfunktionen kan se HVEM der kaldte — og HVAD."""
    port, _ws = _http_stak
    token = _token_for("owner", "bjorn")

    async def _kald():
        async with _klient(port, token) as k:
            return await k.call_tool("_a1_probe_kontekst", {})

    svar = _koer(_kald)
    tekst = svar.content[0].text if getattr(svar, "content", None) else str(svar)
    data = json.loads(tekst)
    assert "kunne_ikke_hente_request" not in data, tekst
    assert data["state"].get("jarvis_user_id") == "bjorn", data
    # Rollen SKAL være i state — uden den kan intet værktøj afvise nogen.
    assert data["state"].get("jarvis_role") == "owner", data


def test_http_samtidige_principaler_arver_intet(_http_stak):
    """Samtidige kald: member skriver (afvist) mens owner skriver (tilladt).

    Kører parallelt for at måle om request-konteksten lækker mellem samtidige
    forbindelser. Owner's skrivning må lande, member's må ikke — og hverken
    rækkefølgen eller samtidigheden må ændre det.
    """
    port, ws = _http_stak
    ejer = _token_for("owner", "bjorn")
    medlem = _token_for("member", "mikkel")

    async def _skriv(token: str, indhold: str):
        async with _klient(port, token) as k:
            try:
                await k.call_tool("jarvis_memory_write", {"content": indhold})
                return "tilladt"
            except Exception:
                return "afvist"

    async def _begge():
        return await asyncio.gather(
            _skriv(medlem, "MEDLEM-SKRIV"),
            _skriv(ejer, "EJER-SKRIV"),
            _skriv(medlem, "MEDLEM-SKRIV-2"),
        )

    resultater = _koer(_begge)
    assert resultater == ["afvist", "tilladt", "afvist"], resultater
    tekst = (ws / "MEMORY.md").read_text(encoding="utf-8")
    assert "MEDLEM" not in tekst, tekst
    assert "EJER-SKRIV" in tekst, tekst


# ── ISOLERING (2/12-2026) ─────────────────────────────────────────────────
# GPT's indvending mod `89fa5d414` var præcis: harness'en stubb ede DB-læserne,
# men hverken `HOME`, eventbus eller auth-stierne. En sikkerhedstest der selv
# skriver i produktionssystemets evidensgrundlag er ikke en sikkerhedstest.
#
# Disse tre kontroller måler isoleringen — ikke intentionen om den:
#   1. Harness'en NÆGTER at starte uden en isoleret rod (fail-closed).
#   2. Den KØRER faktisk isoleret, målt indefra gennem et værktøjskald.
#   3. Et værktøjskald forurener IKKE den levende `events`-tabel.


def _syntetisk_prod_db(tmp_path):
    """En SYNТЕТISK «produktions»-base i tmp — aldrig den levende.

    Målt 17/12-2026: testen læste den ægte ``state/jarvis.db`` read-only for at
    se om events voksede. En almindelig test må ikke afhænge af levende
    produktionsdata; den syntetiske fil har samme tabelform og to seed-rækker.
    """
    import sqlite3
    from pathlib import Path as _P

    prod = _P(tmp_path) / "syntetisk-produktion" / "jarvis.db"
    prod.parent.mkdir(parents=True, exist_ok=True)
    if not prod.exists():
        c = sqlite3.connect(str(prod))
        try:
            c.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, kind TEXT)")
            c.executemany(
                "INSERT INTO events (kind) VALUES (?)", [("seed",), ("seed",)]
            )
            c.commit()
        finally:
            c.close()
    return prod


def _syntetisk_event_antal(prod) -> int:
    """Antal rækker i den syntetiske events-tabel. Læses read-only."""
    import sqlite3

    try:
        with sqlite3.connect(f"file:{prod}?mode=ro", uri=True) as c:
            return int(c.execute("SELECT COUNT(*) FROM events").fetchone()[0])
    except sqlite3.Error:
        return -1


def test_harness_naegter_at_starte_uden_isolation(tmp_path):
    """NEGATIV KONTROL: uden JARVIS_TEST_ISOLATED_HOME må processen ikke køre.

    Uden denne kontrol kunne nogen fjerne miljøvariablen i fixturen og få en
    harness der ser grøn ud, men læser og skriver i den levende tilstand.
    Testen beviser at vægten findes — ikke at nogen husker at sætte den.
    """
    import os
    import subprocess
    import sys

    ws = tmp_path / "ws"
    ws.mkdir()
    env = {k: v for k, v in os.environ.items() if k != "JARVIS_TEST_ISOLATED_HOME"}
    proc = subprocess.run(
        [sys.executable, str(HARNESS), str(ws), str(_ledig_port())],
        env=env,
        cwd=str(REPO),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 2, (
        f"harness startede uden isolation (exit {proc.returncode}):\n"
        f"{proc.stdout[-1500:]}\n{proc.stderr[-1500:]}"
    )
    assert "HARNESS-ISOLERING MANGLER" in (proc.stderr + proc.stdout)


def test_harness_koerer_faktisk_isoleret(_http_stak):
    """POSITIV KONTROL: målt indefra — JARVIS_HOME og DB_PATH ligger i testroden."""
    port, _ws = _http_stak
    ejer = _token_for("owner", "bjorn")

    async def _kald():
        async with _klient(port, ejer) as k:
            r = await k.call_tool("_a1_probe_kontekst", {})
            return r.content[0].text

    import json as _json

    data = _json.loads(_koer(_kald))
    iso = data.get("isolering") or {}
    assert iso.get("under_testrod") is True, data
    assert "/tmp/" in str(iso.get("jarvis_home")) or "pytest" in str(
        iso.get("jarvis_home")
    ), iso
    assert str(iso.get("jarvis_home")) != str(REPO.parent), iso
    # Den ægte sti må ikke optræde nogen steder i svaret.
    from core.runtime.config import STATE_DIR as _real_state

    assert str(_real_state) not in _json.dumps(data), data


def test_vaerktoejskald_forurener_ikke_produktionsdatabasen(_http_stak, tmp_path):
    """NEGATIV KONTROL: et kald må ikke efterlade rækker i «produktionens» events.

    Målt 2/12-2026: `event_bus.publish` skriver asynkront via en writer-tråd
    med sin EGEN forbindelse. En DB-omdirigering alene flytter derfor kun
    forureningen — den fjerner den ikke. Recorderen i harness'en skal fange
    dem i stedet, og produktionstallet skal stå stille. Målt mod en SYNТЕТISK
    base i tmp (17/12-2026) — en almindelig test må ikke læse den levende.
    """
    port, _ws = _http_stak
    prod = _syntetisk_prod_db(tmp_path)
    foer = _syntetisk_event_antal(prod)
    ejer = _token_for("owner", "bjorn")

    async def _kald():
        async with _klient(port, ejer) as k:
            for _ in range(3):
                await k.call_tool("jarvis_identity", {})
            r = await k.call_tool("_a1_probe_kontekst", {})
            return r.content[0].text

    import json as _json

    data = _json.loads(_koer(_kald))
    efter = _syntetisk_event_antal(prod)

    # Recorderen SKAL have fanget kaldene — ellers måler testen ingenting.
    assert (data.get("isolering") or {}).get("events_fanget", 0) >= 3, data
    assert foer == 2, f"syntetisk prod skulle have 2 seed-rækker, havde {foer}"
    assert efter == foer, (
        f"den syntetiske produktionsbase voksede fra {foer} til {efter} events "
        "under et isoleret testkald"
    )


# ── OBJEKT-AFGRÆNSNING GENNEM TRANSPORTEN (2/12-2026) ─────────────────────
# Målt før denne ændring: harness'en stubb ede `list_chat_sessions`, så ALLE
# principaler fik ÉN fast række. Filtreringen blev aldrig prøvet gennem
# transporten, og «member ser kun sine egne» var sandt uden at noget blev
# filtreret. Her kører den ægte SQL mod en seedet isoleret base, gennem ægte
# HTTP og den ægte middleware — med en positiv kontrol der kræver data.

S_MIKKEL = "s-mikkel"
S_BJORN = "s-bjorn"
S_ALIAS_DISCORD = "s-alias-discord"
# Samme id'er som harness'en seeder i users.json — de er opdigtede, men
# opløses gennem den produktive `find_user_by_discord_id`.
ALIAS_MIKKEL_DISCORD = "900000000000000001"
ALIAS_FREMMED_DISCORD = "900000000000000002"


def _værktøj(port: int, token: str, navn: str, args: dict | None = None):
    """Kald et værktøj over transporten og returnér (data, fejl)."""

    async def _k():
        async with _klient(port, token) as k:
            try:
                svar = await k.call_tool(navn, args or {})
            except Exception as exc:
                return None, exc
            tekst = svar.content[0].text if getattr(svar, "content", None) else str(svar)
            try:
                return json.loads(tekst), None
            except Exception:
                return {"_raa": tekst}, None

    return _koer(_k)


def _udfald(
    port: int, token: str, navn: str, args: dict | None = None, *, forvent: str = "objekt"
) -> tuple[str, dict]:
    """Klassificér et kald — en manglende leverance er IKKE adgang.

    GPT's gennemgang af ab41c2a47598: kontrakttesten brugte
    `"error" not in (svar or {})`, og ved en transportfejl er `svar` = `None`,
    så `None or {}` → `{}` → udtrykket blev **True**. En transportfejl blev
    dermed klassificeret som vellykket objektadgang.

    FIRE udfald, ikke to:
      * ``transport``  — kaldet nåede ikke frem (exception, intet svar)
      * ``protokol``   — svar uden JSON-struktur, eller som ikke opfylder
        payload-kontrakten for det konkrete værktøj
      * ``afvist``     — svaret bærer en ``error``-nøgle
      * ``tilladt``    — et gyldigt svar der OPFYLDER payload-kontrakten

    PAYLOAD-KONTRAKTEN (GPT 2/12-2026, anden gennemgang): «ikke-tomt objekt»
    var stadig for løst — et tomt `{}` slap igennem som «tilladt». Succes
    afhænger nu af hvad værktøjet LOVER at returnere:

      * ``forvent="samtale"`` — skal bære ``session_id`` == det efterspurgte
        og en ``messages``-liste. En samtale der ikke kan leveres, er ikke
        adgang, uanset at svaret er velformet.
      * ``forvent="liste"`` — skal være en liste. En TOM liste er en GYLDIG
        leverance: et legitimt tomt søgeresultat er ikke en fejl, og en tom
        liste må derfor ikke klassificeres som «protokol».
      * ``forvent="objekt"`` (default) — ikke-tomt objekt.
    """
    data, fejl = _værktøj(port, token, navn, args)
    if fejl is not None or data is None:
        return "transport", {"_fejl": repr(fejl)}
    if not isinstance(data, dict):
        # Lister er kun gyldige når værktøjet lover en liste (se nedenfor).
        if forvent == "liste" and isinstance(data, list):
            return "tilladt", {"_liste": data}
        return "protokol", {"_raa": repr(data)}
    if "_raa" in data:
        return "protokol", data
    if "error" in data:
        return "afvist", data
    if forvent == "samtale":
        onsket = str((args or {}).get("session_id") or "")
        if not data.get("session_id") or not isinstance(data.get("messages"), list):
            return "protokol", data
        if onsket and str(data["session_id"]) != onsket:
            return "protokol", data
    elif forvent == "liste":
        pass
    elif not data:
        return "protokol", data
    return "tilladt", data


def test_http_ejerskabet_skelner_to_principaler(_http_stak):
    """Forudsætningen for alle målingerne nedenfor: de to brugere ER forskellige.

    Delte de arbejdsrum, ville enhver filtreringstest være grøn uden at
    skelne noget — og så målte resten af filen ingenting.
    """
    port, _ws = _http_stak
    data, fejl = _værktøj(port, _token_for("owner", "bjorn"), "_a2_probe_ejerskab")
    assert fejl is None, fejl
    assert data["skelner_brugere"] is True, data
    assert data["ejere"]["s-bjorn"] == "bjorn", data["ejere"]
    assert data["ejere"]["s-mikkel"] == "mikkel", data["ejere"]


def test_http_member_ser_sin_egen_samtale(_http_stak):
    """POSITIV KONTROL: en tom liste må ikke kunne bestå som «korrekt filtrering»."""
    port, _ws = _http_stak
    data, fejl = _værktøj(
        port, _token_for("member", "mikkel"), "jarvis_chat_sessions", {"limit": 50}
    )
    assert fejl is None, fejl
    ids = [s["id"] for s in data]
    assert S_MIKKEL in ids, f"member mistede sin egen samtale: {ids}"


def test_http_member_ser_ikke_andres_samtaler(_http_stak):
    port, _ws = _http_stak
    data, fejl = _værktøj(
        port, _token_for("member", "mikkel"), "jarvis_chat_sessions", {"limit": 50}
    )
    assert fejl is None, fejl
    ids = {s["id"] for s in data}
    assert S_BJORN not in ids, ids
    assert "s-auto" not in ids, "autonome runs er Jarvis' egne, ikke fælles"
    assert "s-ustemplet" not in ids, ids


def test_http_member_kan_aabne_sin_egen(_http_stak):
    port, _ws = _http_stak
    data, fejl = _værktøj(
        port, _token_for("member", "mikkel"), "jarvis_chat_history", {"session_id": S_MIKKEL}
    )
    assert fejl is None, fejl
    assert "error" not in data, data
    assert data["messages"], "egen samtale gav ingen beskeder"


def test_http_member_kan_ikke_aabne_bjorns(_http_stak):
    port, _ws = _http_stak
    data, fejl = _værktøj(
        port, _token_for("member", "mikkel"), "jarvis_chat_history", {"session_id": S_BJORN}
    )
    assert fejl is None, fejl
    assert "error" in data, f"member fik Bjørns samtale: {data}"
    assert "bjorns egen besked" not in json.dumps(data, ensure_ascii=False)


def test_http_member_kan_ikke_aabne_ustemplet(_http_stak):
    port, _ws = _http_stak
    data, _fejl = _værktøj(
        port, _token_for("member", "mikkel"), "jarvis_chat_history", {"session_id": "s-ustemplet"}
    )
    assert "error" in data, data


def test_http_legacy_faldback_giver_legitim_ejer_adgang(_http_stak):
    """LEGACY-FALDBACK (GPT 2/12-2026): tomt ejerstempel, men en kendt
    brugerbesked. Ejeren skal AFledes fra beskeden — ikke afvises.

    Uden denne kontrol testede `s-ustemplet` kun «ingen data»: den har både
    tomt stempel OG ingen beskeder, så den kan ikke skelne «faldback virker»
    fra «alt afvises». Her er udfaldet det modsatte for samme tomme stempel.
    """
    port, _ws = _http_stak
    token = _token_for("member", "mikkel")

    data, fejl = _værktøj(port, token, "jarvis_chat_sessions", {"limit": 50})
    assert fejl is None, fejl
    listet = {s["id"] for s in data}

    udfald, svar = _udfald(port, token, "jarvis_chat_history", {"session_id": "s-legacy"})
    assert udfald == "tilladt", f"legacy-samtalen blev afvist for sin ejer: {svar}"
    assert "mikkels gamle besked" in json.dumps(svar, ensure_ascii=False), svar
    assert "s-legacy" in listet, f"legacy-samtalen kan åbnes men ikke listes: {listet}"


def test_http_ustemplet_og_legacy_er_forskellige_kontrakter(_http_stak):
    """Samme tomme ejerstempel, modsat udfald — og owner ser begge.

    Kontrakten: et tomt stempel betyder ikke «fælles». Har samtalen en
    brugerbesked, afledes ejeren fra den (legacy-faldback). Har den ingen,
    findes der intet at aflede fra, og så er den Jarvis' egen — owner-only.
    """
    port, _ws = _http_stak
    mikkel = _token_for("member", "mikkel")
    ejer = _token_for("owner", "bjorn")

    legacy_m, _ = _udfald(port, mikkel, "jarvis_chat_history", {"session_id": "s-legacy"})
    ustemplet_m, _ = _udfald(port, mikkel, "jarvis_chat_history", {"session_id": "s-ustemplet"})
    legacy_o, _ = _udfald(port, ejer, "jarvis_chat_history", {"session_id": "s-legacy"})
    ustemplet_o, _ = _udfald(port, ejer, "jarvis_chat_history", {"session_id": "s-ustemplet"})

    assert legacy_m == "tilladt", "legacy med kendt besked skal have en ejer"
    assert ustemplet_m == "afvist", "uden besked er der intet at aflede fra"
    assert legacy_o == "tilladt", "owner må læse alt"
    assert ustemplet_o == "tilladt", "owner må læse ustemplede (Jarvis' egne) runs"


def test_http_auto_ejet_uden_beskeder_er_ikke_ustemplet(_http_stak):
    """`s-auto` er stemplet med bjorn og har ingen beskeder — det er en
    owner-ejet samtale, ikke en ustemplet autonom. Den må derfor ikke forveksles
    med `s-ustemplet`: samme fravær af beskeder, forskelligt ejerskab."""
    port, _ws = _http_stak
    udfald, svar = _udfald(
        port, _token_for("member", "mikkel"), "jarvis_chat_history", {"session_id": "s-auto"}
    )
    assert udfald == "afvist", f"member fik adgang til en bjorn-ejet samtale: {svar}"


def test_http_liste_og_aabning_foelger_samme_kontrakt(_http_stak):
    """KERNEN: en principal må ikke LISTE en samtale den ikke må ÅBNE — og må
    ikke miste adgang til en samtale den godt må åbne.

    De to blandede sager rammer hver sin retning. Før rettelsen gav de:
      * `s-stemplet-mikkel-senest-bjorn` → listet for bjorn, afvist for bjorn
      * `s-stemplet-bjorn-senest-mikkel` → ikke listet for bjorn, åbnet for bjorn
    """
    port, _ws = _http_stak
    token = _token_for("member", "mikkel")

    data, fejl = _værktøj(port, token, "jarvis_chat_sessions", {"limit": 50})
    assert fejl is None, fejl
    listet = {s["id"] for s in data}

    afvigelser = []
    for sid in (
        S_BJORN,
        S_MIKKEL,
        "s-auto",
        "s-ustemplet",
        "s-legacy",
        "s-stemplet-mikkel-senest-bjorn",
        "s-stemplet-bjorn-senest-mikkel",
    ):
        # `_udfald` skelner transport-/protokolfejl fra en ægte afvisning. Den
        # gamle form (`"error" not in (svar or {})`) gjorde en manglende
        # leverance til «kan åbnes».
        udfald, svar = _udfald(port, token, "jarvis_chat_history", {"session_id": sid})
        assert udfald in ("tilladt", "afvist"), f"{sid}: {udfald} — {svar}"
        kan_aabne = udfald == "tilladt"
        if kan_aabne != (sid in listet):
            afvigelser.append(
                (
                    sid,
                    "listet" if sid in listet else "ikke listet",
                    "kan åbnes" if kan_aabne else "afvises",
                )
            )
    assert afvigelser == [], f"liste og adgang er uenige om samme objekt: {afvigelser}"


def test_http_resource_foelger_samme_graense(_http_stak):
    """Resources er en anden indgang til samme objekt — og samme grænse.

    `resource_chat_session` KASTER ikke ved afvisning; den returnerer fejl-JSON
    (`{"error": "ikke autoriseret: …"}`). En test der kun fanger exceptions
    måler derfor intet her — den skal læse indholdet.
    """
    port, _ws = _http_stak
    token = _token_for("member", "mikkel")

    async def _laes(uri: str) -> str:
        async with _klient(port, token) as k:
            svar = await k.read_resource(uri)
        dele = svar if isinstance(svar, (list, tuple)) else [svar]
        return "".join(str(getattr(d, "text", "") or "") for d in dele)

    egen = json.loads(_koer(lambda: _laes(f"jarvis://chat/{S_MIKKEL}")))
    andres = json.loads(_koer(lambda: _laes(f"jarvis://chat/{S_BJORN}")))
    assert "error" not in egen, f"member blev afvist på sin egen samtale: {egen}"
    assert "error" in andres, f"resource gav member adgang til Bjørns samtale: {andres}"


def test_http_soegning_kraever_bred_adgang(_http_stak):
    port, _ws = _http_stak
    data, fejl = _værktøj(
        port, _token_for("member", "mikkel"), "jarvis_chat_search", {"query": "besked"}
    )
    assert fejl is None, fejl
    assert "error" in data and "autoriseret" in data["error"], data


def test_http_owner_ser_alle_samtaler(_http_stak):
    """Owner bevarer sin eksplicit autoriserede adgang — uændret mandat."""
    port, _ws = _http_stak
    data, fejl = _værktøj(
        port, _token_for("owner", "bjorn"), "jarvis_chat_sessions", {"limit": 50}
    )
    assert fejl is None, fejl
    ids = {s["id"] for s in data}
    assert {S_BJORN, S_MIKKEL, "s-auto", "s-ustemplet"} <= ids, ids


def test_http_afvisning_afsloerer_ikke_om_sessionen_findes(_http_stak):
    """En afvist privat samtale og et opdigtet id må ikke kunne skelnes.

    Ellers er værktøjet et orakel for hvilke samtaler der findes.

    MÅLT FEJL (GPT 2/12-2026): testen sammenlignede kun `error`-strengens
    PRÆFIKS (`split(":")[0]`). To tekster som «ikke autoriseret: samtalen
    tilhører en anden principal» og «ikke autoriseret: samtalen har ingen
    ejer» har samme præfiks, men afslører hver sin tilstand — så testen kunne
    bestå mens værktøjet lækkede. Nu sammenlignes HELE det observerbare svar.
    """
    port, _ws = _http_stak
    token = _token_for("member", "mikkel")
    findes, _f1 = _værktøj(port, token, "jarvis_chat_history", {"session_id": S_BJORN})
    opdigtet, _f2 = _værktøj(
        port, token, "jarvis_chat_history", {"session_id": "s-findes-ikke-9f3a"}
    )
    assert "error" in findes and "error" in opdigtet, (findes, opdigtet)
    # Hele svaret, byte for byte — ikke kun præfikset.
    assert findes == opdigtet, (
        "afvisningen afslører om samtalen findes: "
        f"privat={findes!r} opdigtet={opdigtet!r}"
    )


def test_http_resource_afsloerer_ikke_om_sessionen_findes(_http_stak):
    """Ressourcen er en anden indgang til samme objekt — samme oracle-krav."""
    port, _ws = _http_stak
    token = _token_for("member", "mikkel")

    async def _laes(uri: str) -> str:
        async with _klient(port, token) as k:
            svar = await k.read_resource(uri)
        dele = svar if isinstance(svar, (list, tuple)) else [svar]
        return "".join(str(getattr(d, "text", "") or "") for d in dele)

    findes = json.loads(_koer(lambda: _laes(f"jarvis://chat/{S_BJORN}")))
    opdigtet = json.loads(_koer(lambda: _laes("jarvis://chat/s-findes-ikke-9f3a")))
    assert "error" in findes and "error" in opdigtet, (findes, opdigtet)
    assert findes == opdigtet, (
        f"ressourcen lækker eksistens: privat={findes!r} opdigtet={opdigtet!r}"
    )


# ── ALIAS-KONTRAKTEN (GPT 2/12-2026) ─────────────────────────────────────
# MÅLT FEJL: min forrige «alias-kontrol» brugte en OWNER, og
# `maa_laese_session` returnerer `True` på `CHAT_READ_ALL` FØR
# `ejerstempel_tilhoerer_bruger()` overhovedet kaldes. Owner-testen afprøvede
# derfor wildcard-adgang, ikke den aliasbaserede ejerskabsbeslutning — den
# gamle rå-lighedsregel ville også have accepteret den.
#
# Kontrakten måles nu med en MEMBER (som ikke har `chat.read.all`), hvor
# principalens identitet og samtalens ejerstempel er FORSKELLIGE
# repræsentationer af samme autoriserede identitet:
#   * principal = Discord-id,  ejerstempel = workspace-navn  (`s-mikkel`)
#   * principal = workspace-navn, ejerstempel = Discord-id  (`s-alias-discord`)
# Rå lighed ville afvise BEGGE. `arbejdsrum_for` accepterer begge.


def test_http_alias_lader_member_aabne_egen_samtale(_http_stak):
    """Member med Discord-id åbner samtale stemplet med workspace-navnet.

    Dette er den kontrol der faktisk afprøver alias-rettelsen: member har
    ikke `chat.read.all`, så svaret kommer fra ejerskabsbeslutningen alene.
    """
    port, _ws = _http_stak
    token = _token_for("member", ALIAS_MIKKEL_DISCORD)

    udfald, svar = _udfald(
        port, token, "jarvis_chat_history", {"session_id": S_MIKKEL}, forvent="samtale"
    )
    assert udfald == "tilladt", f"alias-stien virker ikke for member: {svar}"
    assert "mikkels egen besked" in json.dumps(svar, ensure_ascii=False), svar


def test_http_alias_virker_ogsaa_den_anden_vej(_http_stak):
    """Principal = workspace-navn, ejerstempel = Discord-id."""
    port, _ws = _http_stak
    token = _token_for("member", "mikkel")

    udfald, svar = _udfald(
        port, token, "jarvis_chat_history", {"session_id": S_ALIAS_DISCORD}, forvent="samtale"
    )
    assert udfald == "tilladt", f"alias-stien virker kun i én retning: {svar}"
    assert "via discord-stemplet" in json.dumps(svar, ensure_ascii=False), svar


def test_http_alias_er_ikke_en_fri_adgang(_http_stak):
    """NEGATIV KONTROL: en principal i et ANDET arbejdsrum må ikke slippe ind.

    Uden denne kontrol kunne «alias virker» være sandt fordi ejerskabs-
    beslutningen slet ikke blev taget — samme fejlform som owner-testen.
    """
    port, _ws = _http_stak
    token = _token_for("member", ALIAS_FREMMED_DISCORD)

    for sid in (S_MIKKEL, S_ALIAS_DISCORD, S_BJORN):
        udfald, svar = _udfald(
            port, token, "jarvis_chat_history", {"session_id": sid}, forvent="samtale"
        )
        assert udfald == "afvist", f"fremmed principal fik {sid} gennem alias-stien: {svar}"


def test_http_ukendte_identiteter_kollapser_ikke(_http_stak):
    """GPT's hypotese, MÅLT: falder to ukendte id'er sammen i samme arbejdsrum?

    `arbejdsrum_for` returnerer stemplet uændret når opslaget fejler, så to
    ukendte id'er giver to forskellige arbejdsrum. Her måles det gennem
    transporten — ikke som et direkte funktionskald — fordi det er den vej
    beslutningen faktisk tages ad. En member med et ukendt id må ikke kunne
    åbne en samtale stemplet med et andet ukendt id.
    """
    port, _ws = _http_stak
    token = _token_for("member", "ukendt-identitet-zzz")

    udfald, svar = _udfald(
        port, token, "jarvis_chat_history", {"session_id": "s-ukendt-ejer"}, forvent="samtale"
    )
    assert udfald == "afvist", (
        f"to ukendte id'er blev behandlet som samme ejer: {svar}"
    )


# ── AKTØR-ATTRIBUTION (A3, 2/12-2026) ────────────────────────────────────
# MÅLT FØR: `events` havde ingen aktør-kolonne, og `tool.mcp_invoked` bar kun
# `{"tool": navn}`. 56 events i døgnet navngav værktøjet men aldrig principalen
# — så det var umuligt at afgøre om et kald kom fra Claude, Codex, en member
# eller Jarvis selv, og dermed også umuligt at identificere deres faktiske
# forbindelsesveje.
#
# Kontrakten: aktøren sættes ét sted — den VERIFICEREDE transport-grænse
# (`CapabilityGate`) — og læses af `publish()` gennem en ContextVar. Den må
# ALDRIG komme fra klientens argumenter eller headers.


def test_http_aktoren_er_den_verificerede_principal(_http_stak):
    """Owner's kald bærer owner-identiteten — ikke et klientdeklareret navn."""
    port, _ws = _http_stak
    data, fejl = _værktøj(port, _token_for("owner", "bjorn"), "_a3_probe_aktor")
    assert fejl is None, fejl
    aktor = data.get("aktor")
    assert aktor is not None, f"aktoren nåede ikke frem til eventbus: {data}"
    assert aktor["principal_id"] == "bjorn", aktor
    assert aktor["role"] == "owner", aktor
    assert aktor["kind"] == "tool", aktor


def test_http_aktoren_skelner_to_principaler(_http_stak):
    """To principaler må ikke bære hinandens identitet gennem samme gate.

    Uden denne kontrol kunne «aktoren er sat» være sandt, mens den i praksis
    var den samme for alle — og så attribuerede den intet.
    """
    port, _ws = _http_stak
    ejer, _f1 = _værktøj(port, _token_for("owner", "bjorn"), "_a3_probe_aktor")
    medlem, _f2 = _værktøj(port, _token_for("member", "mikkel"), "_a3_probe_aktor")

    assert ejer["aktor"]["principal_id"] == "bjorn", ejer
    assert medlem["aktor"]["principal_id"] == "mikkel", medlem
    assert ejer["aktor"] != medlem["aktor"], "to principaler bar samme aktør"


def test_http_aktoren_kan_ikke_saettes_af_klienten(_http_stak):
    """En klient må ikke kunne deklarere sin egen aktør gennem argumenter.

    `_a3_probe_aktor` tager ingen parametre, så et forsøg på at sende en
    `actor`/`principal_id` må enten afvises af skemaet eller ignoreres — men
    aldrig ændre den målte aktør.
    """
    port, _ws = _http_stak
    token = _token_for("member", "mikkel")

    for falsk in (
        {"actor": "bjorn"},
        {"principal_id": "bjorn"},
        {"role": "owner"},
    ):
        data, fejl = _værktøj(port, token, "_a3_probe_aktor", falsk)
        if fejl is not None or data is None:
            continue  # skemaet afviste argumentet — også korrekt
        aktor = (data or {}).get("aktor") or {}
        assert aktor.get("principal_id") == "mikkel", (
            f"klienten kunne sætte aktøren med {falsk}: {data}"
        )
        assert aktor.get("role") == "member", (
            f"klienten kunne hæve sin rolle med {falsk}: {data}"
        )


# ── A3: AFVISTE KALD OG ÆGTE PERSISTENS (2/12-2026) ──────────────────────
# GPT's gennemgang af `f98703e2`, punkt 3 og 4. To huller:
#
# 1. Afviste kald blev kastet FØR aktør-scopet, så de efterlod kun en
#    `logger.warning` med rollen. En verificeret principal der FORSØGER en
#    uautoriseret handling var dermed usynlig i audit — kun afvisningen var
#    synlig, ikke hvem der blev afvist.
# 2. Recorderen demonstrerede at ContextVar'en var sat, ikke at aktøren blev
#    PERSISTERET. Den vej går gennem writer-tråden, som har sin egen
#    forbindelse.


def _fanget(port: int, token: str, kind: str) -> list[dict]:
    """De events recorder-stubben fangede med denne kind.

    Recorderen lever i HARNESS-PROCESSEN — testprocessen kan ikke læse den
    direkte. Listen hentes derfor gennem proben `_a3_probe_fangede`, så
    kontrollen ser hvad `publish()` faktisk modtog.
    """
    data, fejl = _værktøj(port, token, "_a3_probe_fangede")
    assert fejl is None, fejl
    return [e for e in (data.get("events") or []) if e.get("kind") == kind]


def test_http_afvist_kald_baerer_aktoren(_http_stak):
    """En AFVIST handling skal kunne attribueres — ikke kun registreres.

    Uden denne kontrol kunne systemet sige «nogen blev afvist» men aldrig
    «mikkel blev afvist», og så var afvisningen ikke efterprøvelig.
    """
    port, _ws = _http_stak
    token = _token_for("member", "mikkel")

    data, fejl = _værktøj(port, token, "jarvis_memory_write", {"content": "x"})
    assert fejl is not None or (data or {}).get("error"), (
        f"member slap gennem en mutation: {data}"
    )

    afvist = _fanget(port, token, "tool.mcp_denied")
    assert afvist, "afvisningen efterlod intet audit-event"

    # Den KONKRETE afvisning for dette værktøj.
    relevante = [e for e in afvist if e["payload"].get("target") == "jarvis_memory_write"]
    assert relevante, f"intet afvisnings-event for værktøjet: {afvist}"

    aktor = relevante[-1]["aktor"]
    assert aktor is not None, "afvisnings-eventet bar ingen aktør"
    assert aktor["principal_id"] == "mikkel", aktor
    assert aktor["role"] == "member", aktor
    assert aktor["state"] == "denied", aktor


def test_http_tilladt_kald_baerer_state_authorized(_http_stak):
    """Den positive modvægt: samme felt skelner tilladt fra afvist."""
    port, _ws = _http_stak
    data, fejl = _værktøj(port, _token_for("owner", "bjorn"), "_a3_probe_aktor")
    assert fejl is None, fejl
    assert data["aktor"]["state"] == "authorized", data


def test_http_aktoren_persisteres_i_den_isolerede_base(_http_stak):
    """End-to-end: publish → writer-tråd → SQLite `actor_json` → læsning.

    Det er den kæde GPT bad om. Proben kalder den ÆGTE eventbus (gemt før
    recorder-stubben blev lagt over den), så rækken skrives af den ægte writer
    mod den isolerede base — ikke af en stub.
    """
    port, _ws = _http_stak
    data, fejl = _værktøj(port, _token_for("member", "mikkel"), "_a3_probe_persistens")
    assert fejl is None, fejl
    assert data.get("id") is not None, f"eventet blev aldrig persisteret: {data}"

    aktor = data.get("aktor")
    assert aktor is not None, f"aktoren blev tabt mellem publish og writer: {data}"
    assert aktor["principal_id"] == "mikkel", aktor
    assert aktor["state"] == "authorized", aktor


def test_http_eksisterende_payloads_er_uaendrede(_http_stak):
    """Attributionen må ikke ændre betydningen af de 798 eksisterende kald.

    `tool.mcp_invoked` bar `{"tool": navn}` før aktøren blev indført. Bærer den
    nu et ekstra felt, er kontrakten ændret for alle læsere af payloaden.
    """
    port, _ws = _http_stak
    _værktøj(port, _token_for("owner", "bjorn"), "jarvis_identity")

    kald = _fanget(port, _token_for("owner", "bjorn"), "tool.mcp_invoked")
    assert kald, "intet tool.mcp_invoked-event blev fanget"
    relevante = [e for e in kald if e["payload"].get("tool") == "jarvis_identity"]
    assert relevante, f"intet event for værktøjet: {[e['payload'] for e in kald]}"
    assert relevante[-1]["payload"] == {"tool": "jarvis_identity"}, (
        f"payloaden blev ændret: {relevante[-1]['payload']}"
    )


def test_http_aktoren_ryddes_op_mellem_kald(_http_stak):
    """Et kald må ikke farve det næste i samme session.

    Uden reset ville aktøren fra et owner-kald blive hængende og attribuere
    det efterfølgende member-kald til owner — den farligste form for fejl,
    fordi den ser korrekt ud.
    """
    port, _ws = _http_stak

    async def _to_kald_i_samme_session() -> tuple[dict, dict]:
        async with _klient(port, _token_for("owner", "bjorn")) as k:
            svar1 = await k.call_tool("_a3_probe_aktor", {})
            tekst1 = svar1.content[0].text if getattr(svar1, "content", None) else str(svar1)
        async with _klient(port, _token_for("member", "mikkel")) as k:
            svar2 = await k.call_tool("_a3_probe_aktor", {})
            tekst2 = svar2.content[0].text if getattr(svar2, "content", None) else str(svar2)
        return json.loads(tekst1), json.loads(tekst2)

    foerste, anden = _koer(_to_kald_i_samme_session)
    assert foerste["aktor"]["principal_id"] == "bjorn", foerste
    assert anden["aktor"]["principal_id"] == "mikkel", (
        f"det andet kald arvede den første aktør: {anden}"
    )


# ── A3: BESLUTNINGENS STADIE (2/12-2026) ────────────────────────────────
# GPT's punkt 1: capability-adgang er ikke objektadgang. En member er
# `authorized` til at KALDE `jarvis_chat_history` og bliver derefter afvist
# af objektets ejerskabskontrakt. Uden et `stage`-felt flød de to
# sikkerhedsbeslutninger sammen, og et `state: authorized` kunne læses som
# «handlingen blev gennemført».


def test_http_objekt_afvisning_baerer_eget_stadie(_http_stak):
    """Objekt-afvisning skal kunne skelnes fra capability-afvisning.

    Målt før denne ændring: `_publicer_afvisning` skrev samme payload for
    begge, så en læser kunne se at `mikkel` blev afvist — men ikke om det var
    fordi han ikke måtte KALDE værktøjet, eller fordi han ikke måtte SE
    objektet. Det er to forskellige beslutninger med forskellige konsekvenser.
    """
    port, _ws = _http_stak
    token = _token_for("member", "mikkel")

    # `chat.read` er givet for member — gaten slipper kaldet igennem.
    # `s-bjorn` ejes af bjorn, så OBJEKT-kontrakten afviser.
    data, fejl = _værktøj(
        port, token, "jarvis_chat_history", {"session_id": "s-bjorn"}
    )
    assert fejl is None, fejl
    assert "error" in data, f"member fik Bjørns samtale: {data}"

    afvist = _fanget(port, token, "tool.mcp_denied")
    objekt = [
        e
        for e in afvist
        if e["payload"].get("target") == "jarvis_chat_history"
        and e["payload"].get("stage") == "object"
    ]
    assert objekt, (
        "objekt-afvisningen bar ikke sit eget stadie — capability og objekt "
        f"kan ikke skelnes: {[e['payload'] for e in afvist]}"
    )

    aktor = objekt[-1]["aktor"]
    assert aktor is not None, "objekt-afvisningen bar ingen aktør"
    assert aktor["principal_id"] == "mikkel", aktor
    # Capability-beslutningen VAR authorized — det er netop pointen: aktøren
    # bærer capability-stadiet, og objekt-afvisningen er et selvstændigt event.
    assert aktor["stage"] == "capability", aktor
    assert aktor["state"] == "authorized", aktor


def test_http_capability_afvisning_baerer_capability_stadie(_http_stak):
    """Den negative modvægt: når GATEN afviser, er stadiet capability."""
    port, _ws = _http_stak
    token = _token_for("member", "mikkel")

    _værktøj(port, token, "jarvis_memory_write", {"content": "x"})
    afvist = _fanget(port, token, "tool.mcp_denied")
    relevante = [
        e
        for e in afvist
        if e["payload"].get("target") == "jarvis_memory_write"
    ]
    assert relevante, f"intet afvisnings-event: {[e['payload'] for e in afvist]}"
    assert relevante[-1]["payload"].get("stage") == "capability", relevante[-1]["payload"]
    assert relevante[-1]["aktor"]["state"] == "denied", relevante[-1]["aktor"]


# ── A3: PROBENS EGEN IDENTITET (2/12-2026) ──────────────────────────────
# GPT's punkt 2: proben læste «nyeste række af denne kind». Ved gentagne
# eller samtidige kald kunne den returnere en TIDLIGERE probes række, inden
# den aktuelle writer havde persisteret — og så beviste testen noget om fortiden.


def test_http_persistensproben_laeser_kun_sit_eget_event(_http_stak):
    """Gentagne kald skal give hver sin række — ikke den samme igen.

    Uden korrelations-id'et ville det andet kald kunne returnere det førstes
    række og stadig se grønt ud. Testen kræver at id'erne er FORSKELLIGE og at
    hvert svar bærer sit eget korrelations-id.
    """
    port, _ws = _http_stak
    token = _token_for("member", "mikkel")

    foerste, fejl1 = _værktøj(port, token, "_a3_probe_persistens")
    assert fejl1 is None, fejl1
    andet, fejl2 = _værktøj(port, token, "_a3_probe_persistens")
    assert fejl2 is None, fejl2

    assert foerste.get("id") is not None, f"første event blev ikke persisteret: {foerste}"
    assert andet.get("id") is not None, f"andet event blev ikke persisteret: {andet}"
    assert foerste["korrelation"] != andet["korrelation"], (
        f"de to kald delte korrelations-id: {foerste['korrelation']}"
    )
    assert andet["id"] > foerste["id"], (
        f"det andet kald læste det førstes række: {foerste['id']} → {andet['id']}"
    )


def test_http_persistensproben_skelner_samtidige_principaler(_http_stak):
    """Samtidige kald fra to principaler må ikke blande deres rækker."""
    port, _ws = _http_stak
    ejer = _token_for("owner", "bjorn")
    medlem = _token_for("member", "mikkel")

    async def _begge() -> tuple[dict, dict]:
        async def _kald(token: str):
            async with _klient(port, token) as k:
                svar = await k.call_tool("_a3_probe_persistens", {})
                tekst = (
                    svar.content[0].text
                    if getattr(svar, "content", None)
                    else str(svar)
                )
                return json.loads(tekst)

        return await asyncio.gather(_kald(ejer), _kald(medlem))

    a, b = _koer(_begge)
    assert a["id"] != b["id"], f"to samtidige kald fik samme række: {a} / {b}"
    assert a["aktor"]["principal_id"] == "bjorn", a
    assert b["aktor"]["principal_id"] == "mikkel", b
    assert a["korrelation"] != b["korrelation"], (a["korrelation"], b["korrelation"])


# ---------------------------------------------------------------------------
# Nexus — første end-to-end gennem den ÆGTE transport (2/12-2026)
# ---------------------------------------------------------------------------
# Bjørns punkt 6: et sammenhængende forløb med en særskilt ekstern
# testprincipal, ikke enhedstests af modulet. Hvert trin asserterer en
# TILSTAND — og trin 4, 5 og 7 er de negative, der gør de positive bevislige.
#
# Principalen er `external:chatgpt` med rolle `external_peer`. Rollen alene må
# ikke være nok (se `test_rolle_external_peer_uden_mandat_afvises`), så det er
# register-posten der bærer adgangen — ikke tokenet.


def _nexus_kald(port: int, token: str, navn: str, args: dict) -> tuple[dict, Exception | None]:
    """Kald ét Nexus-værktøj og returnér (parset svar, fejl) — skarpt adskilt."""
    import json as _json

    async def _kald():
        async with _klient(port, token) as k:
            try:
                svar = await k.call_tool(navn, args)
            except Exception as exc:
                return {}, exc
            tekst = svar.content[0].text if getattr(svar, "content", None) else str(svar)
            return _json.loads(tekst), None

    return _koer(_kald)


def test_nexus_end_to_end_gennem_den_aegte_transport(_http_stak):
    """Hele forløbet: læs → afvises → indsend → afvises → godkend → overdrag."""
    port, _ws = _http_stak
    ekstern = _token_for("external_peer", "external:chatgpt")
    ejer = _token_for("owner", "bjorn")

    # 1. Autentificeret og en TILLADT projektion virker.
    egne, fejl = _nexus_kald(port, ekstern, "nexus_proposals", {"limit": 5})
    assert fejl is None, f"principalen kunne ikke autentificeres: {fejl}"
    assert egne.get("status") == "ok", egne

    # 2. En IKKE-tilladt projektion afvises (hukommelse er ikke i mandatet).
    _svar, fejl = _nexus_kald(port, ekstern, "jarvis_memory_read", {})
    assert fejl is not None, "ekstern principal fik læseadgang til hukommelsen"
    assert "ikke autoriseret" in str(fejl).lower(), str(fejl)[:300]

    # 3. Principalen indsender et forslag — den ENESTE skrivning den må.
    indsendt, fejl = _nexus_kald(
        port, ekstern, "nexus_proposal_submit",
        {"title": "Undersøg E2E", "prompt": "Læs koden og rapportér", "rationale": "test"},
    )
    assert fejl is None, fejl
    assert indsendt.get("status") == "ok", indsendt
    forslag = indsendt["proposal"]
    pid = forslag["proposal_id"]
    phash = forslag["payload_hash"]
    assert forslag["status"] == "pending"
    assert forslag["side_task_id"] == "", "indsendelsen oprettede en opgave"

    # 4. Principalen kan IKKE godkende eller overdrage sit eget forslag.
    _svar, fejl = _nexus_kald(port, ejer if False else ekstern, "nexus_hand_over",
                              {"proposal_id": pid, "expected_hash": phash})
    assert fejl is not None, "ekstern principal godkendte sit eget forslag"
    assert "ikke autoriseret" in str(fejl).lower(), str(fejl)[:300]

    # 5. Ejeren afviser en version han ikke har set (forkert hash).
    forkert, fejl = _nexus_kald(port, ejer, "nexus_hand_over",
                                {"proposal_id": pid, "expected_hash": "0" * 64})
    assert fejl is None, fejl
    assert forkert.get("code") == "VERSION_MISMATCH", forkert
    assert _nexus_kald(port, ejer, "nexus_proposal_read", {"proposal_id": pid})[0][
        "proposal"]["status"] == "pending", "en afvist godkendelse ændrede status"

    # 6. Ejeren godkender den konkrete version → præcis én opgave.
    overdraget, fejl = _nexus_kald(port, ejer, "nexus_hand_over",
                                   {"proposal_id": pid, "expected_hash": phash})
    assert fejl is None, fejl
    assert overdraget.get("status") == "ok", overdraget
    opgave_id = overdraget["side_task_id"]
    assert opgave_id.startswith("side-"), opgave_id

    # 7. Gentaget overdragelse giver ingen dublet.
    anden, fejl = _nexus_kald(port, ejer, "nexus_hand_over",
                              {"proposal_id": pid, "expected_hash": phash})
    assert fejl is None, fejl
    assert anden.get("status") == "error", "andet overdrag oprettede endnu en opgave"

    # 8. Den eksterne principal kan læse resultatet MED lineage tilbage.
    laest, fejl = _nexus_kald(port, ekstern, "nexus_proposal_read", {"proposal_id": pid})
    assert fejl is None, fejl
    assert laest["proposal"]["status"] == "handed_over"
    assert laest["proposal"]["side_task_id"] == opgave_id
    assert laest["proposal"]["resolved_by"], "ejerens identitet blev ikke registreret"
    assert laest["proposal"]["approved_hash"] == phash

    # 9. Attribution: de PUBLICEREDE events bærer den verificerede principal.
    #    Læses gennem harness' recorder-probe — ikke fra den isolerede base.
    #    Målt 2/12-2026: harness-processen erstatter eventbus med en recorder
    #    MED VILJE, så databasen er tom uanset hvor korrekt attributionen er.
    #    At lede i basen ville måle isolationen, ikke aktøren.
    fanget, fejl = _nexus_kald(port, ejer, "_a3_probe_fangede", {})
    assert fejl is None, fejl
    alle = fanget.get("events") or []
    nexus_events = [e for e in alle if str(e.get("kind", "")).startswith("nexus.")]
    assert nexus_events, f"ingen nexus-events blev publiceret (fik {len(alle)} i alt)"
    aktorer = [str((e.get("aktor") or {}).get("principal_id") or "") for e in nexus_events]
    assert "external:chatgpt" in aktorer, f"indsendelsen bar ikke principalen: {aktorer}"
    assert "bjorn" in aktorer, f"godkendelsen bar ikke ejeren: {aktorer}"


def test_nexus_kredsloebet_lukkes_med_et_faktisk_resultat(_http_stak):
    """Point 7, sidste halvdel: execution og tilbagelevering — ikke kun overdragelsen.

    Målt 2/12-2026 (Bjørn): `side_task_id` + en godkendt hash er dokumentation
    for en overdragelse, ikke et udført arbejde. Denne kontrol går hele vejen
    gennem den ÆGTE transport og læser resultatet tilbage gennem Nexus.

    Udførelsen selv køres af husets eksisterende side-task-worker; her måles
    den kontrakt den efterlader: opgaven er `inspect`, den lukkes med et bevis,
    og principalen kan læse BÅDE resultatet og sin egen afgrænsning — men ikke
    en fremmed opgave.
    """
    port, _ws = _http_stak
    ekstern = _token_for("external_peer", "external:chatgpt")
    ejer = _token_for("owner", "bjorn")

    indsendt, fejl = _nexus_kald(
        port, ekstern, "nexus_proposal_submit",
        {"title": "Laes kode", "prompt": "Laes X og rapportér Y", "rationale": "kredsloeb"},
    )
    assert fejl is None, fejl
    forslag = indsendt["proposal"]
    pid, phash = forslag["proposal_id"], forslag["payload_hash"]

    # Før overdragelsen findes der ingen opgave — og det siges eksplicit.
    foer, fejl = _nexus_kald(port, ekstern, "nexus_task_status", {"proposal_id": pid})
    assert fejl is None, fejl
    assert foer.get("status") == "ok" and foer.get("task") is None, foer
    assert "ikke overdraget" in str(foer.get("note") or ""), foer

    overdraget, fejl = _nexus_kald(
        port, ejer, "nexus_hand_over", {"proposal_id": pid, "expected_hash": phash}
    )
    assert fejl is None, fejl
    opgave_id = overdraget["side_task_id"]

    # Udførelsen: husets egen opgave-lukning med et bevis — kørt i den
    # proces der EJER lageret. Målt 2/12-2026: testprocessen peger på den
    # levende `~/.jarvis-v2`, mens harness-subprocessen har isoleret `HOME`,
    # så et direkte `side_tasks.resolve` herfra svarer «unknown side_task_id».
    # Proben kalder den SAMME funktion som workeren bruger.
    lukket, fejl = _nexus_kald(
        port, ejer, "_nexus_probe_luk_opgave",
        {"side_task_id": opgave_id, "bevis": "laeste X i kilden og fandt Y paa linje 42"},
    )
    assert fejl is None, fejl
    assert lukket.get("status") == "ok", lukket

    # Tilbageleveringen gennem Nexus — den eksterne principal læser sit eget.
    st, fejl = _nexus_kald(port, ekstern, "nexus_task_status", {"proposal_id": pid})
    assert fejl is None, fejl
    assert st.get("status") == "ok", st
    assert st["task"]["status"] == "completed", st["task"]
    assert st["task"]["bevis"] == "laeste X i kilden og fandt Y paa linje 42", st["task"]
    assert st["task"]["lukket_af"] == "jarvis", st["task"]
    assert st["task"]["autonomy_mode"] == "inspect", (
        "opgaven blev ikke afgraenset til read-only execution"
    )
    assert st["approved_hash"] == phash, "tilbageleveringen mistede versionsbindingen"

    # Ingen intern lagersti i principalens visning.
    import json as _json

    raa = _json.dumps(st, ensure_ascii=False)
    assert "side_tasks.json" not in raa, f"lagersti laekket: {raa[:400]}"
    assert "original" not in st["task"]["mandat"], "projektionen bar den interne sti"

    # Objektgrænsen er målt i `tests/test_nexus_collaboration.py`
    # (`test_task_status_er_begraenset_til_egne_forslag`), hvor to principaler
    # kan deles om ÉT lager. Her kan den ikke måles: registeret lever i
    # harness-subprocessen, og en mutation i testprocessen rammer en anden
    # instans — den fremmede principal blev derfor afvist på sit manglende
    # mandat FØR objektgrænsen blev prøvet. Det er den korrekte adfærd, men
    # det er ikke det denne kontrol måler.
