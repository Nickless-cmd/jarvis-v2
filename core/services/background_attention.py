"""One durable exit path for findings from unattended runtime work.

Background producers may log as much telemetry as they need.  A finding that
needs a decision, however, must also acquire an owner-facing address.  This
module is that small boundary: it emits one structured event, updates one
deduplicated inbox item, and optionally creates one explicitly bounded side
task.  It never executes the task itself.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any, Final


STATUSES: Final[frozenset[str]] = frozenset(
    {"completed", "finding", "blocked", "failed", "critical"}
)
SEVERITIES: Final[frozenset[str]] = frozenset(
    {"info", "low", "normal", "high", "critical"}
)
AUTONOMY_MODES: Final[frozenset[str]] = frozenset(
    {"none", "inspect", "local_write"}
)
_TOKEN = re.compile(r"[^a-z0-9_.-]+")


def _token(value: object, fallback: str) -> str:
    text = _TOKEN.sub("-", str(value or "").strip().lower()).strip("-")
    return (text or fallback)[:120]


def _owner_user_id() -> str:
    try:
        from core.identity.owner_resolver import owner_user_id

        return str(owner_user_id() or "").strip()
    except Exception:  # missing owner prevents unsafe cross-user delivery
        return ""


def _publish(payload: dict[str, Any]) -> None:
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish("background.attention", payload)
    except Exception:  # telemetry is best-effort beside durable persistence
        # Telemetry must not become a new failure mode for the producer.
        pass


def _write_inbox(**kwargs: Any) -> dict[str, Any]:
    from core.services.inbox_state import registrer_kilde

    return registrer_kilde(**kwargs)


def _existing_inbox(*, owner: str, inbox_id: str) -> dict[str, Any] | None:
    try:
        from core.runtime import db_inbox

        return db_inbox.hent(bruger_id=owner, kilde_id=inbox_id)
    except Exception:  # lookup failure falls through to durable upsert
        return None


def _nyeste_inbox(*, owner: str, inbox_id: str) -> dict[str, Any] | None:
    """Nyeste post for kilden — ogsaa en der er gemt med generation-suffiks."""
    try:
        from core.runtime import db_inbox

        return db_inbox.nyeste_for_kilde(bruger_id=owner, kilde_id=inbox_id)
    except Exception:  # a lookup failure must never close the wrong post
        return None


def _luk_resterende(*, owner: str, basis_id: str) -> int:
    """Luk ALLE aabne poster for kilden — ikke kun den nyeste generation.

    Maalt 22/11-2026: hver fejl skabte en ny generation (`<id>-<generation>`),
    men `report_background_recovered` lukkede kun den nyeste. 52 fejl mod 7
    succeser efterlod 45 foraeldreloese aabne poster for EN kilde — de var
    samtidig de eneste aabne high-poster i hele indbakken.

    En tilstand har ÉT svar, ikke 45 generationer. Returnerer antal lukkede.
    """
    from core.runtime import db_inbox
    from core.runtime.db_inbox import meld_kilde_faerdig

    try:
        poster = db_inbox.liste(bruger_id=owner, kun_aabne=True, maks=2000)
    except Exception:  # en liste der fejler må ikke vælte selvhelbredelsen
        return 0
    lukkede = 0
    for post in poster:
        kid = str(post.get("kilde_id") or "")
        if not kid or (kid != basis_id and not kid.startswith(basis_id + "-")):
            continue
        try:
            if str(meld_kilde_faerdig(bruger_id=owner, kilde_id=kid, exit_kode=0)
                   .get("status") or "") == "ok":
                lukkede += 1
        except Exception:  # én post der ikke kan lukkes må ikke stoppe resten
            continue
    return lukkede


def _write_side_task(**kwargs: Any) -> dict[str, Any]:
    from core.services.side_tasks import flag

    return flag(**kwargs)


def report_background_outcome(
    *,
    source_kind: str,
    source_id: str,
    status: str,
    summary: str,
    severity: str = "normal",
    run_id: str = "",
    session_id: str = "",
    evidence_ref: str = "",
    suggested_next_step: str = "",
    requires_attention: bool = False,
    create_side_task: bool = False,
    autonomy_mode: str = "none",
    safe_to_continue: bool = True,
    max_minutes: int = 20,
    max_tool_calls: int = 12,
) -> dict[str, Any]:
    """Project one background outcome without granting it extra authority.

    ``autonomy_mode`` applies only to an optional side task.  ``inspect`` may
    gather evidence; ``local_write`` may use the existing local-write tools.
    Unknown values fail closed instead of silently becoming executable.
    """
    source_kind_n = _token(source_kind, "background")
    source_id_n = _token(source_id or run_id, "unknown")
    status_n = str(status or "").strip().lower()
    severity_n = str(severity or "normal").strip().lower()
    autonomy_n = str(autonomy_mode or "none").strip().lower()
    summary_n = " ".join(str(summary or "").split())[:1000]
    next_step_n = " ".join(str(suggested_next_step or "").split())[:1200]

    if status_n not in STATUSES:
        return {"status": "error", "error": f"unknown background status {status_n!r}"}
    if severity_n not in SEVERITIES:
        return {"status": "error", "error": f"unknown severity {severity_n!r}"}
    if autonomy_n not in AUTONOMY_MODES:
        return {"status": "error", "error": f"unknown autonomy_mode {autonomy_n!r}"}
    if not summary_n:
        return {"status": "error", "error": "summary is required"}
    if create_side_task and not next_step_n:
        return {"status": "error", "error": "a side task requires suggested_next_step"}

    attention = bool(requires_attention or status_n in {"blocked", "failed", "critical"})
    dedupe_key = f"background:{source_kind_n}:{source_id_n}"
    payload = {
        "source_kind": source_kind_n,
        "source_id": source_id_n,
        "run_id": str(run_id or "")[:160],
        "session_id": str(session_id or "")[:160],
        "status": status_n,
        "severity": severity_n,
        "summary": summary_n,
        "requires_attention": attention,
        "safe_to_continue": bool(safe_to_continue),
        "dedupe_key": dedupe_key,
        "evidence_ref": str(evidence_ref or "")[:500],
    }
    _publish(payload)

    result: dict[str, Any] = {
        "status": "recorded", "inbox": "skipped", "side_task": "skipped",
        "dedupe_key": dedupe_key,
    }
    if not attention:
        return result

    owner = _owner_user_id()
    if not owner:
        return {**result, "status": "partial", "inbox": "no-owner"}

    inbox_id = f"background-{source_kind_n}-{source_id_n}"[:220]
    existing = _existing_inbox(owner=owner, inbox_id=inbox_id)
    # An open incident is updated.  A resolved incident is history and must
    # not swallow a genuine recurrence, so a new generation gets its own id.
    if existing and str(existing.get("status") or "") in {
        # `fejlet` (12/11-2026): en hændelse hvis kørsel gik galt er også
        # HISTORIE. Uden den her ville en fejlet post sluge den næste ægte
        # gentagelse — samme fejl som listen findes for at undgå.
        "done", "afsluttet_af_kilde", "fejlet",
    }:
        generation = _token(run_id, "") or datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        inbox_id = f"{inbox_id}-{generation}"[:240]
        dedupe_key = f"{dedupe_key}:{generation}"
        result["dedupe_key"] = dedupe_key
    inbox_result = _write_inbox(
        bruger_id=owner,
        kildetype="background_attention",
        kilde_id=inbox_id,
        oprettende_run_id=str(run_id or ""),
        paastaaet_ejer="huset",
        beskrivelse=(
            f"[{severity_n}/{status_n}] {summary_n}"
            + (f" Næste skridt: {next_step_n}" if next_step_n else "")
            + (f" Evidens: {str(evidence_ref)[:300]}" if evidence_ref else "")
        )[:1600],
        session_id=str(session_id or ""),
        importance=severity_n,
    )
    result["inbox"] = str(inbox_result.get("status") or "error")

    if create_side_task:
        task_result = _write_side_task(
            title=f"Følg op: {summary_n[:140]}",
            # (2/12-2026) Loftet laa HER og klippede en prompt der allerede var
            # bygget af klippede dele (summary[:1000], next_step[:1200]) — tabet
            # skete ved FOEDSELEN, ikke bagefter, og kunne ikke gendannes fra
            # nogen kilde. Persistens gemmer nu hele teksten; projektionen
            # klipper ved laesning (side_tasks.projektion).
            prompt=(
                f"{next_step_n}\n\nKilde: {source_kind_n}/{source_id_n}. "
                f"Status: {status_n}. Alvor: {severity_n}. Fund: {summary_n}"
                + (f" Evidens: {evidence_ref}" if evidence_ref else "")
            ),
            tldr=summary_n[:600],
            session_id=str(session_id or "") or None,
            finding_key=dedupe_key,
            source_run_id=str(run_id or ""),
            evidence=summary_n,
            autonomy_mode=autonomy_n,
            max_minutes=max_minutes,
            max_tool_calls=max_tool_calls,
        )
        result["side_task"] = str(task_result.get("status") or "error")
        result["side_task_id"] = str(task_result.get("side_task_id") or "")
        result["deduplicated"] = bool(task_result.get("deduplicated"))
    return result


def report_background_recovered(*, source_kind: str, source_id: str) -> dict[str, Any]:
    """Kilden melder sig frisk igen — luk dens EGEN post, hvis den står åben.

    Hvorfor den findes (27/10-2026)
    -------------------------------
    `report_background_outcome` projicerer en FEJL til indbakken, men der
    fandtes ingen vej tilbage. Målt: `central_hypothesis_sampler` overskred
    75 s kl. 13:32, kørte derefter fint på 50 s og 32 s — og posten stod
    stadig `aaben` kl. 15:30 og gatede indtil den blev lukket i hånden.

    Det er samme fejlklasse som config-drift-flaget: en transient fejl bliver
    permanent, fordi kun fejl-retningen er koblet på. En post der beskriver en
    TILSTAND skal lukke sig selv når tilstanden er væk.

    `meld_kilde_faerdig` er den rigtige vej, ikke en sletning: den nedgraderer
    til `afsluttet_af_kilde` (beviset bevares), den frigiver gaten i samme
    greb (`kraever_handling = 0`), og den rører ikke en post Bjørn allerede
    har lukket som `done`. Findes posten ikke, læses den som `ukendt` — ingen
    skrivning, ingen ny række.
    """
    kind_n = _token(source_kind, "background")
    id_n = _token(source_id, "unknown")
    owner = _owner_user_id()
    if not owner:
        return {"status": "partial", "inbox": "no-owner"}
    inbox_id = f"background-{kind_n}-{id_n}"[:220]
    basis_id = inbox_id  # uden generation — bruges til at finde soeskende
    # Det praecise opslag finder kun den FOERSTE generation. En gentaget
    # haendelse gemmes som `<id>-<generation>`, saa vi slaar den NYESTE op —
    # den er den eneste der beskriver tilstanden lige nu (12/11-2026).
    existing = _nyeste_inbox(owner=owner, inbox_id=inbox_id)
    if not existing:
        return {"status": "ok", "inbox": "ingen-post"}
    # Luk den post der FAKTISK findes. Et generation-suffikseret id kan ikke
    # genskabes af det vi byggede herover.
    inbox_id = str(existing.get("kilde_id") or "") or inbox_id
    havde = str(existing.get("status") or "")
    # Kun en AABEN post beskriver en tilstand der stadig gælder. `done` er
    # Bjørns egen afgørelse, `afsluttet_af_kilde` er allerede lukket, og en
    # `udloebet` post skal ikke genåbnes af en rutine der kørte.
    if havde != "aaben":
        # MEN ældre generationer kan staa aabne mens den NYESTE er lukket — og
        # de beskriver den SAMME tilstand (maalt 22/11-2026: den nyeste var
        # `afsluttet_af_kilde`, mens 45 ældre stod `aaben`). Uden dette greb
        # returnerede selvhelbredelsen «allerede-lukket» og lod dem staa.
        ogsaa = _luk_resterende(owner=owner, basis_id=basis_id)
        return {"status": "ok", "inbox": "allerede-lukket", "havde": havde,
                "ogsaa_lukket": ogsaa}
    try:
        from core.runtime.db_inbox import meld_kilde_faerdig

        lukket = meld_kilde_faerdig(bruger_id=owner, kilde_id=inbox_id, exit_kode=0)
    except Exception:  # en lukning der fejler må ikke vælte produceren
        return {"status": "error", "inbox": "lukning-fejlede"}
    # RESTEN (22/11-2026): hver fejl skabte en ny generation, men kun den nyeste
    # blev lukket — 45 foraeldreloese poster for EN kilde. `basis_id` er id'et
    # UDEN generation, saa soeskende-generationer kan findes.
    ogsaa_lukket = _luk_resterende(owner=owner, basis_id=basis_id)
    return {
        "status": "ok",
        "inbox": str(lukket.get("status") or "error"),
        "ny_status": str(lukket.get("ny_status") or ""),
        "ogsaa_lukket": ogsaa_lukket,
    }


__all__ = ["report_background_outcome", "report_background_recovered"]
