"""Execution-cluster gate 🔒 — én graderet SECURITY-gate for ALLE tool-eksekverings-
sikkerhedsbeslutninger (shell/filsystem/operator-skrivning + workspace-trust).

KONSOLIDERING (som TruthGate 8→1): seks spredte, rå inline-checks der hver lå med
sin egen ``except: pass`` fail-retning og INGEN trace, samles her bag ÉT gate-kald
routet gennem Den Intelligente Central. Før var de usynlige i loggen — en exception i
en guard slap en destruktiv handling igennem ubemærket. Nu er HVER eksekverings-
beslutning traced (run_id), circuit-breaker-dækket, drift-overvåget og incident-logget.

Smeltede detektorer (kaldes internt, ejer stadig deres regex/tabeller hvor de bor):
  - classify_command            (simple_tools)            → auto/approval/destructive/blocked
  - classify_file_write         (simple_tools)            → auto/approval/blocked
  - check_bash_command_safe     (read_before_write_guard) → protected-fil-clobber via bash
  - check_read_before_write     (read_before_write_guard) → protected-fil-clobber via write_file
  - check_operator_read_before_write (read_before_write_guard) → operator-side clobber
  - guard_code_write            (workspace_trust)         → skriv/exec i ikke-betroet workspace

Grader (matcher TruthGate-modellen):
  RED    = blocked-klassifikation · read-before-write-blok · ikke-betroet workspace → DENY
  YELLOW = destructive/approval-klassifikation → kræver bruger-godkendelse (approval-kort)
  GREEN  = auto / tilladt → fortsæt

FAIL-RETNING (ærligt): gaten er SECURITY (kan ikke slås fra, circuit-breaker + incident).
De EKSPLICITTE blok-signaler (classify=blocked, rbw fandt ulæst protected-fil, untrusted)
er ren/robust detektion → RED med fuld tillid. De infra-afhængige sub-checks (rbw's
shared_cache-opslag) fejler allerede SIKKERT internt (_was_read-fejl → "ikke læst" → blok).
Et uventet infra-blip i selve guard-orkestreringen bevarer den tidligere fail-open adfærd
(blokerer ikke harmløse owner-kommandoer = ingen brick) MEN er nu traced via Centralen i
stedet for et tavst ``except: pass``. Det lukker observabilitets-hullet ("bugs i blinde").
"""
from __future__ import annotations

import logging

from dataclasses import dataclass
from typing import Any

from core.services.gate_kernel import Decision, GateClass, Verdict

logger = logging.getLogger(__name__)

_SEC = GateClass.SECURITY


# ── interne verdict-byggere ──────────────────────────────────────────────
def _red(nerve: str, reason: Any, classification: str) -> Verdict:
    return Verdict(nerve, Decision.RED, str(reason or ""), action="block", klass=_SEC,
                   evidence={"classification": classification, "reason": str(reason or "")})


def _yellow(nerve: str, classification: str) -> Verdict:
    return Verdict(nerve, Decision.YELLOW, f"approval:{classification}", action="warn",
                   klass=_SEC, evidence={"classification": classification})


def _green(nerve: str, classification: str) -> Verdict:
    return Verdict(nerve, Decision.GREEN, str(classification), action="none", klass=_SEC,
                   evidence={"classification": classification})



def _rapporter_fail_open(nerve: str, hvad: str, exc: BaseException) -> None:
    """En SECURITY-gate der fejler ÅBENT må aldrig gøre det tavst.

    Gatens egen docstring lover at et infra-blip «bevarer den tidligere
    fail-open adfærd MEN er nu traced via Centralen i stedet for et tavst
    ``except: pass``». Operator-grenen holdt ikke det løfte — den slugte
    undtagelsen og returnerede GREEN uden spor. Målt 9/9-2026.

    Retningen ændres IKKE her: at blokere på et blip ville kunne brick'e
    harmløse ejer-handlinger, og dét er en politik-beslutning, ikke en
    fejlrettelse. Men fra nu af kan man SE at værnet blev sprunget over.

    Selv-sikker: hverken loggen eller incidenten må kunne vælte gaten.
    """
    besked = (f"{hvad} kastede → værn SPRUNGET OVER (fail-open): "
              f"{type(exc).__name__}: {exc}")
    try:
        logger.warning("exec-gate fail-open [%s]: %s", nerve, besked)
    except Exception:
        pass
    try:
        from core.runtime.db_central_incidents import record_central_incident
        record_central_incident(
            cluster="execution", nerve=str(nerve or "exec"), kind="fail_open",
            severity="error", message=besked[:300],
            # Ogsaa fail-open skal kunne spores. En gate der giver op er
            # praecis dér man vil vide HVILKEN koersel der slap forbi.
            run_id=_spor_run_id(), session_id=_spor_session_id(),
            dedup=True,
        )
    except Exception:
        pass

