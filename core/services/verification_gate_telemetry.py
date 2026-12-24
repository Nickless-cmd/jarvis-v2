"""R2 verification gate telemetry — track whether warnings get heeded.

The verification gate (R2) is observational only — it surfaces
"⚠ N mutations, M verifies" and lets the model decide. We've never
known whether the model actually ACTS on these warnings.

This module records two streams of evidence:

1. **Surfaces** — every time verification_gate_section returns non-None,
   we log a snapshot (warning kind, mutation_count, failed_verify_count,
   timestamp).

2. **Heed** — a warning is "heeded" only when a successful verify_* or
   read-back call hits one of the *targets the warning was about* (file path,
   service, URL) within 240 minutes. A fast call on something else is not
   heed. No such call → "ignored". A warning without any recorded target
   (e.g. bash-only mutations, or records from before this rule) is
   "unmeasurable": neither heeded nor ignored.

3. **Reaction latency** — whether *any* verify/read-back call arrived within
   60 seconds, whatever it looked at. Reported separately; it is not heed.

Aggregate:
- `surfaced_total`, `measurable_total`, `unmeasurable_total`
- `heeded_total`, `ignored_total`
- `heed_rate` = heeded / measurable (None when nothing is measurable)
- `reaction_60s_rate` = latency only, over all surfaces
- per-warning-kind breakdown

Promotion path: when `heed_rate < 0.4` over a meaningful window AND
unverified mutations are still flowing, we have data to flip R2 → R2.5
(conditional blocking). That decision is left to the user; this module
just provides the numbers.
"""
from __future__ import annotations

import logging
import os
import shlex
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

from core.runtime.state_store import load_json, save_json

logger = logging.getLogger(__name__)


_TELEMETRY_KEY = "r2_verification_gate_telemetry"
#: Kun latens: «kom der et kald inden for 60 s?». Afgør IKKE heed.
_REACTION_WINDOW_SECONDS = 60
#: Hvor længe efter en advarsel et kald mod advarslens mål stadig tæller som
#: heed. Samme som den bredeste horisont i `_OUTCOME_HORIZONS_MINUTES`.
_HEED_HORIZON_MINUTES = 240
#: Fast målevindue. Horisonten skal være en *tid*, ikke et *antal*: et antal
#: flytter målevinduet når aktiviteten gør (målt 20/9-2026: 500 poster dækkede
#: 9,7 døgn ved ~52/døgn — ved 500/døgn ville «7d» være 1 døgn, og tallet ville
#: se lige så rigtigt ud). 30 dage er husets etablerede horisont (jf.
#: `visual_memory`: «4/day × 30 days»).
_RETENTION_DAYS = 30
#: Sikkerhedsnet mod vækst, IKKE den effektive horisont. Ved ~52 poster/døgn
#: binder loftet først ved ~667/døgn — aldersvinduet rammer længe før.
_MAX_RECORDS = 20000


def _load() -> dict[str, Any]:
    try:
        data = load_json(_TELEMETRY_KEY, {}) or {}
        if not isinstance(data, dict):
            return {}
        data.setdefault("surfaces", [])
        data.setdefault("reactions", [])
        return data
    except Exception:
        return {"surfaces": [], "reactions": []}


def _save(data: dict[str, Any]) -> None:
    try:
        # Beskaering der TAELLER, paa et fast tidsvindue.
        #
        # Foer stod her `list(...)[-_MAX_RECORDS:]` — maalt 20/9-2026 stod begge
        # ringe praecis paa 500/500, altsaa havde de kastet vaek, og der fandtes
        # ikke ét tal for hvor meget (samme symptom som `decision_signal_telemetry`
        # fik fixet 13/9; denne tvilling blev aldrig migreret).
        #
        # Fase 10, kriterium 2: «tolerate loss honestly». Tab er i orden for
        # telemetri — det er netop forskellen paa telemetri og sandhed. Usynligt
        # tab er ikke.
        try:
            from core.services.telemetry_gate import beskaer_efter_alder
            data["surfaces"] = beskaer_efter_alder(
                data.get("surfaces", []), _RETENTION_DAYS,
                navn="verification_gate_telemetry.surfaces", maks=_MAX_RECORDS)
            data["reactions"] = beskaer_efter_alder(
                data.get("reactions", []), _RETENTION_DAYS,
                navn="verification_gate_telemetry.reactions", maks=_MAX_RECORDS)
        except Exception:
            # Regnskabet maa aldrig koste os selve beskaeringen — en ring uden
            # loft ville vokse til den spiste state-filen.
            data["surfaces"] = list(data.get("surfaces", []))[-_MAX_RECORDS:]
            data["reactions"] = list(data.get("reactions", []))[-_MAX_RECORDS:]
        save_json(_TELEMETRY_KEY, data)
    except Exception as exc:
        logger.debug("r2_telemetry: persist failed: %s", exc)


_lock = threading.Lock()


def _norm_target(target: str) -> str:
    target = str(target or "").strip()
    if target == "~" or target.startswith("~/"):
        target = os.path.expanduser(target)
    return os.path.normpath(target) if target.startswith("/") else target


def _event_target(payload: dict[str, Any]) -> str:
    """Hvad et `tool.completed`-kald kiggede på. Tom = ukendt mål."""
    return str(payload.get("path") or payload.get("verify_target") or "")


def _scratch_roots() -> tuple[str, ...]:
    """Absolutte scratch-rødder hvis filer ikke er verificerbare kontrolpunkter."""
    from core.runtime.config import CACHE_DIR

    roots = [
        "/tmp",
        "/var/tmp",
        os.path.normpath(os.path.expanduser("~/.jarvis-v2/cache")),
        os.path.normpath(str(CACHE_DIR)),
    ]
    jarvis_home = os.environ.get("JARVIS_HOME", "").strip()
    if jarvis_home:
        roots.append(
            os.path.normpath(os.path.join(os.path.expanduser(jarvis_home), "cache"))
        )
    return tuple(
        dict.fromkeys(
            r.rstrip("/") for r in roots if r and r.startswith("/") and r != "/"
        )
    )


def _is_scratch_target(target: str) -> bool:
    """Absolut mål der ikke kan læses tilbage som kontrolpunkt: scratch-rødder
    (/tmp, /var/tmp, ~/.jarvis-v2/cache) eller shell-parse-junk som /de."""
    n = _norm_target(str(target or "").strip())
    if not n.startswith("/"):
        return False
    if any(n == root or n.startswith(f"{root}/") for root in _scratch_roots()):
        return True
    # Shell-parse-junk: ét-segment absolutte tokens uden filendelse (/de, /d, /dev).
    return n.count("/") == 1 and "." not in n


def _is_recordable_target(target: str) -> bool:
    """Afvis tokens der ikke kan være en fil (``=``, ``tests``, tom streng).

    Målt 15/12-2026: 37 af 60 advarsler havde ingen brugbare targets; poster
    med ``=`` og bare ord stammer fra før shell-token-filteret i gaten. Her
    gælder samme regel som i gaten, så ingen kalder kan skrive dem igen.
    """
    t = str(target or "").strip()
    if not (bool(t) and ("/" in t or "." in t) and not t.startswith("-")):
        return False
    return not _is_scratch_target(t)


def _recordable_targets(targets: list[str] | None) -> list[str]:
    """De mål der kan læses tilbage som kontrolpunkter.

    Samme prædikat som ved registrering (`_is_recordable_target`), så nævneren
    ikke tæller /tmp-scratch og shell-junk som målbare.
    """
    return [
        str(t) for t in (targets or [])
        if str(t or "").strip() and _is_recordable_target(str(t))
    ]


