"""Hvem kaldte hvilket vaerktoej — gjort taelleligt.

## Hvorfor modulet findes

`tool_router._always_core_set()` bygger den faste vaerktoejskerne som «top-N
efter kald de sidste 7 dage». Den har ingen bruger- og ingen rolle-dimension:
én global liste betjener hele husstanden. Bjoern 29/9-2026: «andre brugere har
andre tool saet.. vores maaling holder stadig ikke.»

Han har ret, og det er vaerre end et maaleproblem. Rangeringen KAN ikke skelne,
for identiteten laa inde i `arguments`:

    json_extract(payload_json, '$._runtime_user_id')  ->  None for alle 59.778

Maalt samme dag: 20.408 kald fra ét bruger-id, 3.033 uden id (Jarvis' egne
autonome runs), nul fra nogen anden. Men 63 % af `tool.invoked` manglede
feltet helt, saa selv med den rigtige sti ville taellingen vaere halv.

Derfor loeftes identiteten op i payloadens ROD her, og et manglende id skrives
som ``UKENDT`` i stedet for at blive udeladt: en taelling hvor 63 % falder ud
lyder som et resultat, mens den er et haul. Feltet i ``arguments`` bliver
staaende — elleve steder i kodebasen laeser det derfra.

## Boy Scout

Udskilt fra `simple_tools.py` (2.256 linjer) 29/9-2026 foer aendringen, jf.
reglen i CLAUDE.md. Udgivelsen af `tool.invoked` er en naturlig enhed: den har
ét ansvar, ét kald, og er nu testbar uden at koere et vaerktoej.
"""
from __future__ import annotations

import contextvars
import logging
from contextlib import contextmanager
from typing import Any

logger = logging.getLogger(__name__)

#: Skrives naar identiteten ikke kan fastslaas. En taelling skal kunne vise
#: hvor stort hullet er — ikke skjule det ved at springe raekken over.
UKENDT = "UKENDT"


# ── Interne kald: systemets egen trafik er ikke model-kald (10/10-2026) ─────
#
# Job-pollen er ikke et vaerktoejskald. Den er panelets puls: serveren spoerger
# broen «hvad koerer derovre?», og svaret gaar til et panel — ikke til en model.
# Alligevel gik hvert poll gennem hele observations-laget: `tool.invoked`,
# `tool.completed` (med ~12 abonnenter), outcome-memory og Centralens
# tools-observation. Maalt 10/10: 34.079 events i doegnet = 59 % af HELE
# begivenhedsstroemmen, fra 11.351 kald.
#
# Flaget saettes EET sted — hvor pollens bro-kald faktisk sker
# (`background_jobs._bro_svar`) — og baeres ned gennem kall-stakken. Et
# parameter ville kraeve at hver af de tre kaldere huskede det; det goer denne
# ikke. Konteksten er per-traad, saa et poll i én traad ikke kan slaa
# observation fra for et model-kald i en anden.
_INTERNT_KALD: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "jarvis_internt_tool_kald", default=False,
)


@contextmanager
def internt_kald():
    """Markér kaldet som systemets eget — ikke et model-kald.

    Alt observations-arbejde i tool-laget springes over mens konteksten varer.
    """
    _tok = _INTERNT_KALD.set(True)
    try:
        yield
    finally:
        _INTERNT_KALD.reset(_tok)


def er_internt_kald() -> bool:
    """Er vi inde i et af systemets egne kald? Se `internt_kald`."""
    return _INTERNT_KALD.get()

#: Argumenterne afkortes i eventet. 100 tegn har vaeret grænsen siden
#: begyndelsen; den er BEVARET her med vilje, saa udskillelsen ikke aendrer
#: adfaerd. (Den er for kort til at diagnosticere en lang kommando — en
#: `commit_with_attribution.py`-linje staar afkortet ved «--repo» — men det er
#: en separat beslutning med en lagerpris, ikke noget der hoerer til her.)
ARG_GRAENSE = 100


def _fra_args(arguments: dict[str, Any], navn: str) -> str:
    return str(arguments.get(navn) or "").strip()