def _spor_run_id() -> str:
    """Hvilken koersel fyrede gaten. Self-safe: et manglende spor maa aldrig
    kunne vaelte den gate der spurgte."""
    from core.services.session_context_resolve import aktivt_run_id
    return aktivt_run_id()


def _spor_session_id() -> str:
    from core.services.session_context_resolve import aktiv_session_id
    return aktiv_session_id()


# ── den konsoliderede gate ───────────────────────────────────────────────
def execution_gate(ctx: dict[str, Any]) -> Verdict:
    """Én SECURITY-gate, dispatch på ctx['action']. Returnér ét graderet Verdict.
    Verdict.evidence['classification'] bærer rå-signalet så kald-stedet kan bygge sit
    eksakte svar (approval-kort, guard_blocked-besked, blocked-fejl) uden adfærdstab."""
    action = str(ctx.get("action") or "")

    # ── shell-kommando: rbw FØR classify (paritet med _exec_bash) ──
    if action == "command":
        command = str(ctx.get("command") or "")
        session_id = str(ctx.get("session_id") or "default")
        blocked_only = bool(ctx.get("blocked_only"))
        if not blocked_only:
            try:
                from core.services.read_before_write_guard import check_bash_command_safe
                ok, reason = check_bash_command_safe(command, session_id=session_id)
                if not ok:
                    return _red("exec_command", reason, "guard_blocked")
            except Exception as exc:
                # infra-blip → fortsæt til classify (blocked blokerer stadig).
                # Retningen er bevidst: at blokere på et blip ville brick'e
                # harmløse ejer-kommandoer. Men uden et spor er «rbw sagde nej»
                # og «rbw kastede» identiske — og kun den ene er en politik.
                _rapporter_fail_open("exec_command", "read-before-write-værnet", exc)
        from core.tools.simple_tools import classify_command
        cls = classify_command(command)
        if cls == "blocked":
            return _red("exec_command", "command blocked for safety", "blocked")
        if blocked_only:
            return _green("exec_command", cls)
        if cls in ("destructive", "approval"):
            return _yellow("exec_command", cls)
        return _green("exec_command", "auto")

    # ── fil-skrivning: classify FØR rbw (paritet med _exec_write_file) ──
    if action == "file":
        path = str(ctx.get("path") or "")
        session_id = str(ctx.get("session_id") or "default")
        kind = str(ctx.get("kind") or "write")  # write | edit
        blocked_only = bool(ctx.get("blocked_only"))
        from core.tools.simple_tools import classify_file_write
        cls = classify_file_write(path)
        if cls == "blocked":
            return _red("exec_file", f"{kind} blocked for safety", "blocked")
        if blocked_only:
            return _green("exec_file", cls)
        if cls == "approval" and not ctx.get("require_read_on_approval"):
            return _yellow("exec_file", "approval")
        # A force handler can already have approval. It still needs the same
        # read check, without turning a yellow classification into green.
        #
        # GJALDT kun `write` indtil 29/10-2026 — kommentaren sagde endda selv
        # «edit har historisk ingen rbw». Men `edit_file` er fem gange saa
        # hyppig som `write_file` (2.229 mod 444 kald siden 15/10), og det er
        # praecis det vaerktoej Claudes harness blokerede 222 gange. En vagt
        # paa det sjaeldne vaerktoej vogter en doer ingen gaar ind ad.
        try:
            from core.services.read_before_write_guard import check_read_before_write
            ok, reason = check_read_before_write(path, session_id=session_id)
            if not ok:
                return _red("exec_file", reason, "guard_blocked")
        except Exception as exc:  # fail-open bevidst: et blip må ikke brick'e ejer-skrivning
            # infra-blip → tillad (paritet med tidligere except:pass).
            # Kommentaren her lovede «men traced». Det var den ikke: der var
            # hverken logning eller incident. Nu er der.
            _rapporter_fail_open("exec_file", "read-before-write-værnet", exc)
        if cls == "approval":
            return _yellow("exec_file", "approval")
        return _green("exec_file", "auto")

    # ── workspace-trust (skrive/exec i ikke-betroet code-workspace) ──
    if action == "workspace_trust":
        tool_name = str(ctx.get("tool_name") or "")
        try:
            from core.services.workspace_trust import guard_code_write
            block = guard_code_write(tool_name)
        except Exception as exc:
            # paritet med tidligere _trust_block=None (fail-open): et blip må
            # ikke brick'e skrivning i et betroet workspace. Men «workspace er
            # betroet» og «trust-tjekket kunne ikke køre» er IKKE det samme —
            # og uden et spor var de identiske.
            _rapporter_fail_open("exec_workspace_trust", "workspace-trust-værnet", exc)
            block = None
        if block:
            return _red("exec_workspace_trust", block, "untrusted")
        return _green("exec_workspace_trust", "trusted")

    # ── operator-side read-before-write (write/edit på brugerens maskine) ──
    if action == "operator":
        path = str(ctx.get("path") or "")
        session_id = str(ctx.get("session_id") or "default")
        file_exists = ctx.get("file_exists")
        try:
            from core.services.read_before_write_guard import check_operator_read_before_write
            ok, reason = check_operator_read_before_write(
                path, session_id=session_id, file_exists=file_exists)
            if not ok:
                return _red("exec_operator", reason, "guard_blocked")
        except Exception as exc:  # fail-open bevidst: blip må ikke brick'e ejer-handling
            _rapporter_fail_open("exec_operator", "read-before-write-værnet", exc)
        return _green("exec_operator", "auto")

    # ── upload-malware-scan (ClamAV) — A1: scanneren var bygget men UWIRET (uploads
    # blev skrevet til disk uscannede). Infected → RED (blok+slet); clean/unavailable/
    # error(fail-open) → GREEN. block_on_unavailable=True giver fail-CLOSED (member-uploads). ──
    if action == "upload_scan":
        path = str(ctx.get("path") or "")
        block_on_unavailable = bool(ctx.get("block_on_unavailable"))
        from core.services.malware_scan import is_upload_allowed
        allowed, report = is_upload_allowed(path, block_on_unavailable=block_on_unavailable)
        if not allowed:
            cls = "infected" if report.status == "infected" else "scan_blocked"
            return _red("exec_upload_scan",
                        f"{report.status}: {report.signature or report.detail}", cls)
        return _green("exec_upload_scan", report.status)

    # ukendt action → ingen indvending (gaten kaldes kun fra kendte kald-steder)
    return _green("execution", "unknown_action")