def _is_worktree_target(target: str) -> bool:
    """Sti inde i en git worktree (transient checkout) — ikke et kontrolpunkt.

    En worktree har `.git` som FIL (gitdir-pointer); hovedrepoet har `.git`
    som mappe. Stien selv kan være slettet sammen med worktreen, så
    detektionen går på de forfædre der stadig findes.
    """
    n = _norm_target(str(target or ""))
    if not n.startswith("/"):
        return False
    d = n if os.path.isdir(n) else os.path.dirname(n)
    while d and d != "/":
        if os.path.isfile(os.path.join(d, ".git")):
            return True
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return False


def _target_exists(target: str) -> bool:
    """Findes målet på disk? En slettet probe-/worktree-sti kan ikke læses
    tilbage og er derfor ikke et kontrolpunkt.

    Kun absolutte stier i brugerens faktiske arbejdsområder (/home/bs,
    /media/projects) vurderes mod disk: en relativ sti og en vilkårlig
    absolut sti kan ikke afgøres her og bevares som den er.
    """
    n = _norm_target(str(target or ""))
    if "://" in n or not n.startswith("/"):
        return True
    if not any(
        n == root or n.startswith(f"{root}/")
        for root in ("/home/bs", "/media/projects")
    ):
        return True
    return os.path.exists(n)


def _is_measurable_target(target: str) -> bool:
    """Recordable OG stadig et kontrolpunkt: ikke worktree, findes på disk."""
    return (
        _is_recordable_target(target)
        and not _is_worktree_target(target)
        and _target_exists(target)
    )


def _measurable_targets(targets: list[str] | None) -> list[str]:
    """Mål der kan læses tilbage: recordable og stadig til stede.

    Målt 24/12-2026: 7 af 13 målbare targets i 7 d fandtes ikke på disk
    (slettede worktree-prober som /home/bs/verify-head*, probe3.py,
    .write_test), og ét (/home/bs/tmp_headcheck) var en worktree der stadig
    findes. Eksistens-tjekket ligger ved opgørelsen, ikke ved registreringen,
    så gamle poster også bliver korrekte.
    """
    return [
        str(t) for t in (targets or [])
        if str(t or "").strip() and _is_measurable_target(str(t))
    ]


def _matchable_targets(targets: list[str] | None) -> list[str]:
    """Mål heed-matchningen må bruge: ikke scratch, ikke shell-junk.

    Tjenestenavne uden skråstreg (``orders``, ``svc``) er gyldige her — de
    matches hierarkisk af `_target_at_or_under` og afvises kun ved registrering.
    """
    return [
        str(t) for t in (targets or [])
        if str(t or "").strip() and not _is_scratch_target(str(t))
    ]


def _target_at_or_under(target: str, warned_target: str) -> bool:
    """Er target identisk med eller hierarkisk under advarslens target?"""
    if not str(target or "").strip() or not str(warned_target or "").strip():
        return False
    target = _norm_target(target).rstrip("/") or "/"
    warned_target = _norm_target(warned_target).rstrip("/") or "/"
    # Relative file targets from this repository are comparable to absolute
    # repo paths; leave service names and URLs on their existing semantics.
    if target.startswith("/") != warned_target.startswith("/"):
        relative = warned_target if target.startswith("/") else target
        if ("/" in relative or "." in relative) and "://" not in relative:
            from core.runtime.config import PROJECT_ROOT
            absolute = os.path.normpath(os.path.join(str(PROJECT_ROOT), relative))
            if target.startswith("/"):
                warned_target = absolute
            else:
                target = absolute
    if target == warned_target:
        return True
    if warned_target == "/":
        return target.startswith("/")
    return target.startswith(f"{warned_target}/")


def _shell_read_target(payload: dict[str, Any]) -> str:
    """Infer only simple successful absolute-path reads; never execute commands.

    Historical events omit cwd and can be truncated, so relative paths,
    shell expansions, operators and multi-command pipelines are ambiguous.
    This is a separate read proxy, not a strict verification.
    """
    from core.tools.tool_call_telemetry import COMMAND_GRAENSE
    if payload.get("tool") not in _SHELL_TOOLS or payload.get("exit_code") != 0:
        return ""
    command = payload.get("command")
    if not isinstance(command, str) or not command or len(command) >= COMMAND_GRAENSE:
        return ""
    if any(c in command for c in "\n\r;|&<>$`*?[]{}"):
        return ""
    try:
        words = shlex.split(command)
    except ValueError:  # an incomplete shell token cannot identify a read target
        return ""
    if len(words) != 2 or words[0] not in {"cat", "head", "tail"}:
        return ""
    return _norm_target(words[1]) if words[1].startswith("/") else ""


def _resolve_surface_attribution(
    *,
    actor: str | None = None,
    session_id: str | None = None,
    origin: str | None = None,
    run_id: str | None = None,
) -> dict[str, str]:
    """Udled aktør, session, oprindelse og run_id for en gate-surface.

    Eksplicitte ikke-tomme argumenter har altid forrang. Manglende felter
    udledes fra den levende runtime-kontekst (ContextVars) — aldrig fra
    værktøjs-argumenter — så en dækningsaudit kan skelne Jarvis' egne runs,
    autonome runs, prewarm og subagenter uden reverse-queries mod ``events``.

    Kaster aldrig: enhver utilgængelig kontekst falder ærligt tilbage til
    tom streng (eller ``"unknown"`` for ``actor`` når ingen kontekst er sat).
    """
    agent_id = ""
    agent_session_id = ""
    try:
        from core.services.child_authority import current_agent_identity

        ident = current_agent_identity()
        if ident is not None:
            agent_id = str(getattr(ident, "agent_id", "") or "").strip()
            agent_session_id = str(getattr(ident, "session_id", "") or "").strip()
    except Exception as exc:  # kontekst utilgængelig ved isoleret kald
        logger.debug("r2_telemetry: child_authority utilgængelig: %s", exc)

    bus_actor_label = ""
    bus_actor_kind = ""
    try:
        from core.eventbus.context import get_actor

        bus_actor = get_actor() or {}
        pid = str(bus_actor.get("principal_id") or "").strip()
        if pid:
            bus_actor_kind = str(bus_actor.get("kind") or "external").strip() or "external"
            bus_actor_label = f"{bus_actor_kind}:{pid}"[:120]
    except Exception as exc:  # kontekst utilgængelig ved isoleret kald
        logger.debug("r2_telemetry: eventbus actor utilgængelig: %s", exc)

    ctx_run_id = ""
    ctx_origin = ""
    ctx_autonomous = False
    try:
        from core.services.run_autonomy_context import (
            current_origin,
            current_run_id,
            is_autonomous,
        )

        ctx_run_id = str(current_run_id() or "").strip()
        ctx_origin = str(current_origin() or "").strip()
        ctx_autonomous = bool(is_autonomous())
    except Exception as exc:  # kontekst utilgængelig ved isoleret kald
        logger.debug("r2_telemetry: run_autonomy_context utilgængelig: %s", exc)

    ctx_session_id = ""
    try:
        from core.identity.workspace_context import current_session_id

        ctx_session_id = str(current_session_id() or "").strip()
    except Exception as exc:  # kontekst utilgængelig ved isoleret kald
        logger.debug("r2_telemetry: workspace_context utilgængelig: %s", exc)

    prewarm = False
    try:
        from core.services.assembly_prewarm import is_prewarm_active

        prewarm = bool(is_prewarm_active())
    except Exception as exc:  # kontekst utilgængelig ved isoleret kald
        logger.debug("r2_telemetry: assembly_prewarm utilgængelig: %s", exc)

    resolved_run_id = str(run_id or "").strip() or ctx_run_id
    resolved_session_id = (
        str(session_id or "").strip()
        or ctx_session_id
        or agent_session_id
        or ("__prewarm__" if prewarm else "")
    )
    is_prewarm = prewarm or resolved_session_id == "__prewarm__"

    resolved_origin = str(origin or "").strip() or ctx_origin
    if not resolved_origin:
        if is_prewarm:
            resolved_origin = "prewarm"
        elif agent_id:
            resolved_origin = "agent"
        elif ctx_autonomous or resolved_run_id.startswith("autonomous-"):
            resolved_origin = "autonomous"
        elif bus_actor_kind:
            resolved_origin = bus_actor_kind
        elif resolved_run_id.startswith("visible-"):
            resolved_origin = "visible"

    resolved_actor = str(actor or "").strip()
    if not resolved_actor:
        if agent_id:
            resolved_actor = f"agent:{agent_id}"[:120]
        elif bus_actor_label:
            resolved_actor = bus_actor_label
        elif is_prewarm:
            resolved_actor = "prewarm"
        elif ctx_autonomous or resolved_run_id.startswith("autonomous-"):
            resolved_actor = "autonomous_jarvis"
        elif (
            resolved_run_id.startswith("visible-")
            or resolved_origin in ("interactive", "visible", "mcp")
            or (resolved_session_id and not resolved_origin)
        ):
            resolved_actor = "visible_jarvis"
        else:
            resolved_actor = "unknown"

    return {
        "actor": resolved_actor,
        "session_id": resolved_session_id,
        "origin": resolved_origin,
        "run_id": resolved_run_id,
    }


