from __future__ import annotations

import asyncio
import importlib
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

# Poll-cachen i agent_contract_projection maa ikke lække feed mellem tests (samme ejer-id).
# Skal staa FOER modulet importeres; cache-testene saetter selv en TTL.
os.environ.setdefault("JARVIS_FEED_CACHE_TTL_S", "0")

# Ensure repo root is on sys.path for ALL tests at collection time, not
# only those that use the isolated_runtime fixture. Tests that import
# from `core.*` directly at module scope (e.g. test_theater_audit.py
# added 2026-05-08) need this BEFORE pytest imports the test module.
# `conda run` can drop PYTHONPATH, so we can't rely on the env var alone.
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

# ── OS-håndhævet testisolation (bwrap) ──────────────────────────────────────
# Findes en produktionsdatabase på maskinen, re-exec'er vi pytest under et
# bwrap-namespace hvor produktions-state er tomme tmpfs. Det gør den almindelige
# pytest-kørsel — agenternes såvel som min egen — til den isolerede vej; et
# frivilligt shell-script ville ikke være nok. Se core/services/test_isolation.py.
from core.services.test_isolation import ensure_isolated as _ensure_isolated

_ensure_isolated(sys.argv[1:])


# ── Fail-closed DB-værn for hele procestræet (db_core._test_guard_check) ─────
# Flaget arves af børn og børnebørn. Uden det kunne en subprocess der arver den
# rigtige HOME åbne den levende base; med det nægter db_core at åbne den.
os.environ.setdefault("JARVIS_TEST_GUARD", "1")
os.environ.setdefault(
    "JARVIS_TEST_PROD_DB",
    str((Path.home() / ".jarvis-v2" / "state" / "jarvis.db").resolve()),
)


# ── Klasse-identitets-anker for core.services.visible_model ──────────────────
# isolated_runtime reloader core.services.visible_model. importlib.reload()
# re-eksekverer modulet → dets @dataclass-værdiklasser (VisibleModelStreamDone,
# VisibleModelResult, …) bliver NYE klasse-objekter. De tunge konsumenter der
# holder dem — core.services.visible_runs frem for alt (`from
# core.services.visible_model import VisibleModelStreamDone` på modul-niveau) —
# reloades ALDRIG. Efter reload'et bliver visible_runs' interne
# `isinstance(item, VisibleModelStreamDone)` False for en frisk-konstrueret
# stream-done → et gyldigt svar behandles som "intet endeligt resultat" →
# first-pass-provider-error FØR persist-stien → persist_failed-nerven fyrer
# aldrig (test_h5) og visible_runs-adfærdstests bliver ordre-afhængigt flaky.
#
# Vi snapshotter ANKER-klasserne ÉN gang her (ved conftest-load, FØR nogen
# reload) — det er præcis A0, klasserne som de aldrig-reloadede konsumenter
# holder. isolated_runtime gen-installerer dem i det reloadede modul, så
# klasse-identiteten er stabil proces-globalt og isinstance holder.
_VISIBLE_MODEL_ANCHOR_CLASSES: dict[str, type] = {}
try:
    import core.services.visible_model as _anchor_vm  # noqa: E402

    for _anchor_name in (
        "VisibleModelResult",
        "VisibleModelDelta",
        "VisibleModelStreamDone",
        "VisibleModelToolCalls",
        "VisibleModelStreamCancelled",
        "VisibleModelRateLimited",
    ):
        _anchor_obj = getattr(_anchor_vm, _anchor_name, None)
        if isinstance(_anchor_obj, type):
            _VISIBLE_MODEL_ANCHOR_CLASSES[_anchor_name] = _anchor_obj
except Exception:
    _VISIBLE_MODEL_ANCHOR_CLASSES = {}


# ── Klasse-identitets-anker for core.services.visible_runs ───────────────────
# test_visible_runs.py::test_module_imports gør `importlib.reload(visible_runs)`
# (bevidst, for at overflade import-fejl). reload() re-eksekverer modulet ind i
# SAMME modul-__dict__ → dets klasser (PresentationInvariantError, VisibleRun,
# VisibleRunController) bliver NYE objekter, OG modulets funktioner rebindes.
# Downstream-tests der importerede symboler ved collection (fx
# test_visible_runs_presentation_invariant: `from core.services.visible_runs
# import PresentationInvariantError, _assert_presentation_invariant`) holder den
# GAMLE funktion — men funktionen slår `PresentationInvariantError` op i modulets
# __dict__ (func.__globals__), som reload'et netop har erstattet med den NYE
# klasse. `_assert_presentation_invariant` raiser da NEW-klassen mens testen
# `pytest.raises(OLD)` ikke fanger den → ustabile reject-tests alt efter om
# test_visible_runs kørte før dem. BEVIST: test_visible_runs → presentation
# fejler; test_autonomous → presentation passer.
#
# Fix: snapshot ANKER-klasserne (fra første import, FØR nogen reload) og
# gen-installér dem i modul-__dict__ efter HVER test (autouse-fixture nedenfor).
# Idempotent + billig; holder func.__globals__-opslaget stabilt proces-globalt.
_VISIBLE_RUNS_ANCHOR_CLASSES: dict[str, type] = {}
try:
    import core.services.visible_runs as _anchor_vr  # noqa: E402

    for _anchor_name in (
        "PresentationInvariantError",
        "VisibleRun",
        "VisibleRunController",
    ):
        _anchor_obj = getattr(_anchor_vr, _anchor_name, None)
        if isinstance(_anchor_obj, type):
            _VISIBLE_RUNS_ANCHOR_CLASSES[_anchor_name] = _anchor_obj
except Exception:
    _VISIBLE_RUNS_ANCHOR_CLASSES = {}


@pytest.fixture(scope="session")
def _prod_db_shield_path(tmp_path_factory):
    """Én skema-komplet tmp-DB pr. session som ikke-isolerede tests peges mod.

    Skemaet KOPIERES fra den ægte prod-DB (alle tabeller/indekser/triggere, men
    TOMME) — ikke bygget via `init_db()`, som ikke skaber alle prod-tabeller (fx
    `cognitive_decisions`). Kopi = shielden er skema-tro med prod, så en ikke-
    isoleret test der læser/ALTER'er en vilkårlig prod-tabel opfører sig som mod
    prod, bare uden data og uden at røre den ægte DB. init_db() køres bagefter som
    supplement (tabeller der KUN lever i runtime-init, ikke i prod endnu)."""
    import sqlite3
    from core.runtime.config import STATE_DIR as _real_state
    shield = tmp_path_factory.mktemp("prod_db_shield") / "jarvis.db"
    prod = Path(_real_state) / "jarvis.db"
    # 1) Kopiér prods fulde skema (tomt) hvis prod findes.
    if prod.is_file():
        import core.runtime.db_core as _dbcore

        _dbcore._TEST_ALLOW_PROD_SCHEMA_READ = True  # den ENESTE legitime prod-læsning
        try:
            src = sqlite3.connect(f"file:{prod}?mode=ro", uri=True)
            try:
                _rows = src.execute(
                    "SELECT type, name, sql FROM sqlite_master "
                    "WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' "
                    "ORDER BY CASE type WHEN 'table' THEN 0 WHEN 'index' "
                    "THEN 1 ELSE 2 END"
                ).fetchall()
            finally:
                src.close()
            # FTS-skyggetabeller må IKKE kopieres. `CREATE VIRTUAL TABLE` bygger
            # dem selv — men de har type='table' ligesom deres virtuelle tabel,
            # så sorteringen ovenfor lagde dem FØRST. Kopien fejlede da med
            # «fts5: error creating shadow table …_data: table already exists»
            # og den virtuelle tabel blev ALDRIG oprettet. Målt 12/9-2026:
            # `chat_messages_fts` manglede i shielden → `append_chat_message`
            # døde med «no such table: main.chat_messages_fts»
            # (tests/services/test_chat_sessions_id.py). Spring skyggerne over;
            # den virtuelle tabel genskaber dem. Dækker FTS5 og FTS3/4-navnene.
            _shadow: set[str] = set()
            for _t, _n, _s in _rows:
                if _s and _s.lstrip().upper().startswith("CREATE VIRTUAL TABLE"):
                    _shadow |= {
                        f"{_n}_data", f"{_n}_idx", f"{_n}_docsize",
                        f"{_n}_config", f"{_n}_content", f"{_n}_segments",
                        f"{_n}_segdir", f"{_n}_stat",
                    }
            stmts = [s for _t, _n, s in _rows if _n not in _shadow]
            # ÉN transaktion — ellers kører hver DDL i autocommit og får sit
            # eget fsync. Målt 12/9-2026 mod Bjørns 1,98 GB-prod-DB: 564
            # sætninger = 54,49 s, hvilket sprænger pytest-timeout (45 s) og
            # gør at HVER test der rammer den ægte DB fejler i setup (45
            # errors i tre filer). I én transaktion: samme skema, ~0,1 s.
            dst = sqlite3.connect(str(shield), isolation_level=None)
            try:
                dst.execute("BEGIN")
                for sql in stmts:
                    try:
                        dst.execute(sql)
                    except Exception:
                        pass  # dublet/afhængigheds-rækkefølge — skip, aldrig vælt
                dst.execute("COMMIT")
            finally:
                dst.close()
        except Exception:
            pass
        finally:
            _dbcore._TEST_ALLOW_PROD_SCHEMA_READ = False
    # 2) Supplér med init_db() (runtime-only tabeller ikke i prod-skemaet endnu).
    import core.runtime.db_core as db_core
    prev = db_core.DB_PATH
    try:
        db_core.DB_PATH = shield
        from core.runtime.db_schema import init_db
        init_db()
    except Exception:
        pass
    finally:
        db_core.DB_PATH = prev
    return shield


# ── Ingen test maa naa nettet (15/9-2026) ────────────────────────────────
#
# Maalt i to parallelle koersler af hele suiten: tests ringede RIGTIGE
# udbydere op — heartbeat_fallback gennem opencode og nvidia-nim, og ollama
# svarede «429 Too Many Requests». Det bruger kvote i drift, goer suiten
# langsom og goer udfaldet afhaengigt af hvad en udbyder svarer den dag.
#
# Vagten afviser alt der ikke er loopback eller en unix-socket. Koden sluger
# de fleste netvaerksfejl med `except Exception`, saa en afvisning alene ville
# vaere tavs — derfor registreres hvert forsoeg og skrives til sidst.
import os
import socket as _socket

_NET_FORSOEG: list[tuple[str, str]] = []
_ORIG_CONNECT = _socket.socket.connect
_ORIG_CONNECT_EX = _socket.socket.connect_ex


# Model-GENERERING på den lokale Ollama (127.0.0.1:11434). Målt 19/9-2026:
# efterarbejde, indre berigelse og recall hang i sekunder på den, mens den
# indlæste en model, og skrev derefter i den NÆSTE tests database. Blokeres i
# transport-vagten nedenfor — men KUN generering: skill- og tool-routing-
# testene bruger bevidst Ollamas embeddings (hurtige, deterministiske), og de
# faldt da hele porten blev lukket.
_OLLAMA_PORT = 11434
_OLLAMA_GENERERING = ("/api/chat", "/api/generate", "/v1/chat/completions")