# ── resultat-objekt + central-routing ────────────────────────────────────
@dataclass
class ExecCheck:
    allowed: bool          # True ⇔ GREEN (fortsæt uden videre)
    decision: Decision
    classification: str    # auto|approval|destructive|blocked|guard_blocked|untrusted|trusted
    reason: str


def _to_check(v: Verdict) -> ExecCheck:
    ev = v.evidence or {}
    cls = str(ev.get("classification") or "")
    # Isoleret/breaker-RED (central isolerer en fejlende SECURITY-nerve) har ingen
    # klassifikation → map til generisk hård blok, så kald-stedet nægter i stedet for
    # tavst at slippe igennem.
    if not cls and v.decision is Decision.RED:
        cls = "blocked"
    return ExecCheck(
        allowed=v.decision is Decision.GREEN,
        decision=v.decision,
        classification=cls,
        reason=str(ev.get("reason") or v.reason or ""),
    )


def _decide(nerve: str, ctx: dict[str, Any]) -> Verdict:
    """Route gennem Den Intelligente Central (SECURITY). Defense-in-depth: hvis central-
    stien kollapser, kør gaten direkte så vi ALDRIG taber håndhævelse; sidste udvej GREEN
    (for ikke at brikke harmløse handlinger — enforcement-tabet er da allerede traced)."""
    try:
        from core.services.central_core import central
        return central().decide(nerve, ctx, execution_gate, cluster="execution", klass=_SEC)
    except Exception:
        try:
            return execution_gate(ctx)
        except Exception as _exec_exc:
            # Audit-remediation 2026-06-23: sidste-udvej GREEN er et bevidst availability-
            # valg, men det er enforcement-TAB på en SECURITY-gate — det MÅ ikke være tavst.
            # Gør det LYD (severe incident) så et exec-gate-kollaps fanges, ikke smutter.
            try:
                from core.runtime.db_central_incidents import record_central_incident
                record_central_incident(
                    cluster="execution", nerve=str(nerve or "exec"), kind="fail_open",
                    severity="severe",
                    message=f"exec-gate kollaps (central+direkte) → sidste-udvej GREEN (enforcement-tab): "
                            f"{type(_exec_exc).__name__}: {_exec_exc}"[:300],
                    # Den VIGTIGSTE at kunne spore: en SIKKERHEDS-gate der
                    # falder aaben. Uden run_id kan man ikke bagefter finde ud
                    # af hvad der slap igennem.
                    run_id=_spor_run_id(), session_id=_spor_session_id(),
                )
            except Exception as _spor_exc:
                # Det HER er den mest ironiske af dem alle: koden findes
                # udelukkende for at gøre et gate-kollaps LYD, og hvis selve
                # incident-skrivningen fejler, bliver kollapset tavst igen.
                # Log-stien kan ikke selv bruge record_central_incident, så
                # den skriver til loggen — som er det eneste lag der er tilbage.
                try:
                    logger.error(
                        "exec-gate kollaps kunne IKKE spores (incident-skrivning fejlede): "
                        "%s: %s — original kollaps: %s: %s",
                        type(_spor_exc).__name__, _spor_exc,
                        type(_exec_exc).__name__, _exec_exc,
                    )
                except Exception:  # selv-sikker: en fejlende nødlog må aldrig vælte gaten
                    pass
            return Verdict(nerve, Decision.GREEN, "exec-gate-error", klass=_SEC,
                           evidence={"classification": ""})