def record_surface(
    *,
    failed_verify_count: int,
    unverified_count: int,
    mutation_count: int,
    verify_count: int,
    targets: list[str] | None = None,
    actor: str | None = None,
    session_id: str | None = None,
    origin: str | None = None,
    run_id: str | None = None,
) -> None:
    """Called by verification_gate_section when it returns a non-None section.

    `targets` er de stier/services/URL'er advarslen handler om. Uden dem kan
    det ikke afgøres om et senere kald adresserede advarslen.

    `actor`, `session_id`, `origin` og `run_id` stempler hvem/hvilken kørsel
    advarslen blev vist i; udeladte værdier udledes fra runtime-konteksten.
    """
    if failed_verify_count <= 0 and unverified_count <= 0:
        return
    now = datetime.now(UTC)
    attribution = _resolve_surface_attribution(
        actor=actor,
        session_id=session_id,
        origin=origin,
        run_id=run_id,
    )
    record = {
        "at": now.isoformat(),
        "kind": "failed_verify" if failed_verify_count > 0 else "unverified",
        "failed_verify_count": failed_verify_count,
        "unverified_count": unverified_count,
        "mutation_count": mutation_count,
        "verify_count": verify_count,
        "targets": sorted({
            _norm_target(t) for t in targets or []
            if str(t or "").strip() and _is_recordable_target(str(t))
        }),
        "actor": attribution["actor"],
        "session_id": attribution["session_id"],
        "origin": attribution["origin"],
        "run_id": attribution["run_id"],
        "resolved": False,  # set True once heeded, or when the horizon passes
    }
    with _lock:
        data = _load()
        # Suppress duplicate if we just recorded the same warning <60s ago
        existing = data.get("surfaces", [])
        if existing:
            last = existing[-1]
            try:
                last_ts = datetime.fromisoformat(str(last.get("at", "")))
                if (now - last_ts).total_seconds() < 30:
                    return
            except ValueError:
                pass
        existing.append(record)
        data["surfaces"] = existing
        _save(data)


def record_verify_event(
    *, tool: str, status: str, at: datetime | None = None, verify_kind: str = "strict",
    target: str = "", run_id: str = "",
) -> None:
    """Called by the telemetry listener for tool.completed events.

    Two independent things are recorded:
    - latency: the newest surface from the last 60s gets `reacted_at`,
      whatever the call looked at.
    - heed: the newest unresolved surface from the last 240 min whose
      `targets` contain `target` is marked heeded.

    verify_kind: "strict" for explicit verify_* tools, "light" for read-back
    tools (read_file, db_query, process_list, ...). Recorded separately so we
    can tell whether Jarvis explicitly verified or just glanced back.
    """
    now = at or datetime.now(UTC)
    if status != "ok":
        return
    verdict_label = "heeded" if verify_kind == "strict" else "light_heeded"
    wanted = _norm_target(target)
    with _lock:
        data = _load()
        reaction_cutoff = now - timedelta(seconds=_REACTION_WINDOW_SECONDS)
        heed_cutoff = now - timedelta(minutes=_HEED_HORIZON_MINUTES)
        need_latency = True
        need_heed = bool(wanted)
        changed = False
        for s in reversed(data.get("surfaces", [])):
            try:
                s_at = datetime.fromisoformat(str(s.get("at", "")))
            except ValueError:
                continue
            if s_at > now:  # advarslen kom efter kaldet
                continue
            if s_at < heed_cutoff:
                break
            if need_latency and s_at >= reaction_cutoff and not s.get("reacted_at"):
                s["reacted_at"] = now.isoformat()
                need_latency = False
                changed = True
            same_target = any(
                _target_at_or_under(wanted, warned) and _target_at_or_under(warned, wanted)
                for warned in _matchable_targets(s.get("targets"))
            )
            if need_heed and not s.get("resolved") and same_target:
                s["resolved"] = True
                s["heeded_by"] = tool
                s["heeded_at"] = now.isoformat()
                s["heeded_kind"] = verify_kind
                # Hvilket run heedede — uden det kan dækningen ikke skelne
                # efterlevelse fra et heed i samme run som anbefalingen.
                s["heeded_run_id"] = str(run_id or "").strip()
                need_heed = False
                changed = True
                data.setdefault("reactions", []).append({
                    "at": now.isoformat(),
                    "verdict": verdict_label,
                    "tool": tool,
                    "verify_kind": verify_kind,
                    "target": wanted,
                    "surface_at": s.get("at"),
                    "kind": s.get("kind"),
                })
        if changed:
            _save(data)


def sweep_expired_surfaces() -> int:
    """Close surfaces past the heed horizon. Those with targets are 'ignored';
    those without are closed with no verdict. Returns the number ignored."""
    now = datetime.now(UTC)
    cutoff = now - timedelta(minutes=_HEED_HORIZON_MINUTES)
    ignored = 0
    changed = False
    with _lock:
        data = _load()
        surfaces = data.get("surfaces", [])
        for s in surfaces:
            if s.get("resolved"):
                continue
            try:
                s_at = datetime.fromisoformat(str(s.get("at", "")))
            except ValueError:
                continue
            if s_at < cutoff:
                s["resolved"] = True
                changed = True
                if not _recordable_targets(s.get("targets")):
                    continue
                s["ignored_at"] = now.isoformat()
                ignored += 1
                data.setdefault("reactions", []).append({
                    "at": now.isoformat(),
                    "verdict": "ignored",
                    "surface_at": s.get("at"),
                    "kind": s.get("kind"),
                })
        if changed:
            _save(data)
    return ignored


