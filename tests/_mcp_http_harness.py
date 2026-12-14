"""Isoleret HTTP-harness til A1/A2: den ÆGTE MCP-server bag den ÆGTE middleware.

Startes som subprocess af `tests/test_mcp_real_transport_a1.py`. Argumenter:
  argv[1] = workspace-mappe (tmp)   argv[2] = port

ISOLERING (målt 2/12-2026, commit e2f521b6e's opfølgning)
----------------------------------------------------------
`tests/conftest.py` har elleve autouse-værn, men de virker kun IN-PROCESS.
Et subprocess arver ingen af dem, og harness'en kunne derfor skrive til den
levende `events`-tabel gennem `event_bus.publish` — hvert værktøjskald i en
sikkerhedstest efterlod spor i produktionssystemets evidensgrundlag.

Rettelsen er ikke at stube hver enkelt skriver. Den er at flytte hele roden:
`core/runtime/config.py:4` beregner `JARVIS_HOME = Path.home() / ".jarvis-v2"`,
og `Path.home()` læser `HOME`. Sætter man `HOME` FØR `core.runtime.config`
importeres, flytter config, state, logs, cache, sessions, tool_results,
auth og workspaces med — fordi de alle er afledt af `JARVIS_HOME`.

Rækkefølgen er hele pointen, og derfor er den håndhævet: scriptet nægter at
starte hvis `JARVIS_TEST_ISOLATED_HOME` mangler, og nægter at fortsætte hvis
`JARVIS_HOME` efter import ikke ligger under den. En harness der tror den er
isoleret, men ikke er det, er værre end ingen harness — den giver grønne
tests der forurener.

Eventbus stub bes eksplicit: `publish` skriver asynkront til SQLite via en
writer-tråd (`core/eventbus/bus.py:127`), så en DB-omdirigering alene ville
flytte forureningen, ikke fjerne den. Recorderen samler i en liste og gør
den læsbar gennem probe-værktøjet — så testen kan SE hvad der blev publiceret.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# ── 1. ISOLERING FØR ALT ANDET ────────────────────────────────────────────
# Denne blok kører før nogen import af `core.*`. Gør den ikke det, er
# `JARVIS_HOME` allerede låst til den ægte sti og hele scriptet er meningsløst.
_ISO_ROOT = os.environ.get("JARVIS_TEST_ISOLATED_HOME", "").strip()
if not _ISO_ROOT:
    sys.stderr.write(
        "HARNESS-ISOLERING MANGLER: JARVIS_TEST_ISOLATED_HOME er ikke sat. "
        "Harness'en nægter at starte, fordi den ellers ville læse og skrive i "
        "den levende ~/.jarvis-v2/ (state/jarvis.db, events, config, auth).\n"
    )
    raise SystemExit(2)

_ISO = Path(_ISO_ROOT)
os.environ["HOME"] = str(_ISO / "home")
(_ISO / "home").mkdir(parents=True, exist_ok=True)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

WORKSPACE = Path(sys.argv[1])
PORT = int(sys.argv[2])

# Recorderen fyldes af eventbus-stubben og læses af probe-værktøjet.
EVENTS: list[dict] = []


def _verificér_isolation() -> None:
    """Fail-closed: stemmer virkeligheden ikke med hensigten, stop processen."""
    from core.runtime import config as _cfg

    jarvis_home = Path(_cfg.JARVIS_HOME).resolve()
    forventet = (_ISO / "home" / ".jarvis-v2").resolve()
    if jarvis_home != forventet:
        sys.stderr.write(
            "HARNESS-ISOLERING FEJLEDE: JARVIS_HOME peger på "
            f"{jarvis_home}, forventet {forventet}. Processen stopper frem for "
            "at skrive i den levende tilstand.\n"
        )
        raise SystemExit(3)

    from core.runtime import db_core

    db_sti = Path(str(db_core.DB_PATH)).resolve()
    if not str(db_sti).startswith(str(_ISO.resolve())):
        sys.stderr.write(
            f"HARNESS-ISOLERING FEJLEDE: DB_PATH peger på {db_sti}, som ligger "
            "uden for testroden. Processen stopper.\n"
        )
        raise SystemExit(4)

    # Auth-laget beregner sin sti ved import; den skal også være flyttet.
    from core.runtime import jarvisx_auth

    auth_sti = Path(str(jarvisx_auth._SETTINGS_FILE)).resolve()
    if not str(auth_sti).startswith(str(_ISO.resolve())):
        sys.stderr.write(
            f"HARNESS-ISOLERING FEJLEDE: auth-settings peger på {auth_sti}. "
            "Processen stopper.\n"
        )
        raise SystemExit(5)


# ── Samtaler til objekt-afgrænsningen ────────────────────────────────────
# Rækkerne er valgt for at SKELNE, ikke for at fylde: to principaler med hver
# deres samtale, et autonomt run uden brugerbeskeder, en ustemplet
# legacy-samtale — og to blandede sager hvor det STEMPLEDE ejerskab og den
# SENESTE brugerbesked peger på hver sin bruger.
#
# De to blandede er hele pointen (målt 2/12-2026): `list_chat_sessions`
# filtrerede på den seneste brugerbesked, mens `get_session_owner` — som
# adgangsgaten bruger — lægger `chat_sessions.owner_user_id` først. En samtale
# kunne derfor blive LISTET uden at kunne ÅBNES, og en anden ÅBNET uden at
# blive LISTET. Uden disse to rækker ville testen ikke kunne se forskellen.
# ALIAS-MAPPING (GPT 2/12-2026): en principal kan optræde under to
# repræsentationer — Discord-id og workspace-navn. Uden en ÆGTE mapping i
# users.json falder `arbejdsrum_for` tilbage på stemplet selv, og så er der
# ingen alias-sti at måle: testen ville være grøn uden at skelne noget.
# Brugerne her er opdigtede, men de går gennem den produktive opslagsvej
# (`find_user_by_discord_id` → `users.json` under den isolerede HOME).
ALIAS_MIKKEL_DISCORD = "900000000000000001"
ALIAS_FREMMED_DISCORD = "900000000000000002"
BRUGERE = [
    {"discord_id": ALIAS_MIKKEL_DISCORD, "name": "Mikkel", "role": "member", "workspace": "mikkel"},
    {"discord_id": ALIAS_FREMMED_DISCORD, "name": "Fremmed", "role": "member", "workspace": "fremmed"},
]

SAMTALER: dict[str, tuple[str, list[tuple[str, str, str]]]] = {
    "s-bjorn": ("bjorn", [("user", "bjorn", "bjorns egen besked")]),
    "s-mikkel": ("mikkel", [("user", "mikkel", "mikkels egen besked")]),
    # TO RETNINGER AF SAMME ALIAS (GPT 2/12-2026). Ejerskabet afgøres af
    # `arbejdsrum_for`, ikke af rå lighed mellem to strenge. Den gamle
    # rå-lighedsregel ville afvise BEGGE, fordi "mikkel" != Discord-id'et.
    #   s-alias-discord: stempel = Discord-id, principal = workspace-navn
    #   s-mikkel:        stempel = workspace-navn, principal = Discord-id
    "s-alias-discord": (ALIAS_MIKKEL_DISCORD, [("user", "mikkel", "via discord-stemplet")]),
    # Ejet af bjorn, MEN uden beskeder: beviser at ejer-stemplet alene bærer
    # ejerskabet — ikke den udledte seneste-besked-regel.
    "s-auto": ("bjorn", []),
    # LEGACY-FALDBACK (GPT 2/12-2026): tomt ejerstempel, men en kendt
    # brugerbesked. Ejeren skal AFledes fra beskeden — så `mikkel` både kan
    # liste og åbne den, mens `bjorn` afvises. Uden denne række testede
    # `s-ustemplet` kun «ingen data», ikke faldback-reglen.
    "s-legacy": ("", [("user", "mikkel", "mikkels gamle besked")]),
    "s-stemplet-mikkel-senest-bjorn": ("mikkel", [("user", "bjorn", "bjorn skrev sidst")]),
    "s-stemplet-bjorn-senest-mikkel": ("bjorn", [("user", "mikkel", "mikkel skrev sidst")]),
    # ÆGTE ustemplet: intet stempel OG ingen brugerbeskeder. Der er intet at
    # aflede fra, så den er owner-only. Forskellen fra `s-legacy` er præcis
    # den kontrakt der måles: samme tomme stempel, modsat udfald.
    "s-ustemplet": ("", []),
    # UKENDT EJER (GPT 2/12-2026's hypotese): stempel = et id der IKKE findes
    # i users.json. `arbejdsrum_for` falder tilbage til stemplet selv, så et
    # ANDET ukendt id må ikke kunne åbne den. Uden denne række kunne hypotesen
    # ikke måles gennem transporten — kun som et direkte funktionskald.
    "s-ukendt-ejer": (
        "ukendt-ejer-aaa",
        [("user", "ukendt-ejer-aaa", "besked fra en ukendt ejer")],
    ),
}


def _seed_brugere() -> None:
    """Skriv users.json i den isolerede HOME — så alias-opløsningen er ægte.

    `core/identity/users.py:_users_file()` beregner stien ved kaldstid ud fra
    CONFIG_DIR, som er afledt af JARVIS_HOME. Derfor rammer denne skrivning
    testroden og ikke den levende config.
    """
    import json as _json

    from core.identity import users as _users

    sti = _users._users_file()
    sti.parent.mkdir(parents=True, exist_ok=True)
    sti.write_text(_json.dumps({"users": BRUGERE}, ensure_ascii=False), encoding="utf-8")


def _seed_samtaler() -> None:
    """Byg det ÆGTE skema i den isolerede base og læg kendte ejere i den."""
    from core.runtime.db import connect
    from core.runtime.db_schema import init_db

    _seed_brugere()
    init_db()
    with connect() as conn:
        for sid, (ejer, beskeder) in SAMTALER.items():
            conn.execute(
                "INSERT INTO chat_sessions "
                "(session_id, title, created_at, updated_at, owner_user_id) "
                "VALUES (?, ?, ?, ?, ?)",
                (sid, f"titel {sid}", "2026-12-02T10:00:00Z", "2026-12-02T10:00:00Z", ejer),
            )
            for nr, (rolle, uid, indhold) in enumerate(beskeder):
                conn.execute(
                    "INSERT INTO chat_messages "
                    "(message_id, session_id, role, content, user_id, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (f"{sid}-m{nr}", sid, rolle, indhold, uid, f"2026-12-02T10:0{nr}:00Z"),
                )
        conn.commit()


def main() -> None:
    _verificér_isolation()

    import uvicorn

    from apps.api.jarvis_api import mcp_server as ms

    # --- isolation: workspace -------------------------------------------
    (WORKSPACE / "MEMORY.md").write_text("harness-hukommelse", encoding="utf-8")
    (WORKSPACE / "SOUL.md").write_text("harness-sjael", encoding="utf-8")
    (WORKSPACE / "IDENTITY.md").write_text("harness-identitet", encoding="utf-8")
    (WORKSPACE / "USER.md").write_text("harness-bruger", encoding="utf-8")
    ms.ensure_default_workspace = lambda: WORKSPACE

    # --- isolation: DB-læsere -------------------------------------------
    ms.get_protected_inner_voice = lambda: {"stemme": "stub"}
    ms.get_private_self_model = lambda: {"selv": "stub"}
    ms.get_private_retained_memory_record = lambda: {"post": "stub"}
    ms.recent_private_retained_memory_records = lambda limit=10: [{"post": "stub"}]
    # --- isolation: chat-tabellerne er ÆGTE, i den isolerede base --------
    # Her stod tidligere tre stubbe. De gjorde objekt-afgrænsningen umålbar:
    # `list_chat_sessions` returnerede ÉN fast række til enhver principal, så
    # «member ser kun sine egne» var sandt uden at noget blev filtreret, og en
    # grøn test beviste intet. Skemaet bygges derfor i testbasen og seedes med
    # kendte ejere — så kører den ægte SQL gennem den ægte transport.
    _seed_samtaler()

    # --- isolation: eventbus (recorder i stedet for SQLite-writer) -------
    # `publish` skriver asynkront til den kørende DB. Uden denne stub ville
    # hvert værktøjskald i en sikkerhedstest efterlade rækker i `events` —
    # også selv om DB_PATH er flyttet, fordi writer-tråden ejer sin egen
    # forbindelse. Recorderen giver desuden testen mulighed for at SE
    # attributionen, hvilket er hele pointen med A3's aktør-felt.
    from core.eventbus.bus import event_bus as _bus

    # Den ÆGTE publish gemmes før stubben lægges over den. A3's persistens-
    # kontrol skal kunne køre den ægte writer mod den isolerede base — ellers
    # demonstrerer recorderens indhold kun at ContextVar'en var sat, ikke at
    # aktøren blev PERSISTERET.
    _AEGTE_PUBLISH = _bus.publish

    def _record_publish(kind, payload=None, **_kw):
        # Aktøren læses HER — på fødselstidspunktet, i samme scope som kaldet.
        # Læses den senere (fx i writer-tråden), er den væk, og så attribuerer
        # kontrollen ingenting.
        from core.eventbus.context import get_actor

        EVENTS.append(
            {
                "kind": str(kind),
                "payload": dict(payload or {}),
                "aktor": get_actor(),
            }
        )
        return len(EVENTS)

    _bus.publish = _record_publish

    # --- isolation: central-terminal (måles, udføres ikke) --------------
    kaldt: list[str] = []

    def _stub_run_command(line: str):
        kaldt.append(str(line))
        return {"executed": True, "line": line, "kaldt": list(kaldt)}

    import core.services.central_terminal as ct

    ct.run_command = _stub_run_command

    # --- isolation: visible run -----------------------------------------
    async def _tom(**_kw):
        yield "event: done\ndata: {}\n\n"

    import core.services.visible_runs as vr

    vr.start_visible_run = _tom

    # --- probe: hvad kan et værktøj se, og er isolationen ægte? ---------
    # Registreres KUN i harness-processen. Den bærer to målinger: kaldets
    # identitet (A3's design) og isoleringens tilstand (denne test).
    @ms.mcp.tool
    def _a1_probe_kontekst() -> str:
        """A1-probe: kaldets identitet, isoleringens tilstand og eventbus-fangst."""
        import json as _json

        from fastmcp.server.dependencies import get_http_request

        from core.runtime import config as _cfg
        from core.runtime import db_core as _dbc

        try:
            req = get_http_request()
        except Exception as exc:
            return _json.dumps({"kunne_ikke_hente_request": str(exc)})
        state = {}
        raw = getattr(req.state, "_state", None)
        if isinstance(raw, dict):
            for nøgle, værdi in raw.items():
                if isinstance(værdi, (str, int, float, bool)) or værdi is None:
                    state[nøgle] = værdi
        auth = req.headers.get("authorization", "")
        return _json.dumps(
            {
                "state": state,
                "har_authorization": bool(auth),
                "authorization_laengde": len(auth),
                "jarvisx_headers": sorted(
                    k for k in req.headers if k.lower().startswith("x-jarvisx")
                ),
                "isolering": {
                    "jarvis_home": str(_cfg.JARVIS_HOME),
                    "db_path": str(_dbc.DB_PATH),
                    "under_testrod": str(_cfg.JARVIS_HOME)
                    .startswith(str(_ISO)),
                    "events_fanget": len(EVENTS),
                },
            },
            ensure_ascii=False,
        )

    # Probe-værktøjet findes KUN i harness-processen, men gaten kræver en
    # deklareret kontrakt — ellers afviser default-deny målingen selv. Det er
    # præcis kontrakten der virker: kontrakten erklæres her, i testkoden.
    from core.services.mcp_capabilities import TOOL_CAPABILITIES

    TOOL_CAPABILITIES["_a1_probe_kontekst"] = ("debug.probe", False)

    @ms.mcp.tool
    def _a3_probe_aktor() -> str:
        """A3-probe: hvilken AKTØR bærer dette kald?

        Måler den ContextVar som `CapabilityGate` fylder fra det verificerede
        token. Er den None her, når identiteten ikke frem til eventbus, og så
        kan intet event attribueres til en principal.
        """
        import json as _json

        from core.eventbus.context import get_actor

        return _json.dumps({"aktor": get_actor()}, ensure_ascii=False)

    # `chat.read` — ikke `debug.probe`: probe-værktøjet skal kunne kaldes af
    # BÅDE owner og member, ellers kan aktør-attributionen ikke måles for en
    # member (gaten ville afvise kaldet, og `aktor` ville være None fordi
    # værktøjet aldrig kørte). Målt 2/12-2026: med `debug.probe` fejlede
    # `test_http_aktoren_skelner_to_principaler` med `NoneType not
    # subscriptable` — testen målte en afvisning, ikke en aktør.
    TOOL_CAPABILITIES["_a3_probe_aktor"] = ("chat.read", False)

    @ms.mcp.tool
    def _a3_probe_persistens(korrelation: str = "") -> str:
        """A3: kør den ÆGTE eventbus+writer mod den isolerede base og læs tilbage.

        Recorderen beviser at ContextVar'en var sat ved `publish()`. Den beviser
        IKKE at aktøren blev persisteret — den vej går gennem writer-tråden, som
        har sin EGEN forbindelse. Denne probe tager den ægte vej hele vejen:
        publish → writer-tråd → SQLite `actor_json` → læsning.

        KORRELATIONS-ID (GPT's punkt 2, 2/12-2026): den første udgave læste
        «nyeste række af denne kind». Ved gentagne eller samtidige kald kunne
        den returnere en TIDLIGERE probes række, inden den aktuelle writer
        havde persisteret — og så ville testen bevise noget om fortiden.
        Payloaden bærer nu et unikt id, og læsningen matcher KUN eget event.
        """
        import json as _json
        import time
        import uuid

        from core.runtime.db import connect

        kind = "tool.a3_persistens_probe"
        korr = korrelation or uuid.uuid4().hex
        seq = _AEGTE_PUBLISH(kind, {"probe": True, "korrelation": korr})

        # Writer-tråden er asynkron: vent til RÆKKEN MED VORES ID findes, så
        # kontrollen hverken bliver grøn på en tom læsning eller på en
        # tidligere probes række.
        fundet = None
        for _ in range(150):
            with connect() as conn:
                r = conn.execute(
                    "SELECT id, actor_json FROM events WHERE kind = ? "
                    "AND json_extract(payload_json, '$.korrelation') = ? "
                    "ORDER BY id DESC LIMIT 1",
                    (kind, korr),
                ).fetchone()
            if r is not None:
                fundet = r
                break
            time.sleep(0.02)

        if fundet is None:
            return _json.dumps(
                {"seq": seq, "korrelation": korr, "id": None, "aktor": None, "raa": None}
            )

        raa = fundet[1]
        return _json.dumps(
            {
                "seq": seq,
                "korrelation": korr,
                "id": int(fundet[0]),
                "aktor": _json.loads(raa) if raa else None,
                "raa": raa,
            }
        )

    # `chat.read`: proben skal kunne kaldes af både owner og member — ellers
    # kan persistensen ikke måles for en ikke-owner.
    TOOL_CAPABILITIES["_a3_probe_persistens"] = ("chat.read", False)

    @ms.mcp.tool
    def _a3_probe_fangede() -> str:
        """A3: de events recorder-stubben fangede — MED aktøren.

        Recorderen lever i DENNE proces (harness-subprocessen), ikke i
        testprocessen. Uden denne probe kan testen ikke se hvad `publish()`
        faktisk modtog, og så ville den lede i sin egen hukommelse efter data
        der aldrig var der.
        """
        import json as _json

        return _json.dumps({"events": EVENTS}, ensure_ascii=False, default=str)

    TOOL_CAPABILITIES["_a3_probe_fangede"] = ("chat.read", False)

    @ms.mcp.tool
    def _nexus_probe_luk_opgave(side_task_id: str, bevis: str) -> str:
        """Nexus-probe: luk en side task med et bevis — i DENNE proces.

        Målt 2/12-2026: opgaven oprettes i harness-subprocessen (isoleret
        `HOME`), så testprocessen kan ikke lukke den — den peger på den
        levende `~/.jarvis-v2` og får «unknown side_task_id». Proben kalder
        den SAMME `side_tasks.resolve` som workeren bruger, så det der måles
        er husets kontrakt og ikke en genvej skrevet til lejligheden.
        """
        import json as _json

        from core.services import side_tasks

        svar = side_tasks.resolve(
            side_task_id, decision="completed", bevis=bevis, lukket_af="jarvis"
        )
        return _json.dumps(svar, ensure_ascii=False, default=str)

    TOOL_CAPABILITIES["_nexus_probe_luk_opgave"] = ("chat.read", False)

    @ms.mcp.tool
    def _a2_probe_ejerskab() -> str:
        """A2-probe: ejerskabs-opløsningen pr. samtale — og om den SKELNER."""
        import json as _json

        from core.identity.session_access import ejerstempel_tilhoerer_bruger
        from core.services.chat_sessions import get_session_owner, list_chat_sessions

        return _json.dumps(
            {
                # Hvis de to brugere deler arbejdsrum, ville enhver
                # filtreringstest være grøn uden at skelne noget.
                "skelner_brugere": not ejerstempel_tilhoerer_bruger("mikkel", "bjorn"),
                "ejere": {sid: get_session_owner(sid) for sid in SAMTALER},
                "listet_bjorn": sorted(
                    s["id"] for s in list_chat_sessions(user_id="bjorn")
                ),
                "listet_mikkel": sorted(
                    s["id"] for s in list_chat_sessions(user_id="mikkel")
                ),
            },
            ensure_ascii=False,
        )

    TOOL_CAPABILITIES["_a2_probe_ejerskab"] = ("debug.probe", False)

    # --- den ægte app + den ægte middleware ------------------------------
    from starlette.middleware.base import BaseHTTPMiddleware

    from apps.api.jarvis_api.middleware.jarvisx_user_routing import (
        jarvisx_user_routing_middleware,
    )

    app = ms.mcp.http_app(path="/mcp")

    async def _dispatch(request, call_next):
        return await jarvisx_user_routing_middleware(request, call_next)

    app.add_middleware(BaseHTTPMiddleware, dispatch=_dispatch)

    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="error")


if __name__ == "__main__":
    main()
