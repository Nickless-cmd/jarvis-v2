"""Fenced, session-neutral execution of one Routine run."""
from __future__ import annotations

import hashlib
import logging
import threading
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Callable

from core.runtime import db_routines
from core.services.agentic_execution import (
    ExecutionResult,
    ModelDriver,
    RoutineExecutionAdapter,
    ToolCall,
    ToolResult,
    UsageRecord,
    execute_agentic,
)
from core.services.routine_run_recorder import RoutineRunRecorder
from core.services.routine_types import AccessScope, RoutineExecutionContext


_log = logging.getLogger(__name__)

#: Hvor mange kø-kørsler ét tick må sætte til side før det giver op.
#: Grænsen findes fordi en kø af blokerede kørsler ellers ville koste et
#: opslag pr. række hvert tick. Ti dækker de normale tilfælde; resten
#: kommer til ved næste tick.
_ROUTE_CANDIDATES_PER_TICK = 10


def publish_operational_failure(
    *, routine_id: str, run_id: str, component: str,
) -> None:
    """Best-effort fixed-schema projection; never expose execution content."""
    try:
        from core.services.routine_diagnostics import project_failure, publish_failure

        projection = project_failure(RuntimeError("routine execution failed"), {
            "routine_id": routine_id,
            "run_id": run_id,
            "trusted_component": component,
        })
        publish_failure(projection)
    except Exception:
        _log.warning("routine failure projection could not be published", exc_info=True)


_alerted_runs: set[str] = set()


def _alert_owner(text: str, run_id: str) -> None:
    """Råb op til ejeren gennem INDBOKKEN — ikke gennem chatten.

    Rettet 6/12-2026: funktionen skrev både til indbakken OG direkte i ejerens
    app-session, så en blokeret rutine landede som en assistent-besked midt i
    samtalen oveni indbakke-posten. Det er netop den dobbelte levering Bjørn
    bad om at slippe for: «alle disse beskeder der starter med [SYSTEM — IKKE
    FRA BJØRN] bør kun vises i mit notifikations feed og ikk dumpe ind i mit
    chatview» (5/10-2026). Indbakken kan sige «der er noget nyt» uden at dumpe
    indhold; chatten er stedet hvor vi taler.
    """
    from core.identity.owner_resolver import owner_user_id
    from core.services.inbox_state import registrer_kilde

    owner = str(owner_user_id() or "").strip()
    if owner:
        registrer_kilde(
            bruger_id=owner, kildetype="routine_event",
            kilde_id=f"{run_id}:ollama_blocked", kilde_ejer="jarvis",
            beskrivelse=text,
        )


class StaleRoutineLease(RuntimeError):
    """The worker no longer owns the run generation."""


@dataclass(frozen=True)
class RunClaim:
    run_id: str
    routine_id: str
    owner_user_id: str
    lease_generation: int
    lease_expires_at: str


@dataclass(frozen=True)
class RunState:
    run_id: str
    routine_id: str
    status: str
    diagnostic_code: str
    lease_generation: int


def _claim(row: dict) -> RunClaim:
    return RunClaim(
        run_id=str(row["run_id"]),
        routine_id=str(row["routine_id"]),
        owner_user_id=str(row["owner_user_id"]),
        lease_generation=int(row["lease_generation"]),
        lease_expires_at=str(row["lease_expires_at"]),
    )


def _state(row: dict) -> RunState:
    return RunState(
        run_id=str(row["run_id"]),
        routine_id=str(row["routine_id"]),
        status=str(row["status"]),
        diagnostic_code=str(row.get("diagnostic_code") or ""),
        lease_generation=int(row["lease_generation"]),
    )


def _stale(exc: ValueError) -> StaleRoutineLease:
    return StaleRoutineLease("routine lease is no longer current")


# ── Værktøjsadgang for en rutine ─────────────────────────────────────────────
#
# Målt 25/10-2026: et rutine-run svarede «jeg har ikke adgang til et
# madopskrift-værktøj» med ``input_tokens=0``. Årsagen var ikke modellen men
# TRE led der alle manglede: ``RoutineRuntime`` byggede ``RoutineRunner()``
# uden executor, ``_ProviderDriver`` sendte ``requires_tools=False`` og læste
# aldrig ``tool_calls`` tilbage, og en rutine havde ingen oprindelse i
# værktøjspolitikken. De tre er rettet hver for sig; her bindes de sammen.
#
# Executoren er bundet til rutinens EJER, ikke til processen der kører den.
# Uden det ville Michelles rutine læse i Bjørns workspace — samme lækage som
# ``fire_session_id`` havde, blot i værktøjsvejen.


def _standard_provider() -> str:
    """Modellen et rutine-run bruger når rutinen ikke selv peger på én.

    Bjørn 25/10-2026: «Brug ollama lane». Det er også den rigtige kobling —
    ollama-lanen er husets autonome model (heartbeat/dream), og den kan
    værktøjer via sin native /api/chat (målt samme dag: tre rigtige
    madopskrift-kald). Cheap-lane-puljen kunne ALDRIG bruge værktøjer: den
    tager slet ikke imod et ``tools``-argument, og valgte
    ``chinaapi/agnes-3.0-flash`` som svarede «jeg er en tekstbaseret
    AI-model» med ``input_tokens=0``.
    """
    try:
        from core.runtime.settings import load_settings

        indstillinger = load_settings()
        return (
            str(getattr(indstillinger, "heartbeat_model_provider", "") or "").strip()
            or str(getattr(indstillinger, "visible_model_provider", "") or "").strip()
        )
    except Exception:  # noqa: BLE001 — et manglende opslag må ikke vælte kørslen
        _log.warning("rutine: kunne ikke slå standard-udbyder op", exc_info=True)
        return ""