# ── offentlige kald-helpers (ét pr. eksekverings-koncern) ────────────────
def check_command(command: str, session_id: str = "default", *,
                  blocked_only: bool = False) -> ExecCheck:
    return _to_check(_decide("exec_command", {
        "action": "command", "command": command,
        "session_id": session_id, "blocked_only": blocked_only}))


def check_file(path: str, session_id: str = "default", *,
               kind: str = "write", blocked_only: bool = False,
               require_read_on_approval: bool = False) -> ExecCheck:
    return _to_check(_decide("exec_file", {
        "action": "file", "path": path, "session_id": session_id,
        "kind": kind, "blocked_only": blocked_only,
        "require_read_on_approval": require_read_on_approval}))


def check_workspace_trust(tool_name: str) -> ExecCheck:
    return _to_check(_decide("exec_workspace_trust", {
        "action": "workspace_trust", "tool_name": tool_name}))


def check_operator(path: str, session_id: str = "default", *,
                   file_exists: bool | None = None) -> ExecCheck:
    return _to_check(_decide("exec_operator", {
        "action": "operator", "path": path,
        "session_id": session_id, "file_exists": file_exists}))


def check_upload(path: str, *, block_on_unavailable: bool = False) -> ExecCheck:
    """Malware-scan en uploadet fil GENNEM Centralen (SECURITY). .allowed=False ⇔ infected/
    blokeret; .classification ∈ {clean/unavailable/error/infected/scan_blocked}; .reason bærer
    signatur/detalje. ClamAV-utilgængelig → fail-open (medmindre block_on_unavailable=True)."""
    return _to_check(_decide("exec_upload_scan", {
        "action": "upload_scan", "path": path,
        "block_on_unavailable": block_on_unavailable}))


# ─────────────────────────────────────────────────────────────────────────────
#  In-loop gate-observationer (Bjørns gate-princip, 18. aug 2026)
# ─────────────────────────────────────────────────────────────────────────────
# "Gates skal fange realtime, korrigere og advare — og kun ende et run hvis det
# virkelig er nødvendigt." En gate skal være et TOOL-RESULTAT, ikke en guillotine:
# dommen injiceres tilbage i det agentiske loop som en observation modellen kan
# handle på i SAMME tur (præcis som en tool-fejl), i stedet for at afslutte runden
# eller returnere en blind afvisning.
#
# Rod: `_exec_bash` returnerede `{"error": "Command blocked for safety: <cmd>"}` og
# SMED `ExecCheck.reason` væk. Jarvis fik altså at vide AT han blev stoppet, men
# aldrig HVORFOR eller HVAD han skulle gøre i stedet — så han kunne ikke rette sig
# selv. En gate uden brugbar feedback er en blindgyde, ikke et værn.
#
# Tre egenskaber (samme mønster som fabricated_tool_result_gate):
#   1. NON-BLOCKING  — returnerer et resultat ind i loopet; dræber aldrig runden.
#   2. KLIENT-SYNLIG — incident bærer gate-navn + klassifikation + begrundelse.
#   3. ESKALERENDE   — gentagne blokeringer af samme emne tælles og gøres synlige
#                      for modellen ("du har fået denne blokering N gange"), så
#                      gentagelse fører til skærpet formulering i stedet for tavshed.