def _er_lokal(adresse) -> bool:
    if not isinstance(adresse, tuple) or not adresse:
        return True  # unix-socket (str/bytes) eller ukendt form — ikke nettet
    vaert = str(adresse[0])
    return vaert in ("localhost", "::1", "0.0.0.0") or vaert.startswith("127.")


def _hvem() -> str:
    return os.environ.get("PYTEST_CURRENT_TEST", "(baggrundstraad)").split(" ")[0]


def _net_fil():
    # Under xdist koerer testene i workers, men opsummeringen i hovedprocessen.
    # En faelles fil pr. koersel (id'et arves via miljoeet) samler dem.
    koersel = os.environ.get("JARVIS_TEST_NETVAGT_ID", "")
    if not koersel:
        return None
    import tempfile
    return Path(tempfile.gettempdir()) / f"jarvis-test-netvagt-{koersel}.log"


def _noter(adresse) -> None:
    linje = (_hvem(), f"{adresse[0]}:{adresse[1]}")
    _NET_FORSOEG.append(linje)
    fil = _net_fil()
    if fil is not None:
        try:
            with open(fil, "a", encoding="utf-8") as f:
                f.write(f"{linje[0]}\t{linje[1]}\n")
        except Exception:
            pass


def pytest_configure(config):
    if not os.environ.get("JARVIS_TEST_NETVAGT_ID") and not hasattr(config, "workerinput"):
        import uuid
        os.environ["JARVIS_TEST_NETVAGT_ID"] = uuid.uuid4().hex[:12]


def _vagt_connect(self, adresse):
    if _er_lokal(adresse):
        return _ORIG_CONNECT(self, adresse)
    _noter(adresse)
    raise ConnectionRefusedError(f"test-vagt: ingen test maa naa {adresse[0]}")


def _vagt_connect_ex(self, adresse):
    if _er_lokal(adresse):
        return _ORIG_CONNECT_EX(self, adresse)
    _noter(adresse)
    return 111  # ECONNREFUSED


_socket.socket.connect = _vagt_connect
_socket.socket.connect_ex = _vagt_connect_ex


# ── Transport-vagten (19/9-2026) ───────────────────────────────────────────
# Socket-vagten ovenfor stopper forbindelsen, men først EFTER DNS-opslaget, og
# den talte 112 tests / 2.791 forsøg i fuld kørsel. Næsten alle gik gennem
# urllib (cheap-lanens _http_json, heartbeat-fallback, arko, ollama, infra,
# Copilot) og resten gennem httpx. Her stoppes de i transportlaget — ingen
# DNS, ingen socket — med SAMME fejl som en afvist forbindelse (URLError /
# httpx.ConnectError), så kaldernes fallback-veje opfører sig som i dag.
#
# Lokale adresser går igennem (tests mod egne test-servere). Tests der selv
# stubber urlopen eller bruger en MockTransport, vinder stadig: deres stub
# kalder aldrig de metoder der patches her. Det der stoppes, rapporteres i
# sin egen sektion — så det stadig er synligt HVILKE tests der prøver.
_TRANSPORT_STOPPET: list[tuple[str, str]] = []


def _vaert_er_lokal(vaert: str, port: int | None = None, sti: str = "") -> bool:
    if port == _OLLAMA_PORT and sti.rstrip("/").endswith(_OLLAMA_GENERERING):
        return False
    return _er_lokal((vaert or "localhost", port or 0))


def _noter_transport(vaert: str) -> None:
    linje = (_hvem(), vaert)
    _TRANSPORT_STOPPET.append(linje)
    fil = _net_fil()
    if fil is not None:
        try:
            with open(str(fil) + ".transport", "a", encoding="utf-8") as f:
                f.write(f"{linje[0]}\t{linje[1]}\n")
        except Exception:
            pass


import urllib.error as _urllib_error  # noqa: E402
import urllib.request as _urllib_request  # noqa: E402
from urllib.parse import urlsplit as _urlsplit  # noqa: E402

_ORIG_OPENER_OPEN = _urllib_request.OpenerDirector.open


def _vagt_opener_open(self, fullurl, data=None, timeout=_socket._GLOBAL_DEFAULT_TIMEOUT):
    url = fullurl.full_url if isinstance(fullurl, _urllib_request.Request) else str(fullurl)
    _dele = _urlsplit(url)
    vaert = _dele.hostname or ""
    try:
        _port = _dele.port
    except ValueError:
        _port = None
    if url.startswith(("http://", "https://")) and not _vaert_er_lokal(vaert, _port, _dele.path):
        _noter_transport(vaert)
        raise _urllib_error.URLError(
            ConnectionRefusedError(f"test-vagt: ingen test maa naa {vaert}"))
    return _ORIG_OPENER_OPEN(self, fullurl, data, timeout)


_urllib_request.OpenerDirector.open = _vagt_opener_open

try:
    import httpx as _httpx

    _ORIG_HTTPX = _httpx.HTTPTransport.handle_request
    _ORIG_HTTPX_ASYNC = _httpx.AsyncHTTPTransport.handle_async_request

    def _vagt_httpx(self, request):
        if not _vaert_er_lokal(request.url.host, request.url.port, request.url.path):
            _noter_transport(request.url.host)
            raise _httpx.ConnectError(f"test-vagt: ingen test maa naa {request.url.host}",
                                      request=request)
        return _ORIG_HTTPX(self, request)

    async def _vagt_httpx_async(self, request):
        if not _vaert_er_lokal(request.url.host, request.url.port, request.url.path):
            _noter_transport(request.url.host)
            raise _httpx.ConnectError(f"test-vagt: ingen test maa naa {request.url.host}",
                                      request=request)
        return await _ORIG_HTTPX_ASYNC(self, request)

    _httpx.HTTPTransport.handle_request = _vagt_httpx
    _httpx.AsyncHTTPTransport.handle_async_request = _vagt_httpx_async
except ImportError:  # pragma: no cover
    pass


def pytest_terminal_summary(terminalreporter, config):
    if hasattr(config, "workerinput"):
        return  # kun hovedprocessen samler; en worker ville slette filen foerst
    forsoeg = list(_NET_FORSOEG)
    fil = _net_fil()
    if fil is not None and fil.exists():
        for raekke in fil.read_text(encoding="utf-8").splitlines():
            if "\t" in raekke:
                forsoeg.append(tuple(raekke.split("\t", 1)))
        fil.unlink(missing_ok=True)
    stoppet = list(_TRANSPORT_STOPPET)
    if fil is not None:
        tfil = Path(str(fil) + ".transport")
        if tfil.exists():
            for raekke in tfil.read_text(encoding="utf-8").splitlines():
                if "\t" in raekke:
                    stoppet.append(tuple(raekke.split("\t", 1)))
            tfil.unlink(missing_ok=True)
    if stoppet:
        pr_stop: dict[str, set[str]] = {}
        for node, maal in stoppet:
            pr_stop.setdefault(node, set()).add(maal)
        terminalreporter.section(
            f"test-vagt: {len(pr_stop)} test(s) ville kalde nettet — stoppet i transportlaget "
            "(ingen DNS, ingen socket)")
        for node, maal in sorted(pr_stop.items()):
            terminalreporter.write_line(f"{node} -> {', '.join(sorted(maal))[:200]}")
    if not forsoeg:
        return
    pr_test: dict[str, set[str]] = {}
    for node, maal in forsoeg:
        pr_test.setdefault(node, set()).add(maal)
    terminalreporter.section(f"test-vagt: {len(pr_test)} test(s) forsoegte at naa nettet")
    for node, maal in sorted(pr_test.items()):
        terminalreporter.write_line(f"{node} -> {', '.join(sorted(maal))[:200]}")


@pytest.fixture(autouse=True)
def _g2_test_harness():
    """Markér at G2-referencelaget måles ISOLERET af test-infrastrukturen.

    Kontrakten er FAIL-CLOSED som standard: en principal hvis identitet ingen
    levende runtime-kontekst kan bekræfte får ingen adgang. Det låste
    acceptgrundlag i ``tests/g2/`` konstruerer ``AccessContext`` direkte for at
    måle kontrakten — ikke koblingen — og kræver derfor denne markør. Den
    sættes KUN her; produktionskode har ingen vej til den (se
    ``tests/test_reference_contract_production_entrypoints.py``). Tests der
    bevidst simulerer produktionskonteksten slår den fra med
    ``reference_contract.test_harness(False)``.
    """
    from core.services.reference_contract import test_harness

    with test_harness(True):
        yield


@pytest.fixture(autouse=True)
def _pin_deployment_env_for_tests(monkeypatch):
    """Ingen test må arve maskinens levende deploy-env (§20-sikkerhedsflag).

    Målt 12/9-2026: 29 tests i tre filer (tests/test_agent_step_fase4.py,
    tests/api/test_agent_step_envelope.py, tests/multi_user/test_agent_step_scoping.py)
    fejlede LOKALT men ikke i CI. To lækager fra Bjørns maskine — begge
    «testen arvede maskinens tilstand», ikke kode-fejl:

      1. `JARVISX_HTTPS_REDIRECT=1` (systemd-drop-in + runtime-env). TestClient'ens
         host er "testclient" — ikke loopback — så HttpsRedirectMiddleware 301'ede
         hvert kald til https, og redirect-opfølgningen gav 404. Middleware'ens
         egen beslutning var korrekt; det var testklienten der ikke skulle have
         været redirectet.
      2. `config/runtime.json: jarvisx_auth_required=true`. Middleware'en 401'ede
         hvert kald uden bearer-token. `auth_required()` læser miljøet FØRST og
         config'en bagefter, så et "0" her overtrumfer den levende fil.

    I CI findes hverken env-varen eller runtime.json, så testene er grønne der.
    Dette sikkerhedsnet gør suiten hermetsk — samme familie som
    `_guard_prod_db_path` («ingen test må skrive i den ægte prod-DB»).

    Tests der VIL måle 401'en eller redirect'et sætter selv flaget: deres
    opsætning kører EFTER denne fixture og vinder
    (tests/test_jarvisx_user_routing.py patcher `auth_required`;
    tests/test_api_security.py sætter JARVISX_HTTPS_REDIRECT pr. test).
    """
    monkeypatch.setenv("JARVISX_AUTH_REQUIRED", "0")
    monkeypatch.setenv("JARVISX_HTTPS_REDIRECT", "0")
    # Kryptering: `JARVISX_ENCRYPT_WORKSPACES=1` er sat i DRIFT (verificeret
    #    1/10-2026: env-varen står i serverens miljø — ikke i runtime.json, ikke
    #    i koden).
    #    Uden dette punkt skriver member-workspaces `.enc` i stedet for
    #    plaintext, og enhver test der læser `workspaces/<navn>/MEMORY.md`
    #    fejler med FileNotFoundError: grøn i CI, rød i drift. Målt på to filer
    #    (test_workspace_bootstrap, test_multi_user) — samme familie som
    #    punkterne ovenfor: testen arvede maskinens tilstand.
    #
    #    Tests der VIL måle kryptering sætter selv flaget pr. test
    #    (test_workspace_crypto, test_file_tools_exec, test_workspace_files,
    #    test_workspace_capabilities, test_prompt_relevance_backend) — deres
    #    opsætning kører EFTER denne fixture og vinder.
    monkeypatch.setenv("JARVISX_ENCRYPT_WORKSPACES", "0")
    # 3. `config/runtime.json` bærer maskinens levende flag — bl.a. Fase-4's
    #    `agent_step_*`, `client_turn_*`, `skill_autosurface_*` og
    #    `cache_split_*`. `load_settings()` læser filen hvis den findes, så
    #    «flag default = False»-tests arvede Bjørns config, hvor de står True,
    #    og fejlede på deres egen præmis. Peg på en ikke-eksisterende fil →
    #    `load_settings()` returnerer `RuntimeSettings()`-defaults.
    #
    #    MÅLT 12/9-2026 (fjernet igen for at se om den gjorde skade — den gør
    #    ikke): uden dette punkt fejler 8 tests i fire filer
    #    (test_client_turn_live, test_skill_autosurface, test_agent_step_cache_split,
    #    test_client_turn_absorb) plus tests/faults/test_agent_step_faults.py —
    #    alle med præcis samme signatur: «flag default false» målt mod en config
    #    der har det True. Jeg fandt INGEN test der fejlede PÅ GRUND AF punktet.
    #    Derfor er det tilbage.
    #
    #    BEMÆRK hvad det IKKE løser: tests der med rette forventer en VÆRDI fra
    #    config (fx tests/test_settings.py vil have
    #    `context_compact_threshold_tokens >= 200_000`) fejler uanset — Bjørns
    #    config har 130_000, så det er en config↔test-uenighed, ikke pin'en.
    try:
        import tempfile
        from pathlib import Path as _Path

        import core.runtime.settings as _settings_mod

        # Fast, ikke-eksisterende sti: ingen mappe oprettes pr. test (894 af dem),
        # og `load_settings()` tager altid defaults-grenen.
        _tom = _Path(tempfile.gettempdir()) / "jarvis-test-uden-runtime.json"
        if _tom.exists():
            _tom.unlink()
        monkeypatch.setattr(
            _settings_mod,
            "SETTINGS_FILE",
            _tom,
            raising=False,
        )
    except Exception:
        pass
    yield