def get_telemetry_summary(*, hours: int = 24) -> dict[str, Any]:
    """Aggregate counts + heed rates over the lookback window.

    Returns both `strict_heed_rate` (verify_* only) and `effective_heed_rate`
    (strict + light readbacks), both over `measurable_total` — surfaces with a
    recorded target. Still-pending surfaces count in the denominator.
    `reaction_60s_rate` is latency over all surfaces and says nothing about
    whether the warning was addressed.
    """
    sweep_expired_surfaces()
    cutoff = datetime.now(UTC) - timedelta(hours=hours)
    data = _load()
    in_window = 0
    measurable = 0
    reacted = 0
    heeded_strict = 0
    heeded_light = 0
    ignored = 0
    by_kind: dict[str, dict[str, int]] = {}
    for s in data.get("surfaces", []):
        try:
            s_at = datetime.fromisoformat(str(s.get("at", "")))
        except ValueError:
            continue
        if s_at < cutoff:
            continue
        in_window += 1
        kind = str(s.get("kind") or "unknown")
        by_kind.setdefault(
            kind, {"surfaced": 0, "heeded": 0, "light": 0, "ignored": 0, "unmeasurable": 0}
        )
        by_kind[kind]["surfaced"] += 1
        # Poster uden `targets`-nøglen er fra før målkravet: deres `heeded_by`
        # betød netop «et kald inden for 60 s», altså latens.
        if s.get("reacted_at") or ("targets" not in s and s.get("heeded_by")):
            reacted += 1
        if not _measurable_targets(s.get("targets")):
            by_kind[kind]["unmeasurable"] += 1
            continue
        measurable += 1
        heeded_kind = str(s.get("heeded_kind") or "")
        if s.get("heeded_by"):
            if heeded_kind == "light":
                heeded_light += 1
                by_kind[kind]["light"] += 1
            else:
                heeded_strict += 1
                by_kind[kind]["heeded"] += 1
        elif s.get("ignored_at"):
            ignored += 1
            by_kind[kind]["ignored"] += 1
    total_heeded = heeded_strict + heeded_light
    strict_rate = round(heeded_strict / measurable, 3) if measurable else None
    effective_rate = round(total_heeded / measurable, 3) if measurable else None
    return {
        "window_hours": hours,
        "surfaced_total": in_window,
        "measurable_total": measurable,
        "unmeasurable_total": in_window - measurable,
        "reaction_60s_total": reacted,
        "reaction_60s_rate": round(reacted / in_window, 3) if in_window else None,
        "heeded_total": total_heeded,            # back-compat (was strict-only)
        "heeded_strict": heeded_strict,
        "heeded_light": heeded_light,
        "ignored_total": ignored,
        "heed_rate": effective_rate,             # back-compat (now effective)
        "strict_heed_rate": strict_rate,
        "effective_heed_rate": effective_rate,
        "by_kind": by_kind,
    }


#: Horisonter for udfaldsaksen — hvor længe efter en advarsel vi stadig
#: anerkender at verifikationen kom. Den gamle akse
#: (`_REACTION_WINDOW_SECONDS` = 60) måler reaktionstid; målt 17/11-2026 faldt
#: 97,5 % af den ægte verifikation uden for det vindue, så «ignored» betød
#: «svarede ikke inden 60 s» — ikke «verificerede ikke». Den akse er derfor
#: ikke forkert, men den måler noget andet end dækning.
_OUTCOME_HORIZONS_MINUTES: tuple[int, ...] = (1, 5, 10, 30, 60, _HEED_HORIZON_MINUTES)
#: Hovedaksen skal være kortere end afstanden mellem advarslerne. Målt
#: 11/12-2026 gav 240 min permutations-p=1,0 og målte derfor antal kald, ikke
#: sammenhæng. De bredere horisonter beholdes kun i `per_horizon` som diagnose.
_OUTCOME_HORIZON_MINUTES = 30