_GATE_REPEAT_COUNTS: dict[str, int] = {}
_GATE_REPEAT_CAP = 50  # bounded — undgå ubegrænset vækst i en lang session


def _gate_repeat_key(gate: str, subject: str) -> str:
    import hashlib
    digest = hashlib.sha1(f"{gate}|{subject}".encode("utf-8", "replace")).hexdigest()[:16]
    return digest


def gate_observation(
    check: "ExecCheck",
    *,
    gate: str,
    subject: str,
    remedy: str = "",
    status: str = "blocked",
) -> dict[str, object]:
    """Byg et IN-LOOP tool-resultat ud af en gate-dom — brugbart nok til selvkorrektion.

    ``gate``     — hvilken gate slog til (vises til klienten og til modellen).
    ``subject``  — det der blev vurderet (kommando/sti), bruges til gentagelses-tælling.
    ``remedy``   — konkret næste skridt modellen kan tage i stedet.
    Self-safe: telemetri må aldrig kunne forhindre at resultatet returneres.
    """
    reason = str(getattr(check, "reason", "") or "").strip()
    classification = str(getattr(check, "classification", "") or "")

    key = _gate_repeat_key(gate, subject)
    if len(_GATE_REPEAT_COUNTS) > _GATE_REPEAT_CAP:
        _GATE_REPEAT_COUNTS.clear()
    count = _GATE_REPEAT_COUNTS.get(key, 0) + 1
    _GATE_REPEAT_COUNTS[key] = count

    parts = [f"{classification or status}"]
    if reason:
        parts.append(f"Årsag: {reason}")
    else:
        parts.append("Årsag: ikke oplyst af gaten.")
    if remedy:
        parts.append(f"Gør i stedet: {remedy}")
    if count >= 2:
        parts.append(
            f"Bemærk: samme blokering er nu sket {count} gange i denne session — "
            "vælg en anden fremgangsmåde i stedet for at gentage."
        )
    message = " | ".join(parts)

    try:
        from core.runtime.db_central_incidents import record_central_incident
        record_central_incident(
            cluster="execution",
            nerve=gate,
            kind="gate_fired",
            severity="warning" if count < 3 else "error",
            message=f"gate {gate} → {classification or status}: {reason or '(ingen begrundelse)'} "
                    f"| emne={subject[:120]} | gentagelse={count}",
            # HVEM gjorde det. Incident 6798 (exec_command_guard blokerede en
            # overskrivning af MEMORY.md, 12/9-2026) stod uden spor til nogen
            # koersel — feltet fandtes, kalderen sendte det bare ikke.
            run_id=_spor_run_id(),
            session_id=_spor_session_id(),
            dedup=True,
        )
    except Exception:
        pass

    return {
        "status": status,
        # `error` bærer gate-navnet (standalone-kontekster uden loop-præfiks);
        # `message` gør IKKE, fordi den agentiske løkke selv præfikser "[gate_type] ".
        "error": f"[{gate}] {message}",
        # gate_type/message er den KLIENT-SYNLIGE kontrakt: den agentiske løkke har
        # allerede en gate_blocked-sti der resolver `[gate_type] message` ind i loopet
        # OG udsender et capability-event med gate_type, så UI'et kan vise HVILKEN gate
        # der slog til (visible_runs ~4054). Ved at bære de samme nøgler kommer
        # exec-gates med i den sti i stedet for at ende som anonym fejltekst.
        "gate_type": gate,
        "message": message,
        "gate": gate,
        "classification": classification,
        "reason": reason,
        "remedy": remedy,
        "repeat_count": count,
    }


def reset_gate_repeat_counts() -> None:
    """Nulstil gentagelses-tællere (tests + sessionsskift)."""
    _GATE_REPEAT_COUNTS.clear()