@pytest.fixture(autouse=True)
def _isolate_workspace_context_between_tests():
    """Ingen test må arve en tidligere tests bruger-/session-identitet.

    ``workspace_context`` er proces-global ContextVar-state og modulet reloades
    desuden af ``isolated_runtime``. En token fra før reload kan derfor ikke
    nulstille det nye modul. Vi binder den neutrale kontekst ved start og
    rydder igen på det modul, der faktisk er levende ved teardown.
    """
    import core.identity.workspace_context as wsctx

    token = wsctx.set_context(workspace_name="bjorn")
    try:
        yield
    finally:
        current = sys.modules.get("core.identity.workspace_context")
        if current is wsctx:
            try:
                wsctx.reset_context(token)
                return
            except (RuntimeError, ValueError):
                pass
        if current is not None and hasattr(current, "set_context"):
            current.set_context(workspace_name="bjorn")


@pytest.fixture(autouse=True)
def _guard_prod_db_path(request, monkeypatch):
    """Sikkerhedsnet: INGEN test må skrive i den ægte ~/.jarvis-v2/state/jarvis.db."""
    if request.node.get_closest_marker("real_db") is not None:
        import core.runtime.db_core as _dbc

        monkeypatch.setattr(_dbc, "_TEST_ALLOW_PROD_DB", True, raising=False)
        yield
        return
    try:
        import core.runtime.db_core as db_core
        from core.runtime.config import STATE_DIR as _real_state
        real_prod = Path(_real_state) / "jarvis.db"
        if db_core.DB_PATH == real_prod:
            shield = request.getfixturevalue("_prod_db_shield_path")
            monkeypatch.setattr(db_core, "DB_PATH", shield)
    except Exception:
        pass
    yield


@pytest.fixture(autouse=True)
def _afvis_skrivning_til_prod_db(request, monkeypatch):
    """Databaseadgangen selv afviser skrivning til den ægte produktionsbase.

    `_guard_prod_db_path` ovenfor peger `db_core.DB_PATH` mod en shield — men den
    rammer kun den modul-instans der ligger i `sys.modules` i det øjeblik testen
    starter. Et modul der binder `connect` på modul-niveau
    (`from core.runtime.db_core import connect`) holder en FUNKTIONSKOPI fra den
    instans der var importeret dengang; `isolated_runtime` reloader `db_core`, så
    kopien kan pege på en anden `DB_PATH` end den patch'ede.

    Målt 4/11-2026: 154 moduler i `core/` binder `connect` sådan (57 fra
    `db_core`, 97 fra `db`). `db_cadence_journal.py` gjorde det samme, og under
    arbejdet med den landede 121 rækker i den levende base mens hele suiten var
    grøn. Fejlen blev først synlig fordi jeg tilfældigt kiggede i tabellen — ikke
    fordi noget målte den.

    Denne vagt måler ikke VEJEN men PORTEN: `db_core` kalder `sqlite3.connect` som
    attribut-opslag (`sqlite3.connect(DB_PATH, …)`), så en patch her rammer enhver
    kalder — bundet reference, literal sti eller en ny modul-instans. Læseadgang
    slippes igennem (`mode=ro`), fordi `_prod_db_shield_path` kopierer prods skema
    derfra; et værn der også blokerede læsning ville tvinge shielden til at gætte
    skemaet.

    `@pytest.mark.real_db` slipper igennem, som for de øvrige DB-værn.
    """
    if request.node.get_closest_marker("real_db") is not None:
        import core.runtime.db_core as _dbc

        monkeypatch.setattr(_dbc, "_TEST_ALLOW_PROD_DB", True, raising=False)
        yield
        return
    try:
        from core.runtime.config import STATE_DIR as _real_state
        _prod_sti = (Path(_real_state) / "jarvis.db").resolve()
    except Exception:
        yield
        return

    import sqlite3 as _sqlite3

    _oprindelig_connect = _sqlite3.connect

    def _vagt_connect(database, *args, **kwargs):
        _tekst = str(database)
        if "mode=ro" not in _tekst:
            _sti_tekst = (
                _tekst[len("file:"):].split("?", 1)[0]
                if _tekst.startswith("file:")
                else _tekst
            )
            try:
                _loest = Path(_sti_tekst).resolve()
            except Exception:
                _loest = None
            if _loest is not None and _loest == _prod_sti:
                raise AssertionError(
                    "test-vagt: testen åbnede den ÆGTE produktionsdatabase "
                    f"({_prod_sti}) til SKRIVNING. `_guard_prod_db_path` peger "
                    "DB_PATH mod en shield, men en modul-bundet `connect` "
                    "(`from core.runtime.db_core import connect`) holder en kopi "
                    "fra en ældre modul-instans og rammer derfor prod. Importér "
                    "`connect` LAZY inde i funktionen — eller markér testen "
                    "@pytest.mark.real_db hvis den bevidst må røre den ægte base."
                )
        return _oprindelig_connect(database, *args, **kwargs)

    monkeypatch.setattr(_sqlite3, "connect", _vagt_connect)
    yield


@pytest.fixture(scope="session")
def _prod_home_shield_dir(tmp_path_factory):
    """Én tmp-mappe pr. session som `shared/` og `workspaces/` peges mod."""
    return tmp_path_factory.mktemp("prod_home_shield")


@pytest.fixture(autouse=True)
def _guard_prod_shared_dir(request, monkeypatch, _prod_home_shield_dir):
    """INGEN test må skrive i den ægte ~/.jarvis-v2/shared/.

    `state_store` fik sit værn 17/9 efter `in_flight_runs.json`-hændelsen, men
    `shared_dir()` har aldrig haft et. Målt 25/9-2026: 23 moduler skriver dér
    — 12 via `shared_dir() / _STORAGE_REL`, 11 via en literal sti — og fem mere
    via `workspace_dir()`. `tests/test_body_memory.py` og
    `tests/test_dreaming_session.py` ramte begge produktionsfilen.

    Værnet patcher `workspace_paths._jarvis_home` — den ene resolver
    `shared_dir()` og `workspace_dir()` læser. Funktionen respekterer stadig en
    eksplicit `JARVIS_HOME` i env, så tests der sætter den selv vinder.
    `core.runtime.config` (config/, state/, logs/) er urørt, og env'en
    forfalskes IKKE, så børneprocesser ikke arver en pegning der ser ægte ud
    (config læser nu JARVIS_HOME ved import, så en sat variabel ville flytte
    hele hjemmet for et barn der blot arvede den).

    `@pytest.mark.real_home` slipper igennem, som `real_db` og `real_state` gør.
    """
    if request.node.get_closest_marker("real_home") is not None:
        yield
        return
    from core.runtime import workspace_paths

    _shield = Path(_prod_home_shield_dir)

    def _shielded_jarvis_home():
        raa = os.environ.get("JARVIS_HOME")
        return Path(raa) if raa else _shield

    monkeypatch.setattr(workspace_paths, "_jarvis_home", _shielded_jarvis_home)
    _ri = sys.modules.get("core.services.repo_index")
    if _ri is not None and hasattr(_ri, "_jarvis_home"):
        monkeypatch.setattr(_ri, "_jarvis_home", _shielded_jarvis_home)
    yield


@pytest.fixture()
def _prod_state_shield_dir(tmp_path):
    """Én tmp-mappe pr. TEST som `state_store`s JSON-filer peges mod.

    Var session-scoped indtil 8/12-2026. Det gav ÉN delt mappe for hele
    suiten, saa et mandat skrevet af én test var aktiv i alle foelgende tests:
    `session_mandates.json` ligger i `state_store` og blev derfor laest paa
    tvaers af testfiler. En unik session i den enkelte test var ikke nok
    isolation — lageret selv var delt. Per-test er den eneste grad der ikke
    kan laekke, og den daekker ALLE state-filer, ikke kun mandaterne.
    """
    #: Mappen skal FINDES (ellers FileNotFoundError i stedet for isolation),
    #: men den maa ikke ligge INDE i `tmp_path`: file_watch overvaager
    #: `tmp_path` og talte den som en ekstra aendring (maalt 9/12-2026).
    sti = tmp_path.parent / f"{tmp_path.name}-state" / "prod_state_shield"
    sti.mkdir(parents=True, exist_ok=True)
    return sti


@pytest.fixture(autouse=True)
def _guard_prod_state_dir(request, monkeypatch, _prod_state_shield_dir):
    """INGEN test må skrive i de ægte ~/.jarvis-v2/state/*.json.

    Databasen har haft sit værn længe; JSON-state havde intet, og det blev
    dyrt 17/9-2026. `in_flight_runs.json` i produktionen stod fuld af
    test-fikstur — `visible-cap-*`, `session-smoke`, `visible-loop-not-blocked`
    — fordi enhver test der kaldte `mark_started` skrev direkte i den ægte fil.

    Så længe journalen kun blev LÆST var det rod. Med den varige genoptagelse
    er den en KØ: dispatcheren tog to af fikstur-posterne ved næste genstart og
    kørte dem som ægte synlige ture med beskeden «hej» — den ene på den betalte
    lane. Testdata blev til rigtige kald.

    `@pytest.mark.real_state` slipper igennem, som `real_db` gør for DB'en.
    """
    if request.node.get_closest_marker("real_state") is not None:
        yield
        return
    try:
        from core.runtime import state_store
        monkeypatch.setattr(state_store, "_STATE_DIR", Path(_prod_state_shield_dir))
    except Exception:
        pass
    yield


@pytest.fixture(scope="session")
def _bash_daemon_shield_dir(tmp_path_factory):
    """Tom tmp-mappe som bash_session-daemonens pid-fil peges mod."""
    return tmp_path_factory.mktemp("bash_daemon_shield")