def measure_outcome_axis(
    *,
    hours: int = 24,
    horizons_minutes: tuple[int, ...] = _OUTCOME_HORIZONS_MINUTES,
) -> dict[str, Any]:
    """Mål om advarslen blev fulgt af et strict verify-kald inden for en horisont.

    Matcher 1:1 på tid og mål: verify-target skal være identisk med eller ligge
    under et af advarslens targets. Advarsler uden targets er umålbare og
    indgår ikke i dækningsraten; deres andel rapporteres særskilt.

    Læser advarslerne fra telemetri-filen og slår op i `events` om der kom et
    strict verify-kald efter hver enkelt. Forskellen fra
    `get_telemetry_summary` er de to ting der gjorde den metric misvisende:
    den ser på et tidsrum frem for et 60-sekunders vindue, og den tæller ikke
    en simpel læsning som verifikation.

    `cross_tab` viser hvor ofte de to akser er uenige — dvs. advarsler den
    gamle metric kaldte «ignored» som alligevel blev verificeret, og omvendt.
    Det er selve pointen: er uenigheden stor, måler den gamle akse reaktion
    og ikke kontrol.

    Ren læsning — muterer hverken telemetri-filen eller `events`.
    """
    import bisect
    import json as _json

    empty = {
        "window_hours": hours,
        "horizon_minutes": min(_OUTCOME_HORIZON_MINUTES, max(horizons_minutes)),
        "surfaces": 0,
        "measurable": 0,
        "unmeasurable": 0,
        "unmeasurable_rate": None,
        "verified": 0,
        "shell_read_matches": 0,
        "rate": None,
        "per_horizon": {int(h): 0 for h in horizons_minutes},
        "cross_tab": {},
        "median_seconds_to_verify": None,
    }

    cutoff = datetime.now(UTC) - timedelta(hours=hours)
    data = _load()
    surfaces: list[dict[str, Any]] = []
    for s in data.get("surfaces", []):
        try:
            s_at = datetime.fromisoformat(str(s.get("at", "")))
        except ValueError:  # uparseligt tidsstempel: posten kan ikke placeres i tid
            continue
        if s_at < cutoff:
            continue
        surfaces.append(
            {
                "at": s_at,
                "kind": str(s.get("kind") or "unknown"),
                "heeded_kind": str(s.get("heeded_kind") or ""),
                "heeded": bool(s.get("heeded_by")),
                "ignored": bool(s.get("ignored_at")),
                "targets": sorted({
                    _norm_target(t) for t in _matchable_targets(s.get("targets"))
                }),
            }
        )
    if not surfaces:
        return empty

    measurable = sum(bool(s["targets"]) for s in surfaces)
    unmeasurable = len(surfaces) - measurable
    population = {
        **empty,
        "surfaces": len(surfaces),
        "measurable": measurable,
        "unmeasurable": unmeasurable,
        "unmeasurable_rate": round(unmeasurable / len(surfaces), 3),
    }

    try:
        from core.runtime.db import connect
        from core.services.verification_gate import _VERIFY_TOOLS as _strict
    except Exception as exc:
        logger.debug("r2_outcome: kan ikke importere db/gate: %s", exc)
        return {**population, "error": "import"}

    oldest = min(s["at"] for s in surfaces)
    newest = max(s["at"] for s in surfaces) + timedelta(minutes=max(horizons_minutes))
    verifies: list[tuple[datetime, str]] = []
    shell_reads: list[tuple[datetime, str]] = []
    try:
        with connect() as conn:
            rows = conn.execute(
                """
                SELECT payload_json, created_at
                FROM events
                WHERE kind = 'tool.completed'
                  AND created_at >= ?
                  AND created_at <= ?
                ORDER BY created_at ASC
                """,
                (oldest.isoformat(), newest.isoformat()),
            ).fetchall()
        for payload_json, created_at in rows:
            try:
                payload = _json.loads(payload_json or "{}")
            except (ValueError, TypeError):  # ikke-JSON kan ikke bære et værktøjsnavn
                continue
            if not isinstance(payload, dict):
                continue
            if str(payload.get("status") or "") != "ok":
                continue
            shell_target = _shell_read_target(payload)
            if shell_target:
                try:
                    shell_reads.append((datetime.fromisoformat(str(created_at)), shell_target))
                except ValueError:  # an unparseable timestamp cannot be ordered
                    continue
            if str(payload.get("tool") or "") not in _strict:
                continue
            target = _norm_target(_event_target(payload))
            if not target:
                continue
            try:
                verifies.append((datetime.fromisoformat(str(created_at)), target))
            except ValueError:  # uparseligt created_at: rækken kan ikke tidsordnes
                continue
    except Exception as exc:
        logger.debug("r2_outcome: events-opslag fejlede: %s", exc)
        return {**population, "error": "db"}

    verifies.sort()
    verify_times = [at for at, _ in verifies]
    per_horizon = {int(h): 0 for h in horizons_minutes}
    deltas: list[float] = []
    cross = {
        "ignored_but_verified": 0,
        "ignored_and_unverified": 0,
        "heeded_strict": 0,
        "heeded_light_but_unverified": 0,
    }
    widest = max(horizons_minutes)

    # 1:1-matching, ikke «findes der et kald i nærheden». Ét verify-kald kan
    # kun kontrollere ÉT mål (én fil, én service, én URL), så det må højst
    # dække én advarsel. Uden dette loft markerede ét kald fem advarsler som
    # verificerede — den opblæsning koden selv advarer om.
    def _match(horizon_minutes: int) -> dict[int, float]:
        """Returnér {surface-indeks: sekunder til match} for én horisont."""
        brugt: set[int] = set()
        ud: dict[int, float] = {}
        for i, s in enumerate(sorted(range(len(surfaces)), key=lambda k: surfaces[k]["at"])):
            s_at = surfaces[s]["at"]
            slut = s_at + timedelta(minutes=horizon_minutes)
            if not surfaces[s]["targets"]:
                continue
            start = bisect.bisect_right(verify_times, s_at)
            for j in range(start, len(verifies)):
                v_at, v_target = verifies[j]
                if v_at > slut:
                    break
                if j in brugt:
                    continue
                if not any(
                    _target_at_or_under(v_target, warned)
                    for warned in surfaces[s]["targets"]
                ):
                    continue
                brugt.add(j)
                ud[i] = (v_at - s_at).total_seconds()
                break
        return ud

    outcome_horizon = min(_OUTCOME_HORIZON_MINUTES, widest)
    matched_outcome = _match(outcome_horizon)
    # Separate proxy: at most one warning per observed simple shell read.
    shell_reads.sort()
    used_shell_reads: set[int] = set()
    shell_read_matches = 0
    for surface in sorted(surfaces, key=lambda s: s["at"]):
        for j, (at, target) in enumerate(shell_reads):
            if j in used_shell_reads or not surface["at"] < at <= surface["at"] + timedelta(minutes=outcome_horizon):
                continue
            if any(_target_at_or_under(target, warned) for warned in surface["targets"]):
                used_shell_reads.add(j)
                shell_read_matches += 1
                break
    for h in sorted(horizons_minutes):
        per_horizon[int(h)] = len(_match(h))
    deltas = sorted(matched_outcome.values())

    for i, s in enumerate(surfaces):
        if not s["targets"]:
            continue
        verified_outcome = i in matched_outcome
        if s["ignored"]:
            key = "ignored_but_verified" if verified_outcome else "ignored_and_unverified"
            cross[key] += 1
        elif s["heeded_kind"] == "light" and not verified_outcome:
            cross["heeded_light_but_unverified"] += 1
        elif s["heeded_kind"] == "strict":
            cross["heeded_strict"] += 1

    total = len(surfaces)
    verified = len(matched_outcome)
    median = None
    if deltas:
        mid = len(deltas) // 2
        median = round(
            deltas[mid] if len(deltas) % 2 else (deltas[mid - 1] + deltas[mid]) / 2, 1
        )

    return {
        "window_hours": hours,
        "horizon_minutes": outcome_horizon,
        "surfaces": total,
        "measurable": measurable,
        "unmeasurable": unmeasurable,
        "unmeasurable_rate": round(unmeasurable / total, 3),
        "verified": verified,
        "shell_read_matches": shell_read_matches,
        "rate": round(verified / measurable, 3) if measurable else None,
        "per_horizon": per_horizon,
        "cross_tab": cross,
        "median_seconds_to_verify": median,
    }


#: Udfaldsaksen laver et DB-opslag (målt 17 ms). `telemetry_section` kaldes
#: ved HVER prompt-bygning, så uden cache ville hver tur koste en forespørgsel.
#: 5 minutter er kort nok til at tallet følger med, langt nok til at det ikke
#: mærkes.
_OUTCOME_CACHE_TTL_SECONDS = 300
_outcome_cache: dict[str, Any] = {"at": None, "value": None}


def _reset_outcome_cache() -> None:
    """Ryd cachen. Bruges af tests, så én tests tal ikke lækker ind i den næste."""
    _outcome_cache["at"] = None
    _outcome_cache["value"] = None


def _cached_outcome_axis(*, hours: int = 24) -> dict[str, Any]:
    """Cacher `measure_outcome_axis`. Fejler den, viser sektionen bare ikke
    den ægte akse — en DB-fejl må ikke tage prompten med sig."""
    now = datetime.now(UTC)
    at = _outcome_cache.get("at")
    if isinstance(at, datetime) and (
        now - at
    ).total_seconds() < _OUTCOME_CACHE_TTL_SECONDS:
        cached = _outcome_cache.get("value")
        return cached if isinstance(cached, dict) else {}
    try:
        value = measure_outcome_axis(hours=hours)
    except Exception as exc:  # aksens fejl må ikke blokere prompt-bygningen
        logger.debug("r2_outcome: cache-opslag fejlede: %s", exc)
        return {}
    _outcome_cache["at"] = now
    _outcome_cache["value"] = value
    return value


def telemetry_section() -> str | None:
    """Render telemetry as a prompt-awareness section. Only shows when there's
    a meaningful pattern (>= 5 surfaces in the last 24h)."""
    s = get_telemetry_summary(hours=24)
    if s.get("surfaced_total", 0) < 5:
        return None
    strict_rate = s.get("strict_heed_rate")
    eff_rate = s.get("effective_heed_rate")
    strict_str = f"{int(strict_rate * 100)}%" if strict_rate is not None else "n/a"
    eff_str = f"{int(eff_rate * 100)}%" if eff_rate is not None else "n/a"
    flag = ""
    if eff_rate is not None and s["measurable_total"] >= 5 and eff_rate < 0.4:
        flag = " ⚠ under 40% — warned targets not looked at"
    latency = int((s["reaction_60s_rate"] or 0) * 100)
    base = (
        f"R2-gate telemetry (24t): surfaced={s['surfaced_total']} "
        f"measurable={s['measurable_total']} "
        f"strict_heeded={s['heeded_strict']} light_heeded={s['heeded_light']} "
        f"ignored={s['ignored_total']} "
        f"strict={strict_str} effective={eff_str}{flag} "
        f"(heed = ramte advarslens mål ≤240 min) · "
        f"reaktion ≤60s uanset indhold (latens): {latency}%"
    )
    # Udfaldsaksen matcher både tid og mål; umålbare advarsler vises separat.
    outcome = _cached_outcome_axis(hours=24)
    if outcome.get("surfaces", 0) >= 5:
        unmeasurable_rate = outcome.get("unmeasurable_rate")
        if unmeasurable_rate is not None:
            base += (
                f" · udfald umålbar: {outcome['unmeasurable']}/{outcome['surfaces']} "
                f"({int(unmeasurable_rate * 100)}%)"
            )
    if outcome.get("rate") is not None and outcome.get("surfaces", 0) >= 5:
        median = outcome.get("median_seconds_to_verify")
        median_str = f", median {int(median / 60)} min" if median else ""
        base += (
            f" · mål-bundet strict verify ≤{outcome['horizon_minutes']} min: "
            f"{outcome['verified']}/{outcome['measurable']} "
            f"({int(outcome['rate'] * 100)}%){median_str}"
        )
    return base


