"""JarvisX tool-bridge — bidirectional dispatch over WebSocket.

When JarvisX-app (Electron, on operator's desktop) opens a WebSocket to
Jarvis-runtime, it registers as a "bridge" for its user. Runtime can then
dispatch tool invocations over that WS — JarvisX executes them locally
on the operator's desktop and returns results.

Spec: docs/superpowers/specs/2026-05-26-jarvisx-tool-bridge.md

Design notes:
  - One active bridge per user_id; newer registration replaces older.
  - Dispatch matches tool-invoke with tool-result via correlation_id
    (uuid4 generated per call, stored in pending-futures map).
  - Timeout per call (default 30s); on timeout the pending future is
    cancelled and result is {status: error, error: "bridge_timeout"}.
  - Bridge disconnect cancels all pending futures with bridge_disconnected.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)  # DIAGNOSTIC: enable bridge debug logging

_DEFAULT_TIMEOUT_S = 30.0


#: Klientens eget livstegn (Desk svarer pong på serverens ping og sender selv ping hvert 25. sekund).
_LIVENESS_TYPES = frozenset({"pong", "ping"})


def _now() -> float:
    """Vægurstid i sekunder. Et eget punkt, så livstegn kan prøves uden at vente."""
    return time.time()

# ── Cross-process dispatch (runtime-proces → api-proces) ────────────────
#
# bridge_registry er PER-PROCES. Desk-broens WS forbinder til jarvis-api
# (port 8080) og registreres KUN dér. Autonome/wakeup-runs kører i
# jarvis-runtime (port 8011) med sit EGET tomme registry → dispatch
# returnerer bridge_not_connected. Løsning: når en proces ikke har en
# lokal bro, HTTP-forwarder den dispatchen til api-procesen over localhost,
# beskyttet af localhost-only + shared-secret-header.

_INTERNAL_DISPATCH_PATH = "/api/internal/jarvisx-bridge/dispatch"
_INTERNAL_TOKEN_HEADER = "X-Jarvis-Internal-Token"


def internal_dispatch_token() -> str:
    """Shared-secret som BEGGE processer kan udlede ens.

    Foretræk en eksplicit konfigureret top-level ``internal_dispatch_token``
    i runtime.json. Hvis den mangler, udled en stabil token via HMAC over
    ``jarvisx_auth_secret`` (som begge processer allerede deler) — så ingen
    fil-skrivning er nødvendig og api/runtime når frem til SAMME værdi.
    """
    try:
        from core.runtime.secrets import read_runtime_key

        explicit = str(
            read_runtime_key(
                "internal_dispatch_token",
                env_override="JARVIS_INTERNAL_DISPATCH_TOKEN",
            )
        ).strip()
        if explicit:
            return explicit
    except Exception:
        pass

    # Udled stabilt fra et eksisterende delt secret.
    try:
        from core.runtime.secrets import read_runtime_key

        base = str(read_runtime_key("jarvisx_auth_secret")).strip()
    except Exception:
        base = ""
    if not base:
        # Sidste udvej: env (sat af opstart) eller tomt → dispatch fail-safe.
        base = os.environ.get("JARVIS_INTERNAL_DISPATCH_TOKEN", "")
    if not base:
        return ""
    return hmac.new(
        base.encode("utf-8"),
        b"jarvisx-internal-dispatch-v1",
        hashlib.sha256,
    ).hexdigest()


def _api_port() -> int:
    """Port for jarvis-api-procesen (hvor broen lever). Default 8080."""
    raw = os.environ.get("JARVIS_API_PORT", "").strip()
    if raw:
        try:
            return int(raw)
        except ValueError:
            pass
    return 8080


def _runtime_port() -> int:
    """Port for jarvis-runtime-procesen (autonome/wakeup-runs). Default 8011."""
    raw = os.environ.get("JARVIS_RUNTIME_PORT", "").strip()
    if raw:
        try:
            return int(raw)
        except ValueError:
            pass
    return 8011


def _port_for_process(role: str) -> int:
    """Localhost-port for procesrollen. Begge processer kører SAMME uvicorn-app
    (api:8080 / runtime:8011), så det interne dispatch-endpoint svarer på begge."""
    return _runtime_port() if role == "runtime" else _api_port()


def _looks_like_closed_ws(exc: BaseException) -> bool:
    """Er dette en 'send over en allerede-lukket WebSocket'-fejl? Starlette/uvicorn
    kaster en generisk RuntimeError med denne ASGI-tekst når WS er lukket men broen
    endnu ikke er afregistreret (race mellem disconnect-oprydning og dispatch)."""
    text = str(exc).lower()
    return (
        "websocket.send" in text and "websocket.close" in text
    ) or "after sending 'websocket.close'" in text or "response already completed" in text


def _ws_is_closed(ws: Any) -> bool:
    """Bedste-effort: er WS'en allerede lukket? Self-safe → False når ukendt, så vi
    aldrig fejl-evicter en levende bro pga. manglende state-attributter."""
    if ws is None:
        return True
    try:
        from starlette.websockets import WebSocketState

        app_state = getattr(ws, "application_state", None)
        client_state = getattr(ws, "client_state", None)
        return (
            app_state == WebSocketState.DISCONNECTED
            or client_state == WebSocketState.DISCONNECTED
        )
    except Exception:
        return False


@dataclass
class PendingBridgeCall:
    future: asyncio.Future
    owning_loop: asyncio.AbstractEventLoop
    on_output: Callable[..., None] | None = None
    terminal: bool = False
    last_seq: int = 0


@dataclass
class BridgeConnection:
    """One live bridge connection. WS object is platform-dependent."""

    user_id: str
    client: str = "unknown"
    # Stabil id pr. app-INSTANS, ikke pr. bruger. Uden den kunne registret kun
    # holde én bro pr. bruger, og telefonen ville sparke computeren af broen
    # (og omvendt) hver gang Bjoern skiftede enhed. Falder tilbage til
    # ``client``, saa en desk der genforbinder erstatter sig selv — men aldrig
    # en anden enhed.
    client_id: str = ""
    # Registreringsraekkefoelge, sat af registret. Bruges som tie-break naar to
    # klienter melder lige mange vaerktoejer: den nyest forbundne vinder.
    # Alfabetisk paa klientnavn ville vaere vilkaarligt og skjule sig godt.
    reg_seq: int = 0
    version: str = ""
    platform: str = ""
    capabilities: list[str] = field(default_factory=list)
    ws: Any = None  # FastAPI WebSocket, or a fake in tests
    # Klientens SENESTE EGET livstegn (registrering, pong eller ping), vægurstid. At serveren kunne SENDE en ping
    # beviser kun at serveren lever; først klientens svar beviser at forbindelsen gør (Continuity-v1).
    alive_at: float = 0.0
    # Forbindelsens generation, sat af registret: monoton på tværs af processer og genstarter (bridge_state_events), så en
    # ny proces' første forbindelse aldrig ligner en ældre end en gammel proces' sidste.
    generation: int = 0
    # Pending entries: correlation_id → (future, owning_loop). The
    # owning_loop is needed because dispatch() may run from a worker
    # thread with its own event loop, while deliver_result() runs on
    # the main loop (where the WS handler lives). Without recording
    # the loop, set_result() fires on the wrong loop and the awaiter
    # never wakes up — tool-handler times out even though the bridge
    # replied correctly. See test_dispatch_cross_loop_safe.
    _pending: dict[str, PendingBridgeCall] = field(default_factory=dict)
    _send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def note_message(self, mtype: object) -> bool:
        """Er en indkommen besked klientens eget livstegn? Kun pong og ping er det: et værktøjsresultat eller en
        ukendt besked beviser ikke at forbindelsen svarer. Returnerer om den talte."""
        if mtype in _LIVENESS_TYPES:
            self.note_alive()
            return True
        return False

    def note_alive(self, now: float | None = None) -> None:
        """Registrér et livstegn FRA klienten (pong, ping eller registreringen selv)."""
        self.alive_at = _now() if now is None else float(now)

    async def send_raw(self, data: dict, *, timeout_s: float = 10.0) -> None:
        """Send raw JSON over WS with lock and timeout.

        Uses _send_lock to prevent concurrent sends (heartbeat vs
        tool_invoke) and a timeout on the actual send to prevent
        permanent deadlock when the TCP connection is zombie (client
        disappeared without closing). Without this timeout,
        _send_lock is held forever, blocking ALL subsequent dispatches
        — the 'one-shot bug'.
        """
        if self.ws is None:
            raise RuntimeError("bridge_no_transport")
        # Pre-send: hvis WS'en allerede er lukket, undgå ASGI-crashet ('send efter
        # close') og signalér en ren 'bridge_closed' så dispatch kan evicte + forwarde.
        if _ws_is_closed(self.ws):
            raise RuntimeError("bridge_closed")
        async with self._send_lock:
            try:
                await asyncio.wait_for(
                    self.ws.send_json(data),
                    timeout=timeout_s,
                )
            except asyncio.TimeoutError:
                raise RuntimeError("bridge_send_timeout")
            except RuntimeError as exc:
                # Post-send: WS lukkede i vinduet mellem tjek og send. Normalisér den
                # generiske ASGI-tekst til 'bridge_closed' (ellers lækkede den rå ASGI-
                # streng ud som bridge_send_failed og efterlod en zombie i registret).
                if _looks_like_closed_ws(exc):
                    raise RuntimeError("bridge_closed")
                raise

    async def send_invoke(
        self,
        *,
        correlation_id: str,
        tool: str,
        args: dict[str, Any],
        timeout_ms: int,
        extra: dict[str, Any] | None = None,
        stream_output: bool = False,
    ) -> None:
        """Send tool_invoke over WS and register the pending future.

        ``extra`` (agent-contract-v1 E): felter der foelger kaldet (``invocation_id``, ``run_id``,
        ``idempotency_class``, ``assignment_id``), saa klienten kan kvittere for netop dette kald."""
        # §17.6.1: medsend nuværende mode så broen kun eksekverer operator tools
        # lokalt i code mode. Tom scope → broen behandler det som legacy (tillader).
        try:
            from core.tools.tool_scoping import (
                current_tool_scope, COMPUTER_USE_TOOLS, LOCAL_EXECUTION_TOOLS,
                _owner_has_live_bridge,
            )
            mode = current_tool_scope() or ""
            # Bjørn 2026-07-10 (chat-mode operator-fix, Option B): tool_scoping:212 har ALLEREDE
            # scoping-godkendt dette lokalt-eksekverende tool for owner MED live bro. Broens
            # klient-gate (bridge.ts _LOCAL_EXECUTION_MODES) stoler kun på "code". Løft mode
            # chat→"code" for et sådant tool NÅR bro fortsat er live — så broens grænse bevares
            # uændret, og serveren asserter den allerede-verificerede autorisation. Falder bro'en
            # væk mellem scoping og dispatch → mode='chat' → broen afviser (sikker fejl).
            #
            # UNDTAGELSE (21/9-2026): computer-use (mus, tastatur, skaermbillede) maa IKKE
            # loeftes. Loftet hviler paa at scoping ALLEREDE har godkendt tool'et for chat;
            # computer-use er pr. design kun i code-scope, saa den praemis er falsk her.
            # Bjoern: «Det skal kun vaere i code mode, saa alle 17». Uden det her ville en
            # chat-dispatch af operator_mouse_click blive laesset som code af broen.
            if (
                mode == "chat"
                and tool in LOCAL_EXECUTION_TOOLS
                and tool not in COMPUTER_USE_TOOLS
                and _owner_has_live_bridge()
            ):
                mode = "code"
        except Exception as exc:
            # Målt 2/12-2026: samme tavse klasse som _owner_has_live_bridge (tool_scoping:661) —
            # en import- eller gate-fejl her ser ud som "intet løft", ikke som en fejl. Og
            # fallback'en er fail-open (tom scope → broen behandler som legacy/tillader), så den
            # er dobbelt værd at kunne se. Adfærd uændret — kun observability.
            logger.warning(
                "jarvisx_bridge: mode-løft fejlede (%s: %s) — dispatcher i gammel mode i stedet for tavst",
                type(exc).__name__, exc,
            )
            mode = ""
        await self.send_raw({
            "type": "tool_invoke",
            "correlation_id": correlation_id,
            "tool": tool,
            "args": args,
            "timeout_ms": timeout_ms,
            "stream_output": bool(stream_output),
            "mode": mode,
            **({"agent_invocation": dict(extra)} if extra else {}),
        })

    def register_pending(
        self,
        correlation_id: str,
        future: asyncio.Future,
        owning_loop: asyncio.AbstractEventLoop,
        on_output: Callable[..., None] | None = None,
    ) -> None:
        self._pending[correlation_id] = PendingBridgeCall(
            future=future,
            owning_loop=owning_loop,
            on_output=on_output,
        )

    async def deliver_output(
        self,
        *,
        correlation_id: str,
        stream: str,
        seq: int,
        chunk: str,
        truncated: bool = False,
    ) -> None:
        entry = self._pending.get(correlation_id)
        if (
            entry is None
            or entry.terminal
            or entry.on_output is None
            or int(seq) <= entry.last_seq
        ):
            return
        entry.last_seq = int(seq)

        def _deliver() -> None:
            if entry.on_output is None:
                return
            try:
                values = {"stream": str(stream), "seq": int(seq), "chunk": str(chunk)}
                if truncated:
                    values["truncated"] = True
                entry.on_output(**values)
            except Exception as exc:
                logger.debug("bridge output callback failed corr=%s: %s", correlation_id, exc)

        try:
            entry.owning_loop.call_soon_threadsafe(_deliver)
        except RuntimeError:  # owning loop closed; late live output is disposable
            return

    async def deliver_result(
        self,
        *,
        correlation_id: str,
        status: str,
        result: Any = None,
        error: Optional[str] = None,
        timing: dict[str, Any] | None = None,
    ) -> None:
        """Complete the pending future for this correlation_id.

        Marshals set_result onto the future's owning loop so cross-loop
        dispatch (e.g. tool-handler running in a worker thread with its
        own loop, while WS handler runs on the main loop) actually wakes
        the awaiter.
        """
        entry = self._pending.pop(correlation_id, None)
        if entry is None:
            logger.warning(
                "[bridge-dispatch] DELIVER_UNKNOWN corr=%s status=%s (no pending future)",
                correlation_id, status,
            )
            return
        entry.terminal = True
        fut, owning_loop = entry.future, entry.owning_loop
        if fut.done():
            logger.warning(
                "[bridge-dispatch] DELIVER_ALREADY_DONE corr=%s status=%s",
                correlation_id, status,
            )
            return
        logger.debug(
            "[bridge-dispatch] DELIVER corr=%s status=%s pending=%d",
            correlation_id, status, len(self._pending),
        )
        payload = {"status": status, "result": result, "error": error}
        if timing is not None:
            payload["timing"] = timing
        if owning_loop is asyncio.get_event_loop():
            fut.set_result(payload)
        else:
            # Cross-loop: schedule the set_result on the owning loop so
            # the worker-thread awaiter actually receives the wake-up.
            try:
                owning_loop.call_soon_threadsafe(fut.set_result, payload)
            except RuntimeError:
                # Loop closed already — drop result silently
                pass

    def cancel_all_pending(self, *, reason: str = "bridge_disconnected") -> None:
        """Cancel all in-flight calls (e.g. on WS disconnect)."""
        payload = {"status": "error", "result": None, "error": reason}
        for cid, entry in list(self._pending.items()):
            entry.terminal = True
            fut, owning_loop = entry.future, entry.owning_loop
            if fut.done():
                continue
            try:
                if owning_loop.is_closed():
                    continue
                owning_loop.call_soon_threadsafe(
                    lambda f=fut, p=payload: (f.set_result(p) if not f.done() else None),
                )
            except RuntimeError:
                pass
        self._pending.clear()


#: Platforme hvis klient forlader broen af sig selv — ved skaerm-dvale OG ved
#: et almindeligt app-skift. Maalt 14/9-2026 paa Bjoerns telefon.
#:
#: En TOM platform regnes som stabil: en klient der ikke siger hvad den er,
#: skal opfoere sig som foer. At laese tavshed som «kan forsvinde» ville flytte
#: rundt paa aeldre broer uden belaeg.
_FLYGTIGE_PLATFORME = ("android", "ios", "ipados")


def _kan_forsvinde(conn: "BridgeConnection") -> bool:
    """Forlader den her klient broen naar brugeren kigger et andet sted hen?"""
    p = str(getattr(conn, "platform", "") or "").strip().lower()
    return any(p.startswith(x) for x in _FLYGTIGE_PLATFORME)


class BridgeRegistry:
    """Process-local registry of active bridges: user_id → client_id → bro.

    **To niveauer siden 7/9-2026.** Foer laa der én bro pr. bruger, og
    ``register`` rev den eksisterende ned med «tear it down first». Det var
    rigtigt saa laenge der kun fandtes én slags klient (desk), men det
    betyder at telefonen ville sparke computeren af broen i det sekund den
    forbandt under samme ejer-id — og omvendt ved hvert enhedsskift.

    En ny bro erstatter nu kun en bro med SAMME ``client_id`` (den samme app
    der genforbinder). Forskellige enheder lever side om side.
    """

    def __init__(self) -> None:
        # Nøglen er den KANONISKE bro-nøgle (`bridge_identity.bro_noegle`): L og K er samme ejer. `conn.user_id` forbliver det rå registrerede id.
        self._by_user: dict[str, dict[str, BridgeConnection]] = {}
        self._seq = 0
        # (ejer, klient) → generationen der FORSVANDT. Det registret selv har set; ingen historik = ingen «recovered».
        self._offline: dict[tuple[str, str], int] = {}
        # Beskytter ALLE ændringer af _by_user/_offline/_seq på tværs af tråde og event-loops. Aldrig holdt over en
        # ventende operation (annullering, bus, cache): kun de rene dict-ændringer og køens put_nowait.
        self._lock = threading.Lock()
        # Presence: én skriver ad gangen (se _publish_presence). Egen lille lås, aldrig holdt under cache-I/O.
        self._pub_lock = threading.Lock()
        self._pub_pending = False
        self._pub_running = False

    @staticmethod
    def _k(user_id: str) -> str:
        from core.services.bridge_identity import bro_noegle
        return bro_noegle(user_id)

    def klienter_for(self, user_id: str) -> dict[str, BridgeConnection]:
        """De forbundne klienter for en ejer (kanonisk opslag) — den ENESTE vej udefra ind i registret."""
        return self._by_user.get(self._k(user_id)) or {}

    @staticmethod
    def _client_key(conn: BridgeConnection) -> str:
        return str(conn.client_id or conn.client or "unknown")

    @staticmethod
    def _generation_base() -> int:
        """Procesens generations-grundtal. HENTES UDEN FOR LÅSEN: første kald kan røre disken (identitetsfilen)."""
        try:
            from core.services import bridge_state_events

            return bridge_state_events.generation_base()
        except Exception:  # identiteten kan ikke hentes: urbaseret grundtal, aldrig et nedbrud i en registrering
            logger.warning("jarvisx_bridge: generations-grundtallet kunne ikke hentes", exc_info=True)
            return int(time.time()) * 1_000_000

    def register(self, conn: BridgeConnection) -> None:
        nøgle_k = self._k(conn.user_id)
        noegle = self._client_key(conn)
        base = self._generation_base()
        # Identitet, ændring af registret, generation og offline-mærke afgøres ATOMISK under låsen (Codex' review af
        # 1b3e1ac16): ellers kan en anden tråd registrere samme klient mellem en gammel oprydnings identitetstjek og dens
        # sletning, og den gamle sletter så den nye. Annullering, logning og presence sker UDEN for låsen.
        with self._lock:
            klienter = self._by_user.setdefault(nøgle_k, {})
            existing = klienter.get(noegle)
            replaced = existing if existing is not None and existing is not conn else None
            self._seq += 1
            conn.reg_seq = self._seq
            conn.generation = self._generation_for(base, conn.reg_seq)
            conn.note_alive()  # registreringen er selv en besked FRA klienten: et livstegn
            klienter[noegle] = conn
            gone = self._offline.pop((nøgle_k, noegle), None)
            # I låsen, så rækkefølgen af offline/recovered/online er den registret afgjorde (køen holder den).
            if gone is not None:
                self._emit_state(lambda ev: ev.publish_recovered(
                    user_key=nøgle_k, client_key=noegle, generation=conn.generation, previous_generation=gone))
            elif replaced is None:
                # Ingen kendt historik og ingen forbindelse at erstatte: «set forbundet». Lukker en episode en TIDLIGERE
                # proces efterlod åben (samme stabile emne); uden en åben episode gør den intet.
                self._emit_state(lambda ev: ev.publish_online(
                    user_key=nøgle_k, client_key=noegle, generation=conn.generation))
            andre = [k for k in klienter if k != noegle]
        if replaced is not None:
            # Samme klient der genforbinder: riv den gamle sockets ventende kald ned. En ANDEN klient røres ikke.
            replaced.cancel_all_pending(reason="bridge_replaced")
            logger.info("jarvisx_bridge: replacing existing bridge user=%s client=%s", conn.user_id, noegle)
        logger.info(
            "jarvisx_bridge: registered user=%s client=%s capabilities=%d andre=%s",
            conn.user_id, noegle, len(conn.capabilities), andre,
        )
        self._publish_presence()

    def unregister(self, conn: BridgeConnection) -> None:
        """Remove ONLY if the registered bridge for this client IS this conn.
        (Prevents tearing down a newer bridge when an older WS cleans up.)"""
        nøgle_k = self._k(conn.user_id)
        noegle = self._client_key(conn)
        if not self._remove_if_current(nøgle_k, noegle, conn, "disconnected"):
            return
        conn.cancel_all_pending()
        logger.info("jarvisx_bridge: unregistered user=%s client=%s", conn.user_id, noegle)
        self._publish_presence()

    def _remove_if_current(self, nøgle_k: str, noegle: str, conn: "BridgeConnection", reason: str) -> bool:
        """Fjern ``conn`` HVIS den stadig er den aktuelle, og afgør offline i samme atomare trin. Sandt hvis den blev fjernet.

        Identitetstjek, sletning, offline-mærke og hændelsens plads i køen hører sammen: en ældre generations oprydning, der
        kommer for sent, finder en anden forbindelse (eller ingen) og ændrer intet."""
        with self._lock:
            klienter = self._by_user.get(nøgle_k) or {}
            if klienter.get(noegle) is not conn:
                return False
            del klienter[noegle]
            if not klienter:
                self._by_user.pop(nøgle_k, None)
            self._offline[(nøgle_k, noegle)] = conn.generation
            self._emit_state(lambda ev: ev.publish_offline(
                user_key=nøgle_k, client_key=noegle, generation=conn.generation, reason=reason))
            return True

    @staticmethod
    def _emit_state(call: Callable[[Any], None]) -> None:
        """Læg et tilstandsskift i køen. Observation: en fejl her må aldrig hindre en registrering eller afregistrering."""
        try:
            from core.services import bridge_state_events

            call(bridge_state_events)
        except Exception:
            logger.warning("jarvisx_bridge: tilstandsskift kunne ikke lægges i køen", exc_info=True)

    def _evict_if_current(self, user_id: str, conn: "BridgeConnection", *, reason: str) -> None:
        """Fjern en stale/død bro fra registret HVIS den stadig er den aktuelle for
        user_id (samme guard som unregister — riv ikke en nyere bro ned). Kaldes når
        et send afslører en lukket WS, så næste dispatch ikke rammer den samme zombie."""
        nøgle_k = self._k(user_id)
        noegle = self._client_key(conn)
        if not self._remove_if_current(nøgle_k, noegle, conn, f"evicted:{reason}"):
            return
        conn.cancel_all_pending(reason=reason)
        logger.warning(
            "jarvisx_bridge: evicted stale bridge user=%s client=%s reason=%s", user_id, noegle, reason,
        )
        self._publish_presence()

    @staticmethod
    def _norm_version(version: str | None) -> str:
        """Klienter der ikke selv rapporterer version sender "" eller "0.0.0".
        Begge betyder "ved det ikke" — ikke "version nul". Uden denne skelnen kan
        en kompatibilitetskontrol ikke afvise et gammelt klient-build, fordi alle
        ukendte builds ser identiske ud (målt 1/12-2026: jarvisx-electron sendte 0.0.0)."""
        v = str(version or "").strip()
        return "unknown" if v in ("", "0.0.0") else v

    @staticmethod
    def _generation_for(base: int, reg_seq: int) -> int:
        from core.services import bridge_state_events

        return bridge_state_events.generation_for(base, reg_seq)

    def _snapshot(self) -> dict[str, dict[str, BridgeConnection]]:
        """Et øjebliksbillede af registret taget under låsen: presence og diagnose må ikke iterere over en dict som en anden
        tråd samtidig ændrer («dictionary changed size during iteration»)."""
        with self._lock:
            return {uid: dict(klienter) for uid, klienter in self._by_user.items() if klienter}

    def _presence_payload(self) -> dict[str, dict[str, Any]]:
        """Presence-snapshottet bygget af registrets tilstand LIGE NU (øjebliksbillede under låsen, resten uden)."""
        return {
            uid: {
                # Bagudkompatibel form: DEN foretrukne bro staar oeverst, saa
                # laesere der kun kender {client, platform, ...} virker uaendret.
                "client": (foretrukken := self._foretrukken(klienter)).client,
                "platform": foretrukken.platform,
                "version": self._norm_version(foretrukken.version),
                "capabilities": list(foretrukken.capabilities),
                # Nyt: alle forbundne klienter, saa diagnosen kan se at BAADE
                # computer og telefon er der — og hvem der kan hvad.
                "clients": {
                    k: {
                        "client": c.client, "platform": c.platform,
                        "version": self._norm_version(c.version), "capabilities": list(c.capabilities),
                        # Livstegn og generation pr. forbindelse (Continuity-v1): læseren kan ikke tage en
                        # genlæst snapshot for et nyt livstegn, og en ældre generation kan ikke gøre sig gældende.
                        "alive_at": c.alive_at, "generation": c.generation,
                    }
                    for k, c in klienter.items()
                },
            }
            for uid, klienter in self._snapshot().items()
        }

    def _publish_presence(self) -> None:
        """Publicér dette registrys bro'er til shared_cache, så DEN ANDEN proces (og diagnosen) kan se hvilke user_id'er
        har en levende bro og hvor. Self-safe.

        ÉN skriver ad gangen med et FRISKT øjebliksbillede for hver skrivning (Codex' fund efter c2ed20ee1): før kunne to
        tråde tage hvert sit snapshot og skrive dem i vilkårlig rækkefølge, så en gammel TOM skrivning overskrev en
        nyere forbindelse og ``process_for_user`` svarede None. Nu sætter et kald kun «der er en ændring»; er en skriver
        allerede i gang, samler DEN ændringen op med et nyt snapshot lige før næste skrivning, og kalderen vender straks
        tilbage. Cache-I/O sker aldrig under registrets lås. Prisen er at en ændring kan vente på en skrivning der er i
        gang (cachen har en busy-timeout; den er afgrænset)."""
        with self._pub_lock:
            self._pub_pending = True
            if self._pub_running:
                return
            self._pub_running = True
        released = False
        try:
            from core.services import bridge_presence

            while True:
                with self._pub_lock:
                    if not self._pub_pending:
                        self._pub_running = False   # afgjort under samme lås som «pending»: ingen tabt ændring
                        released = True
                        return
                    self._pub_pending = False
                bridge_presence.publish(self._presence_payload())
        except Exception:  # pragma: no cover - presence er blødt: en fejl her må aldrig vælte en registrering
            logger.warning("jarvisx_bridge: presence kunne ikke publiceres", exc_info=True)
        finally:
            # Kun hvis vi IKKE allerede gav skriveren fra os ovenfor: ellers kunne vi nulstille en ny skrivers flag og lade
            # to skrivere køre samtidig. Slap en fejl ud midt i en ændring, tager næste kald den op.
            if not released:
                with self._pub_lock:
                    self._pub_running = False

    def _diagnose_no_bridge(
        self, user_id: str, *, stage: str, tool: str | None = None,
    ) -> dict[str, Any]:
        """Fastslå HVORFOR der ikke er en bro for user_id (i stedet for et blindt
        'bridge_not_connected'): user_id-mismatch, ingen bro nogen steder, eller
        forward-fejl. Observeres i Centralen + logges, så vi ser den ægte grund når
        Bjørn reproducerer fra mobil. Self-safe."""
        try:
            from core.services import bridge_presence
            presence = bridge_presence.all_presence()
        except Exception:
            presence = {}
        local = list(self._snapshot())
        token = bool(internal_dispatch_token())

        # ── «DER ER EN BRO, DEN KAN BARE IKKE DET HER» (8/10-2026) ──────────
        #
        # Maalt paa Bjoern: telefonen var eneste bro (11 capabilities), desk
        # var ikke startet (62). Hvert `operator_bash` gav
        # `reason=forward_failed stage=lookup_stale_presence` — og BEGGE ord
        # var forkerte. Presence var frisk, broen levende, intet forward
        # fejlede. `get_bridge(tool=…)` havde bare ingen kandidat, fordi ingen
        # forbundet klient annoncerer vaerktoejet.
        #
        # Den gamle `else`-gren kaldte alt det her `forward_failed`, saa
        # diagnosen pegede paa procesgraenser og presence-TTL. Den rigtige
        # besked var ét ord: start desk. Derfor faar den sin EGEN grund, og
        # beskeden navngiver baade vaerktoejet og hvad der ER forbundet.
        egne = self.klienter_for(user_id)
        ingen_kan = bool(tool) and bool(egne) and not any(
            tool in (c.capabilities or ()) or not (c.capabilities or ())
            for c in egne.values()
        )

        if ingen_kan:
            reason = "no_capable_client"
        elif presence and self._k(user_id) not in presence and not egne:
            reason = "user_id_mismatch"   # bro FINDES, men under et andet user_id
        elif not presence and not local:
            reason = "no_bridge_anywhere"  # ingen bro overhovedet (desk ikke forbundet)
        elif not presence and not egne:
            reason = "no_bridge_anywhere"
        else:
            reason = "forward_failed"      # bro burde være nåelig, men rundturen fejlede
        detail = {
            "reason": reason, "stage": stage, "requesting_user_id": user_id,
            "token_present": token, "local_bridges": local,
            "presence_user_ids": list(presence.keys()),
            "tool": tool or "",
            "connected_clients": sorted(c.client for c in egne.values()),
            "client_capabilities": {
                c.client: len(c.capabilities or ()) for c in egne.values()
            },
        }
        try:
            from core.services.central_core import central
            central().observe({
                "cluster": "channel", "nerve": "bridge_dispatch_fail", "kind": "observe",
                "decision": "degraded", "reason": reason, **detail,
            })
        except Exception:  # pragma: no cover
            pass
        if reason == "no_capable_client":
            # Den linje et menneske skal kunne handle paa uden at laese kode.
            logger.warning(
                "[bridge-dispatch] NO_CAPABLE_CLIENT tool=%s user=%s forbundet=%s "
                "evner=%s — en enhed der kan vaerktoejet er ikke forbundet",
                tool, user_id, detail["connected_clients"], detail["client_capabilities"],
            )
        else:
            logger.warning(
                "[bridge-dispatch] NO_BRIDGE reason=%s stage=%s user=%s local=%s presence=%s token=%s",
                reason, stage, user_id, local, list(presence.keys()), token,
            )
        return detail

    @staticmethod
    def _foretrukken(klienter: dict[str, BridgeConnection]) -> BridgeConnection:
        """Broen der bruges naar intet vaerktoej peger et bestemt sted hen.

        Den med flest annoncerede vaerktoejer, og ved lige stand den nyest
        forbundne. Det er ikke et skoensmaessigt valg: computeren melder hele
        ``operator_*``-saettet, mens telefonen melder sine faa organer — saa en
        tur uden vaerktoejskrav lander dér hvor der er mest at gribe fat i,
        praecis som foer telefonen fandtes.
        """
        return max(klienter.values(), key=lambda c: (len(c.capabilities), c.reg_seq))

    def get_bridge(
        self, user_id: str, *, tool: str | None = None,
    ) -> Optional[BridgeConnection]:
        """Broen for ``user_id`` — og med ``tool`` DEN der kan udfoere det.

        ``capabilities`` har vaeret registreret og rapporteret hele tiden
        (desk sender ``Object.keys(handlers)``, altsaa sin faktiske
        handler-liste), men ingen har nogensinde LAEST den til routing. Det
        er hele mekanikken bag at telefonen kan faa sine egne vaerktoejer
        uden at nogen skal huske hvilken enhed de bor paa.

        Falder tilbage til den foretrukne bro naar intet melder vaerktoejet —
        saa en klient der (endnu) ikke annoncerer capabilities opfoerer sig
        praecis som foer.
        """
        klienter = self.klienter_for(user_id)
        if not klienter:
            return None
        if tool:
            kan = [c for c in klienter.values() if tool in (c.capabilities or ())]
            if kan:
                # Melder FLERE enheder vaerktoejet, vinder den der ikke kan
                # forsvinde. Maalt 14/9-2026: telefonen var registreret som
                # udfoerer, koerte `operator_bash` hvert tredje sekund indtil
                # 20:37:18, og otte sekunder senere stod der «unregistered
                # client=mobil-…» — hvorefter alt arbejde stoppede doedt.
                # Desk-appen sad forbundet hele tiden.
                #
                # Bjoern: «det sker ikk kun naar skaermen gaar i sort men ogsaa
                # naar man bar gaar ud af appen». En telefon forlader broen ved
                # hvert app-skift; en desk-maskine goer ikke.
                #
                # «Sidst i haanden» er stadig rigtig for ENHEDS-specifikke
                # vaerktoejer — men dér melder kun én klient vaerktoejet, saa
                # den gren naar aldrig herned.
                if len(kan) > 1:
                    stabile = [c for c in kan if not _kan_forsvinde(c)]
                    if stabile:
                        return max(stabile, key=lambda c: c.reg_seq)
                return max(kan, key=lambda c: c.reg_seq)
            # Ingen melder vaerktoejet. Fallbacken nedenfor findes for klienter
            # der slet ikke annoncerer capabilities (aeldre broer) — den maa
            # IKKE sende et enhedsspecifikt kald til en maskine der umuligt kan
            # udfoere det. Maalt 7/9: telefonen var slukket, og phone_location
            # blev routet til desk-broen, som svarede «unknown_tool» efter 20
            # sekunders ventetid. Et aerligt «ingen bro» er langt bedre — saa
            # kan kalderen vaekke telefonen eller sige det som det er.
            tavse = [c for c in klienter.values() if not (c.capabilities or ())]
            if not tavse:
                return None
            return max(tavse, key=lambda c: c.reg_seq)
        return self._foretrukken(klienter)

    def list_bridges(self, user_id: str) -> list[BridgeConnection]:
        """Alle forbundne klienter for en bruger (computer OG telefon)."""
        return list(self.klienter_for(user_id).values())

    def list_user_ids(self) -> list[str]:
        """user_id'er med en aktiv bro (til bro_broker / override-switch)."""
        return list(self._snapshot())

    def clear(self) -> None:
        """Test helper — drop all registrations."""
        with self._lock:
            droppet = [conn for klienter in self._by_user.values() for conn in klienter.values()]
            self._by_user.clear()
            self._offline.clear()  # hvad der var offline hører til de registreringer der netop blev droppet
        for conn in droppet:
            conn.cancel_all_pending(reason="registry_cleared")

    async def dispatch(
        self,
        *,
        user_id: str,
        tool: str,
        args: dict[str, Any],
        timeout_s: float = _DEFAULT_TIMEOUT_S,
        allow_cross_process: bool = True,
        on_output: Callable[..., None] | None = None,
    ) -> dict[str, Any]:
        """Send tool_invoke to user's bridge, await result or timeout.

        Returns {"status": "ok"|"error", "result": ..., "error": ...}.
        Never raises — errors are returned in the dict.

        ``allow_cross_process``: når der ikke findes en LOKAL bro for
        user_id, forward'es dispatchen over localhost-HTTP til api-procesen
        (hvor desk-broen lever). Det interne endpoint kalder dispatch med
        allow_cross_process=False, så api ALDRIG forwarder videre → ingen
        uendelig løkke. Fail-safe: enhver forward-fejl degraderer til
        bridge_not_connected (uændret adfærd når api reelt mangler broen).
        """
        bridge = self.get_bridge(user_id, tool=tool)
        if bridge is None:
            return await self._dispatch_without_local_bridge(
                user_id=user_id, tool=tool, args=args,
                timeout_s=timeout_s, allow_cross_process=allow_cross_process,
                stage="lookup", on_output=on_output,
            )

        correlation_id = str(uuid.uuid4())
        loop = asyncio.get_event_loop()
        fut: asyncio.Future = loop.create_future()
        # Pair future with its owning loop so deliver_result can marshal
        # set_result correctly when WS handler runs on a different loop.
        bridge.register_pending(correlation_id, fut, loop, on_output)

        logger.debug(
            "[bridge-dispatch] START corr=%s tool=%s user=%s timeout=%.1fs pending=%d",
            correlation_id, tool, user_id, timeout_s, len(bridge._pending),
        )

        try:
            invoke_kwargs = {"stream_output": True} if on_output is not None else {}
            await bridge.send_invoke(
                correlation_id=correlation_id,
                tool=tool,
                args=args,
                timeout_ms=int(timeout_s * 1000),
                **invoke_kwargs,
            )
            logger.info("[bridge-dispatch] SENT corr=%s", correlation_id)
        except Exception as exc:
            bridge._pending.pop(correlation_id, None)
            # Stale/lukket WS (race mellem disconnect-oprydning og dispatch): evict den
            # døde bro og fald tilbage til presence/forward-stien i stedet for at lække
            # den rå ASGI-fejl ud som bridge_send_failed (16× bridge_not_connected +
            # 2× 'send efter close' i live-diagnosen 4. jul).
            # ── EN ANDEN LOKAL KLIENT FOERST (14/9-2026) ────────────────────
            # Bjoern: «Et run maa aldrig doe».
            #
            # Kan klienten ikke tage kaldet, er det ligegyldigt HVORDAN fejlen
            # staves — der sad maaske en anden klient hos samme bruger der kan
            # udfoere det. Maalt i aften: telefonen forsvandt midt i arbejdet
            # mens desk-appen sad forbundet hele tiden, og broen forwardede
            # videre til en anden PROCES uden at proeve den.
            #
            # Vagten laa foer bag `_looks_like_closed_ws`, altsaa bag en
            # stregmatch paa exceptionens tekst. Det er praecis den slags der
            # holder op med at virke naar et bibliotek omformulerer sin fejl.
            #
            # Kun ÉT ekstra forsoeg: `_evict_if_current` har fjernet den doede
            # bro, saa `get_bridge` kan ikke give den samme igen, og en loekke
            # over alle klienter ville goere et doedt kald til en runde af
            # timeouts. En aerlig fejl er bedre end en langsom.
            self._evict_if_current(user_id, bridge, reason="send_failed")
            anden = self.get_bridge(user_id, tool=tool)
            if anden is not None and anden is not bridge:
                logger.warning(
                    "[bridge-dispatch] FAILOVER corr=%s user=%s -> client=%s",
                    correlation_id, user_id, self._client_key(anden),
                )
                return await self.dispatch(
                    user_id=user_id, tool=tool, args=args,
                    timeout_s=timeout_s, allow_cross_process=allow_cross_process,
                    on_output=on_output,
                )
            if "bridge_closed" in str(exc) or _looks_like_closed_ws(exc):
                logger.warning("[bridge-dispatch] STALE_WS_EVICTED corr=%s user=%s", correlation_id, user_id)
                return await self._dispatch_without_local_bridge(
                    user_id=user_id, tool=tool, args=args,
                    timeout_s=timeout_s, allow_cross_process=allow_cross_process,
                    stage="post_stale_evict", on_output=on_output,
                )
            logger.error("[bridge-dispatch] SEND_FAIL corr=%s err=%s", correlation_id, exc)
            return {
                "status": "error",
                "result": None,
                "error": f"bridge_send_failed: {exc!s}"[:200],
            }

        try:
            result = await asyncio.wait_for(fut, timeout=timeout_s)
            logger.debug(
                "[bridge-dispatch] RECV corr=%s status=%s pending=%d",
                correlation_id, result.get("status"), len(bridge._pending),
            )
            return result
        except asyncio.CancelledError:
            bridge._pending.pop(correlation_id, None)
            logger.warning(
                "[bridge-dispatch] CANCELLED corr=%s pending=%d",
                correlation_id, len(bridge._pending),
            )
            return {
                "status": "error",
                "result": None,
                "error": "bridge_call_cancelled",
            }
        except asyncio.TimeoutError:
            bridge._pending.pop(correlation_id, None)
            logger.error(
                "[bridge-dispatch] TIMEOUT corr=%s after %.1fs pending=%d",
                correlation_id, timeout_s, len(bridge._pending),
            )
            return {
                "status": "error",
                "result": None,
                "error": f"bridge_timeout after {timeout_s}s",
            }

    async def _dispatch_without_local_bridge(
        self,
        *,
        user_id: str,
        tool: str,
        args: dict[str, Any],
        timeout_s: float,
        allow_cross_process: bool,
        stage: str,
        on_output: Callable[..., None] | None = None,
    ) -> dict[str, Any]:
        """Ingen LEVENDE lokal bro for user_id (aldrig registreret, eller netop evictet
        som stale). Afgør deterministisk hvad der sker via presence:

        - Presence siger EN ANDEN proces holder broen → forward til DEN proces' port
          (api:8080 / runtime:8011 kører samme app). Retter self-loop'et hvor forward
          altid ramte api selv når broen sad i runtime.
        - Presence populeret men user_id fraværende → ægte mismatch/ingen bro → diagnose.
        - Presence tom/utilgængelig → bevar konservativ gammel adfærd (forward til api),
          så den fungerende autonome-forward ikke brækkes ved cache-blip.
        - allow_cross_process=False (vi ER forward-målet) → definitiv: diagnose.
        """
        if not allow_cross_process:
            diag = self._diagnose_no_bridge(user_id, stage=f"{stage}_terminal", tool=tool)
            return {"status": "error", "result": None,
                    "error": "bridge_not_connected", "diagnosis": diag}

        try:
            from core.services import bridge_presence
            from core.services.central_xproc import process_role
            presence = bridge_presence.all_presence()
            own_role = process_role()
        except Exception:
            presence, own_role = {}, ""

        if presence and self._k(user_id) not in presence:
            diag = self._diagnose_no_bridge(user_id, stage=f"{stage}_pre_forward", tool=tool)
            return {"status": "error", "result": None,
                    "error": "bridge_not_connected", "diagnosis": diag}

        # Deterministisk mål: den proces presence siger holder broen. Ukendt → api
        # (konservativ). Peger presence på VORES egen proces men vi har ingen lokal
        # bro → stale presence (bro døde, TTL ikke udløbet) → diagnose i stedet for
        # at forwarde til os selv (self-loop).
        target_role = str((presence.get(self._k(user_id)) or {}).get("process") or "") if presence else ""
        if target_role and own_role and target_role == own_role:
            # Er aarsagen at ingen FORBUNDET klient kan vaerktoejet, er presence
            # ikke gammel — den er sand. Diagnosen afgoer navnet, saa stage'en
            # ikke paastaar en procesgraense der ikke er problemet (8/10-2026).
            diag = self._diagnose_no_bridge(user_id, stage=f"{stage}_probe", tool=tool)
            if diag.get("reason") != "no_capable_client":
                diag = self._diagnose_no_bridge(
                    user_id, stage=f"{stage}_stale_presence", tool=tool)
            return {"status": "error", "result": None,
                    "error": "bridge_not_connected", "diagnosis": diag}

        target_port = _port_for_process(target_role) if target_role else _api_port()
        return await self._forward_cross_process(
            user_id=user_id, tool=tool, args=args,
            timeout_s=timeout_s, target_port=target_port,
            on_output=on_output,
        )

    async def _forward_cross_process(
        self,
        *,
        user_id: str,
        tool: str,
        args: dict[str, Any],
        timeout_s: float,
        target_port: Optional[int] = None,
        on_output: Callable[..., None] | None = None,
    ) -> dict[str, Any]:
        """HTTP-forward dispatch til den proces der holder broen (dens interne endpoint).

        ``target_port`` vælges af kalderen ud fra presence (api:8080 / runtime:8011);
        None → api (konservativ default). Self-safe: fanger ALT og degraderer til
        bridge_not_connected, så en forward-fejl (proces nede, connection refused,
        timeout) aldrig hænger den autonome løkke og bevarer uændret adfærd når broen
        reelt mangler.
        """
        token = internal_dispatch_token()
        if not token:
            # Uden delt secret kan vi ikke forwarde sikkert → uændret adfærd.
            logger.warning(
                "[bridge-dispatch] CROSS_PROCESS_NO_TOKEN user=%s — bridge_not_connected",
                user_id,
            )
            return {"status": "error", "result": None, "error": "bridge_not_connected"}

        port = int(target_port) if target_port else _api_port()
        url = f"http://127.0.0.1:{port}{_INTERNAL_DISPATCH_PATH}"
        # Læse-timeout en anelse længere end operator-timeouten, så bro-rundturen
        # i api-procesen kan nå at fuldføre før vores HTTP-klient giver op.
        read_timeout = float(timeout_s) + 10.0
        try:
            import httpx

            timeout = httpx.Timeout(connect=3.0, read=read_timeout, write=5.0, pool=3.0)
            request_body = {
                "user_id": user_id,
                "tool": tool,
                "args": args,
                "timeout_s": timeout_s,
                "stream_output": on_output is not None,
            }
            async with httpx.AsyncClient(timeout=timeout) as client:
                if on_output is None:
                    resp = await client.post(
                        url,
                        json=request_body,
                        headers={_INTERNAL_TOKEN_HEADER: token},
                    )
                else:
                    async with client.stream(
                        "POST",
                        url,
                        json=request_body,
                        headers={_INTERNAL_TOKEN_HEADER: token},
                    ) as streamed:
                        if streamed.status_code != 200:
                            return {"status": "error", "result": None,
                                    "error": "bridge_not_connected"}
                        async for line in streamed.aiter_lines():
                            if not line:
                                continue
                            frame = json.loads(line)
                            if frame.get("type") == "output_delta":
                                try:
                                    values = {
                                        "stream": str(frame.get("stream") or "stdout"),
                                        "seq": int(frame.get("seq") or 0),
                                        "chunk": str(frame.get("chunk") or ""),
                                    }
                                    if frame.get("truncated"):
                                        values["truncated"] = True
                                    on_output(**values)
                                except Exception as exc:
                                    logger.debug("cross-process output callback failed: %s", exc)
                                continue
                            if frame.get("type") == "result":
                                return {key: value for key, value in frame.items()
                                        if key != "type"}
                            if "status" in frame:  # legacy unframed terminal JSON
                                return frame
                    return {"status": "error", "result": None,
                            "error": "bridge_not_connected"}
            if resp.status_code != 200:
                logger.warning(
                    "[bridge-dispatch] CROSS_PROCESS_HTTP_%s user=%s — bridge_not_connected",
                    resp.status_code, user_id,
                )
                return {"status": "error", "result": None, "error": "bridge_not_connected"}
            data = resp.json()
            if not isinstance(data, dict) or "status" not in data:
                return {"status": "error", "result": None, "error": "bridge_not_connected"}
            logger.info(
                "[bridge-dispatch] CROSS_PROCESS_OK user=%s tool=%s status=%s",
                user_id, tool, data.get("status"),
            )
            return data
        except Exception as exc:
            logger.warning(
                "[bridge-dispatch] CROSS_PROCESS_FAIL user=%s err=%s — bridge_not_connected",
                user_id, exc,
            )
            return {"status": "error", "result": None, "error": "bridge_not_connected"}


# Module-level singleton — one registry per Python process
bridge_registry = BridgeRegistry()


# ── Main-loop reference (for thread-safe coroutine submission) ──────────
#
# The bridge's WebSocket lives on uvicorn's main asyncio loop. When sync
# tool-handlers want to call dispatch() from a worker thread, they need
# to run the coroutine ON the main loop (not on a thread-local loop) —
# otherwise ws.send_json races with concurrent traffic and the result
# delivery never wakes the awaiter.
#
# Use asyncio.run_coroutine_threadsafe(coro, get_main_loop()) from sync
# code, then call .result(timeout=...) on the returned concurrent.futures.
# Future. This gives us a clean thread → main-loop bridge.

_main_loop: Optional[asyncio.AbstractEventLoop] = None


def set_main_loop(loop: asyncio.AbstractEventLoop) -> None:
    """Register the main uvicorn loop. Called from app startup."""
    global _main_loop
    _main_loop = loop


def get_main_loop() -> Optional[asyncio.AbstractEventLoop]:
    """Return the registered main loop, or None if not set yet."""
    return _main_loop
