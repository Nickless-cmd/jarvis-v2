"""Active Pursuit — kæden fra langsigtet mål til arbejdsskridt, evaluering og næste skridt.

Baggrund:
``long_horizon_goals`` lagrer aktive mål, ``goal_reporter`` måler nøgletal tilbage til
målet, og ``initiative_queue`` (``runtime_initiatives``) er den arbejds-kø som både
heartbeat (``heartbeat_runtime.act_on_initiative``), heartbeat-prompten, synlig chat
(``initiatives_prompt_section``) og Mission Control faktisk læser. Men der fandtes ingen
kodevej der omsatte et aktivt langsigtet mål til et afgrænset arbejdsskridt, målte om
skridtet flyttede målet, og gemte evalueringen til næste tur.

Kæden (``run_goal_pursuit_cycle``):
1. ``select_active_goal`` — vælger ét aktivt mål fra ``long_horizon_goals``
2. ``evaluate_pursuit_step`` — hvis målet allerede har et åbent skridt der er færdigt,
   har flyttet målet eller er løbet surt, måles effekten mod ``long_horizon_goals`` +
   ``runtime_initiatives`` og evalueringen gemmes i ``goal_pursuit_steps``
3. ``derive_next_step`` — udleder ét konkret, afgrænset næste skridt ud fra målets
   tilstand, svageste kriterium og seneste evaluering (gentager aldrig et uvirksomt skridt)
4. ``register_pursuit_step`` — gemmer skridtet i ``goal_pursuit_steps`` og registrerer
   det i ``initiative_queue`` (``source="goal_pursuit"``) så det faktisk læses og køres
5. ``format_pursuit_for_heartbeat`` — eksponerer aktivt skridt + seneste evaluering
   og ``next_step_hint`` til næste tur
"""
from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from typing import Any

from core.eventbus.bus import event_bus
from core.runtime import db as runtime_db
from core.runtime import db_goal_pursuit, db_goals
from core.services import initiative_queue, long_horizon_goals

logger = logging.getLogger(__name__)

PURSUIT_SOURCE = "goal_pursuit"
DEFAULT_STALE_AFTER_HOURS = 24.0

_TERMINAL_INITIATIVE_STATUSES = frozenset({"acted", "declined", "expired", "rejected"})
_NON_ACTIVE_GOAL_STATUSES = frozenset({"completed", "abandoned", "paused"})

_WEAKEST_RE = re.compile(r"svageste led:\s*([^\n|]+)", re.IGNORECASE)
_FAILING_CRITERION_RE = re.compile(r"-\s*([^:\n]+):[^\n]*✗")


def _parse_iso(ts: object) -> datetime | None:
    raw = str(ts or "").strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:  # ulæseligt ISO-tidsstempel skal give None (ukendt), aldrig kaste på datastøj
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _age_hours(created_at: object, *, now: datetime | None = None) -> float:
    dt = _parse_iso(created_at)
    if dt is None:
        return 0.0
    ref = now or datetime.now(UTC)
    return max(0.0, (ref - dt).total_seconds() / 3600.0)


def _clip(text: str, limit: int) -> str:
    clean = " ".join(str(text or "").split()).strip()
    if len(clean) <= limit:
        return clean
    cut = clean[: max(1, limit - 1)].rsplit(" ", 1)[0].strip()
    return (cut or clean[: max(1, limit - 1)]) + "…"


def _map_priority(goal_priority: object) -> str:
    try:
        p = int(goal_priority if goal_priority is not None else 50)
    except (TypeError, ValueError):  # ugyldig prioritetsværdi fra DB falder tilbage til medium (50)
        p = 50
    if p >= 80:
        return "high"
    if p >= 40:
        return "medium"
    return "low"


def _extract_weakest_criterion(*texts: object) -> str:
    """Find et navngivet svageste/fejlende kriterium (fx fra goal_reporter-noter)."""
    for raw in texts:
        text = str(raw or "")
        if not text:
            continue
        m = _WEAKEST_RE.search(text)
        if m:
            return m.group(1).strip().rstrip(".")
        m2 = _FAILING_CRITERION_RE.search(text)
        if m2:
            return m2.group(1).strip()
    return ""