# ── Eventbus DB-polling listener ───────────────────────────────────────────
# Was previously an in-process event_bus.subscribe() loop — but eventbus
# subscribers are per-process Python queues. The api workers (where chat
# lives and verify_* calls actually fire) had no subscriber attached
# because governance_bootstrap is gated on JARVIS_ENABLE_RUNTIME_SERVICES,
# which is 0 on jarvis-api.service. Net effect: ~63 of 71 real verify
# events since 8 May never reached the telemetry listener.
#
# Fix (2026-05-14): poll the events DB table instead. SQLite is shared
# across processes, so a single listener (running on jarvis-runtime)
# now sees every tool.completed regardless of which process emitted it.


_subscribed = False
_POLL_INTERVAL_SECONDS = 5.0


def _poll_db_for_verify_events() -> None:
    """Poll the events table for new tool.completed verify_* events.

    Cursor is last_event_id_seen, stored in memory. On first run we
    initialize the cursor to the current MAX(id) so we don't replay
    history. Subsequent polls fetch only new rows.
    """
    import time as _time
    try:
        from core.runtime.db import connect
    except Exception:
        return

    # Initialize cursor at current max id — we don't want to replay
    # old verifies against new surfaces.
    last_id = 0
    try:
        with connect() as conn:
            row = conn.execute("SELECT COALESCE(MAX(id), 0) FROM events").fetchone()
            last_id = int(row[0] or 0) if row else 0
    except Exception as exc:
        logger.debug("r2_telemetry: cursor init failed: %s", exc)

    while True:
        _time.sleep(_POLL_INTERVAL_SECONDS)
        try:
            import json as _json
            with connect() as conn:
                rows = conn.execute(
                    """
                    SELECT id, payload_json, created_at
                    FROM events
                    WHERE id > ?
                      AND kind = 'tool.completed'
                    ORDER BY id ASC
                    LIMIT 500
                    """,
                    (last_id,),
                ).fetchall()
            # Pull tool-set classifications fresh each cycle so changes
            # to _LIGHT_VERIFY_TOOLS propagate without restart.
            try:
                from core.services.verification_gate import (
                    _VERIFY_TOOLS as _STRICT,
                    _LIGHT_VERIFY_TOOLS as _LIGHT,
                )
            except Exception:
                _STRICT, _LIGHT = frozenset(), frozenset()
            for row in rows:
                eid = int(row[0])
                last_id = max(last_id, eid)
                try:
                    payload = _json.loads(row[1] or "{}")
                except (ValueError, TypeError):
                    continue
                if not isinstance(payload, dict):
                    continue
                tool = str(payload.get("tool") or "")
                status = str(payload.get("status") or "")
                if status != "ok":
                    continue
                if tool in _STRICT:
                    verify_kind = "strict"
                elif tool in _LIGHT:
                    verify_kind = "light"
                else:
                    continue
                created_at_raw = str(row[2] or "")
                try:
                    event_at = datetime.fromisoformat(created_at_raw)
                except ValueError:
                    event_at = datetime.now(UTC)
                record_verify_event(
                    tool=tool, status=status, at=event_at, verify_kind=verify_kind,
                    target=_event_target(payload),
                    run_id=str(payload.get("run_id") or ""),
                )
        except Exception as exc:
            logger.debug("r2_telemetry: poll cycle failed: %s", exc)
            continue


def subscribe() -> None:
    """Start the DB-polling telemetry listener. Idempotent per process."""
    global _subscribed
    if _subscribed:
        return
    _subscribed = True
    threading.Thread(
        target=_poll_db_for_verify_events,
        name="r2-telemetry-db-poll",
        daemon=True,
    ).start()


# ---------------------------------------------------------------------------
# Readback-aksen (12/12-2026)
# ---------------------------------------------------------------------------
#
# HVORFOR den findes: gaten taeller ikke det den paastaar at taelle. Dens
# `mutations` er de haendelser der BLIVER TILBAGE naar readback- og
# exit_code-grenene har fjernet alt selv-verificeret arbejde — og den klasse
# er `bash` med ikke-nul exit, som aldrig baerer en sti (maalt: 0 af 14.148).
# Fil-mutationer baerer altid en sti (maalt: 139 af 139), men de naar aldrig
# naevneren. Resultatet er at `warned_targets` er tom, `get_telemetry_summary`
# melder nul maalbare, og den eneste rate der ikke er null er tids-proxyen.
#
# Denne akse vender det om: den maaler paa de haendelser DER baerer identitet,
# og spoerger praecis det kriteriet hedder — blev filen laest tilbage paa samme
# sti? Den er ren laesning og indgaar ikke i nogen gate-beslutning.

#: Vaerktoejer der aendrer en fil OG baerer stien i sit payload.
_FILE_MUTATION_TOOLS: frozenset[str] = frozenset({"write_file", "edit_file"})

#: Vaerktoejer der laeser et maal tilbage. Kun dem der baerer `path` kan matche.
_READBACK_TOOLS: frozenset[str] = frozenset({"read_file", "verify_file_contains"})

# Shell-vaerktoejer der kan baere en testkoersel. Bruges KUN til test-kanalen.
_SHELL_TOOLS: frozenset[str] = frozenset(
    {"bash", "bash_session_run", "operator_bash", "operator_bash_session_run"}
)


def _run_stratum(run_id: str) -> str:
    """Hvilken slags koersel en haendelse hoerer til. `other` = ukendt ophav."""
    if run_id.startswith("visible-"):
        return "visible"
    if run_id.startswith("autonomous-"):
        return "autonomous"
    return "other"


def _same_path(a: str, b: str) -> bool:
    """To stier peger paa samme fil — absolut vs relativ tælles som samme."""
    return bool(a) and bool(b) and (a == b or a.endswith(b) or b.endswith(a))


def _parse_ts(raw: str) -> datetime | None:
    """Tidsstempel eller None. Et utolkeligt tidsstempel kan ikke tidsmaales."""
    try:
        return datetime.fromisoformat(str(raw))
    except (TypeError, ValueError):  # ikke-tidsstempel, ikke en fejl der skal rejses
        return None