def _standard_model() -> str:
    """Se :func:`_standard_provider` — samme måling, samme grund."""
    try:
        from core.runtime.settings import load_settings

        indstillinger = load_settings()
        return (
            str(getattr(indstillinger, "heartbeat_model_name", "") or "").strip()
            or str(getattr(indstillinger, "visible_model_name", "") or "").strip()
        )
    except Exception:  # noqa: BLE001 — et manglende opslag må ikke vælte kørslen
        _log.warning("rutine: kunne ikke slå standard-model op", exc_info=True)
        return ""


#: Det kuraterede kerne-sæt en rutine får når den ikke selv peger på værktøjer.
#:
#: MÅLT 25/10-2026: med alle 111 tilladte værktøjer valgte ollama-modellen
#: ``recall`` og ``note_list`` — men ALDRIG ``madopskrift`` — og svarede
#: derefter «jeg har ikke adgang til et madopskrift-værktøj». Med det samme
#: værktøj i et sæt på 1–2 kaldte den det tre gange med rigtige danske
#: søgeord. Bredden var problemet, ikke værktøjet: et skema på 111 funktioner
#: drukner det relevante. Sættet her er de opgaver en rutine faktisk løser —
#: læse, søge, huske, hente data, handle og skrive.
#:
#: En rutine kan pege på sit eget sæt med ``permission_policy["tools"]``
#: (liste af navne). Det krydses ALTID med det tilladte sæt, så en politik
#: aldrig kan udvide adgangen — kun indsnævre den.
_RUTINE_KERNE_TOOLS: frozenset[str] = frozenset({
    # Læse og søge
    "read_file", "find_files", "search", "read_tool_result",
    "web_search", "web_fetch",
    # Hukommelse
    "recall", "search_memory", "remember_this", "read_memory_topic",
    # Sansearkiv (28/10-2026). Uden disse kunne en rutine LÆSE sit arkiv men
    # ikke skrive i det — og natrutinen, hvis hele formål er at sanse og
    # arkivere, meldte `succeeded` med nul indlæg i fire døgn.
    #
    # Målt 28/10-2026 på `run_f43a8b354a864f0d846beec34930b73f`: kørslen
    # svarede «Sanseværktøjerne var ikke i denne kørsels capability scope» med
    # alle fire markeret ✗. Årsagen var ikke `ORIGIN_TOOLS` — den var denne
    # liste: `_rutine_tools_payload` falder tilbage til
    # `_RUTINE_KERNE_TOOLS & tilladte` når rutinen ikke har en `tools`-policy
    # (natrutinens policy er kun `{"max_rounds": 20}`), så et værktøj der ikke
    # står HER når aldrig modellen, uanset hvad politikken i øvrigt tillader.
    #
    # Det er sansning, ikke handling i verden: at se og lytte er perception,
    # samme klasse som `read_file`, og `dream`-originens sæt har dem allerede.
    # Rutinen gjorde det RIGTIGE ved at nægte at digte indtryk — fejlen var at
    # den ikke måtte sanse.
    "look_around", "mic_listen", "record_sensory_memory",
    "recall_sensory_memories",
    # Data og handling
    "madopskrift", "get_weather", "home_assistant",
    "notify_user", "send_push_notification",
    # Levering (18/11-2026). `notify_user` går pr. definition til EJEREN, så en
    # rutine der skal nå en ANDEN person (Michelles og Mikkels morgenbrief)
    # havde ingen vej ud: `send_discord_dm` var tilladt for origin `routine`,
    # men stod ikke i dette sæt — og sættet er det der afgør hvad modellen ser.
    # Målt 13.–18/11-2026: hver kørsel svarede «værktøjet findes ikke i denne
    # kørsel», gemte briefen som note og meldte alligevel `succeeded`. Den
    # 11/11 virkede den — den sidste kørsel på session-stien, som bar
    # sessionens eget værktøjssæt. Da rutinerne 12/11 flyttede til baggrund,
    # arvede de dette sæt i stedet, og leveringsevnen forsvandt uden en fejl.
    "send_discord_dm", "vis_widget",
    # Skrive og notere
    "write_file", "edit_file", "note_add", "note_list",
    # Planer
    "goal_list", "todo_add", "todo_list",
    # Bogføring af egne fund (27/11-2026). `flag_side_task` stod i bund-sættet
    # og var dermed TILLADT for origin `routine` — men ikke her, og
    # `_rutine_tools_payload` krydser de to sæt. En rutine kunne derfor per
    # konstruktion ikke efterlade sig en side-opgave, mens kørslen meldte
    # `succeeded`. Samme fælde som sanseværktøjerne 28/10 og `send_discord_dm`
    # 13.–18/11: navnet stod i politikken, men ikke i det sæt modellen ser.
    # Målt 27/11-2026: alle 13 aktive rutiner har `tools=None`, så de falder
    # tilbage til netop denne liste.
    "flag_side_task",
})