@pytest.fixture(autouse=True)
def _guard_bash_session_daemon(request, monkeypatch, _bash_daemon_shield_dir):
    """Lukker panelets vej ind til den ægte bash_session-daemon.

    `bash_session._STATE_DIR` beregnes ved import som
    `Path.home()/".jarvis-v2"/"state"` og læser ALDRIG `JARVIS_HOME`. Værnene
    for `shared/` og for `state/*.json` rammer den derfor ikke: pid-filen,
    soklen og låsen peger på produktionen uanset hvad en test sætter.

    Det blev farligt 26/9-2026, da baggrundsjob-panelet fik en kilde der
    spørger daemonen om åbne sessioner. To ting gør den sti giftig i en test:
    `_ensure_daemon_running()` STARTER en daemon når der ikke er nogen, og
    ENHVER forespørgsel — også `list` — nulstiller dens inaktivitets-ur, som
    selv-nedlukningen efter en time hænger på. En test der kaldte
    `background_jobs.liste()` kunne altså både starte en shell-daemon på
    maskinen og bagefter forhindre den i at lukke ned igen.

    Værnet peger pid-filen mod en tom mappe: `_read_daemon_pid()` svarer None,
    og kaldere der spørger FØR de laver IPC — som `_lokale_shell_sessioner` —
    stopper dér. Verificeret 26/9-2026: med pid-filen fjernet startede
    `test_background_jobs*` og `test_conftest_vaern` ingen daemon.

    **Det er ikke et totalt værn, og det skal ikke læses som ét.**
    `_ensure_daemon_running()` pinger `_SOCKET_PATH` FØRST, og soklen er ikke
    skærmet. En test der kalder `_exec_bash_session_run` eller `_open` vil
    derfor stadig ramme — eller starte — en ægte daemon. At skærme soklen ville
    gøre det værre: så ville den spawne en daemon på tmp-soklen i stedet.
    Den fulde afskærmning er at lade `_ensure_daemon_running` svare False, og
    den koster at `test_bash_session*` skal markeres; de bruger i dag `_Session`
    direkte og rører ikke daemonen, så regningen er lille men ikke nul.

    `tests/test_bash_session_selvhelbredelse.py` sætter selv `_PID_PATH` pr.
    test og overskriver værnet, hvilket er meningen.

    `@pytest.mark.real_bash_daemon` slipper igennem, som `real_home` og
    `real_state` gør.
    """
    if request.node.get_closest_marker("real_bash_daemon") is not None:
        yield
        return
    try:
        from core.tools import bash_session
        monkeypatch.setattr(
            bash_session, "_PID_PATH",
            Path(_bash_daemon_shield_dir) / "findes-ikke.pid", raising=False)
    except Exception:
        pass
    yield


@pytest.fixture(autouse=True)
def _restore_visible_runs_anchor_classes():
    """Gen-installér visible_runs' ANKER-klasser efter hver test (se blok ovenfor).

    Fanger den destruktive `importlib.reload(visible_runs)` i test_visible_runs.py,
    så en efterfølgende test der holder GAMLE symboler (PresentationInvariantError
    m.fl.) igen ser samme klasse-objekt som modulets funktioner raiser.
    """
    yield
    if not _VISIBLE_RUNS_ANCHOR_CLASSES:
        return
    _vr_mod = sys.modules.get("core.services.visible_runs")
    if _vr_mod is None:
        return
    for _cls_name, _obj in _VISIBLE_RUNS_ANCHOR_CLASSES.items():
        try:
            if getattr(_vr_mod, _cls_name, None) is not _obj:
                setattr(_vr_mod, _cls_name, _obj)
        except Exception:
            pass


import time as _time_modul  # noqa: E402

_ECHTE_MONOTONIC = _time_modul.monotonic


def _vent_paa_nye_traade(foer: set[object]) -> tuple[float, list[object]]:
    """Drain test-started threads, including descendants created while joining."""
    import threading

    start = _ECHTE_MONOTONIC()
    frist = start + float(os.environ.get("JARVIS_TEST_TRAADVENT_S", "3.0"))
    while True:
        nye = [
            t for t in threading.enumerate()
            if t not in foer and t is not threading.current_thread() and t.is_alive()
        ]
        if not nye:
            break
        for t in nye:
            rest = frist - _ECHTE_MONOTONIC()
            if rest <= 0:
                return _ECHTE_MONOTONIC() - start, nye
            t.join(timeout=rest)
        if _ECHTE_MONOTONIC() >= frist:
            break
    stadig = [
        t for t in threading.enumerate()
        if t not in foer and t is not threading.current_thread() and t.is_alive()
    ]
    return _ECHTE_MONOTONIC() - start, stadig


@pytest.fixture(autouse=True)
def _vent_paa_testens_egne_traade(monkeypatch):
    """Lad testens egne baggrundstråde skrive færdigt i testens EGEN database.

    Forbindelses-poolen (db_core.connect) peger automatisk om når DB_PATH
    skifter — det er det der gør isolated_runtime mulig. Men det betyder også
    at en fire-and-forget-tråd der overlever sin test, skriver i den NÆSTE
    tests database. Målt 19/9-2026 i fuld kørsel: test_ledger_canary fik
    «database is locked», og test_visible_runs_open_loop_materialization fandt
    2 open-loop-signaler hvor den selv skrev 1 — begge grønne alene.

    Her ventes op til 3 s (samlet) på tråde testen selv startede. Langlivede
    løkker der aldrig slutter, springes over når budgettet er brugt; de er
    dæmoner og dør med processen. Transport-vagten ovenfor får LLM-kald til
    at fejle med det samme, så de fleste tråde er færdige på millisekunder.
    """
    import threading
    foer = set(threading.enumerate())
    yield
    # Afhængigheden af monkeypatch er bevidst: denne teardown skal køre FØR
    # testens stubs rulles tilbage, så en sen tråd ikke pludselig rammer drift.
    _ = monkeypatch
    ventet, stadig = _vent_paa_nye_traade(foer)
    _log = os.environ.get("JARVIS_TEST_TRAADLOG")
    if _log:
        with open(_log + ".tid", "a", encoding="utf-8") as f:
            f.write(f"{ventet:.2f}\t{_hvem()}\n")
        with open(_log, "a", encoding="utf-8") as f:
            for t in stadig:
                f.write(f"{t.name}\t{getattr(getattr(t, '_target', None), '__qualname__', '?')}\n")
                if os.environ.get("JARVIS_TEST_TRAADSTAK"):
                    import sys as _sys
                    import traceback as _tb
                    fr = _sys._current_frames().get(t.ident)
                    if fr is not None:
                        f.write("".join(_tb.format_stack(fr)[-22:-8]) + "\n")


@pytest.fixture(autouse=True)
def _luk_r2_5_haandhaevelsen():
    """Ingen test må arve en åben R2.5-blok (19/9-2026).

    Håndhævelsen er modul-tilstand i processen: en test der får R2.5 til at
    blokere, ville ellers få en senere tests edit_file/bash afvist."""
    yield
    try:
        from core.services.r2_5_haandhaevelse import nulstil
        nulstil()
    except Exception:
        pass


@pytest.fixture(autouse=True)
def _ensure_current_event_loop():
    """Guarantee ``asyncio.get_event_loop()`` works in every (sync) test.

    pytest-asyncio (strict mode) creates a fresh function-scoped event loop
    for each ``@pytest.mark.asyncio`` test and, on teardown, closes it and
    leaves the thread-local current-loop set to None/closed. A *sync* test
    that runs afterwards and calls ``asyncio.get_event_loop()`` (e.g. the
    ``_run`` helpers in tests/test_central_*_route.py) then blows up with
    ``RuntimeError: There is no current event loop in thread 'MainThread'``.

    That is pure cross-test global-state leakage: the affected tests pass in
    isolation and only fail when an async test ran before them in the same
    process. This autouse fixture repairs the invariant before each test by
    ensuring a live, open current event loop exists — creating and installing
    a fresh one if the current loop is missing or was closed. It does not run
    or own the loop; it only restores the default-loop contract that
    ``get_event_loop()``-style call sites rely on.
    """
    try:
        loop = asyncio.get_event_loop_policy().get_event_loop()
        if loop.is_closed():
            raise RuntimeError("closed")
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    yield


@pytest.fixture(autouse=True)
def _reset_ensure_once_cache():
    """Tøm _ENSURED_TABLES cache før hver test.

    Cachen lever module-level i core.runtime.db_core (efter 2026-05-15
    split). Cache-key er (func_name, conn_db_id). For :memory: connections
    er conn_db_id = "memory:{id(conn)}" — CPython genbruger memory addresses
    efter GC, så to sekventielle tests kan ramme samme cache-key og
    fejle silent (anden test får cache-hit, tabel oprettes ikke).

    Denne autouse-fixture invaliderer cachen før hver test for at undgå
    race condition. Pre-2026-05-15 var cachen i db.py og blev tømt af
    conftest's reload-liste.
    """
    try:
        from core.runtime.db_core import invalidate_ensure_once_cache
        invalidate_ensure_once_cache()
    except ImportError:
        pass

    # 2026-05-17: efter perf-fix returnerer get_timed_runtime_surface samme
    # objekt på hver cache-hit (ingen per-read deepcopy). _TIMED_CACHE er
    # module-level state der ellers lækker mellem tests — clear før hver.
    try:
        from core.services.runtime_surface_cache import _TIMED_CACHE
        _TIMED_CACHE.clear()
    except ImportError:
        pass

    # 2026-09-15: build_cognitive_frame fik en 45 s cache i 9590482b6. En test
    # der monkeypatcher en carry-flade og bygger frame'en, fik ellers den
    # FORRIGE tests frame — maalt i test_cognitive_conductor (7 roede) og
    # test_emotional_memory_integration (roed i hver parallel koersel). Kun
    # hvis modulet allerede er indlaest, saa fixturen ikke importerer det.
    _rcc = sys.modules.get("core.services.runtime_cognitive_conductor")
    if _rcc is not None:
        getattr(_rcc, "_FRAME_CACHE", {}).clear()

    # 2026-07-07: core.services.emotion_concepts holder ÉT proces-globalt
    # register af aktive emotion-koncepter (_active) + akkumuleret residue
    # (_expired_residue) + trigger-throttle (_last_trigger_at). Modulet
    # reloades ALDRIG af isolated_runtime, så koncepter som én test aktiverer
    # (direkte via activate/trigger, eller indirekte via approval_feedback-
    # subscriber, cognitive-episode-triggers, osv.) overlever ind i næste test.
    #
    # get_lag1_influence_deltas() blander disse aktive koncepter ind i Lag-1-
    # akserne (confidence/curiosity/frustration/fatigue). En efterfølgende test
    # der forventer sin egen rene emotional_baseline (fx
    # test_affective_meta_state: fatigue skal være 0.1) får i stedet baseline +
    # lækket delta (fatigue → 0.07 pga. et lækket 'warmth'-koncept med
    # fatigue -0.03). Rammer også de tunge DB-tests længere nede i suiten via
    # samme delte modul-state. Nulstil registret før hver test.
    try:
        from core.services import emotion_concepts as _ec
        if hasattr(_ec, "_lock"):
            with _ec._lock:  # type: ignore[attr-defined]
                _ec._active.clear()  # type: ignore[attr-defined]
                for _ax in _ec._expired_residue:  # type: ignore[attr-defined]
                    _ec._expired_residue[_ax] = 0.0  # type: ignore[attr-defined]
                _ec._last_trigger_at.clear()  # type: ignore[attr-defined]
        else:
            _ec._active.clear()  # type: ignore[attr-defined]
    except (ImportError, AttributeError):
        pass