def _publish_event(kind: str, payload: dict[str, Any]) -> None:
    try:
        event_bus.publish(kind, payload)
    except Exception as exc:
        logger.warning("goal_pursuit: event_bus.publish(%s) fejlede: %s", kind, exc)


def select_active_goal() -> dict[str, Any] | None:
    """Vælg ét aktivt mål fra ``long_horizon_goals``.

    Prioritering:
    1. Et aktivt mål der allerede har et åbent pursuit-skridt (luk løkken før ny spredning).
    2. Højeste ``priority`` blandt aktive mål.
    3. Ved ens prioritet: ældste reelle fremskridt (``last_progress_map`` eller ``created_at``),
       så det mest forsømte højprioritetsmål vælges først.
    """
    active = long_horizon_goals.list_active_goals(limit=50)
    if not active:
        return None

    active_by_id = {str(g["goal_id"]): g for g in active if g.get("goal_id")}
    open_steps = db_goal_pursuit.list_pursuit_steps(status="open", limit=20)
    for step in open_steps:
        gid = str(step.get("goal_id") or "")
        if gid in active_by_id:
            return active_by_id[gid]

    progress_map = long_horizon_goals.last_progress_map(list(active_by_id.keys()))

    def _rank(goal: dict[str, Any]) -> tuple[int, str, str]:
        gid = str(goal.get("goal_id") or "")
        prio = int(goal.get("priority") or 0)
        last_real = progress_map.get(gid) or str(goal.get("created_at") or "")
        return (-prio, last_real, gid)

    return min(active, key=_rank)