def identitet(arguments: dict[str, Any]) -> dict[str, str]:
    """Bruger, samtale og run — fra argumenterne, ellers fra konteksten.

    Bro-kald (desk' `operator_bash`) gaar uden om `simple_tool_executor`, som
    er den der normalt haefter `_runtime_user_id` paa. Derfor spoerges
    contextvar'en ogsaa: er den sat, er svaret rigtigt, og ellers staar der
    ``UKENDT`` — ikke ingenting.
    """
    uid = _fra_args(arguments, "_runtime_user_id")
    if not uid:
        try:
            from core.identity.workspace_context import current_user_id
            uid = str(current_user_id() or "").strip()
        except Exception as exc:  # ImportError/LookupError — kontekst mangler
            logger.debug("tool_call_telemetry: ingen bruger i konteksten: %s", exc)
            uid = ""
    # Run'et spoerges paa SAMME maade — og af samme grund. Maalt 15/10-2026:
    # 1.517 af 4.000 `tool.invoked` (38 %) bar ``UKENDT``, og ALLE var
    # `operator_bash`. Bro-kaldet gaar uden om executoren, saa
    # `_runtime_turn_id` naaede aldrig med, og henfoeringen faldt tilbage til
    # en PROCES-GLOBAL (`run_closure_gate._get_current_run`) som samtidige
    # koersler overskriver for hinanden. Koerslen saetter selv sit run-id i en
    # ContextVar (`set_run_identity`), saa her er svaret det rigtige — ogsaa
    # naar to koersler overlapper.
    rid = _fra_args(arguments, "_runtime_turn_id")
    if not rid:
        try:
            from core.services.run_autonomy_context import current_run_id
            rid = str(current_run_id() or "").strip()
        except Exception as exc:  # ImportError/LookupError — kontekst mangler
            logger.debug("tool_call_telemetry: intet run i konteksten: %s", exc)
            rid = ""
    # ── SIDSTE UDVEJ: RUNNETS EGEN RAEKKE (4/11-2026) ─────────────────────
    #
    # Maalt: 647 af 5.491 `tool.invoked` (13 %) bar `user_id=UKENDT` — og 647
    # af dem havde en AEGTE session (`chat-…`). Moenstret var pr. RUN: hele
    # runs manglede ejeren mens naboerne i samme session havde den.
    #
    # Men ejeren var aldrig ukendt. `visible_runs.user_id` skrives af samme
    # `force_user_id` som binder konteksten, og den stod rigtigt for BEGGE
    # slags runs. Svaret laa altsaa i en raekke vi ikke spurgte.
    #
    # Hvorfor ContextVar'en tabes for netop de runs er IKKE afklaret — stien i
    # `visible_runs` var tavs (rettet i samme commit). Indtil den naeste
    # forekomst kan diagnosticeres, maa taellingen ikke vaere forkert: en
    # ejer-dimension der mangler 13 % kan ikke bruges til det modulet findes
    # for (hvem kalder hvad).
    #
    # Kun naar baade args og kontekst er tomme, og kun med et kendt run-id.
    # Self-safe: enhver fejl lader `UKENDT` staa — hullet skal stadig kunne ses.
    if not uid and rid:
        uid = _ejer_fra_run(rid)
    return {
        "user_id": uid or UKENDT,
        "session_id": _fra_args(arguments, "_runtime_session_id") or UKENDT,
        "run_id": rid or UKENDT,
    }


#: Run-id -> ejer. Et run skifter aldrig ejer, saa opslaget er gyldigt for
#: runnets levetid. Uden cachen ville hvert vaerktoejskald koste en forespoergsel.
_EJER_CACHE: dict[str, str] = {}
_EJER_CACHE_MAX = 512