def _readback_rate(
    events: list[tuple[str, dict[str, Any]]], *, window_minutes: int = 60
) -> dict[str, Any]:
    """Ren funktion: hvor mange GENNEMFOERTE filmutationer blev laest tilbage.

    Tre ting blev rettet 13/12-2026 efter maaling paa 27.182 events i syv doegn:

    1. **Naevneren.** Et forsoeg der blev blokeret af guarden, afvist eller
       fejlede skrev ingen fil — der er intet at verificere. Alligevel talte
       de som mutationer (maalt: 270 af 1.602, hvoraf 253 var `guard_blocked`).
       De taelles nu som `attempts_blocked` og indgaar ALDRIG i naevneren.
    2. **Vinduet.** Foer talte kun en laesning i SAMME koersel. Maalt var kun
       3 af 1.602 mutationer det sidste event i deres koersel, saa den
       begraensning var ikke det der gjorde tallet lavt — men et kald i en
       senere koersel er stadig en aegte disklasening af samme sti, og naar
       den ligger inden for `window_minutes`, er aendringen stadig i haand.
    3. **Tierne holdes adskilt.** `read_back` (samme koersel) er den strenge
       tier og aendrer ikke betydning; `read_back_window` er den brede. Begge
       rapporteres, saa ingen enkelt rate kan paastaa at vaere «den».

    Maalt 13/12-2026 (7 d): 1.332 gennemfoerte skrivninger, 132 (9,9 %) laest
    tilbage i samme koersel, 590 (44,3 %) inden for 60 minutter. Alle 1.332
    havde vaerktoejets egen disklasening (`readback: true`); de 270 uden var
    udelukkende blokerede forsoeg.
    """
    ordered = sorted(events, key=lambda kv: str(kv[0]))
    reads: list[tuple[int, str, dict[str, Any]]] = []
    for i, (ts, payload) in enumerate(ordered):
        if str(payload.get("tool") or "") not in _READBACK_TOOLS:
            continue
        if str(payload.get("path") or ""):
            reads.append((i, ts, payload))

    # Test-kanalen: en pytest-koersel i SAMME run laeser de filer den daekker.
    # Den er en PROXY — den beviser at aendringen gik ind i en
    # verifikationsloekke, ikke at netop den fil blev assertet. Derfor er den
    # sin egen tier og maa aldrig kaldes «daekningen» alene.
    test_runs: list[tuple[int, str, str]] = []
    for i, (ts, payload) in enumerate(ordered):
        if str(payload.get("tool") or "") not in _SHELL_TOOLS:
            continue
        if str(payload.get("status") or "") != "ok":
            continue
        cmd = str(payload.get("command") or payload.get("cmd") or "")
        if "pytest" not in cmd:
            continue
        test_runs.append((i, ts, str(payload.get("run_id") or "")))

    total = {
        "mutations": 0,
        "with_path": 0,
        "read_back": 0,
        "read_back_window": 0,
        "read_back_by_test_run": 0,
        "verified_any": 0,
        "attempts_blocked": 0,
    }
    strata: dict[str, dict[str, int]] = {}

    for i, (ts, payload) in enumerate(ordered):
        if str(payload.get("tool") or "") not in _FILE_MUTATION_TOOLS:
            continue
        if str(payload.get("status") or "") != "ok":
            total["attempts_blocked"] += 1
            continue
        total["mutations"] += 1
        path = str(payload.get("path") or "")
        if not path:
            continue
        rid = str(payload.get("run_id") or "")
        bucket = strata.setdefault(_run_stratum(rid), {"with_path": 0, "read_back": 0})
        total["with_path"] += 1
        bucket["with_path"] += 1
        same_run = in_window = False
        at = _parse_ts(ts)
        for j, ts2, later in reads:
            if j <= i or not _same_path(str(later.get("path") or ""), path):
                continue
            if rid and str(later.get("run_id") or "") == rid:
                same_run = True
            at2 = _parse_ts(ts2)
            if at and at2 and (at2 - at).total_seconds() <= window_minutes * 60:
                in_window = True
            if same_run and in_window:
                break
        by_test = False
        if rid and at:
            for j, ts3, run3 in test_runs:
                if j <= i or run3 != rid:
                    continue
                at3 = _parse_ts(ts3)
                if at3 and (at3 - at).total_seconds() <= window_minutes * 60:
                    by_test = True
                    break
        if by_test:
            total["read_back_by_test_run"] += 1
        if same_run:
            total["read_back"] += 1
            bucket["read_back"] += 1
        if in_window:
            total["read_back_window"] += 1
        if in_window or by_test:
            total["verified_any"] += 1

    rate = (total["read_back"] / total["with_path"]) if total["with_path"] else None
    rate_window = (
        total["read_back_window"] / total["with_path"] if total["with_path"] else None
    )
    residual = total["with_path"] - total["verified_any"]
    rate_with_test = (
        total["verified_any"] / total["with_path"] if total["with_path"] else None
    )
    rate_residual = residual / total["with_path"] if total["with_path"] else None
    return {
        "mutations": total["mutations"],
        "with_path": total["with_path"],
        "read_back": total["read_back"],
        "read_back_window": total["read_back_window"],
        "read_back_by_test_run": total["read_back_by_test_run"],
        "verified_any": total["verified_any"],
        "residual": residual,
        "attempts_blocked": total["attempts_blocked"],
        "rate": rate,
        "rate_window": rate_window,
        "rate_with_test": rate_with_test,
        "rate_residual": rate_residual,
        "window_minutes": window_minutes,
        "by_stratum": strata,
    }


def _final_state_rate(
    events: list[tuple[str, dict[str, Any]]], *, window_minutes: int = 60
) -> dict[str, Any]:
    """Ren funktion: blev filens SLUTVERSION verificeret — ikke en mellemtilstand.

    Maalt 13/12-2026 (7 d, 27.159 tool-events): de 44,5 % i `rate_window`
    taeller HVER skrivning, ogsaa de mellemliggende i en redigeringsloekke.
    Maalt paa de 464 filer der blev skrevet i vinduet i stedet: 61 (13,1 %)
    havde deres sidste skrivning laest tilbage inden for 60 min, mens 335
    (72,2 %) havde en pytest-koersel i samme run. Unionen var 348 (75,0 %);
    for repo-kilde (.py/.ts/.tsx) 88,1 %.

    En readback af en MELLEMTILSTAND er ikke en verifikation af resultatet.
    Den korrelerer endda negativt med omskrivning — 87,8 % af de laeste
    skrivninger blev omskrevet inden 6 timer mod 39,4 % af de ulaeste, ogsaa
    naar der kontrolleres for loekkestoerrelse. En fil der laeses tilbage er
    typisk en fil der stadig redigeres. Derfor maales slutversionen saerskilt,
    og den maa ikke erstattes af den brede tier: de svarer paa to spoergsmaal.

    `files` er distinkte stier. `read_back` og `by_test_run` er hver sin kanal,
    `verified_any` er unionen, `residual` er filer uden nogen af dem.
    """
    ordered = sorted(events, key=lambda kv: str(kv[0]))

    reads_by_path: dict[str, list[tuple[int, datetime | None]]] = {}
    test_runs: list[tuple[int, datetime | None, str]] = []
    last_write: dict[str, tuple[int, datetime | None, str]] = {}

    for i, (ts, payload) in enumerate(ordered):
        tool = str(payload.get("tool") or "")
        if tool in _READBACK_TOOLS:
            path = str(payload.get("path") or "")
            if path:
                reads_by_path.setdefault(path, []).append((i, _parse_ts(ts)))
            continue
        if tool in _SHELL_TOOLS and str(payload.get("status") or "") == "ok":
            cmd = str(payload.get("command") or payload.get("cmd") or "")
            if "pytest" in cmd:
                test_runs.append((i, _parse_ts(ts), str(payload.get("run_id") or "")))
            continue
        if tool in _FILE_MUTATION_TOOLS and str(payload.get("status") or "") == "ok":
            path = str(payload.get("path") or "")
            if path:
                last_write[path] = (i, _parse_ts(ts), str(payload.get("run_id") or ""))

    read_back = by_test = verified = 0
    for path, (i, at, rid) in last_write.items():
        got_read = any(
            j > i and at2 and at and (at2 - at).total_seconds() <= window_minutes * 60
            for j, at2 in reads_by_path.get(path, [])
        )
        got_test = False
        if rid and at:
            for j, at3, run3 in test_runs:
                if j > i and run3 == rid and at3 and (at3 - at).total_seconds() <= window_minutes * 60:
                    got_test = True
                    break
        read_back += 1 if got_read else 0
        by_test += 1 if got_test else 0
        verified += 1 if (got_read or got_test) else 0

    files = len(last_write)
    return {
        "files": files,
        "read_back": read_back,
        "by_test_run": by_test,
        "verified_any": verified,
        "residual": files - verified,
        "rate_final": (read_back / files) if files else None,
        "rate_final_any": (verified / files) if files else None,
        "window_minutes": window_minutes,
    }