@pytest.fixture(autouse=True)
def _bypass_timed_surface_cache(request, monkeypatch):
    """Omgå den proces-globale timed-surface-cache i tests (undtagen dens egen test).

    2026-07-07: ORDRE-AFHÆNGIG FLAKY
    (test_visible_runs_open_loop_materialization::…downstream_tracking).
    `build_runtime_open_loop_signal_surface` m.fl. cacher deres resultat i
    core.services.runtime_surface_cache._TIMED_CACHE (60s TTL, key=(navn,limit),
    UDEN DB-identitet). Baggrunds-daemons der er varmet af en TIDLIGERE test (fx
    test_visible_runs_loop_not_blocked's ægte _stream_visible_run) BLIVER ved med
    at køre og skrive TOMME surfaces (bygget mod deres egen tomme DB) ind i
    _TIMED_CACHE — også EFTER test-start-clear'en OG efter isolated_runtime's
    pre-yield-clear, MENS denne tests krop kører. Den efterfølgende surface-læsning
    rammer da den cachede tomme surface → open-loop-signalet er usynligt →
    lifecycle-extractoren giver 0 → `assert len(lifecycle) == 2` fejler. Ren
    test-start-clear kan ikke vinde løbet mod en levende baggrunds-tråd.

    Fix: gør `get_timed_runtime_surface(key, ttl, builder)` til en ren
    passthrough (`builder()`) under tests → cachen konsulteres aldrig, så en
    forurenet cache-post kan ikke lække ind. Produktions-adfærd er uændret; kun
    test-processen påvirkes. `test_runtime_surface_cache.py` tester cachen
    eksplicit og springes over her, så dens kontrakt-tests består.

    Rent test-side; ingen runtime-fil røres.
    """
    # Tests der bevidst VERIFICERER at den tidsbegrænsede cache collapser gentagne
    # builds må IKKE få cachen no-op'et (ellers bygger de N gange og fejler assert).
    _fspath = str(getattr(request.node, "fspath", ""))
    if ("test_runtime_surface_cache" in _fspath
            or "test_cognitive_architecture_surface" in _fspath):
        yield
        return
    try:
        import core.services.runtime_surface_cache as _rsc

        # get_timed_runtime_surface læser/skriver modulets _TIMED_CACHE-dict via
        # `.get()`/`[]=`. Alle surface-builder-moduler importerer FUNKTIONEN ved
        # navn (`from … import get_timed_runtime_surface`), så det er upålideligt
        # at monkeypatche selve funktionen (den er kopieret ind i N moduler).
        # I stedet erstatter vi _TIMED_CACHE med en dict hvis reads ALTID misser
        # og writes er no-ops → funktionen kalder altid builder() (frisk DB-læs),
        # uanset hvilken baggrunds-tråd der forsøger at forurene cachen. Samme
        # _TIMED_CACHE-objekt bruges af funktionen (modul-global lookup), så
        # dette rammer alle call-sites. Genskabes efter testen (monkeypatch).
        class _NoTimedCache(dict):
            def get(self, *_a, **_k):  # noqa: ANN001, ANN002, ANN003
                return None

            def __getitem__(self, _k):  # noqa: ANN001
                raise KeyError(_k)

            def __setitem__(self, _k, _v):  # noqa: ANN001
                return None

        monkeypatch.setattr(_rsc, "_TIMED_CACHE", _NoTimedCache(), raising=False)
    except Exception:
        pass
    yield


@pytest.fixture(autouse=True)
def _neutralize_inner_voice_shadow_llm(monkeypatch):
    """Gør inner_voice_shadow's LLM-kald fail-fast i tests (ingen ægte netværk).

    2026-07-07: ORDRE-AFHÆNGIG FLAKY (test_autonomous_visible_runs
    ::…_interrupted…): den autonome run's fake `_stream_visible_run` kalder det
    ÆGTE `set_last_visible_run_outcome` → `write_private_terminal_layers` →
    `private_inner_note._private_summary` → `inner_voice_shadow.
    generate_private_summary_via_llm`. Den spawner en tråd der kører det ÆGTE
    `_call_llm` (→ `execute_cheap_lane_via_pool`, RIGTIGT provider-HTTP-kald) og
    `thread.join(timeout=5s)`. Kørt ALENE fejler cheap-lane-poolen hurtigt
    (ingen varm provider) → summary falder straks tilbage. Men efter en test der
    har VARMET provider-poolen (fx test_visible_runs_loop_not_blocked, der driver
    det ægte _stream_visible_run) laver `_call_llm` et RIGTIGT netværkskald der
    tager de fulde ~5s pr. kald × flere private-lag-summaries → runnet passerer
    ALDRIG sit finally (interrupted-publish) inden testens 2s-deadline → nerven
    mangler. BEVIST via faulthandler: den autonome tråd stod i
    inner_voice_shadow.generate_appraisal → threading.join → _wait_for_tstate_lock.

    Fix: stub `_call_llm` til et øjeblikkeligt fejl-svar. Modulets egen kontrakt
    (fail → template_fallback) er intakt, og de dedikerede inner_voice_shadow-
    tests (test_inner_voice_shadow.py m.fl.) sætter deres EGEN `_call_llm` i
    test-kroppen, der kører EFTER denne autouse-fixture → deres patch vinder.
    Rent test-side; ingen runtime-fil røres.
    """
    try:
        import core.services.inner_voice_shadow as _ivs

        def _fast_fail_llm(prompt):  # noqa: ANN001
            return {
                "output": None,
                "provider": None,
                "model": None,
                "latency_ms": 0,
                "error": "test-neutralized",
            }

        monkeypatch.setattr(_ivs, "_call_llm", _fast_fail_llm, raising=False)
    except Exception:
        pass
    yield