def _ejer_fra_run(run_id: str) -> str:
    """Ejeren af et synligt run, slaaet op én gang pr. run. "" ved enhver tvivl."""
    if run_id in _EJER_CACHE:
        return _EJER_CACHE[run_id]
    svar = ""
    try:
        from core.runtime.db_core import connect
        with connect() as conn:
            row = conn.execute(
                "SELECT user_id FROM visible_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        svar = str((row["user_id"] if row else "") or "").strip()
    except Exception as exc:  # DB nede/skema aendret — hullet forbliver synligt
        logger.debug("tool_call_telemetry: ejer-opslag for %s fejlede: %s", run_id, exc)
    if len(_EJER_CACHE) >= _EJER_CACHE_MAX:
        _EJER_CACHE.clear()          # simpelt loft; runs er kortlivede
    _EJER_CACHE[run_id] = svar
    return svar


def byg_payload(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Selve eventet. Adskilt fra udgivelsen, saa formen kan testes alene."""
    return {
        "tool": str(name),
        **identitet(arguments or {}),
        "arguments": {k: str(v)[:ARG_GRAENSE] for k, v in (arguments or {}).items()},
    }


def udgiv_tool_invoked(name: str, arguments: dict[str, Any]) -> None:
    """Udgiv `tool.invoked`. Maa ALDRIG braekke et vaerktoejskald."""
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish("tool.invoked", byg_payload(name, arguments))
    except Exception as exc:  # bussen nede / payload userialiserbar
        logger.warning("tool_call_telemetry: kunne ikke udgive tool.invoked for %s: %s",
                       name, exc)


def udgiv_execution_timing(payload: dict[str, Any]) -> None:
    """Publish one terminal timing summary without affecting the tool call."""
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish("tool.execution_timing", payload)
    except Exception as exc:
        logger.warning("tool_call_telemetry: kunne ikke udgive execution timing: %s", exc)


#: Shell-vaerktoejer — kun de baerer baade en kommando OG en exit-kode i
#: resultatet. Det er den raa substans bagud-maalingen kraever: detektoren
#: `silent_chain_break` er en REN funktion af (kommando, exit-kode).
SHELL_TOOLS = frozenset({"bash", "bash_session_run", "operator_bash"})

#: Kommandoen gemmes i completed-eventet op til denne graense. `tool.invoked`
#: klipper ved 100 tegn — for kort til at afgoere kaede-strukturen i en rigtig
#: kommando. Detektoren klipper selv ved 400.
COMMAND_GRAENSE = 400

#: Fil-vaerktoejer. Deres completed-event bar INGEN sti (maalt 29/10-2026):
#: `tool.completed` for `edit_file` var `{tool, status, run_id, tool_use_id}`
#: og intet mere. Foelgen var at spoergsmaalet «skrev jeg til en fil jeg ikke
#: havde laest?» ikke kunne besvares bagud — praecis den maaling der skulle
#: afgoere om en read-before-write-vagt var vaerd at bygge. Et event der ikke
#: baerer det man vil maale, goer maalingen umulig uden at nogen opdager det.
FILE_TOOLS = frozenset({"read_file", "edit_file", "write_file", "stage_edit_file", "stage_write_file"})

#: Stien er kort nok til at gemmes hel. Graensen er mod en enkelt patologisk
#: sti, ikke mod normal brug.
PATH_GRAENSE = 500

#: Verify-vaerktoejer (maalt 17/11-2026). Deres completed-event bar INGEN
#: maal-identifikator: 187 `verify_file_contains`-events i `events` havde nul
#: sti — payloaden var `{tool, status, run_id, tool_use_id}` og intet mere.
#: Foelgen var at R2-telemetriens udfaldsakse ikke kunne afgoere om en strict
#: verify gjaldt netop den fil der blev muteret. Den maalte derfor kun tidslig
#: naerhed: `_REACTION_WINDOW_SECONDS = 60`, mens median latenstid fra mutation
#: til verify er 243 s — vinduet fangede 4 af 27 tilfaelde. Samme fejlform som
#: fil-stien ovenfor: et event der ikke baerer det man vil maale.
#:
#: `verify_file_contains` faar `path` — praecis samme noegle som
#: read_file/write_file/edit_file baerer — fordi det er den noegle parringen
#: mellem en mutation og dens verifikation skal ske paa. De to andre har intet
#: filsystem-maal og faar `verify_target` (unit-navn / URL).
VERIFY_FILE_TOOLS = frozenset({"verify_file_contains"})
VERIFY_TARGET_TOOLS = frozenset({"verify_service_active", "verify_endpoint_responds"})

#: Det forventede substring gemmes i completed-eventet op til denne graense.
#: Uden det kan man se AT en verify svarede ok, men ikke om den gjaldt det man
#: faktisk skrev.
VERIFY_TEXT_GRAENSE = 200

#: Fejl-aarsagen gemmes op til denne graense. Maalt 8/12-2026: `vis_widget`
#: stod med 103 fejl af 311 kald i `tool_usage`, men completed-eventet var
#: `{tool, status, run_id, tool_use_id}` — kun en TAALLER, ingen aarsag. 39 af
#: fejlene kunne derfor ikke klassificeres bagud, og de resterende 64 havde
#: slet intet event. Det er tredje gang samme fejlform i denne fil (fil-stien
#: 29/10, verify-maalet 17/11): et event der ikke baerer det man vil maale.
#: Graensen er mod en patologisk besked, ikke mod normal brug — de faktiske
#: beskeder fra `widget_dokument` er 60-140 tegn.
ERROR_GRAENSE = 300

#: Statusser der betyder «kaldet lykkedes». Samme maengde som
#: `tool_call_observation` bruger til forbrugstaelleren, saa de to maalinger
#: ikke kan blive uenige om hvad en fejl er.
_OK_STATUSSER = frozenset({"ok", "accepted", "completed", "noop"})


def byg_completed_payload(
    name: str,
    status: str,
    arguments: dict[str, Any],
    result: dict[str, Any] | None = None,
    pre_read: bool | None = None,
) -> dict[str, Any]:
    """`tool.completed` — nu med de to felter der goer parringen mulig.

    Frem til 3/10-2026 bar eventet kun ``{tool, status, mutating}``. Et
    ``tool.invoked`` kunne derfor ikke parres med sit svar, og et panel der
    ville vise «hvad koerer lige nu» kunne ikke se forskel paa et kald der var
    i gang og et der var faerdigt — uden at gaette ud fra raekkefoelgen, hvilket
    netop fejler naar to kald gaar i samme runde.

    ``run_id`` og ``tool_use_id`` ligger begge i ``arguments`` allerede
    (``simple_tool_executor`` haefter dem), saa det er en loeftning, ikke en ny
    maaling. Et UI-kald gennem ``execute_tool`` uden om executoren har dem ikke —
    og faar dermed tomme felter, hvilket er den aerlige beskrivelse af et kald
    der ikke hoerer til et model-run.
    """
    args = arguments or {}
    payload = {
        "tool": str(name),
        "status": str(status),
        "run_id": _fra_args(args, "_runtime_turn_id"),
        "tool_use_id": _fra_args(args, "_runtime_tool_use_id"),
        # Receipt-bindingen kommer fra den autoriserede execution-path, ikke
        # fra modelargumenter. `call_id` er ledger-navnet; `tool_use_id`
        # bevares som den eksisterende telemetry-kontrakt.
        "call_id": _fra_args(args, "_runtime_tool_use_id"),
        "operation_key": _fra_args(args, "_runtime_operation_key"),
        "owner": _fra_args(args, "_runtime_owner"),
        "workspace": _fra_args(args, "_runtime_workspace"),
        "execution_target": _fra_args(args, "_runtime_execution_target"),
        "mandate": _fra_args(args, "_runtime_mandate"),
        "round_key": _fra_args(args, "_runtime_round_key"),
    }
    # The executor reserves the file ID before dispatch; chat persistence uses it.
    result_id = _fra_args(args, "_runtime_result_id")
    if result_id and status != "approval_needed":
        payload["result_id"] = result_id
    if str(name) == "commit_staged_edits" and status == "ok" and isinstance(result, dict):
        rows = result.get("results")
        if isinstance(rows, list):
            payload["paths"] = [row["path"] for row in rows
                                if isinstance(row, dict) and row.get("status") == "applied"
                                and isinstance(row.get("path"), str) and row["path"]]
    # Exit-koden (10/10-2026). `tool.completed` bar den ikke, saa Smiths
    # tavse-kaede-detektor kunne kun maales i NUET: exit-koden findes kun i
    # `result` og blev smidt vaek ved udgivelsen. Uden den kan «hvor ofte
    # knækker mine kaeder?» ikke besvares bagud. Kommandoen gemmes med, fordi
    # detektoren er en ren funktion af (kommando, exit-kode) — med begge dele
    # kan historikken afspilles gennem den aegte funktion i stedet for et gæt.
    if str(name) in SHELL_TOOLS and isinstance(result, dict):
        kode = result.get("exit_code")
        if kode is not None:
            payload["exit_code"] = kode
        kommando = _fra_args(args, "command")
        if kommando:
            payload["command"] = kommando[:COMMAND_GRAENSE]
    # Fil-stien (29/10-2026). `file_tools_exec` returnerer allerede den
    # RESOLVEDE sti i `result["path"]` — den foretraekkes, fordi den er den
    # fil der faktisk blev roert. Ved en fejl findes den ikke, saa vi falder
    # tilbage til argumentet: et fejlet skrivningsforsoeg er netop det
    # interessant case, og det maa ikke forsvinde ud af maalingen.
    if str(name) in FILE_TOOLS:
        sti = ""
        if isinstance(result, dict):
            sti = str(result.get("path") or "")
        if not sti:
            sti = _fra_args(args, "path")
        if sti:
            payload["path"] = sti[:PATH_GRAENSE]
        # Sat af `execute_tool` FOER handleren koerte — se simple_tools.
        if pre_read is not None:
            payload["pre_read"] = bool(pre_read)
        # Readback (17/11-2026). Tredje loeftning i samme moenster som stien
        # ovenfor: `file_tools_exec` laeser filen tilbage fra disken efter
        # skrivningen og lægger svaret i `result["readback"]`. Uden denne
        # linje kunne gatens readback-gren ALDRIG fyre — den laeste
        # `payload["result"]`, som denne funktion ikke saetter og aldrig har
        # sat. Maalt 17/11-2026: 2.186 fil-skrivninger paa syv doegn, NUL bar
        # feltet, og 101 af R2-gatens 149 uverificerede advarsler var netop
        # skrivninger der allerede havde verificeret sig selv.
        if isinstance(result, dict) and "readback" in result:
            payload["readback"] = bool(result["readback"])
    # Verify-maalet (17/11-2026). Samme loeftning som fil-stien ovenfor:
    # handleren returnerer allerede maalet i `result` — `verify_file_contains`
    # baerer `path` i ALLE grene (ogsaa naar filen mangler), de to andre baerer
    # `service` / `url`. Ved en fejl findes maalet ikke, saa vi falder tilbage
    # til argumentet: en verify der fejlede ER netop det interessante tilfaelde
    # og maa ikke forsvinde ud af maalingen.
    if str(name) in VERIFY_FILE_TOOLS:
        sti = ""
        if isinstance(result, dict):
            sti = str(result.get("path") or "")
        if not sti:
            sti = _fra_args(args, "path")
        if sti:
            payload["path"] = sti[:PATH_GRAENSE]
        # Hvad verifikationen bad om, og hvad den svarede. Uden begge kan et
        # `status: ok` ikke skelnes fra en verify der gjaldt noget andet.
        forventet = _fra_args(args, "expected_substring")
        if forventet:
            payload["verify_expected"] = forventet[:VERIFY_TEXT_GRAENSE]
        if isinstance(result, dict):
            for noegle in ("found_substring", "exists"):
                if result.get(noegle) is not None:
                    payload[f"verify_{noegle}"] = bool(result[noegle])
    elif str(name) in VERIFY_TARGET_TOOLS:
        maal = ""
        if isinstance(result, dict):
            maal = str(result.get("service") or result.get("url") or "")
        if not maal:
            maal = _fra_args(args, "name") or _fra_args(args, "url")
        if maal:
            payload["verify_target"] = maal[:PATH_GRAENSE]
        # Forventet HTTP-status er en del af paastanden: uden den kunne et
        # senere «svarer 500 som ventet» afloese et fejlet «svarer 200».
        if str(name) == "verify_endpoint_responds":
            payload["verify_expected"] = str(args.get("expected_status") or 200)
    # Fejl-aarsagen (8/12-2026). `status` og `tool` alene gjorde fejlene
    # UTALTE: 103 af 311 vis_widget-kald fejlede, og ingen af dem bar en
    # aarsag bagud. Uden den kan en fejl-batch kun taelles, ikke rettes.
    if isinstance(result, dict) and str(status) not in _OK_STATUSSER:
        aarsag = str(result.get("error") or "").strip()
        if aarsag:
            # Redaktion FOER klipning (8/12-2026, Bjoern: «afkortning til 300
            # tegn er ikke sanitering»). Raekkefoelgen er ikke ligegyldig: en
            # noegle der klippes midt i mister sit praefiks og undslipper
            # dermed moenstret. Kan redaktionen ikke koere, gemmes INTET —
            # hellere en utalt fejl end en urenset.
            try:
                from core.services.secret_redaction import redact as _redact
                aarsag = _redact(aarsag)
            except Exception:  # noqa: BLE001 — fail-closed, se ovenfor
                logger.warning("kunne ikke redigere fejl-aarsagen — gemmer den ikke",
                               exc_info=True)
                aarsag = ""
            payload["error"] = aarsag[:ERROR_GRAENSE]
    # Reconciliation-evidens er et eksplicit output fra verifier-handleren.
    # Kun det lukkede skema løftes; en generisk status=ok eller caller-fritekst
    # må aldrig blive fortolket som bevis for ekstern effekt.
    if isinstance(result, dict) and isinstance(
        result.get("reconciliation_evidence"), dict
    ):
        raw_evidence = result["reconciliation_evidence"]
        evidence = {
            key: str(raw_evidence.get(key) or "").strip()
            for key in (
                "target_call_id",
                "target_operation_key",
                "conclusion",
                "detail",
                "compensation_policy",
            )
            if str(raw_evidence.get(key) or "").strip()
        }
        if evidence:
            payload["reconciliation_evidence"] = evidence
    return payload
