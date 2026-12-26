"""Event-socketen streamede hans indre liv til enhver der forbandt.

## Målt 15/9-2026

`/ws` kaldte `await ws.accept()` uden noget tjek. Middlewaren er registreret
som `app.middleware("http")`, så **WebSockets går uden om den helt**. En
forbindelse uden token gav straks rigtige interne events, og Caddy
videresender alle stier på det offentligt nåelige api.srvlab.dk.

Hvad der lå i strømmen (sidste time på bussen, målt før rettelsen):

    thought_stream.fragment_generated        hans indre stemme
    private_brain.continuity_completed
    reasoning.conclusion.captured      1.144
    cognitive_state.somatic_body_updated

Det er ikke telemetri.

## Hvorfor subprotokol og ikke `?token=`

Browsere kan ikke sætte headers på en WebSocket. Den nærliggende udvej er en
query-parameter — og den er forkert her: uvicorns adgangslog skriver hele
stien med query, så hver eneste forbindelse ville lægge et **gyldigt token i
journalen**. `Sec-WebSocket-Protocol` kan browseren sætte, og den logges ikke.

## Hvem bruger den

Web-UI'en (ét sted) og desk (tre steder). Mobilen bruger den ikke — den har
sin egen bro-socket, og **den var allerede beskyttet**.
"""
from __future__ import annotations

import pytest

from core.runtime import ws_auth


# ─────────────────────────────────────────────────── hvor tokenet maa komme fra

def test_headeren_virker_for_klienter_der_kan_saette_den():
    t, sub = ws_auth.token_fra_handshake({"Authorization": "Bearer abc123"})
    assert t == "abc123"
    assert sub is None


def test_subprotokollen_virker_for_browsere():
    t, sub = ws_auth.token_fra_handshake(
        {"sec-websocket-protocol": "jarvis-bearer, abc123"})
    assert t == "abc123"
    assert sub == "jarvis-bearer"


def test_headeren_vinder_over_subprotokollen():
    """En klient der kan sætte headers har ikke brug for omvejen."""
    t, _ = ws_auth.token_fra_handshake({
        "authorization": "Bearer fra-header",
        "sec-websocket-protocol": "jarvis-bearer, fra-sub",
    })
    assert t == "fra-header"


def test_protokol_UDEN_token_er_ikke_legitimation():
    """«jarvis-bearer» alene er et ønske om en protokol, ikke et bevis."""
    t, sub = ws_auth.token_fra_handshake({"sec-websocket-protocol": "jarvis-bearer"})
    assert t == ""
    assert sub == "jarvis-bearer"


def test_en_ukendt_protokol_bekraeftes_ikke():
    """Serveren må ALDRIG vælge en protokol klienten ikke bad om — browseren
    afviser så forbindelsen."""
    t, sub = ws_auth.token_fra_handshake({"sec-websocket-protocol": "noget-andet, x"})
    assert sub is None


def test_ingen_headers_giver_intet():
    t, sub = ws_auth.token_fra_handshake({})
    assert t == ""
    assert sub is None


@pytest.mark.parametrize("v", ["abc123", "bearer", "Basic abc", "Bearer", ""])
def test_kun_en_rigtig_bearer_taeller(v):
    """«Bearer» uden vaerdi, og et bart token uden ordet, er ikke gyldige."""
    t, _ = ws_auth.token_fra_handshake({"authorization": v})
    assert t == ""


# ───────────────────────────────────────────────────────── fejlretningen

def test_et_ugyldigt_token_er_et_NEJ():
    assert ws_auth.verificer("ikke-et-token") is None


def test_et_tomt_token_er_et_NEJ():
    assert ws_auth.verificer("") is None


def test_verificer_kaster_ALDRIG(monkeypatch):
    """En vagt der slipper igennem når den selv brækker, er ingen vagt."""
    import core.runtime.jarvisx_auth as ja
    monkeypatch.setattr(ja, "verify_token", lambda _t: (_ for _ in ()).throw(RuntimeError("i stykker")))
    assert ws_auth.verificer("hvadsomhelst") is None


# ────────────────────────────────────── og er vagten KOBLET paa ruten?