def derive_next_step(
    goal: dict[str, Any],
    *,
    recent_updates: list[dict[str, Any]] | None = None,
    previous_steps: list[dict[str, Any]] | None = None,
    attempt_total: int | None = None,
) -> dict[str, str]:
    """Udled ét konkret, afgrænset og handlingsorienteret arbejdsskridt for målet.

    Skridtet starter altid med et imperativt handlingsverbum og er <= 200 tegn,
    så det overholder ``initiative_queue``s kvalitetsport og kan eksekveres på én tur.
    """
    title = _clip(str(goal.get("title") or goal.get("goal_id") or "mål"), 70)
    description = _clip(str(goal.get("description") or ""), 90)
    latest_note = str(goal.get("latest_note") or "")
    # Et ikke-målt mål står som «ikke målt», aldrig som «0%».
    if goal.get("progress_measured", 1) == 0:
        pct = "ikke målt"
    else:
        pct = f'{int(goal.get("progress_pct") or 0)}%'

    # `goal_reporter` er den ENESTE kilde der skriver den målte dom
    # («→ N% — sat af det svageste led: X»). Målt 13/12-2026: 23 af 25
    # reporter-noter bærer den, men de bliver skubbet ud af vinduet af mine
    # egne `measurement`-noter (8 af de seneste 8 var measurement). Uden
    # denne prioritering faldt generatoren til `hint`-grenen og genbrugte sin
    # EGEN forrige sætning som næste instruks — 156 skridt, 71,8% no_movement.
    reporter_notes = [
        str(u.get("note") or "")
        for u in (recent_updates or [])
        if str(u.get("source") or "") == "goal_reporter"
    ]
    update_notes = [str(u.get("note") or "") for u in (recent_updates or [])[:3]]
    weakest = _extract_weakest_criterion(
        *(reporter_notes + [latest_note] + update_notes + [description])
    )

    evaluated_prev = [
        s for s in (previous_steps or []) if str(s.get("status") or "") == "evaluated"
    ]
    latest_eval = evaluated_prev[0] if evaluated_prev else None
    # `previous_steps` er et VINDUE, ikke historikken. Uden `attempt_total`
    # bliver «runde N» lig med vinduesstørrelsen (altid 5) i stedet for det
    # faktiske forsøgsnummer — og det tal står i titlen på hver tur.
    if attempt_total is not None:
        attempt_num = max(int(attempt_total) + 1, len(evaluated_prev) + 1)
    else:
        attempt_num = len(evaluated_prev) + 1

    if latest_eval is not None:
        prev_outcome = str(latest_eval.get("outcome") or "")
        prev_title = str(latest_eval.get("step_title") or "").strip()
        hint = _clip(str(latest_eval.get("next_step_hint") or ""), 85)

        if prev_outcome == "moved":
            if weakest:
                step_title = (
                    f"Fortsæt forbedring af {weakest} for '{title}' ({pct}), "
                    "og log næste målte fremskridt med goal_update"
                )
                rationale = (
                    f"Forrige skridt flyttede målet til {pct}; svageste led er stadig {weakest}."
                )
            elif hint:
                step_title = f"Fortsæt '{title}' ({pct}): {hint}"
                rationale = f"Bygger direkte på evalueret fremgang fra forrige skridt ({latest_eval.get('step_id')})."
            else:
                step_title = (
                    f"Gennemfør delskridt #{attempt_num} mod '{title}' ({pct}), "
                    "og log målt effekt med goal_update"
                )
                rationale = f"Forrige skridt gav fremgang; fortsætter næste afgrænsede delskridt."
        else:
            # Forrige skridt rykkede ikke målet (declined / expired / no_movement / blocked)
            # — gentag ikke samme formulering, men skift vinkel / indsnævr omfanget.
            if weakest:
                step_title = (
                    f"Afgræns årsagen til lav {weakest} for '{title}' ({pct}, runde {attempt_num}), "
                    "og log ét målbart fund med goal_update"
                )
                rationale = (
                    f"Forrige skridt gav outcome='{prev_outcome}'; skifter til fokuseret diagnose på {weakest}."
                )
            elif hint:
                step_title = f"Afprøv ny vinkel på '{title}' ({pct}, runde {attempt_num}): {hint}"
                rationale = (
                    f"Forrige skridt ({latest_eval.get('step_id')}) gav outcome='{prev_outcome}'; følger evalueringens hint."
                )
            else:
                step_title = (
                    f"Bryd '{title}' ({pct}) ned i ét mindre verifikationsskridt (runde {attempt_num}), "
                    "og log resultat med goal_update"
                )
                rationale = (
                    f"Forrige skridt gav outcome='{prev_outcome}' uden fremgang; reducerer skridtstørrelsen."
                )

        step_title = _clip(step_title, 200)
        if step_title.lower() == prev_title.lower():
            step_title = _clip(
                f"Skift angrebsvinkel på '{title}' ({pct}, runde {attempt_num}) "
                "og log én konkret blokering eller fremgang med goal_update",
                200,
            )
        return {"step_title": step_title, "rationale": _clip(rationale, 400)}

    if weakest:
        step_title = (
            f"Undersøg og forbedr {weakest} for målet '{title}' ({pct}), "
            "og registrér målt effekt med goal_update"
        )
        rationale = f"Målets nyeste måling peger på '{weakest}' som det svageste led."
    elif description:
        step_title = (
            f"Gennemfør et afgrænset arbejdsskridt for '{title}' ({pct}): "
            f"{description} — log effekt med goal_update"
        )
        rationale = "Første arbejdsskridt udledt fra målets beskrivelse og status."
    else:
        step_title = (
            f"Gennemfør første afgrænsede arbejdsskridt for målet '{title}' ({pct}), "
            "og registrér målt fremgang med goal_update"
        )
        rationale = "Første arbejdsskridt for et aktivt langsigtet mål uden tidligere pursuit-skridt."

    return {"step_title": _clip(step_title, 200), "rationale": _clip(rationale, 400)}