@pytest.fixture()
def isolated_runtime(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    import os

    repo_root = Path(__file__).resolve().parents[1]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    monkeypatch.chdir(repo_root)

    _prev_home = os.environ.get("HOME")
    _prev_ws = os.environ.get("JARVIS_WORKSPACES_DIR")

    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("JARVIS_WORKSPACES_DIR", str(tmp_path / "workspaces"))

    module_names = [
        "core.runtime.config",
        "core.runtime.settings",
        # runtime_json_io binds SETTINGS_FILE/CONFIG_DIR at import time. If it is
        # not reloaded after HOME is repointed at tmp_path, its writer targets the
        # REAL ~/.jarvis-v2/config/runtime.json while load_settings() reads the tmp
        # copy — settings writes silently escape isolation (and pollute the real
        # config). Reload it right after config so writes land in the tmp config.
        "core.runtime.runtime_json_io",
        # secrets binder `SETTINGS_FILE` via `from core.runtime.config import
        # SETTINGS_FILE` ved import-tid. Uden reload (efter config ovenfor) peger
        # `secrets.SETTINGS_FILE` stadig på den ÆGTE ~/.jarvis-v2/config/runtime.json,
        # så `read_runtime_key(...)` læser rigtige secrets ind i isolerede tests
        # (import-rækkefølge-afhængigt) — fx blev huggingface_token synlig og gjorde
        # HF-slottet "ready" i cheap-lane-tests der asserter en eksakt provider-liste.
        "core.runtime.secrets",
        # db_core skal reloades FØR db, fordi db re-eksporterer fra db_core
        # og _ENSURED_TABLES cache lever i db_core (efter 2026-05-15 split).
        # Uden dette overlever cache-entries mellem tests og forurener
        # downstream tests (fx test_subscriber_ignores_unrelated_events).
        "core.runtime.db_core",
        "core.runtime.db",
        "core.runtime.bootstrap",
        "core.auth.profiles",
        "core.auth.copilot_oauth",
        "core.auth.openai_oauth",
        "core.runtime.provider_router",
        "core.identity.workspace_bootstrap",
        "core.identity.visible_identity",
        "core.tools.workspace_capabilities",
        # prompt_support_signals does `from core.runtime.db import
        # list_runtime_goal_signals, list_runtime_world_model_signals, ...` AT
        # MODULE LEVEL. When isolated_runtime reloads core.runtime.db under the
        # tmp HOME, prompt_support_signals keeps its STALE db-func references
        # bound to whatever db module a *previous* test reloaded — so its
        # list_runtime_goal_signals() reads an earlier tmp/real DB, not the one
        # the test inserted its goal signal into. The "Goal support signal:"
        # block then never appears (test_world_model_prompt_bridge:
        # test_visible_input_includes_small_subordinate_goal_support_block).
        # prompt_contract re-imports these names FROM prompt_support_signals, so
        # this must be reloaded AFTER core.runtime.db and BEFORE prompt_contract.
        "core.services.prompt_support_signals",
        "core.services.prompt_contract",
        # Boy-scout split (2026-07-07): visible_model was split into a facade +
        # sibling submodules. Mutable module-level state that HEAD kept in the
        # single module now lives in _adapters (_GITHUB_VISIBLE_COOLDOWN_UNTIL /
        # _READINESS_PROBE_CACHE). HEAD's isolated_runtime reset that state every
        # test by reloading visible_model (its `X = {}` re-ran). After the split
        # those dicts live in the never-reloaded _adapters module → cross-test
        # cooldown/probe pollution (test_github_visible_execution_readiness_shows_
        # cooldown flips flaky by order). Reload _adapters FIRST so its state
        # resets; the facade reload below then re-imports the fresh objects.
        # IMPORTANT: do NOT reload visible_model_types — its @dataclass value
        # classes are the process-global isinstance anchor (see top of file); a
        # fresh _adapters re-imports the SAME (unreloaded) value classes, so
        # class identity stays stable across the module boundary.
        "core.services.visible_model_adapters",
        "core.services.visible_model",
        "core.services.cheap_provider_runtime",
        "core.services.heartbeat_runtime",
        "core.services.candidate_tracking",
        "core.services.non_visible_lane_execution",
        "core.services.reflection_signal_tracking",
        "core.services.temporal_recurrence_signal_tracking",
        "core.services.witness_signal_tracking",
        "core.services.open_loop_signal_tracking",
        "core.services.internal_opposition_signal_tracking",
        "core.services.self_review_signal_tracking",
        "core.services.self_review_record_tracking",
        "core.services.self_review_run_tracking",
        "core.services.self_review_outcome_tracking",
        "core.services.self_review_cadence_signal_tracking",
        "core.services.dream_hypothesis_signal_tracking",
        "core.services.dream_adoption_candidate_tracking",
        "core.services.dream_influence_proposal_tracking",
        "core.services.self_authored_prompt_proposal_tracking",
        "core.services.user_understanding_signal_tracking",
        "core.services.remembered_fact_signal_tracking",
        "core.services.private_inner_note_signal_tracking",
        "core.services.private_initiative_tension_signal_tracking",
        "core.services.private_inner_interplay_signal_tracking",
        "core.services.private_state_snapshot_tracking",
        "core.services.diary_synthesis_signal_tracking",
        "core.services.private_temporal_curiosity_state_tracking",
        "core.services.inner_visible_support_signal_tracking",
        "core.services.regulation_homeostasis_signal_tracking",
        "core.services.relation_state_signal_tracking",
        "core.services.relation_continuity_signal_tracking",
        "core.services.meaning_significance_signal_tracking",
        "core.services.temperament_tendency_signal_tracking",
        "core.services.self_narrative_continuity_signal_tracking",
        "core.services.metabolism_state_signal_tracking",
        "core.services.release_marker_signal_tracking",
        "core.services.consolidation_target_signal_tracking",
        "core.services.selective_forgetting_candidate_tracking",
        "core.services.attachment_topology_signal_tracking",
        "core.services.loyalty_gradient_signal_tracking",
        "core.services.autonomy_pressure_signal_tracking",
        "core.services.proactive_loop_lifecycle_tracking",
        "core.services.proactive_question_gate_tracking",
        "core.services.tiny_webchat_execution_pilot",
        "core.services.self_narrative_self_model_review_bridge",
        "core.services.executive_contradiction_signal_tracking",
        "core.services.private_temporal_promotion_signal_tracking",
        "core.services.chronicle_consolidation_signal_tracking",
        "core.services.chronicle_consolidation_brief_tracking",
        "core.services.chronicle_consolidation_proposal_tracking",
        "core.services.emergent_signal_tracking",
        "core.services.user_md_update_proposal_tracking",
        "core.services.memory_md_update_proposal_tracking",
        "core.services.selfhood_proposal_tracking",
        "core.services.open_loop_closure_proposal_tracking",
        "core.services.internal_cadence",
        "core.services.embodied_state",
        "core.services.affective_meta_state",
        "core.services.experiential_runtime_context",
        "core.services.epistemic_runtime_state",
        "core.services.subagent_ecology",
        "core.services.council_runtime",
        "core.services.adaptive_planner_runtime",
        "core.services.adaptive_reasoning_runtime",
        "core.services.guided_learning_runtime",
        "core.services.adaptive_learning_runtime",
        "core.services.dream_influence_runtime",
        "core.services.self_system_code_awareness",
        "core.services.bounded_repo_tools_runtime",
        "core.services.bounded_action_continuity_runtime",
        "core.services.bounded_mutation_intent_runtime",
        "core.services.tool_intent_approval_runtime",
        "core.services.tool_intent_runtime",
        "core.services.loop_runtime",
        "core.services.idle_consolidation",
        "core.services.dream_articulation",
        "core.services.prompt_evolution_runtime",
        "core.services.self_critique_runtime",
        "core.services.creative_journal_runtime",
        "core.services.finitude_runtime",
        "core.services.dream_distillation_daemon",
        "core.services.unconscious_temperature_field",
        "core.services.runtime_self_model",
        # runtime_candidates imports list_runtime_contract_candidates &
        # friends BY NAME from core.runtime.db at module import. When
        # isolated_runtime reloads core.runtime.db under the tmp HOME,
        # runtime_candidates keeps its STALE references bound to whatever db
        # module a *previous* test reloaded — so its connect()/DB_PATH point
        # at an earlier tmp DB with leftover candidate rows. The freshly
        # inserted candidate then never surfaces (list returns stale rows,
        # workflow["items"] is empty → IndexError in
        # test_candidate_apply_readiness). Reload both contract modules so
        # they rebind to the just-reloaded db. Must come AFTER core.runtime.db
        # and BEFORE mission_control (which imports build_runtime_contract_state).
        "core.identity.runtime_candidates",
        "core.identity.runtime_contract",
        # candidate_workflow gør `from core.runtime.db import
        # get_runtime_contract_candidate, ...` PÅ MODUL-NIVEAU. Uden reload
        # holder den STALE db-referencer bundet til en tidligere test's
        # db-reload → apply/approve_runtime_contract_candidate læser en anden
        # DB end testens insert (via db) → "Runtime contract candidate not
        # found" i test_canonical_self_candidate_apply i fuld suite. Samme
        # stale-binding-familie som runtime_candidates ovenfor. Reload EFTER db.
        "core.identity.candidate_workflow",
        "apps.api.jarvis_api.routes.mission_control",
        "core.identity.users",
        "core.identity.workspace_context",
        "core.identity.user_attribution_migrations",
    ]
    # 2026-07-07: CLASS-IDENTITY-LÆK fra reload af core.services.visible_model
    # (den flaky "Visible model stream completed without final result"-familie).
    #
    # Reload-listen indeholder core.services.visible_model. importlib.reload()
    # RE-EKSEKVERER modulet → dets @dataclass-værdiklasser (VisibleModelStreamDone,
    # VisibleModelResult, VisibleModelToolCalls, …) bliver NYE klasse-objekter.
    # Men de tunge konsumenter der holder dem — core.services.visible_runs frem for
    # alt (`from core.services.visible_model import VisibleModelStreamDone` på
    # modul-niveau, linje 193-204) — reloades ALDRIG. Efter reload'et peger
    # visible_runs' `VisibleModelStreamDone` på DEN GAMLE klasse, mens en test der
    # importerer klassen frisk (fx test_streaming_observability_nerves,
    # test_visible_runs_loop_not_blocked) får DEN NYE. visible_runs' interne
    # `isinstance(item, VisibleModelStreamDone)` (visible_runs.py:1316) bliver da
    # False for en frisk-konstrueret stream-done → runnet behandler et gyldigt
    # svar som "intet endeligt resultat" → first-pass-provider-error FØR persist-
    # stien → persist_failed-nerven fyrer aldrig (test_h5) og de øvrige
    # visible_runs-adfærdstests bliver ustabile alt efter om en isolated_runtime-
    # test kørte før dem. BEVIST: vr.VisibleModelStreamDone is (frisk import) →
    # True alene, False efter en isolated_runtime-test.
    #
    # Fix: bevar KLASSE-IDENTITETEN på tværs af reload'et. Klasserne er rene
    # data-containere (ingen HOME-afhængig tilstand), så det er sikkert at gen-
    # installere de ORIGINALE klasse-objekter i det reloadede modul. Så ser ALLE
    # moduler (reloadede som ej) samme klasse-objekt, og isinstance holder.
    # ANKER: de ORIGINALE klasse-objekter fra FØRSTE import (conftest-load, FØR
    # nogen reload). Det er PRÆCIS de klasser som de aldrig-reloadede konsumenter
    # (visible_runs m.fl.) holder. Vi må IKKE gen-snapshotte pr. fixture-entry: har
    # en tidligere isolated_runtime-test allerede reloadet visible_model, er
    # sys.modules-klassen da en NYERE klasse (A1) end den visible_runs stadig
    # holder (A0) → et re-snapshot ville fastfryse A1 og aldrig hele identiteten.
    # _VISIBLE_MODEL_ANCHOR_CLASSES (module-level, taget én gang) er den sande A0.
    def _restore_visible_model_anchor() -> None:
        # Re-installér ANKER-værdiklasserne i det netop-reloadede visible_model,
        # så klasse-identiteten er stabil proces-globalt (se blok ovenfor).
        # KRITISK-TIMING: dette SKAL køre lige efter visible_model reloades og
        # IGEN til sidst. Ellers importerer et SENERE modul i reload-listen (fx
        # heartbeat_runtime/runtime_self_model/cheap_provider_runtime) —
        # eller visible_runs via deres import-kæde — visible_model MENS den
        # bærer de NYE reload-klasser, og binder da den nye klasse for evigt
        # (visible_runs reloades aldrig). Restore lige efter reload'et af
        # visible_model gør at alle downstream-importer ser ANKER-klassen.
        _vm_mod = sys.modules.get("core.services.visible_model")
        if _vm_mod is not None and _VISIBLE_MODEL_ANCHOR_CLASSES:
            for _cls_name, _obj in _VISIBLE_MODEL_ANCHOR_CLASSES.items():
                setattr(_vm_mod, _cls_name, _obj)

    modules: dict[str, object] = {}
    for name in module_names:
        module = importlib.import_module(name)
        modules[name] = importlib.reload(module)
        if name == "core.services.visible_model":
            _restore_visible_model_anchor()

    # Tokenudsteder og renderkvittering skal bruge samme midlertidige
    # runtime.json, selv når jarvisx_auth var importeret før denne prøve.
    monkeypatch.setattr("core.runtime.jarvisx_auth._SETTINGS_FILE",
                        modules["core.runtime.config"].SETTINGS_FILE)

    # Sikkerheds-restore til sidst (idempotent) hvis en senere reload alligevel
    # re-eksekverede visible_model.
    _restore_visible_model_anchor()

    # 2026-07-07: STALE db-submodule connect() binding (den store DB-læk).
    #
    # core/runtime/db.py er splittet (boy scout) i mange db_*-submoduler
    # (db_emotional_memory, db_self_repair, db_users, …). HVER af dem gør
    # `from core.runtime.db import connect, _now_iso` PÅ MODUL-NIVEAU og
    # db.py re-eksporterer deres funktioner (list_emotional_memory_anchors
    # osv.) tilbage.
    #
    # isolated_runtime reloader db_core + db, så connect()/DB_PATH peger på
    # tmp-DB'en. MEN submodulerne reloades IKKE: når db reloades, RE-IMPORTERER
    # den blot de allerede-cachede submodul-objekter, hvis modul-globale
    # `connect` stadig peger på et TIDLIGERE db_core-modul (fx efter at en
    # anden test kørte sin egen db-reload-harness). Resultat: db.py's
    # re-eksporterede list_emotional_memory_anchors() åbner den ÆGTE
    # ~/.jarvis-v2/state/jarvis.db, mens testens egne insert/prune (frisk
    # `from core.runtime.db import connect`) rammer tmp-DB'en → "list ser 50
    # rækker fra ægte DB" + "prune: no such table" i samme test. Rammer de
    # tunge DB-tests (emotional_memory_engine, self_repair_engine, user_db,
    # canonical_self_candidate_apply, causal_graph, …) i fuld suite, aldrig
    # alene. BEVIST: dbe.connect is dbc.connect == False; connect-path ==
    # /home/bs/.jarvis-v2/state/jarvis.db mens dbc.DB_PATH == tmp.
    #
    # Fix: reload db_*-submodulerne EFTER db (så deres `connect` rebinder til
    # den friske db.connect), og reload derefter db ÉN gang til så dens
    # re-eksporter peger på de friske submodul-funktioner. Målrettet — kun de
    # submoduler der binder connect/_now_iso ved import.
    _db_submodules = [
        "core.runtime.db_capability_approval",
        "core.runtime.db_users",
        "core.runtime.db_autonomy",
        "core.runtime.db_scheduled_tasks",
        "core.runtime.db_private_brain",
        "core.runtime.db_emotional_memory",
        "core.runtime.db_self_repair",
        "core.runtime.db_user_contradiction",
        "core.runtime.db_concept_baseline",
        "core.runtime.db_anomalies",
        "core.runtime.db_absence_traces",
        "core.runtime.db_api_connections",
        "core.runtime.db_central_incidents",
        "core.runtime.db_composites",
        "core.runtime.db_credit_assignment",
        "core.runtime.db_decisions",
        "core.runtime.db_dream_bias",
        "core.runtime.db_embeddings",
        "core.runtime.db_gate_verdicts",
        "core.runtime.db_goals",
        "core.runtime.db_instrument",
        "core.runtime.db_interlanguage_blind",
        "core.runtime.db_sensory",
        "core.runtime.db_user_temperature",
    ]
    for _sub in _db_submodules:
        try:
            _m = sys.modules.get(_sub) or importlib.import_module(_sub)
            importlib.reload(_m)
        except Exception:
            pass
    # Re-reload db so its re-exported names bind to the fresh submodule funcs.
    modules["core.runtime.db"] = importlib.reload(
        sys.modules["core.runtime.db"]
    )

    runtime_bootstrap = modules["core.runtime.bootstrap"]
    runtime_db = modules["core.runtime.db"]
    workspace_bootstrap = modules["core.identity.workspace_bootstrap"]

    runtime_bootstrap.ensure_runtime_dirs()
    runtime_db.init_db()
    workspace_bootstrap.ensure_default_workspace()

    # 2026-07-07: STALE TIMED-SURFACE-CACHE-LÆK (den flaky
    # test_visible_runs_open_loop_materialization::…downstream_tracking).
    #
    # `build_runtime_open_loop_signal_surface` (og søster-surfaces) cacher
    # resultatet i core.services.runtime_surface_cache._TIMED_CACHE med 60s TTL,
    # keyed (surface_name, limit) — UDEN DB-identitet i nøglen. En tidligere test
    # der driver det ægte _stream_visible_run (fx test_visible_runs_loop_not_blocked)
    # varmer baggrunds-daemons der bygger disse surfaces mod DERES DB (tom for
    # denne tests open-loop-signal) → cacher en TOM open-loop-surface. autouse-
    # clear'en (_reset_ensure_once_cache) tømmer cachen ved test-START, men de
    # lækkede daemon-tråde kører videre OG re-populerer _TIMED_CACHE bagefter.
    # Når så DENNE test materialiserer sit open-loop-signal i DB'en og læser via
    # surface-builderen, får den den CACHEDE tomme surface (TTL ikke udløbet) →
    # `open items: 0` → lifecycle-extractoren returnerer [] → 0 proaktive-loop-
    # lifecycle-rækker → `assert len(lifecycle) == 2` fejler (0 == 2). BEVIST:
    # _TIMED_CACHE.clear() lige før læsningen giver open items: 1, extractor: 2.
    #
    # Cachen kan ikke afskaffes globalt (test_runtime_surface_cache tester den),
    # men vi kan tømme den lige FØR testkroppen kører (efter init_db), så et
    # isolated_runtime-baseret run altid starter fra en frisk surface-cache — ud
    # over autouse-clear'en, der kan være blevet re-forurenet af lækkede daemons.
    try:
        from core.services.runtime_surface_cache import _TIMED_CACHE as _tsc
        _tsc.clear()
    except Exception:
        pass

    _ns = SimpleNamespace(
        config=modules["core.runtime.config"],
        settings=modules["core.runtime.settings"],
        db=runtime_db,
        bootstrap=runtime_bootstrap,
        auth_profiles=modules["core.auth.profiles"],
        copilot_oauth=modules["core.auth.copilot_oauth"],
        openai_oauth=modules["core.auth.openai_oauth"],
        provider_router=modules["core.runtime.provider_router"],
        runtime_surface_cache=importlib.import_module(
            "core.services.runtime_surface_cache"
        ),
        workspace_bootstrap=workspace_bootstrap,
        visible_identity=modules["core.identity.visible_identity"],
        workspace_capabilities=modules["core.tools.workspace_capabilities"],
        prompt_contract=modules["core.services.prompt_contract"],
        visible_model=modules["core.services.visible_model"],
        cheap_provider_runtime=modules[
            "core.services.cheap_provider_runtime"
        ],
        heartbeat_runtime=modules["core.services.heartbeat_runtime"],
        candidate_tracking=modules["core.services.candidate_tracking"],
        non_visible_lane_execution=modules[
            "core.services.non_visible_lane_execution"
        ],
        reflection_tracking=modules[
            "core.services.reflection_signal_tracking"
        ],
        temporal_recurrence_tracking=modules[
            "core.services.temporal_recurrence_signal_tracking"
        ],
        witness_tracking=modules[
            "core.services.witness_signal_tracking"
        ],
        open_loop_tracking=modules[
            "core.services.open_loop_signal_tracking"
        ],
        internal_opposition_tracking=modules[
            "core.services.internal_opposition_signal_tracking"
        ],
        self_review_tracking=modules[
            "core.services.self_review_signal_tracking"
        ],
        self_review_record_tracking=modules[
            "core.services.self_review_record_tracking"
        ],
        self_review_run_tracking=modules[
            "core.services.self_review_run_tracking"
        ],
        self_review_outcome_tracking=modules[
            "core.services.self_review_outcome_tracking"
        ],
        self_review_cadence_tracking=modules[
            "core.services.self_review_cadence_signal_tracking"
        ],
        dream_hypothesis_tracking=modules[
            "core.services.dream_hypothesis_signal_tracking"
        ],
        dream_adoption_candidate_tracking=modules[
            "core.services.dream_adoption_candidate_tracking"
        ],
        dream_influence_proposal_tracking=modules[
            "core.services.dream_influence_proposal_tracking"
        ],
        self_authored_prompt_proposal_tracking=modules[
            "core.services.self_authored_prompt_proposal_tracking"
        ],
        user_understanding_signal_tracking=modules[
            "core.services.user_understanding_signal_tracking"
        ],
        remembered_fact_signal_tracking=modules[
            "core.services.remembered_fact_signal_tracking"
        ],
        private_inner_note_signal_tracking=modules[
            "core.services.private_inner_note_signal_tracking"
        ],
        private_initiative_tension_signal_tracking=modules[
            "core.services.private_initiative_tension_signal_tracking"
        ],
        private_inner_interplay_signal_tracking=modules[
            "core.services.private_inner_interplay_signal_tracking"
        ],
        private_state_snapshot_tracking=modules[
            "core.services.private_state_snapshot_tracking"
        ],
        diary_synthesis_signal_tracking=modules[
            "core.services.diary_synthesis_signal_tracking"
        ],
        private_temporal_curiosity_state_tracking=modules[
            "core.services.private_temporal_curiosity_state_tracking"
        ],
        inner_visible_support_signal_tracking=modules[
            "core.services.inner_visible_support_signal_tracking"
        ],
        regulation_homeostasis_signal_tracking=modules[
            "core.services.regulation_homeostasis_signal_tracking"
        ],
        relation_state_signal_tracking=modules[
            "core.services.relation_state_signal_tracking"
        ],
        relation_continuity_signal_tracking=modules[
            "core.services.relation_continuity_signal_tracking"
        ],
        meaning_significance_signal_tracking=modules[
            "core.services.meaning_significance_signal_tracking"
        ],
        temperament_tendency_signal_tracking=modules[
            "core.services.temperament_tendency_signal_tracking"
        ],
        self_narrative_continuity_signal_tracking=modules[
            "core.services.self_narrative_continuity_signal_tracking"
        ],
        metabolism_state_signal_tracking=modules[
            "core.services.metabolism_state_signal_tracking"
        ],
        release_marker_signal_tracking=modules[
            "core.services.release_marker_signal_tracking"
        ],
        consolidation_target_signal_tracking=modules[
            "core.services.consolidation_target_signal_tracking"
        ],
        selective_forgetting_candidate_tracking=modules[
            "core.services.selective_forgetting_candidate_tracking"
        ],
        attachment_topology_signal_tracking=modules[
            "core.services.attachment_topology_signal_tracking"
        ],
        loyalty_gradient_signal_tracking=modules[
            "core.services.loyalty_gradient_signal_tracking"
        ],
        autonomy_pressure_signal_tracking=modules[
            "core.services.autonomy_pressure_signal_tracking"
        ],
        proactive_loop_lifecycle_tracking=modules[
            "core.services.proactive_loop_lifecycle_tracking"
        ],
        proactive_question_gate_tracking=modules[
            "core.services.proactive_question_gate_tracking"
        ],
        tiny_webchat_execution_pilot=modules[
            "core.services.tiny_webchat_execution_pilot"
        ],
        self_narrative_self_model_review_bridge=modules[
            "core.services.self_narrative_self_model_review_bridge"
        ],
        executive_contradiction_signal_tracking=modules[
            "core.services.executive_contradiction_signal_tracking"
        ],
        private_temporal_promotion_signal_tracking=modules[
            "core.services.private_temporal_promotion_signal_tracking"
        ],
        chronicle_consolidation_signal_tracking=modules[
            "core.services.chronicle_consolidation_signal_tracking"
        ],
        chronicle_consolidation_brief_tracking=modules[
            "core.services.chronicle_consolidation_brief_tracking"
        ],
        chronicle_consolidation_proposal_tracking=modules[
            "core.services.chronicle_consolidation_proposal_tracking"
        ],
        emergent_signal_tracking=modules[
            "core.services.emergent_signal_tracking"
        ],
        user_md_update_proposal_tracking=modules[
            "core.services.user_md_update_proposal_tracking"
        ],
        memory_md_update_proposal_tracking=modules[
            "core.services.memory_md_update_proposal_tracking"
        ],
        selfhood_proposal_tracking=modules[
            "core.services.selfhood_proposal_tracking"
        ],
        open_loop_closure_proposal_tracking=modules[
            "core.services.open_loop_closure_proposal_tracking"
        ],
        internal_cadence=modules[
            "core.services.internal_cadence"
        ],
        embodied_state=modules[
            "core.services.embodied_state"
        ],
        affective_meta_state=modules[
            "core.services.affective_meta_state"
        ],
        experiential_runtime_context=modules[
            "core.services.experiential_runtime_context"
        ],
        epistemic_runtime_state=modules[
            "core.services.epistemic_runtime_state"
        ],
        subagent_ecology=modules[
            "core.services.subagent_ecology"
        ],
        council_runtime=modules[
            "core.services.council_runtime"
        ],
        adaptive_planner_runtime=modules[
            "core.services.adaptive_planner_runtime"
        ],
        adaptive_reasoning_runtime=modules[
            "core.services.adaptive_reasoning_runtime"
        ],
        guided_learning_runtime=modules[
            "core.services.guided_learning_runtime"
        ],
        adaptive_learning_runtime=modules[
            "core.services.adaptive_learning_runtime"
        ],
        self_system_code_awareness=modules[
            "core.services.self_system_code_awareness"
        ],
        bounded_action_continuity_runtime=modules[
            "core.services.bounded_action_continuity_runtime"
        ],
        bounded_mutation_intent_runtime=modules[
            "core.services.bounded_mutation_intent_runtime"
        ],
        bounded_repo_tools_runtime=modules[
            "core.services.bounded_repo_tools_runtime"
        ],
        tool_intent_approval_runtime=modules[
            "core.services.tool_intent_approval_runtime"
        ],
        tool_intent_runtime=modules[
            "core.services.tool_intent_runtime"
        ],
        dream_influence_runtime=modules[
            "core.services.dream_influence_runtime"
        ],
        loop_runtime=modules[
            "core.services.loop_runtime"
        ],
        idle_consolidation=modules[
            "core.services.idle_consolidation"
        ],
        dream_articulation=modules[
            "core.services.dream_articulation"
        ],
        prompt_evolution_runtime=modules[
            "core.services.prompt_evolution_runtime"
        ],
        self_critique_runtime=modules[
            "core.services.self_critique_runtime"
        ],
        creative_journal_runtime=modules[
            "core.services.creative_journal_runtime"
        ],
        finitude_runtime=modules[
            "core.services.finitude_runtime"
        ],
        dream_distillation_daemon=modules[
            "core.services.dream_distillation_daemon"
        ],
        unconscious_temperature_field=modules[
            "core.services.unconscious_temperature_field"
        ],
        runtime_self_model=modules[
            "core.services.runtime_self_model"
        ],
        mission_control=modules["apps.api.jarvis_api.routes.mission_control"],
    )

    # ── In-memory kørselstilstand må ikke overleve en test ────────────────
    # `_LAST_VISIBLE_RUN_OUTCOME` er en modul-global i core.services.visible_runs,
    # som bevidst ALDRIG reloades (klasse-identitets-ankret, se blokken ovenfor).
    # En test der kalder `set_last_visible_run_outcome` efterlader derfor en FRISK
    # outcome — `_FRISK_HUKOMMELSE_S` er 30 s — og næste test læser den i stedet
    # for sin egen DB-række. Målt 2/11-2026: test_notifikations_kobling satte
    # run_id "r-1" med tom text_preview, hvorefter tre hydrerings-tests der bruger
    # samme id fik "" i stedet for svaret fra DB. Nulstilles her, så hver test
    # starter uden en fremmed kørsel i hukommelsen.
    _vr_mod = sys.modules.get("core.services.visible_runs")
    if _vr_mod is not None:
        _vr_mod._LAST_VISIBLE_RUN_OUTCOME = None

    try:
        yield _ns
    finally:
        # Restore the DB path binding to the REAL runtime home.
        #
        # This fixture reloads core.runtime.{config,db_core,db} under the tmp
        # HOME so DB_PATH/connect() point at tmp_path. Previously it used
        # `return` (no teardown), so after any isolated_runtime test the reloaded
        # db_core.DB_PATH stayed bound to the now-deleted tmp DB. Any *later* test
        # that used the raw core.runtime.db.connect() without its own isolation
        # (e.g. tests/test_credit_assignment.py, device_tokens/push tests) then hit
        # a fresh/empty tmp DB → "sqlite3.OperationalError: no such table: ..."
        # or missing rows. monkeypatch reverts HOME only *after* fixture teardown,
        # so restore it explicitly here, then reload the path-binding modules back
        # onto the real paths. Reloading just this chain (not all ~130 modules) is
        # enough: connect()/DB_PATH and STATE_DIR are what leak.
        if _prev_home is not None:
            os.environ["HOME"] = _prev_home
        else:
            os.environ.pop("HOME", None)
        if _prev_ws is not None:
            os.environ["JARVIS_WORKSPACES_DIR"] = _prev_ws
        else:
            os.environ.pop("JARVIS_WORKSPACES_DIR", None)
        # NB: intentionally does NOT reload core.runtime.state_store here.
        # Reloading it rebinds load_json/save_json, which desynchronises modules
        # (e.g. core.services.agentic_tool_cache) that imported those functions by
        # name — turning a benign JSON-cache state into a cross-test failure. The
        # sqlite path binding (db_core.DB_PATH/connect) is the one that produces
        # the OperationalError cluster, so restore only the config→db chain.
        for _name in (
            "core.runtime.config",
            "core.runtime.runtime_json_io",
            # core.runtime.settings binds SETTINGS_FILE BY VALUE at import
            # (`from core.runtime.config import CONFIG_DIR, SETTINGS_FILE`).
            # This fixture reloads settings (line ~127) under the tmp HOME, so
            # its SETTINGS_FILE points into tmp_path. Without reloading it here,
            # settings.SETTINGS_FILE stays bound to the now-deleted tmp path →
            # load_settings() finds no file and silently returns DEFAULTS for
            # every later test (e.g. context_compact_threshold_tokens 200000 →
            # 130000), which breaks tests/test_settings.py that read the real
            # config. Reload settings AFTER config so it rebinds to the real path.
            "core.runtime.settings",
            # `core.runtime.secrets` binder SETTINGS_FILE ved import og RELOADES
            # i setup (se listen ovenfor) — men blev ikke bundet tilbage. Efter
            # en isolated_runtime-test pegede den derfor på den slettede
            # tmp-config, så `read_runtime_key()` fandt ingenting og senere
            # tests fejlede med «deepseek credentials missing for profile
            # deepseek». Fire tests i test_visible_followup_adapters faldt af
            # den grund, og KUN når de kørte efter tests/services/
            # test_autonomous_lease.py (målt ved halvering 9/9-2026).
            "core.runtime.secrets",
            # `core.auth.profiles` reloades ogsaa i setup. Uden en tilsvarende
            # gendannelse beholder `cheap_provider_runtime_adapters` — som
            # importerer `get_provider_credentials` VED VÆRDI paa modul-niveau —
            # den tmp-bundne udgave, og alle senere provider-kald fejler med
            # «auth-not-ready». Consumeren reloades bagefter, saa dens
            # by-value-binding følger med tilbage.
            "core.auth.profiles",
            # `provider_router` reloades i SETUP men blev ikke bundet tilbage.
            # `visible_followup_adapters._build_request` slaar provider →
            # auth_profile op DER (deepseek bruger profilen «default», ikke
            # «deepseek»), og falder tilbage til provider-navnet naar registret
            # ikke kan laeses. Efter en isolated_runtime-test pegede loaderen paa
            # tmp-config'en uden registry → profilen blev «deepseek» → ingen
            # legitimation → «auth-not-ready».
            #
            # Fire tests i test_visible_followup_adapters faldt af netop dét, og
            # KUN naar de koerte efter tests/services/test_autonomous_lease.py.
            # Fundet ved halvering over 65 filer, ikke ved gaetteri —
            # de tre foregaaende gaet (secrets, profiles, cheap_provider_runtime)
            # ramte alle ved siden af.
            "core.runtime.provider_router",
            "core.runtime.db_core",
            "core.runtime.db",
        ):
            _m = sys.modules.get(_name)
            if _m is not None:
                importlib.reload(_m)


def kald_rute(vaerdi):
    """Kald en API-rute i en test — uanset om den er `def` eller `async def`.

    Central-ruterne blev lavet SYNKRONE, men testene pakkede dem stadig i en
    event-loop (`asyncio…run_until_complete`). Det gav
    «An asyncio.Future, a coroutine or an awaitable is required» i halvtreds
    tests fordelt på elleve filer — én årsag, mange ofre (målt 9/9-2026).

    Hjælperen venter kun når der ER noget at vente på. Så holder testene op med
    at knække hver gang en rute skifter form, og fejlen kan ikke gentage sig
    stille i den anden retning heller.
    """
    import asyncio
    import inspect

    if inspect.isawaitable(vaerdi):
        return asyncio.new_event_loop().run_until_complete(vaerdi)
    return vaerdi


@pytest.fixture(autouse=True)
def _tomt_godkendelses_lager():
    """Godkendelses-kortene bor paa DISKEN (24/9-2026) — tom dem foer hver test.

    Kortene laa foer i en dict i hukommelsen, indlaest én gang ved import.
    `jarvis-api` og `jarvis-runtime` deler filen, saa et kort skabt i den ene
    proces var usynligt i den anden indtil en genstart — Bjoerns tilbagevendende
    «jeg tror han er staaet af, men kortet ligger paa mobilen».

    Nu er disken sandheden. Men shield-mappen er session-scoped, saa uden denne
    oprydning ville kort fra én test laekke ind i den naeste.
    """
    try:
        import core.services.visible_runs as vr
        for _aid in list(vr.godkendelser_nu()):
            vr.fjern_godkendelse(_aid)
    except Exception:
        pass   # lageret findes maaske ikke i en minimal testkontekst
    yield


@pytest.fixture
def ejeren_er_bjorn(monkeypatch):
    """Lås ejer-identiteten til `"bjorn"` under indbakke-testene.

    Uden den læser `owner_resolver.owner_user_id()` den RIGTIGE bruger-tabel:
    på CT105 svarer den `1246415163603816499`, på min maskine noget andet, og
    i CI ingenting. En test der sammenligner læserens id med ejerens ville
    altså måle hvilken maskine den kørte på — og `_min_post`s regel om
    ejerløse poster ville aldrig blive målt nogen steder.

    Patch på MODULET, ikke på `inbox_state._ejer_id`: den sidste ER reglen
    under test. Og importen inde i `_ejer_id` henter attributten ved kaldet,
    så en patch af modulet bliver set — havde den stået på modulniveau, bandt
    `from … import …` en kopi, og patchen ville ramme ved siden af.
    """
    import core.identity.owner_resolver as _or
    monkeypatch.setattr(_or, "owner_user_id", lambda: "bjorn")
    # Advarslen er proces-global og "én gang per proces" — nulstil den, eller
    # ser kun den FØRSTE test der rammer faldet den.
    from core.services import inbox_state as _is
    _is._HAR_ADVARET[0] = False
    return "bjorn"


_ROUTE_TEST_MODULES = {"tests.test_agent_model_policy", "tests.test_agent_model_router"}


@pytest.fixture(autouse=True)
def _agent_ruten_er_fastlaast(request, monkeypatch):
    """Gør agentens modelvalg uafhængigt af maskinen (agent-contract-v1 D).

    ``decide_route`` læser den RIGTIGE udbyderkonfiguration: på CT105 findes der kandidater, på en
    ren CI-maskine ingen, og en dispatch-test ville måle hvilken maskine den kørte på. De to
    ruttefiler styrer selv deres kandidater (på sømmen under ``_agent_candidates``) og er undtaget;
    alle andre får én fast pulje- og én fast cheap-lane-kandidat."""
    if request.module.__name__ in _ROUTE_TEST_MODULES:
        yield
        return
    from core.services import agent_model_policy as pol

    def _fast(*, role, min_tokens, exclude, allow_paid):
        pool = [("copilot-premium", "claude-sonnet-5")] if allow_paid else []
        return pool + [("kilo", "test/fri-model-120b")]

    monkeypatch.setattr(pol, "_agent_candidates", _fast)
    yield


@pytest.fixture(autouse=True)
def _reset_post_run_vagt():
    """Nulstil post-run-vagten mellem tests.

    ``visible_runs_outcomes._POST_RUN_SEEN`` er proces-global med vilje: i drift
    er et ``run_id`` unikt pr. kørsel, så vagten skal netop leve så længe
    processen gør. I tests genbruges ``run_id`` på tværs af testfunktioner, og
    uden denne nulstilling ville en senere test se sin kørsel som «allerede
    behandlet» — en falsk negativ der intet siger om koden.
    """
    def _tom() -> None:
        try:
            import core.services.visible_runs_outcomes as _vro
            _vro._POST_RUN_SEEN.clear()
        except Exception:
            pass

    _tom()
    yield
    _tom()


@pytest.fixture(autouse=True)
def _session_ejer_testtilstand(request, monkeypatch):
    """Testmiljøet har intet brugerregister, og over 130 testfiler opretter sessioner med vilkårlige id'er (`owner`, `u1`, tomt).
    Derfor gennemgår id'et UÆNDRET som standard. Invarianten selv (`core/services/session_owner.py`) prøves af tests der markeres
    `@pytest.mark.strikt_session_ejer`; produktionskoden har ingen sådan omvej."""
    if request.node.get_closest_marker("strikt_session_ejer"):
        return
    import core.services.session_owner as so
    monkeypatch.setattr(so, "kanonisk_session_ejer", lambda raa, **kw: str(raa or "").strip())