def test_ruten_afviser_uden_legitimation():
    """Husets hyppigste fejl: mekanismen findes, kalderen mangler. Her ville
    den betyde at hele rettelsen var pynt."""
    import ast
    import inspect
    from apps.api.jarvis_api.routes import live

    kilde = inspect.getsource(live.websocket_stream)
    tekst = ast.unparse(ast.parse(kilde.strip()))
    assert "token_fra_handshake" in tekst, "handshaket laeses ikke"
    assert "kraeves_auth" in tekst, "der spoerges ikke om auth er paakraevet"
    assert "auth_required" in tekst, "der lukkes ikke med en grund"
    # accept() maa ikke staa FOER afvisningen.
    assert tekst.index("token_fra_handshake") < tekst.index("accept")


def test_alle_desk_kaldesteder_bruger_hjaelperen():
    """Desk har TRE steder. Tre kopier ville drive fra hinanden, og den ene der
    blev glemt ville fejle tavst — socketen falder tilbage til polling, så
    intet ser i stykker ud.

    `new WebSocket(` alene er ikke et brud (rettet 6/12-2026). Legitimationen
    sendes som subprotokol i selve kaldet, og ternary-formen

        token ? new WebSocket(url, [SUBPROTOKOL, token]) : new WebSocket(url)

    har det RÅ kald som fallback for en enhed uden token — på samme linje som
    konstanten. Den gamle vagt undtog derfor kun `api.ts` ved navn, og
    `browserStream.ts`/`desktopStream.ts` faldt igennem selv om de gør præcis
    det samme. En navne-undtagelse kan ikke se forskel; mønstret kan.
    """
    import pathlib
    rod = pathlib.Path("apps/jarvis-desk/src")
    raa = []
    for f in rod.rglob("*.ts*"):
        if f.name == "api.ts":
            continue
        linjer = f.read_text().split("\n")
        for nr, linje in enumerate(linjer, 1):
            if "new WebSocket(" not in linje:
                continue
            # Baerer linjen subprotokollen, er kaldet legitimeret — ogsaa naar
            # det raa kald staar som fallback i samme ternary.
            if "[SUBPROTOKOL" in linje or "[WS_SUBPROTOKOL" in linje:
                continue
            # Ternaryen kan vaere delt over linjer (apiRealtime.ts siden 18/12-2026):
            #   token
            #     ? new WebSocket(url, [WS_SUBPROTOKOL, token])
            #     : new WebSocket(url)
            # Det raa fallback er legitimt KUN som `:`-gren lige efter en gren der baerer subprotokollen.
            if linje.strip().startswith(":") and nr >= 2 and ("[SUBPROTOKOL" in linjer[nr - 2] or "[WS_SUBPROTOKOL" in linjer[nr - 2]):
                continue
            raa.append(f"{f.relative_to(rod)}:{nr}")
    assert not raa, f"raa WebSocket uden legitimation: {raa}"


def test_de_tre_navne_er_ENS():
    """Serveren, web-UI'en og desk skal bruge samme protokolnavn. Driver de
    fra hinanden, fejler forbindelsen tavst."""
    import pathlib
    assert ws_auth.SUBPROTOKOL == "jarvis-bearer"
    ui = pathlib.Path("apps/ui/src/lib/auth.js").read_text()
    # Hjaelperen `openEventSocket` blev flyttet fra api.ts til apiRealtime.ts (18-19/12-2026); navnet staar der.
    desk = pathlib.Path("apps/jarvis-desk/src/lib/apiRealtime.ts").read_text()
    assert f"'{ws_auth.SUBPROTOKOL}'" in ui
    assert f"'{ws_auth.SUBPROTOKOL}'" in desk


# ─────────────────────────── den AEGTE rute, baade afvisning og accept

@pytest.fixture
def klient(monkeypatch):
    """En rigtig ASGI-klient mod selve ruten.

    Enhedstestene ovenfor maaler funktionerne. De kan ikke se om ruten faktisk
    lukker nogen ind — og en vagt der afviser ALLE er lige saa ubrugelig som en
    der afviser ingen. Uden denne test ville et braekket accept-led sende desk
    tilbage til polling og UI'en i tavshed.
    """
    from fastapi import FastAPI
    from starlette.testclient import TestClient
    from apps.api.jarvis_api.routes import live

    app = FastAPI()
    app.include_router(live.router)
    return TestClient(app)