def _rutine_tools_payload(context: RoutineExecutionContext) -> list[dict]:
    """Værktøjsskemaet denne rutine må byde modellen. Tom = værktøjs-fri."""
    if str(getattr(context, "capability_scope", "") or "") == "system":
        # Systemrutiner (heartbeat/dream) er rammer, ikke opgaver: de skal ikke
        # kunne nå ud i verden. De beholder den værktøjs-fri adfærd.
        return []
    try:
        from core.tools.autonomous_tool_policy import allowed_tools_for_origin
        from core.tools.simple_tools_definitions import TOOL_DEFINITIONS
    except Exception:  # noqa: BLE001 — et manglende skema må ikke vælte kørslen
        _log.warning("rutine: kunne ikke indlæse værktøjsskemaet", exc_info=True)
        return []
    tilladte = allowed_tools_for_origin("routine")

    politik = getattr(context, "permission_policy", None) or {}
    eget = politik.get("tools") if isinstance(politik, dict) else None
    if isinstance(eget, (list, tuple, set, frozenset)):
        ønsket = {str(n).strip() for n in eget if str(n).strip()}
        # Krydses med det tilladte sæt: en rutine-politik kan indsnævre, aldrig
        # udvide. Ukendte navne ignoreres stille — de findes ikke i skemaet.
        valgte = ønsket & tilladte
    else:
        valgte = _RUTINE_KERNE_TOOLS & tilladte

    return [
        definition for definition in TOOL_DEFINITIONS
        if str((definition.get("function") or {}).get("name") or "") in valgte
    ]


def _rutine_max_rounds(context: RoutineExecutionContext) -> int:
    """Læs et afgrænset rundebudget fra rutinens egen policy."""
    policy = getattr(context, "permission_policy", None) or {}
    raw = policy.get("max_rounds", 8) if isinstance(policy, dict) else 8
    if isinstance(raw, bool):
        return 8
    try:
        value = int(raw)
    except (TypeError, ValueError):  # Ugyldig brugerpolicy falder sikkert til standarden.
        return 8
    return max(2, min(value, 64))


@contextmanager
def _ejer_kontekst(owner_user_id: str, *, run_id: str = ""):
    """Kør blokken som rutinens ejer: workspace, oprindelse og autonomi.

    Workspacet slås op på det KANONISKE id via ``get_user``. ``workspace_dir``
    kan ikke bruges her — den kræver et Discord-id og nægter ellers (målt
    25/10-2026), så et rutine-run ville fejle på kontekst frem for på arbejde.
    """
    from core.services import run_autonomy_context as autonomy
    from core.identity.workspace_context import current_session_id, reset_context, set_context

    workspace = ""
    try:
        from core.identity.user_db import get_user

        bruger = get_user(owner_user_id) or {}
        workspace = str(bruger.get("workspace") or "").strip()
    except Exception:  # noqa: BLE001 — kontekst er et gode, ikke en forudsætning
        _log.warning("rutine: kunne ikke slå workspace op for ejeren", exc_info=True)

    ws_token = None
    if workspace:
        ws_token = set_context(workspace_name=workspace, user_id=owner_user_id,
                               session_id=current_session_id())
    aut_token = autonomy.set_autonomous(True)
    presence_token = autonomy.set_user_present(False)
    try:
        with autonomy.run_identity_scope(run_id or "routine", origin="routine"):
            yield
    finally:
        try:
            autonomy.reset_user_present(presence_token)
        except Exception:  # noqa: BLE001
            pass
        try:
            autonomy.reset_autonomous(aut_token)
        except Exception:  # noqa: BLE001
            pass
        if ws_token is not None:
            try:
                reset_context(ws_token)
            except Exception:  # noqa: BLE001
                pass