def measure_readback_axis(*, hours: int = 168) -> dict[str, Any]:
    """Maal om aendrede filer blev laest tilbage paa samme sti inden for vinduet.

    `rate` er None naar ingen filmutation baerer en sti — det betyder «ikke
    maalt», ikke «0 %». `by_stratum` deler paa synlige og autonome koersler,
    saa et fald i den ene ikke kan skjules af den anden.

    Maalt 13/12-2026 (7 d, 27.182 events): af 1.332 gennemfoerte skrivninger
    blev 132 (9,9 %) laest tilbage i samme koersel og 590 (44,3 %) inden for
    60 minutter. 270 forsoeg blev blokeret eller fejlede og skrev intet; de
    taelles som `attempts_blocked`, ikke som uverificerede mutationer. Alle
    1.332 gennemfoerte skrivninger havde vaerktoejets egen disklasening.

    `rate` er den strenge tier (samme koersel) og `rate_window` den brede.
    Begge rapporteres — en enkelt rate maa ikke kaldes «daekningen».
    """
    import json as _json

    empty = {
        "window_hours": hours,
        "mutations": 0,
        "with_path": 0,
        "read_back": 0,
        "read_back_window": 0,
        "read_back_by_test_run": 0,
        "verified_any": 0,
        "residual": 0,
        "attempts_blocked": 0,
        "rate": None,
        "rate_window": None,
        "rate_with_test": None,
        "rate_residual": None,
        "window_minutes": 60,
        "by_stratum": {},
        "final_state": {},
    }

    cutoff = (datetime.now(UTC) - timedelta(hours=hours)).isoformat()
    try:
        from core.runtime.db import connect

        with connect() as conn:
            rows = conn.execute(
                """
                SELECT created_at, payload_json
                FROM events
                WHERE kind = 'tool.completed'
                  AND created_at >= ?
                ORDER BY created_at ASC
                """,
                (cutoff,),
            ).fetchall()
    except Exception as exc:
        logger.debug("r2_readback: events-opslag fejlede: %s", exc)
        return {**empty, "error": "db"}

    events: list[tuple[str, dict[str, Any]]] = []
    for created_at, payload_json in rows:
        try:
            payload = _json.loads(payload_json or "{}")
        except (ValueError, TypeError):  # ikke-JSON kan ikke baere et vaerktoejsnavn
            continue
        if isinstance(payload, dict):
            events.append((str(created_at), payload))
    measured = _readback_rate(events)
    return {**empty, **measured, "final_state": _final_state_rate(events)}


# ---------------------------------------------------------------------------
# Afledt strict verify (side-3ae9b120bb) — MAALING, ingen adfaerdsaendring
# ---------------------------------------------------------------------------


def measure_derivable_verify(
    *, hours: int = 168, horizon_minutes: int = _HEED_HORIZON_MINUTES
) -> dict[str, Any]:
    """Hvor mange fil-mutationer ville faa et strict verify hvis det blev
    afledt af mutationen i stedet for at afhaenge af disciplin?

    Taeller kun; AFLEDER INTET og roerer hverken naevneren (advarslerne) eller
    taelleren. En afledt verify tilfoejet i telemetrien alene ville vaere
    tautologisk — den ville markere en advarsel «verificeret» uden at nogen
    har kontrolleret noget. Et aegte afledt verify skal koere i vaerktoejs-
    laget (laes filen tilbage efter write_file/edit_file) og dukke op som et
    rigtigt `tool.completed`; denne maaling viser hvor stort det loeft er.

    - `mutations`: gennemfoerte write_file/edit_file med sti.
    - `verified_now`: match i samme kendte run, med samme normaliserede sti,
      inden for horisonten; hvert verify bruges højst én gang.
    - `derivable_gain`: kendte mutationer uden sådant match, IKKE en målt gevinst.
    - `surfaces_with_mutated_target`: kun stioverlap i vinduet; uden run- og
      tidsbinding er det ikke evidens for advarselsdækning.
    """
    import json as _json

    result: dict[str, Any] = {
        "window_hours": hours,
        "horizon_minutes": horizon_minutes,
        "mutations": 0,
        "mutations_with_run": 0,
        "mutations_without_run": 0,
        "verified_now": 0,
        "derivable_gain": 0,
        "rate_now": None,
        "rate_if_derived": None,
        "surfaces": 0,
        "surfaces_with_mutated_target": 0,
    }
    cutoff = datetime.now(UTC) - timedelta(hours=hours)
    try:
        from core.runtime.db import connect
        with connect() as conn:
            rows = conn.execute(
                """
                SELECT payload_json, created_at
                FROM events
                WHERE kind = 'tool.completed' AND created_at >= ?
                ORDER BY created_at ASC
                """,
                (cutoff.isoformat(),),
            ).fetchall()
    except Exception as exc:
        logger.debug("r2_derivable: events-opslag fejlede: %s", exc)
        return {**result, "error": "db"}

    muts: list[tuple[datetime, str, str]] = []
    verifies: list[tuple[datetime, str, str]] = []
    for payload_json, created_at in rows:
        at = _parse_ts(created_at)
        if at is None:
            continue
        try:
            p = _json.loads(payload_json or "{}")
        except (ValueError, TypeError):  # ikke-JSON baerer intet vaerktoejsnavn
            continue
        if not isinstance(p, dict) or str(p.get("status") or "") != "ok":
            continue
        tool = str(p.get("tool") or "")
        target = _norm_target(_event_target(p))
        run_id = str(p.get("run_id") or "").strip()
        if not target:
            continue
        if tool in _FILE_MUTATION_TOOLS:
            muts.append((at, target, run_id))
        elif tool == "verify_file_contains" and run_id:
            verifies.append((at, target, run_id))

    used: set[int] = set()
    horizon = timedelta(minutes=horizon_minutes)
    verified = 0
    for m_at, m_path, m_run in muts:
        if not m_run:
            continue
        for j, (v_at, v_path, v_run) in enumerate(verifies):
            if j in used or v_at <= m_at:
                continue
            if v_at > m_at + horizon:
                break
            if m_run == v_run and m_path == v_path:
                used.add(j)
                verified += 1
                break

    mutated = {p for _, p, _ in muts}
    surfaces = [
        s for s in _load().get("surfaces", [])
        if (a := _parse_ts(s.get("at", ""))) is not None and a >= cutoff
    ]
    with_target = sum(
        1 for s in surfaces
        if any(_same_path(t, m) for t in (s.get("targets") or []) for m in mutated)
    )
    n = len(muts)
    known = sum(bool(run_id) for _, _, run_id in muts)
    result.update(
        mutations=n,
        mutations_with_run=known,
        mutations_without_run=n - known,
        verified_now=verified,
        derivable_gain=known - verified,
        rate_now=round(verified / known, 3) if known else None,
        rate_if_derived=None,
        surfaces=len(surfaces),
        surfaces_with_mutated_target=with_target,
    )
    return result