def _kraev_auth(monkeypatch, paa: bool):
    import core.runtime.jarvisx_auth as ja
    monkeypatch.setattr(ja, "auth_required", lambda: paa)


def _tokenet_holder(monkeypatch):
    import core.runtime.jarvisx_auth as ja
    monkeypatch.setattr(ja, "verify_token", lambda raw: {"sub": "u1", "role": "owner"})


def test_ruten_LUKKER_uden_token(klient, monkeypatch):
    from starlette.websockets import WebSocketDisconnect
    _kraev_auth(monkeypatch, True)
    with pytest.raises(WebSocketDisconnect) as ei:
        with klient.websocket_connect("/ws"):
            pass
    assert ei.value.code == 1008


def test_ruten_LUKKER_IND_med_gyldig_subprotokol(klient, monkeypatch):
    """Den positive side. Uden den ville en rettelse der afviser alle se
    fuldstændig korrekt ud i alle andre tests."""
    _kraev_auth(monkeypatch, True)
    _tokenet_holder(monkeypatch)
    with klient.websocket_connect(
        "/ws", subprotocols=[ws_auth.SUBPROTOKOL, "et-gyldigt-token"],
    ) as ws:
        assert ws is not None


def test_ruten_bekraefter_den_protokol_klienten_bad_om(klient, monkeypatch):
    """Vælger serveren en anden — eller én klienten ikke bad om — afviser
    browseren forbindelsen, og det ville se ud som et netværksproblem."""
    _kraev_auth(monkeypatch, True)
    _tokenet_holder(monkeypatch)
    with klient.websocket_connect(
        "/ws", subprotocols=[ws_auth.SUBPROTOKOL, "t"],
    ) as ws:
        valgt = ws.scope.get("subprotocol") if hasattr(ws, "scope") else None
        assert valgt in (None, ws_auth.SUBPROTOKOL), valgt


def test_uden_auth_paakraevet_slipper_alle_ind(klient, monkeypatch):
    """Enkeltbruger-localhost uden auth skal stadig kunne køre — samme udvej
    som bro-socketen har."""
    _kraev_auth(monkeypatch, False)
    with klient.websocket_connect("/ws") as ws:
        assert ws is not None


def test_serveren_vaelger_INGEN_protokol_naar_klienten_ikke_bad_om_én(monkeypatch):
    """Mutationen der overlevede: `accept(subprotocol=SUBPROTOKOL)` altid.

    En browser afviser en forbindelse hvor serveren vælger en protokol klienten
    ikke bad om — og det ville ligne et netværksproblem, ikke en fejl i koden.
    Testen ovenfor tillod både `None` og navnet, så den kunne ikke se det.
    Her måles selve argumentet til `accept()`.
    """
    import asyncio
    from starlette.websockets import WebSocket
    from apps.api.jarvis_api.routes import live

    _kraev_auth(monkeypatch, False)
    valgt: list = []

    async def _falsk_accept(self, subprotocol=None, headers=None):
        valgt.append(subprotocol)
        raise _Stop()

    class _Stop(Exception):
        pass

    monkeypatch.setattr(WebSocket, "accept", _falsk_accept, raising=False)

    class _Ws:
        headers: dict = {}
        client = None
        async def accept(self, subprotocol=None, headers=None):
            valgt.append(subprotocol)
            raise _Stop()
        async def close(self, code=1000, reason=""):
            pass

    with pytest.raises(_Stop):
        asyncio.get_event_loop_policy().new_event_loop().run_until_complete(
            live.websocket_stream(_Ws()))
    assert valgt == [None], valgt


# ─────────────────────────────────────────── hvad en ikke-ejer må se (19/9-2026)
#
# Legitimationen lukkede for fremmede, men ruten tjekkede aldrig ROLLEN: enhver
# gyldig bruger i husstanden fik hans indre liv og andres chat-beskeder.