def build_tool_executor(owner_user_id: str, *, run_id: str = "") -> Callable[[ToolCall], object]:
    """Executor for ét rutine-run, scopet til rutinens ejer.

    ``execute_tool_force`` bruges fordi et rutine-run er forhåndsgodkendt af
    sin ejer: der findes ingen dialog at parkere i. Politikken håndhæves
    stadig — ``is_allowed`` siger nej til alt uden for rutinens sæt, og et
    destruktivt kald rammer fortsat sin egen gate.
    """

    def _executér(call: ToolCall) -> object:
        from core.tools.simple_tools import execute_tool_force
        from core.tools.tool_result_format import format_tool_result_for_model

        with _ejer_kontekst(owner_user_id, run_id=run_id):
            from core.tools.autonomous_tool_policy import is_allowed

            if not is_allowed(call.name):
                return (
                    f"[Tool {call.name} error: ikke tilladt i en rutine-kørsel]"
                )
            try:
                raw = execute_tool_force(call.name, dict(call.arguments or {}))
            except Exception as exc:  # noqa: BLE001 — fejlen skal til MODELLEN
                return f"[Tool {call.name} error: {type(exc).__name__}: {exc}]"
            if not isinstance(raw, dict):
                raw = {"status": "ok", "text": str(raw)}
            if str(raw.get("status") or "") == "approval_needed":
                # En rutine har ingen at spørge. At parkere kørslen ville
                # efterlade den halvt udført uden nogen der kan frigive den.
                return f"[Tool {call.name} kræver godkendelse — ikke muligt i en rutine]"
            # G2 (Bjoern 8/12-2026): den nye vej leverer en afgraenset
            # projektion. Den gamle vej maa derfor ikke foere raadata tilbage i
            # modelkonteksten for det samme resultat.
            # Kaldet ligger INDE i ejer-konteksten (rettet 9/12-2026): uden for
            # den findes ingen verificeret principal, og projektionen faldt
            # derfor altid tilbage til den gamle vej i drift — altsaa virkede
            # den kun i test. Et vaern der ikke bliver kaldt, beskytter intet.
            from core.services.reference_contract import (
                ReferenceViewRefused,
                model_view_for_result,
            )

            try:
                bounded = model_view_for_result(call.name, raw)
            except ReferenceViewRefused as exc:
                # Resultatet var stort nok til at vaere en reference, og
                # referencen blev afvist. Den gamle vej maa derfor IKKE
                # levere raadata — saa ville afvisningen vaere en alternativ
                # adgangsvej til praecis det data referencen beskyttede.
                return (
                    f"[Tool {call.name}: resultatet kunne ikke leveres "
                    f"autoriseret — {exc}]"
                )
            if bounded is not None:
                return bounded
            return format_tool_result_for_model(call.name, raw)

    return _executér


class RoutineRunRepository:
    def claim(
        self, run_id: str, *, holder: str, now: datetime | None = None,
    ) -> RunClaim | None:
        row = db_routines.claim_run(run_id, holder=holder, now=now, lease_seconds=90)
        return None if row is None else _claim(row)

    def reclaim(
        self, run_id: str, *, expected_generation: int, holder: str,
        now: datetime | None = None,
    ) -> RunClaim:
        try:
            return _claim(db_routines.reclaim_run(
                run_id, expected_generation=expected_generation, holder=holder,
                now=now, lease_seconds=90,
            ))
        except ValueError as exc:
            raise _stale(exc) from exc

    def assert_current(
        self, run_id: str, *, generation: int, holder: str | None = None,
    ) -> dict:
        try:
            return db_routines.assert_current_run_lease(
                run_id, expected_generation=generation, holder=holder,
            )
        except ValueError as exc:
            raise _stale(exc) from exc

    def renew(self, run_id: str, *, generation: int, holder: str) -> RunClaim:
        try:
            return _claim(db_routines.renew_run_lease(
                run_id, holder=holder, expected_generation=generation, lease_seconds=90,
            ))
        except ValueError as exc:
            raise _stale(exc) from exc

    def get_run(self, run_id: str, *, decrypt_for: str | None = None) -> RunState | dict:
        row = db_routines.get_run(run_id, decrypt_for=decrypt_for)
        if row is None:
            raise KeyError(run_id)
        return row if decrypt_for is not None else _state(row)

    def next_queued_run(self, *, exclude: set[str] | None = None) -> RunState | None:
        row = db_routines.next_queued_run(exclude=exclude)
        return None if row is None else _state(row)

    def record_tool_dispatch_started(
        self, run_id: str, *, generation: int, call: ToolCall,
        holder: str | None = None, now: datetime | None = None,
    ) -> dict:
        try:
            return db_routines.record_tool_effect_started(
                run_id=run_id, call_id=call.call_id, tool_name=call.name,
                expected_generation=generation, holder=holder, now=now,
            )
        except ValueError as exc:
            raise _stale(exc) from exc

    def settle_tool_dispatch(
        self, run_id: str, *, generation: int, call: ToolCall, succeeded: bool,
        holder: str | None = None,
    ) -> dict:
        try:
            return db_routines.settle_tool_effect(
                run_id=run_id, call_id=call.call_id,
                expected_generation=generation, succeeded=succeeded, holder=holder,
            )
        except ValueError as exc:
            raise _stale(exc) from exc

    def list_open_tool_effects(self, run_id: str) -> list[dict]:
        return db_routines.list_open_tool_effects(run_id)

    def transition(
        self, run_id: str, *, status: str, generation: int,
        result: bytes | None = None, diagnostic_code: str = "",
    ) -> RunState:
        try:
            return _state(db_routines.transition_run(
                run_id, to_status=status, expected_generation=generation,
                result=result, diagnostic_code=diagnostic_code,
            ))
        except ValueError as exc:
            raise _stale(exc) from exc

    def complete_success(
        self, run_id: str, *, generation: int, result: bytes,
        delivery_channel: str | None, transcript=None,
    ) -> RunState:
        try:
            return _state(db_routines.complete_run_success(
                run_id, expected_generation=generation, result=result,
                delivery_channel=delivery_channel, transcript=transcript,
            ))
        except ValueError as exc:
            raise _stale(exc) from exc

    def get_failure_count(self, routine_id: str) -> int:
        return db_routines.get_execution_failure_count(routine_id)