def register_pursuit_step(
    goal: dict[str, Any],
    *,
    step_title: str,
    rationale: str = "",
) -> dict[str, Any]:
    """Opret skridtet i ``goal_pursuit_steps`` og læg det i ``initiative_queue``."""
    goal_id = str(goal.get("goal_id") or "").strip()
    if not goal_id:
        raise ValueError("goal dict missing goal_id")

    baseline_pct = int(goal.get("progress_pct") or 0)
    baseline_updates = db_goal_pursuit.count_progress_updates(goal_id)
    # Nævneren skridtet starter på. Uden den kan evalueringen ikke se forskel på
    # et mål der flyttede sig, og et mål der blev målt på noget andet.
    from core.runtime.db_goals import _last_axis

    baseline_axis = _last_axis(goal_id) or ""

    step = db_goal_pursuit.create_pursuit_step(
        goal_id=goal_id,
        step_title=step_title,
        rationale=rationale,
        baseline_progress_pct=baseline_pct,
        baseline_update_count=baseline_updates,
        baseline_axis=baseline_axis,
        baseline_measured=goal.get("progress_measured", 1) != 0,
    )

    init_priority = _map_priority(goal.get("priority"))
    initiative_id = initiative_queue.push_initiative(
        focus=step["step_title"],
        source=PURSUIT_SOURCE,
        source_id=step["step_id"],
        priority=init_priority,
    )
    if not initiative_id:
        db_goal_pursuit.record_pursuit_evaluation(
            step_id=step["step_id"],
            evaluated_progress_pct=baseline_pct,
            progress_delta=0,
            initiative_status="rejected_by_gate",
            moved_goal=False,
            outcome="abandoned",
            evaluation_note="initiative_queue afviste skridtet i kvalitetsporten.",
            next_step_hint="Formulér et konkret handlingsverbum uden spørgsmålstegn eller tilstandsbeskrivelse.",
            new_status="abandoned",
        )
        raise RuntimeError(
            f"goal_pursuit: initiative_queue afviste skridtet {step['step_title']!r}"
        )

    attached = db_goal_pursuit.attach_initiative(step["step_id"], initiative_id)
    if attached is None:
        raise RuntimeError(
            f"goal_pursuit: kunne ikke knytte initiative {initiative_id} til {step['step_id']}"
        )

    _publish_event(
        "goal.pursuit_step_registered",
        {
            "step_id": attached["step_id"],
            "goal_id": goal_id,
            "goal_title": str(goal.get("title") or "")[:120],
            "step_title": attached["step_title"],
            "initiative_id": initiative_id,
            "priority": init_priority,
            "baseline_progress_pct": baseline_pct,
        },
    )
    return attached