_PRIVAT = {"id": 1, "kind": "inner_voice.line", "family": "inner_voice",
           "payload": {"text": "hemmelig tanke"}, "created_at": "t"}
_DRIFT = {"id": 2, "kind": "channel.chat_message_appended", "family": "channel",
          "payload": {"message": {"content": "Bjørns besked"}}, "created_at": "t"}


def test_ejeren_faar_alt_uaendret():
    assert ws_auth.til_klient(_PRIVAT, ejer=True) is _PRIVAT
    assert ws_auth.til_klient(_DRIFT, ejer=True) is _DRIFT


def test_en_member_faar_aldrig_private_familier():
    assert ws_auth.til_klient(_PRIVAT, ejer=False) is None


def test_en_member_faar_kun_metadata_aldrig_payload():
    ud = ws_auth.til_klient(_DRIFT, ejer=False)
    assert ud == {"id": 2, "kind": "channel.chat_message_appended", "family": "channel",
                  "created_at": "t"}


def test_member_filteret_er_fail_closed(monkeypatch):
    """Kan de private familier ikke slås op, sendes intet — en tom liste må
    aldrig betyde «alt er offentligt»."""
    monkeypatch.setattr(ws_auth, "_private_familier", lambda: frozenset())
    assert ws_auth.til_klient(_DRIFT, ejer=False) is None


@pytest.mark.parametrize("krav,ejer", [
    ({"role": "owner"}, True), ({"role": "member"}, False), ({"role": "guest"}, False),
    ({}, False), (None, True),
])
def test_rollen_afgoer_ejerskab(krav, ejer):
    assert ws_auth.er_ejer(krav) is ejer


def _bus_med(monkeypatch, items):
    from apps.api.jarvis_api.routes import live
    monkeypatch.setattr(live.event_bus, "recent", lambda limit=20: list(items))
    monkeypatch.setattr(live.event_bus, "recent_since_id", lambda *a, **k: [])


@pytest.mark.parametrize("rolle,forventet", [
    ("owner", [_PRIVAT, _DRIFT]),
    ("member", [{"id": 2, "kind": "channel.chat_message_appended",
                 "family": "channel", "created_at": "t"}]),
])
def test_ruten_sender_efter_rolle(klient, monkeypatch, rolle, forventet):
    """Gennem selve ruten: det er dér et glemt filter ville lække."""
    import core.runtime.jarvisx_auth as ja
    _kraev_auth(monkeypatch, True)
    monkeypatch.setattr(ja, "verify_token", lambda raw: {"sub": "u1", "role": rolle})
    _bus_med(monkeypatch, [_PRIVAT, _DRIFT])
    with klient.websocket_connect("/ws", subprotocols=[ws_auth.SUBPROTOKOL, "t"]) as ws:
        modtaget = [ws.receive_json() for _ in forventet]
    assert modtaget == forventet


# ── «Kan ikke afgøre» må ikke være «auth er slået fra» (4/10-2026) ────────────
#
# `kraeves_auth` svarede False når opslaget fejlede. Kalderen i `live.py` afviser
# KUN når den svarer ja — så et fejlende opslag gav en ANONYM klient hele den
# private event-strøm. Retningen er nu fail-closed.

def test_kraeves_auth_fejler_lukket_naar_opslaget_kaster(monkeypatch):
    import core.runtime.jarvisx_auth as ja

    def _kaster():
        raise RuntimeError("kunne ikke læse runtime.json")

    monkeypatch.setattr(ja, "auth_required", _kaster)
    assert ws_auth.kraeves_auth() is True


def test_kraeves_auth_foelger_indstillingen_naar_den_kan_laeses(monkeypatch):
    """Modprøven: den normale vej er uændret."""
    import core.runtime.jarvisx_auth as ja

    monkeypatch.setattr(ja, "auth_required", lambda: True)
    assert ws_auth.kraeves_auth() is True
    monkeypatch.setattr(ja, "auth_required", lambda: False)
    assert ws_auth.kraeves_auth() is False