class _FencedRecorder:
    def __init__(self, recorder: RoutineRunRecorder):
        self._recorder = recorder

    def append(self, *args, **kwargs):
        try:
            return self._recorder.append(*args, **kwargs)
        except ValueError as exc:
            if "stale routine lease" in str(exc):
                raise _stale(exc) from exc
            raise

    def list(self, *args, **kwargs):
        return self._recorder.list(*args, **kwargs)


class _RunSink:
    def __init__(self, recorder: _FencedRecorder, run_id: str, generation: int):
        self.recorder = recorder
        self.run_id = run_id
        self.generation = generation

    def _append(self, kind: str, payload: dict) -> None:
        self.recorder.append(
            self.run_id, kind=kind, payload=payload, generation=self.generation,
        )

    def model_fragment(self, text: str) -> None:
        self._append("model_fragment", {"text": text})

    def tool_requested(self, call: ToolCall) -> None:
        self._append("tool_requested", {"call_id": call.call_id, "name": call.name})

    def approval_requested(self, call: ToolCall) -> None:
        self._append("approval_requested", {"call_id": call.call_id, "name": call.name})

    def tool_result(self, result: ToolResult) -> None:
        self._append("tool_result", {
            "call_id": result.call_id,
            "name": result.name,
            "succeeded": result.succeeded,
            "output": str(result.output),
        })

    def usage(self, usage: UsageRecord) -> None:
        self._append("usage", {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cost_usd": usage.cost_usd,
        })


class _LeaseProbe:
    def __init__(self, repository: RoutineRunRepository, claim: RunClaim, holder: str):
        self.repository = repository
        self.claim = claim
        self.holder = holder

    def _check(self) -> None:
        row = self.repository.assert_current(
            self.claim.run_id, generation=self.claim.lease_generation, holder=self.holder,
        )
        expires = datetime.fromisoformat(str(row["lease_expires_at"]))
        if (expires - datetime.now(UTC)).total_seconds() <= 30:
            self.claim = self.repository.renew(
                self.claim.run_id, generation=self.claim.lease_generation, holder=self.holder,
            )

    def check_before_effect(self) -> None:
        self._check()

    def check_between_rounds(self) -> None:
        self._check()


class _LeaseKeeper:
    """Fornyer leasen MENS et værktøjskald kører.

    Målt 4/11-2026: to rutine-kørsler (1/11 og 4/11) blev erklæret
    ``tool_outcome_unknown`` af ``reconcile_expired_runs``. Årsagen var ikke
    værktøjet: ét enkelt kald tog 103 s henholdsvis 41 s, mens leasen er 90 s
    og kun blev fornyet af ``_LeaseProbe`` FØR en effect og MELLEM runder.
    Under selve kaldet stod tiden stille — så et langsomt værktøj dræbte sin
    egen lease og blev bagefter dømt som «ukendt udfald», selv om det svarede
    korrekt.

    Tråden her lukker det hul: den fornyer hvert 30. sekund indtil kaldet
    returnerer. Fejler fornyelsen (fx fordi en anden worker har overtaget),
    stopper den stille — ``settle_tool_dispatch`` opdager det og kaster
    ``StaleRoutineLease``, som er den ærlige dom.
    """

    #: Leasen er 90 s; 30 s giver to forsøg før den løber ud.
    INTERVAL_S = 30.0

    def __init__(self, repository: "RoutineRunRepository", run_id: str, holder: str):
        self.repository = repository
        self.run_id = run_id
        self.holder = holder
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._generation = 0

    def _loop(self) -> None:
        while not self._stop.wait(self.INTERVAL_S):
            try:
                claim = self.repository.renew(
                    self.run_id, generation=self._generation, holder=self.holder,
                )
                self._generation = claim.lease_generation
            except ValueError:
                # Leasen er reelt tabt (en anden worker har overtaget). At
                # forny videre ville være at lyve om ejerskabet — stop.
                _log.debug("rutine: leasen er overtaget — fornyelse stopper", exc_info=True)
                return
            except Exception:  # noqa: BLE001 — forbigående fejl må ikke dræbe vagten
                # Målt 15/11-2026: én fejlet fornyelse stoppede tråden for
                # resten af kørslen, og så var leasen udækket igen — vagten
                # døde stille, præcis som den fejl den skulle lukke. En låst
                # DB er forbigående; næste interval prøver igen.
                _log.warning("rutine: lease-fornyelse fejlede — prøver igen", exc_info=True)
                continue

    def __enter__(self) -> "_LeaseKeeper":
        try:
            row = self.repository.assert_current(self.run_id, generation=0, holder=self.holder)
            self._generation = int(row["lease_generation"])
        except Exception:  # noqa: BLE001 — generationen sættes af kalderen
            pass
        self._thread = threading.Thread(
            target=self._loop, name=f"routine-lease-{self.run_id[:12]}", daemon=True,
        )
        self._thread.start()
        return self

    def __exit__(self, *exc_info) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)

    def set_generation(self, generation: int) -> None:
        self._generation = int(generation)