def evaluate_pursuit_step(
    step_id: str,
    *,
    stale_after_hours: float = DEFAULT_STALE_AFTER_HOURS,
    force: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Mål mod DB om et åbent pursuit-skridt flyttede målet, og gem evalueringen."""
    step = db_goal_pursuit.get_pursuit_step(step_id)
    if step is None:
        return {"status": "error", "error": f"pursuit step not found: {step_id}"}
    if step.get("status") != "open":
        return {
            "status": "ok",
            "evaluated": False,
            "already_evaluated": True,
            "step": step,
        }

    goal_id = str(step["goal_id"])
    goal = db_goals.get_goal(goal_id)
    baseline_pct = int(step.get("baseline_progress_pct") or 0)
    baseline_updates = int(step.get("baseline_update_count") or 0)

    init_id = str(step.get("initiative_id") or "")
    init_row = runtime_db.get_runtime_initiative(init_id) if init_id else None
    init_status = str((init_row or {}).get("status") or "")
    action_summary = str((init_row or {}).get("action_summary") or "").strip()
    disposition_reason = str((init_row or {}).get("disposition_reason") or "").strip()

    if goal is None:
        saved = db_goal_pursuit.record_pursuit_evaluation(
            step_id=step_id,
            evaluated_progress_pct=baseline_pct,
            progress_delta=0,
            initiative_status=init_status,
            moved_goal=False,
            outcome="abandoned",
            evaluation_note="Målet findes ikke længere i long_horizon_goals.",
            next_step_hint="Vælg et andet aktivt langsigtet mål.",
        )
        return {
            "status": "ok",
            "evaluated": True,
            "moved_goal": False,
            "progress_delta": 0,
            "outcome": "abandoned",
            "step": saved,
        }

    current_pct = int(goal.get("progress_pct") or 0)
    progress_delta = current_pct - baseline_pct

    # Et mellemrum uden måling gør også en senere måling usammenlignelig.
    # Historiske opdateringer har NULL og påstås ikke at være umålte.
    with runtime_db.connect() as conn:
        gap = conn.execute(
            "SELECT 1 FROM long_horizon_goal_updates WHERE goal_id=? AND created_at>=? "
            "AND progress_measured=0 LIMIT 1", (goal_id, step["created_at"]),
        ).fetchone()
    measurement_gap = (step.get("baseline_measured", 1) == 0 or
                       goal.get("progress_measured", 1) == 0 or gap is not None)
    if measurement_gap:
        progress_delta = 0

    from core.runtime.db_goals import _last_axis

    baseline_axis = str(step.get("baseline_axis") or "")
    current_axis = _last_axis(goal_id) or ""
    # Et spring hen over et akse-skift er ikke fremgang (målt 13/12-2026: tre
    # skridt fik +7, +28 og +1 for omdefineringer, ikke for adfærd). Begge akser
    # skal være kendt — en tom baseline betyder «ukendt», ikke «uændret».
    axis_skift = bool(baseline_axis and current_axis and baseline_axis != current_axis)
    goal_status = str(goal.get("status") or "active")
    current_updates = db_goal_pursuit.count_progress_updates(goal_id)
    new_progress_updates = max(0, current_updates - baseline_updates)
    goal_completed = goal_status == "completed"
    moved_goal = ((progress_delta > 0) and not axis_skift and not measurement_gap) or (
        goal_completed and current_pct >= baseline_pct and not measurement_gap
    )
    age_h = _age_hours(step.get("created_at"), now=now)

    ready = (
        force
        or moved_goal
        or axis_skift
        or goal_status in _NON_ACTIVE_GOAL_STATUSES
        or init_status in _TERMINAL_INITIATIVE_STATUSES
        or new_progress_updates > 0
        or age_h >= float(stale_after_hours)
    )
    if not ready:
        return {
            "status": "waiting",
            "evaluated": False,
            "step": step,
            "initiative_status": init_status,
            "age_hours": round(age_h, 2),
        }

    if measurement_gap:
        outcome = "measurement_gap"
        evaluation_note = "Målet var ikke målt i en del af forløbet; fremgang kan ikke sammenlignes."
        next_step_hint = "Etablér en ny målt baseline før fremgang vurderes."
    elif goal_completed:
        outcome = "moved"
        evaluation_note = (
            f"Målet blev fuldført ({baseline_pct}% → {current_pct}%, delta {progress_delta:+d}%)."
        )
        next_step_hint = "Målet er fuldført — vælg næste aktive mål."
    elif axis_skift and progress_delta > 0:
        outcome = "axis_redefined"
        evaluation_note = (
            f"Nævneren blev omdefineret ({baseline_axis} → {current_axis}) mens skridtet "
            f"var åbent. Springet {baseline_pct}% → {current_pct}% "
            f"({progress_delta:+d}) er ikke adfærd og tælles ikke som fremgang."
        )
        next_step_hint = (
            "Mål igen på den nye akse uden at skifte nævner, og lad et nyt skridt bære fremgangen."
        )
    elif moved_goal:
        outcome = "moved"
        suffix = f" Udførelse: {_clip(action_summary, 120)}." if action_summary else ""
        evaluation_note = (
            f"Skridtet flyttede målet fra {baseline_pct}% til {current_pct}% "
            f"({progress_delta:+d}%).{suffix}"
        )
        next_step_hint = (
            f"Byg videre på fremgangen fra {current_pct}% med næste afgrænsede skridt "
            "mod målets næste delkriterium."
        )
    elif init_status in {"declined", "rejected"}:
        outcome = "declined"
        grund = _clip(disposition_reason, 120) or "uden begrundelse"
        evaluation_note = (
            f"Initiativet blev afvist ({grund}); målet stod på {current_pct}% "
            f"(delta {progress_delta:+d}%)."
        )
        next_step_hint = (
            f"Omformulér skridtet så det undgår afvisningsgrunden ({grund[:80]}) "
            "og vælg et mindre, konkret delskridt."
        )
    elif init_status == "expired":
        outcome = "expired"
        evaluation_note = (
            f"Initiativet udløb uden udførelse; målet stod på {current_pct}% "
            f"(delta {progress_delta:+d}%)."
        )
        next_step_hint = (
            "Del arbejdet op i et mindre skridt der kan fuldføres i én enkelt heartbeat-tur."
        )
    elif init_status == "acted":
        outcome = "no_movement"
        suffix = f" ({_clip(action_summary, 120)})" if action_summary else ""
        evaluation_note = (
            f"Initiativet blev udført{suffix}, men målet rykkede ikke "
            f"({baseline_pct}% → {current_pct}%, delta {progress_delta:+d}%)."
        )
        next_step_hint = (
            "Skift vinkel: undersøg hvad der blokerer målets svageste kriterium, "
            "og mål effekten direkte via goal_update."
        )
    elif goal_status in {"abandoned", "paused"}:
        outcome = "abandoned"
        evaluation_note = (
            f"Målet skiftede til status '{goal_status}' ved {current_pct}% "
            f"(delta {progress_delta:+d}%)."
        )
        next_step_hint = "Målet er ikke længere aktivt — skift fokus til næste aktive mål."
    else:
        outcome = "blocked" if init_status == "pending" else "no_movement"
        evaluation_note = (
            f"Ingen målbar fremgang efter {age_h:.1f}t "
            f"({baseline_pct}% → {current_pct}%, delta {progress_delta:+d}%, "
            f"initiativ={init_status or 'ukendt'})."
        )
        next_step_hint = (
            "Afgræns et mindre, direkte eksekverbart delskridt og afklar evt. "
            "blokering i initiativkøen."
        )

    saved = db_goal_pursuit.record_pursuit_evaluation(
        step_id=step_id,
        evaluated_progress_pct=current_pct,
        progress_delta=progress_delta,
        initiative_status=init_status,
        moved_goal=moved_goal,
        outcome=outcome,
        evaluation_note=evaluation_note,
        next_step_hint=next_step_hint,
    )
    if saved is None:
        return {"status": "error", "error": f"could not persist evaluation for {step_id}"}

    _publish_event(
        "goal.pursuit_evaluated",
        {
            "step_id": step_id,
            "goal_id": goal_id,
            "initiative_id": init_id,
            "initiative_status": init_status,
            "baseline_progress_pct": baseline_pct,
            "evaluated_progress_pct": current_pct,
            "progress_delta": progress_delta,
            "moved_goal": moved_goal,
            "outcome": outcome,
            "next_step_hint": next_step_hint,
        },
    )
    return {
        "status": "ok",
        "evaluated": True,
        "moved_goal": moved_goal,
        "progress_delta": progress_delta,
        "outcome": outcome,
        "step": saved,
    }


# Et afvist skridt må ikke straks erstattes af et nyt med samme indhold.
# Målt 1/1-2027: samme opgave blev skubbet i køen 35 gange på ét døgn
# (37 skridt, 32 declined), fordi `work_coordination` afviste hver enkelt som
# «allerede-udfoert» inden for sin 24-timers frist. Vinduet matcher den frist.
_DECLINED_BACKOFF_HOURS = 24.0


def _declined_backoff_active(
    steps: list[dict[str, Any]], *, now: datetime | None = None
) -> bool:
    """Er det seneste evaluerede skridt afvist som «allerede-udfoert» inden for fristen?

    Sandt betyder at et nyt skridt med samme indhold ikke kan passere køen endnu —
    så cyklussen venter i stedet for at skubbe et identisk skridt ind.
    """
    latest = next(
        (s for s in (steps or []) if str(s.get("status") or "") == "evaluated"), None
    )
    if latest is None:
        return False
    if str(latest.get("outcome") or "") != "declined":
        return False
    if "allerede-udfoert" not in str(latest.get("evaluation_note") or ""):
        return False
    return _age_hours(latest.get("evaluated_at") or latest.get("created_at"), now=now) < _DECLINED_BACKOFF_HOURS


def run_goal_pursuit_cycle(
    *,
    goal_id: str | None = None,
    stale_after_hours: float = DEFAULT_STALE_AFTER_HOURS,
    force_evaluate: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Kør én fuld Active Pursuit-cyklus.

    - Har det valgte aktive mål allerede et åbent skridt: evaluér det først.
      Venter det stadig på udførelse (og er friskt), afvent uden at spamme et nyt.
    - Når der ikke er et åbent skridt (eller det åbne netop blev evalueret og målet
      stadig er aktivt): udled næste konkrete skridt og registrér det i ``initiative_queue``.
    """
    if goal_id is not None:
        goal = db_goals.get_goal(goal_id)
        if goal is None or str(goal.get("status") or "") != "active":
            return {
                "status": "no_active_goal",
                "goal_id": goal_id,
                "reason": "angivet mål findes ikke eller er ikke aktivt",
                "evaluation": None,
                "step": None,
            }
    else:
        goal = select_active_goal()
        if goal is None:
            return {
                "status": "no_active_goal",
                "goal_id": None,
                "reason": "ingen aktive mål i long_horizon_goals",
                "evaluation": None,
                "step": None,
            }

    gid = str(goal["goal_id"])
    evaluation: dict[str, Any] | None = None

    open_step = db_goal_pursuit.get_open_pursuit_step(gid)
    if open_step is not None:
        evaluation = evaluate_pursuit_step(
            str(open_step["step_id"]),
            stale_after_hours=stale_after_hours,
            force=force_evaluate,
            now=now,
        )
        if evaluation.get("status") == "waiting":
            return {
                "status": "waiting",
                "goal_id": gid,
                "goal_title": goal.get("title"),
                "open_step": open_step,
                "evaluation": evaluation,
                "step": None,
            }
        # Genlæs målet efter evaluering — det kan være blevet fuldført/forladt.
        goal = db_goals.get_goal(gid)
        if goal is None or str(goal.get("status") or "") != "active":
            return {
                "status": "evaluated",
                "goal_id": gid,
                "goal_title": (goal or {}).get("title"),
                "evaluation": evaluation,
                "step": None,
            }

    previous_steps = db_goal_pursuit.list_pursuit_steps(goal_id=gid, limit=5)
    if _declined_backoff_active(previous_steps, now=now):
        return {
            "status": "backoff",
            "goal_id": gid,
            "goal_title": goal.get("title"),
            "evaluation": evaluation,
            "step": None,
        }
    # 25, ikke 5: reporterens note skal kunne findes selv om mine egne
    # målinger ligger øverst. Den nyeste reporter-note lå 13/12 på plads 8.
    recent_updates = db_goals.list_goal_updates(gid, limit=25)
    derived = derive_next_step(
        goal,
        recent_updates=recent_updates,
        previous_steps=previous_steps,
        attempt_total=db_goal_pursuit.count_pursuit_steps(gid),
    )
    registered = register_pursuit_step(
        goal,
        step_title=derived["step_title"],
        rationale=derived["rationale"],
    )
    return {
        "status": "ok",
        "goal_id": gid,
        "goal_title": goal.get("title"),
        "evaluation": evaluation,
        "step": registered,
    }


def format_pursuit_for_heartbeat(*, max_goals: int = 3) -> str:
    """Kompakt én-linjes oversigt til heartbeat-prompten, så næste tur ser både
    aktivt arbejdsskridt og seneste evaluering + ``next_step_hint``.
    """
    active = long_horizon_goals.list_active_goals(limit=max_goals)
    if not active:
        return ""
    chunks: list[str] = []
    for goal in active:
        gid = str(goal.get("goal_id") or "")
        if not gid:
            continue
        steps = db_goal_pursuit.list_pursuit_steps(goal_id=gid, limit=5)
        if not steps:
            continue
        open_step = next((s for s in steps if s.get("status") == "open"), None)
        last_eval = next((s for s in steps if s.get("status") == "evaluated"), None)
        parts: list[str] = []
        if open_step is not None:
            init_ref = open_step.get("initiative_id") or "?"
            parts.append(
                f"aktivt skridt: {_clip(str(open_step.get('step_title') or ''), 90)} "
                f"[{init_ref}]"
            )
        if last_eval is not None:
            delta = int(last_eval.get("progress_delta") or 0)
            outcome = str(last_eval.get("outcome") or "?")
            hint = _clip(str(last_eval.get("next_step_hint") or ""), 80)
            eval_txt = f"seneste evaluering: {outcome} ({delta:+d}%)"
            if hint:
                eval_txt += f" → næste: {hint}"
            parts.append(eval_txt)
        if parts:
            title = _clip(str(goal.get("title") or gid), 50)
            chunks.append(f"{title}: {' ; '.join(parts)}")
    return " | ".join(chunks)