# ── Én sender, receive-loop, last_seen_id efter send (30/11-2026) ─────────────
#
# Maalt: 1.440 "Cannot call send once a close message has been sent" paa 6 timer.
# To tasks skrev til samme socket, og ingen laeste — close-frame'en blev foerst
# opdaget naar en send fejlede. last_seen_id blev desuden sat FOER send.

def _events(n):
    return [{"id": i, "kind": "k", "family": "runtime", "created_at": "t", "payload": {}}
            for i in range(1, n + 1)]


def _owner(monkeypatch):
    import core.runtime.jarvisx_auth as ja
    _kraev_auth(monkeypatch, False)
    monkeypatch.setattr(ja, "verify_token", lambda raw: {"sub": "u1", "role": "owner"})


def test_to_samtidige_sendere_skriver_aldrig_samtidigt(klient, monkeypatch):
    import asyncio
    from starlette.websockets import WebSocket
    from apps.api.jarvis_api.routes import live
    _owner(monkeypatch)
    monkeypatch.setattr(live, "_PING_INTERVAL_S", 0.001)
    monkeypatch.setattr(live, "_EVENT_POLL_INTERVAL_S", 0.001)
    monkeypatch.setattr(live.event_bus, "recent", lambda limit=20: [])
    sendt = {"i_gang": 0, "max": 0, "n": 0}

    def hent(last_id, limit=100):
        return [e for e in _events(30) if e["id"] > last_id][:5]
    monkeypatch.setattr(live.event_bus, "recent_since_id", hent)

    orig = WebSocket.send_json

    async def sporet(self, data, mode="text"):
        sendt["i_gang"] += 1
        sendt["max"] = max(sendt["max"], sendt["i_gang"])
        await asyncio.sleep(0.002)
        try:
            return await orig(self, data, mode)
        finally:
            sendt["i_gang"] -= 1
            sendt["n"] += 1
    monkeypatch.setattr(WebSocket, "send_json", sporet)
    with klient.websocket_connect("/ws") as ws:
        for _ in range(35):
            ws.receive_json()
    assert sendt["max"] == 1


def test_klientens_close_opdages_uden_send_fejl(klient, monkeypatch, caplog):
    import logging
    from apps.api.jarvis_api.routes import live
    _owner(monkeypatch)
    monkeypatch.setattr(live, "_PING_INTERVAL_S", 0.001)
    monkeypatch.setattr(live, "_EVENT_POLL_INTERVAL_S", 0.001)
    _bus_med(monkeypatch, [])
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        with klient.websocket_connect("/ws") as ws:
            ws.receive_json()  # mindst en ping
    tekst = caplog.text
    assert "websocket disconnected" in tekst
    assert "websocket error" not in tekst
    assert "Cannot call send" not in tekst


def test_send_efter_remote_close_er_ren_afslutning(klient, monkeypatch, caplog):
    import logging
    from starlette.websockets import WebSocket, WebSocketDisconnect
    from apps.api.jarvis_api.routes import live
    _owner(monkeypatch)
    _bus_med(monkeypatch, _events(3))

    async def doed(self, data, mode="text"):
        raise WebSocketDisconnect(1006)
    monkeypatch.setattr(WebSocket, "send_json", doed)
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        with klient.websocket_connect("/ws"):
            pass
    assert "websocket error" not in caplog.text
    assert "websocket disconnected" in caplog.text


def test_last_seen_id_foelger_kun_vellykket_send(klient, monkeypatch, caplog):
    import logging
    from starlette.websockets import WebSocket, WebSocketDisconnect
    from apps.api.jarvis_api.routes import live
    _owner(monkeypatch)
    _bus_med(monkeypatch, _events(5))
    orig = WebSocket.send_json
    antal = {"n": 0}

    async def fejler_ved_3(self, data, mode="text"):
        antal["n"] += 1
        if antal["n"] == 3:
            raise WebSocketDisconnect(1006)
        return await orig(self, data, mode)
    monkeypatch.setattr(WebSocket, "send_json", fejler_ved_3)
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        with klient.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.receive_json()
    assert "cleanup client=" in caplog.text
    assert "last_seen_id=2" in caplog.text
    assert "last_seen_id=3" not in caplog.text