class RoutineRunner:
    def __init__(
        self, *, driver: ModelDriver | None = None,
        tool_executor: Callable[[ToolCall], object] | None = None,
        holder: str | None = None,
    ):
        self.driver = driver
        self.tool_executor = tool_executor
        self.holder = holder or f"routine-worker-{uuid.uuid4().hex}"
        self.repository = RoutineRunRepository()
        self.recorder = _FencedRecorder(RoutineRunRecorder())

    def dispatch_tool(
        self, run_id: str, *, generation: int, call: ToolCall,
        raw_executor: Callable[[ToolCall], object] | None = None,
    ) -> object:
        self.repository.assert_current(run_id, generation=generation, holder=self.holder)
        self.repository.record_tool_dispatch_started(
            run_id, generation=generation, call=call, holder=self.holder,
        )
        succeeded = False
        try:
            executor = raw_executor or self.tool_executor
            if executor is None:
                raise RuntimeError(f"no executor configured for tool {call.name}")
            # Leasen skal holdes i live MENS værktøjet kører — se _LeaseKeeper.
            with _LeaseKeeper(self.repository, run_id, self.holder) as keeper:
                keeper.set_generation(generation)
                output = executor(call)
            succeeded = True
            return output
        finally:
            self.repository.settle_tool_dispatch(
                run_id, generation=generation, call=call, succeeded=succeeded,
                holder=self.holder,
            )

    def _context(self, row: dict, generation: int) -> RoutineExecutionContext:
        definition = dict(row["definition_snapshot"])
        execution = dict(row.get("execution_context") or {})
        workspace = dict(definition.get("workspace") or {})
        instruction = bytes(definition["instruction"])
        return RoutineExecutionContext(
            run_id=str(row["run_id"]),
            routine_id=str(row["routine_id"]),
            routine_version=int(row["routine_version"]),
            owner_user_id=str(row["owner_user_id"]),
            access_scope=AccessScope(str(row["access_scope"])),
            instruction_ref=f"routine:{row['routine_id']}:v{row['routine_version']}",
            instruction_hash=hashlib.sha256(instruction).hexdigest(),
            trigger_inputs=execution,
            workspace_name=str(workspace.get("name") or ""),
            workspace_kind=str(workspace.get("kind") or ""),
            workspace_root=str(workspace.get("root") or ""),
            capability_scope=str(definition["capability_scope"]),
            permission_policy=dict(definition.get("permission_policy") or {}),
            approval_policy=dict(execution.get("approval_policy") or {}),
            provider=str(execution.get("provider") or "") or _standard_provider(),
            model=str(execution.get("model") or "") or _standard_model(),
            lease_generation=generation,
        )

    def run_once(self, run_id: str) -> ExecutionResult:
        claim = self.repository.claim(run_id, holder=self.holder)
        if claim is None:
            raise StaleRoutineLease("routine run is not claimable")
        row = self.repository.get_run(run_id, decrypt_for=claim.owner_user_id)
        context = self._context(row, claim.lease_generation)
        instruction = bytes(row["definition_snapshot"]["instruction"])
        tools_payload = _rutine_tools_payload(context)
        # Den RÅ executor (ejer-scopet) leveres ind til ``dispatch_tool``, som
        # stadig ejer lease-tjekket og værktøjs-events. Uden den omvej ville et
        # værktøjskald kunne køre efter at leasen var udløbet.
        raw_executor = self.tool_executor
        if raw_executor is None and tools_payload:
            raw_executor = build_tool_executor(claim.owner_user_id, run_id=run_id)
        adapter = RoutineExecutionAdapter(
            context,
            instruction=instruction,
            driver=self.driver,
            tool_executor=lambda call: self.dispatch_tool(
                run_id, generation=claim.lease_generation, call=call,
                raw_executor=raw_executor,
            ),
            tools_payload=tools_payload,
            max_rounds=_rutine_max_rounds(context),
        )
        # Leasen skal holdes i live gennem HELE kørslen — også modelkaldet.
        #
        # Målt 13/11-2026: Sansernes Arkiv-rutinen døde med
        # ``lease_expired_after_retries``. Sidste værktøjssvar faldt 17:19:19,
        # den terminale hændelse 17:21:06 — 107 s hvor intet fornyede leasen.
        # ``_LeaseKeeper`` dækkede værktøjskaldet, men modelkaldet — det trin
        # der tager længst tid — var det eneste udækkede, fordi ``_LeaseProbe``
        # kun tjekker FØR en effect og MELLEM runder. Et modelkald over 90 s
        # dræbte derfor sin egen lease, og tre i træk pausede rutinen.
        # Rutinens EGEN samtale sættes som kontekst FØR kørslen, så et værktøj
        # der knytter noget til «den aktive samtale» rammer den flade kørslen
        # vises i.
        #
        # Målt 19/11-2026: morgenbriefen kaldte `vis_widget` 16 gange forgæves.
        # Registreringen kræver en session (uden ophav ville filen dukke op i
        # ENHVER samtale), og et baggrundsrun har ingen — selv om rutinens egen
        # session allerede findes. Uden dette kan en rutine aldrig levere en
        # flade eller et genereret medie; den kan kun skrive tekst.
        #
        # Konteksten er en bekvemmelighed, ikke et krav: fejler den, kører
        # rutinen som før.
        _rutine_sid = ""
        _session_token = None
        _attachment_token = None
        _attachment_scope = True
        try:
            from core.identity.workspace_context import set_session_id
            from core.services import routine_session as _rs_foer

            _title = str((row.get("definition_snapshot") or {}).get("name") or claim.routine_id)
            from core.services.attachment_authorization import pilot_enabled
            from core.services import routine_attachment_authority as _raa
            _rutine_sid = _rs_foer.routine_session_id(claim.routine_id)
            # Mask any inherited HTTP credential even if the pilot changes mid-run.
            _attachment_token = _raa.bind(run_id, self.holder, claim.lease_generation, _rutine_sid)
            _attachment_scope = pilot_enabled()
            if _attachment_scope:
                _raa.ensure_claimed_session(run_id, self.holder, claim.lease_generation, _title)
            else:
                _rutine_sid = _rs_foer.ensure_routine_session(
                    claim.routine_id, title=_title, owner_user_id=claim.owner_user_id,
                )
            _session_token = set_session_id(_rutine_sid)
        except Exception as _exc:
            _rutine_sid = ""
            if _attachment_scope:
                # Never inherit a caller's session after a rejected routine binding.
                from core.identity.workspace_context import set_session_id
                _session_token = set_session_id("")
            logging.getLogger(__name__).warning(
                "routine session context failed for %s: %s", run_id, type(_exc).__name__
            )

        try:
            with _LeaseKeeper(self.repository, run_id, self.holder) as keeper:
                keeper.set_generation(claim.lease_generation)
                result = execute_agentic(
                    adapter,
                    _RunSink(self.recorder, run_id, claim.lease_generation),
                    _LeaseProbe(self.repository, claim, self.holder),
                )
        finally:
            if _attachment_token is not None:
                from core.services import routine_attachment_authority as _raa
                _raa.reset(_attachment_token)
            if _session_token is not None:
                try:
                    from core.identity.workspace_context import reset_context

                    reset_context(_session_token)
                except Exception:
                    logging.getLogger(__name__).debug(
                        "routine session context reset failed for %s", run_id, exc_info=True
                    )
        if result.status == "succeeded":
            delivery_policy = dict(row["definition_snapshot"].get("delivery_policy") or {})
            channel = str(delivery_policy.get("channel") or "desk").strip().lower()
            from core.services.attachment_authorization import pilot_enabled
            _transcript = None
            _use_fenced = _attachment_scope or pilot_enabled()
            if _use_fenced and _rutine_sid:
                try:
                    from core.services.routine_transcript_write import prepare
                    _transcript = prepare(run_id, self.holder, claim.lease_generation, _rutine_sid,
                                          instruction.decode("utf-8", "replace"), result.text)
                except Exception as _exc:
                    logging.getLogger(__name__).warning(
                        "routine transcript preparation failed for %s: %s", run_id, type(_exc).__name__
                    )
            try:
                _kwargs = dict(generation=claim.lease_generation, result=result.text.encode("utf-8"),
                               delivery_channel=channel)
                if _transcript is not None:
                    _kwargs["transcript"] = _transcript
                self.repository.complete_success(run_id, **_kwargs)
                if _transcript is not None:
                    try:
                        _transcript.finish()
                    except Exception as _exc:
                        logging.getLogger(__name__).warning(
                            "routine transcript projection failed: %s", type(_exc).__name__
                        )
            finally:
                if _transcript is not None:
                    try:
                        _transcript.close()
                    except Exception as _exc:
                        logging.getLogger(__name__).warning(
                            "routine transcript lease release failed: %s", type(_exc).__name__
                        )
            from core.services.routine_inbox import project_event_to_inbox

            project_event_to_inbox({
                "owner_user_id": claim.owner_user_id,
                "routine_id": claim.routine_id,
                "run_id": run_id,
                "event_id": f"{run_id}:succeeded",
                "event_type": "succeeded",
            })
            self.record_execution_success(claim.routine_id)
            # Skriv kørslen ind i rutinens EGEN samtale, så den kan læses og
            # besvares fra rutinefladen. Uden dette ligger svaret kun i
            # `routine_runs.result` og er usynligt fra enhver samtale
            # (målt 15/11-2026: 190 kørsler, nul med session).
            try:
                from core.services import routine_session as _rs

                # The legacy writer does not atomically fence the owner stamp.
                # Do not publish even a previously verified run into a session
                # that could have changed hands between validation and append.
                from core.services.attachment_authorization import pilot_enabled
                if _use_fenced:
                    return result

                _sid = _rutine_sid or _rs.ensure_routine_session(
                    claim.routine_id,
                    title=str(
                        (row.get("definition_snapshot") or {}).get("name") or claim.routine_id
                    ),
                    owner_user_id=claim.owner_user_id,
                )
                _rs.append_run(
                    _sid,
                    run_id=run_id,
                    instruction=instruction.decode("utf-8", "replace"),
                    result=result.text,
                )
            except Exception as _exc:  # transcript må ikke vælte en kørsel der lykkedes
                logging.getLogger(__name__).warning(
                    "routine session write failed for %s: %s", run_id, type(_exc).__name__
                )
        elif result.status == "waiting_approval":
            self.repository.transition(
                run_id, status="failed", generation=claim.lease_generation,
                result=result.text.encode("utf-8"), diagnostic_code="action_required",
            )
            from core.services.routine_inbox import project_event_to_inbox

            project_event_to_inbox({
                "owner_user_id": claim.owner_user_id,
                "routine_id": claim.routine_id,
                "event_id": f"{run_id}:action-required",
                "event_type": "action_required",
            })
        else:
            code = result.error_code or result.status
            self.repository.transition(
                run_id, status="failed", generation=claim.lease_generation,
                result=result.text.encode("utf-8"), diagnostic_code=code,
            )
            from core.services.routine_inbox import project_event_to_inbox

            project_event_to_inbox({
                "owner_user_id": claim.owner_user_id,
                "routine_id": claim.routine_id,
                "event_id": f"{run_id}:failed",
                "event_type": "failed",
            })
            publish_operational_failure(
                routine_id=claim.routine_id, run_id=run_id, component="runner",
            )
            self.record_execution_failure(claim.routine_id, run_id=run_id)
        return result

    def run_next(self) -> ExecutionResult | None:
        # Execution mode is a creation-time policy.  The worker routes the
        # occurrence before either execution path may claim its lease.
        from core.services.routine_dispatch import route_next

        # EN BLOKERET KOERSEL MA A IKKE SPERRRE KOEEN (7/12-2026).
        # ``route_next`` returnerer ``pending`` naar en koersel ikke kan routes
        # endnu, men den roerer ikke raekkens status. Foer fik hvert forsoeg
        # den SAMME aeldste raekke, og alle andre koe-koersler ventede bag den.
        # Nu saettes de til side i DENNE tick, saa den naeste kan komme til.
        # De bliver staaende som ``queued`` og forsoeges igen ved naeste tick —
        # en midlertidig blokering maa ikke fryse en rutine.
        set_aside: set[str] = set()
        sidste = None
        for _ in range(_ROUTE_CANDIDATES_PER_TICK):
            outcome = route_next(self, exclude=set_aside)
            if outcome is None:
                break
            if getattr(outcome, "path", "") != "pending":
                return outcome
            run_id = str(outcome.run_id)
            self._record_wait(run_id, str(outcome.reason or "unknown"))
            set_aside.add(run_id)
            sidste = outcome
        return sidste

    def _record_wait(self, run_id: str, reason: str) -> None:
        """Gør ventetiden synlig: en kø-kørsel uden events ser hængt ud.

        MÅLT 6/11-2026: run_58799a5b ventede 20 minutter med NUL events.
        ``route_next`` kendte grunden (``reason``) men kastede den væk. Ét
        event pr. (kørsel, grund) — fast ``event_id`` — så et tick hvert
        sekund ikke oversvømmer tabellen.
        """
        try:
            db_routines.append_run_event(
                run_id=run_id, kind="waiting", payload={"reason": reason},
                event_id=f"{run_id}:waiting:{reason}",
            )
        except Exception:  # noqa: BLE001 — synlighed må ikke vælte køen
            _log.warning("rutine: ventegrund kunne ikke skrives", exc_info=True)
        self._check_ollama_while_waiting(run_id)

    def _check_ollama_while_waiting(self, run_id: str) -> None:
        if _standard_provider() != "ollama":
            return
        try:
            from core.services.ollama_balance import probe_ollama, render_reason

            reading = probe_ollama(_standard_model())
            if not reading.blocked:
                return
            text = render_reason(reading)
            db_routines.append_run_event(
                run_id=run_id, kind="waiting",
                payload={"reason": "ollama_blocked", "detail": text},
                event_id=f"{run_id}:waiting:ollama_blocked",
            )
            if run_id not in _alerted_runs:
                _alerted_runs.add(run_id)
                _alert_owner(
                    f"Rutine-kørsel {run_id} venter: {text}. "
                    "Det ligner en blokering på ollama-kontoen, ikke en kodefejl — "
                    "tjek konto/saldo.",
                    run_id,
                )
        except Exception:  # noqa: BLE001
            _log.warning("rutine: ollama-tjek mislykkedes", exc_info=True)

    def cancel(self, run_id: str) -> RunState:
        return _state(db_routines.cancel_run(run_id))

    def record_execution_success(self, routine_id: str) -> None:
        db_routines.update_execution_failure_count(routine_id, success=True)

    def record_execution_failure(
        self, routine_id: str, *, run_id: str, terminal_diagnostic_code: str = "",
    ) -> int:
        count = db_routines.update_execution_failure_count(routine_id, success=False)
        routine = db_routines.get_routine(routine_id)
        if routine is None:
            raise KeyError(routine_id)
        private = db_routines.get_routine(
            routine_id, decrypt_for=str(routine["owner_user_id"]),
        )
        threshold = int(dict(private.get("failure_policy") or {}).get(
            "consecutive_failures", 3,
        ))
        threshold_reached = count >= max(1, threshold)
        if threshold_reached and terminal_diagnostic_code:
            db_routines.transition_run(
                run_id, to_status="failed",
                diagnostic_code=terminal_diagnostic_code,
            )
        if threshold_reached and routine["status"] == "active":
            db_routines.transition_routine(routine_id, to_status="paused")
            from core.services.routine_inbox import project_event_to_inbox

            project_event_to_inbox({
                "owner_user_id": routine["owner_user_id"],
                "routine_id": routine_id,
                "event_id": f"{run_id}:failure-threshold",
                "event_type": "auto_paused",
            })
        return count
