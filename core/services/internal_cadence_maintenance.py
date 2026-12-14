"""Maintenance / health cadence producers (split from internal_cadence.py).

Behavior-preserving extraction (Boy Scout rule): registered in unchanged
order by ``internal_cadence._ensure_producers_registered``.

This group: cache-warmer + reassessment sweeps + health/usage observers
(prompt_assembly_cache_warmer, life_projects_reassessment,
relation_map_refresh, counterfactual_predictions_sweep, shared_cache_cleanup,
central_self_health, central_learning, stream_stall_sweep, config_drift_check,
instrument_scan, provider_health_check, db_health_scan, tool_usage_stats,
endpoint_usage_stats, tmp_cleanup, spild_cleanup, state_backup_cleanup).
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

from core.services.internal_cadence import ProducerSpec

logger = logging.getLogger(__name__)

#: Rod-mappen pytest bruger til sine `pytest-N/`-arbejdsmapper. Modul-konstant
#: saa testen kan pege den paa en tmp_path i stedet for den levende /tmp.
_TMP_PYTEST_ROD = "/tmp/pytest-of-bs"

#: Runtime-state og backup-mappen. Modul-konstanter af samme grund: testen skal
#: kunne pege dem paa en tmp_path, saa den aldrig roerer de levende filer.
_STATE_ROD = str(Path.home() / ".jarvis-v2" / "state")
_BACKUP_ROD = str(Path.home() / ".jarvis-v2" / "state" / "backups")


def register_maintenance_producers(register_producer: Callable[[ProducerSpec], None]) -> None:
    """Register the maintenance / health producers (unchanged order/timing)."""

    def _run_prompt_assembly_cache_warmer(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """Refresh prompt-assembly section caches in background.

        Strategy: every 2 minutes, invalidate + rebuild both rule_conclusions
        and cognitive_frame caches. This way visible-chat turns always see
        ≤2 min stale data, AND never pay the cold-rebuild cost themselves —
        the heartbeat thread absorbs it.

        Without this: 180s TTL means a turn lands exactly when the cache
        expired pays the full 10s rebuild. With this: cache is always warm
        when visible chat needs it.

        Added 2026-05-12 after instrumentation identified rule_conclusions
        + cognitive_frame as the dominant assembly cost.
        """
        # Logger.info so we can SEE when this fires in journal.
        # Without this, the warmer is invisible because the producer
        # doesn't publish events to the DB. Cheap line, big diagnostic value.
        logger.info("prompt_assembly_cache_warmer: tick fired (trigger=%s)", trigger)

        out: dict[str, object] = {
            "rule_conclusions": "skipped", "cognitive_frame": "skipped",
            "cognitive_state": "skipped",
        }
        try:
            from core.services.prompt_sections.rule_conclusions import (
                invalidate_section_cache, rule_conclusions_section,
            )
            invalidate_section_cache()
            _ = rule_conclusions_section()  # rebuild + cache
            out["rule_conclusions"] = "warmed"
        except Exception as exc:
            out["rule_conclusions"] = f"error: {exc}"
        try:
            from core.services.prompt_contract import (
                invalidate_cognitive_frame_cache, _cognitive_frame_section,
            )
            invalidate_cognitive_frame_cache()
            _ = _cognitive_frame_section()
            out["cognitive_frame"] = "warmed"
        except Exception as exc:
            out["cognitive_frame"] = f"error: {exc}"
        # Hold visible_full varm. Cache-opslaget er tilstands-bevidst og fornyer
        # TTL ved uændret state; det bygger kun ved reel state-ændring. Før blev
        # cachen eksplicit slettet her hvert andet minut, samtidig med at
        # cognitive_state_warm tvangsbyggede den hvert tredje minut.
        try:
            from core.services.cognitive_state_assembly import (
                build_cognitive_state_for_prompt,
            )
            _ = build_cognitive_state_for_prompt(compact=False)
            out["cognitive_state"] = "warmed"
        except Exception as exc:
            out["cognitive_state"] = f"error: {exc}"
        logger.info(
            "prompt_assembly_cache_warmer: done rule_conclusions=%s cognitive_frame=%s cognitive_state=%s",
            out["rule_conclusions"], out["cognitive_frame"], out["cognitive_state"],
        )
        return {"status": "ok", **out}

    register_producer(ProducerSpec(
        name="prompt_assembly_cache_warmer",
        cooldown_minutes=2,            # refresh every 2 min (< 3 min TTL)
        visible_grace_minutes=0,       # always run — it's background pre-warm
        run_fn=_run_prompt_assembly_cache_warmer,
        priority=31,
        depends_on=[],
    ))

    # cheap-lane self-heal (16.jul): re-probe providere fanget i en terminal status
    # (unsupported-provider/provider-error/...) uden cooldown → en siden-fikset provider
    # kommer AUTOMATISK tilbage i poolen. "Cheap lane maa aldrig stale eller doe" (Bjoern).
    def _run_cheap_lane_selfheal(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        from core.services.cheap_lane_selfheal import run_selfheal
        return run_selfheal(max_probes=6)

    register_producer(ProducerSpec(
        name="cheap_lane_selfheal",
        cooldown_minutes=20,           # nok til at genoplive en fikset provider hurtigt
        visible_grace_minutes=0,       # baggrunds-infra, altid
        run_fn=_run_cheap_lane_selfheal,
        priority=30,
        depends_on=[],
    ))

    def _run_life_projects_reassessment(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        # PENSIONERET 2026-07-15 — cluster_projects (familie #9) overtager
        # life_projects_reassessment som non-LLM medlem (1440min/24t self-throttle).
        # Gate den gamle produceren på is_enabled så den no-op'er når daemonen er
        # pensioneret (undgår dobbelt-eksekvering + reassessment_due-spam med familien).
        try:
            from core.services import daemon_manager as _dm
            if not _dm.is_enabled("life_projects_reassessment"):
                return {"status": "retired", "reason": "cluster_projects overtager"}
        except Exception:
            pass
        from core.services.life_projects import tick_life_projects_reassessment
        return tick_life_projects_reassessment(trigger=trigger, last_visible_at=last_visible_at)

    register_producer(ProducerSpec(
        name="life_projects_reassessment",
        cooldown_minutes=1440,
        visible_grace_minutes=30,
        run_fn=_run_life_projects_reassessment,
        priority=28,
    ))

    def _run_relation_map_refresh(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        # PENSIONERET 2026-07-15 — cluster_relation (familie #8) overtager relation_map
        # som non-LLM medlem. Gate den gamle produceren på is_enabled så den no-op'er
        # når daemonen er pensioneret (undgår dobbelt-eksekvering med familien).
        try:
            from core.services import daemon_manager as _dm
            if not _dm.is_enabled("relation_map_refresh"):
                return {"status": "retired", "reason": "cluster_relation overtager"}
        except Exception:
            pass
        from core.services.relation_map import tick_relation_map_refresh
        return tick_relation_map_refresh(trigger=trigger, last_visible_at=last_visible_at)

    register_producer(ProducerSpec(
        name="relation_map_refresh",
        cooldown_minutes=720,
        visible_grace_minutes=0,
        run_fn=_run_relation_map_refresh,
        priority=30,
    ))

    def _run_counterfactual_predictions_sweep(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """Counterfactuals Phase 1.5 (2026-05-14) — close the prediction
        resolution loop. Resolves counterfactual-bound predictions whose
        7-day horizon (+1d grace) has passed, marking as 'uncertain' with
        an audit note. Future Phase 2 will replace this with frequency-
        based supported/contradicted assignment."""
        from core.services.counterfactual_predictions import (
            sweep_expired_counterfactual_predictions,
        )
        return sweep_expired_counterfactual_predictions()

    register_producer(ProducerSpec(
        name="counterfactual_predictions_sweep",
        cooldown_minutes=1440,  # daily
        visible_grace_minutes=0,
        run_fn=_run_counterfactual_predictions_sweep,
        priority=35,
    ))

    def _run_shared_cache_cleanup(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """Sweep expired rows from shared_cache (2026-05-14).

        shared_cache lazy-expires individual entries on read, but rows
        written and never read again would linger. Hourly cleanup keeps
        the table tight."""
        from core.services.shared_cache import cleanup_expired, stats
        deleted = cleanup_expired()
        return {"status": "ok", "deleted": deleted, **stats()}

    register_producer(ProducerSpec(
        name="shared_cache_cleanup",
        cooldown_minutes=60,  # hourly
        visible_grace_minutes=0,
        run_fn=_run_shared_cache_cleanup,
        priority=36,
    ))

    def _run_central_self_health(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """§1 (2026-06-22): Centralen prober SIG SELV hver time → observe + eskalér hvis
        decide/observe fejler, breakers er åbne, eller for mange uløste severe incidents."""
        from core.services.central_health import observe_and_escalate
        rep = observe_and_escalate()
        return {"status": "ok", "decide_ok": rep.get("decide_ok"),
                "observe_ok": rep.get("observe_ok"), "degraded": rep.get("degraded"),
                "open_breakers": len(rep.get("open_breakers") or [])}

    register_producer(ProducerSpec(
        name="central_self_health",
        cooldown_minutes=60,  # hver time — self-helbred skal fanges hurtigt
        visible_grace_minutes=0,
        run_fn=_run_central_self_health,
        priority=36,
    ))

    def _run_central_learning(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """#4 (2026-06-22): adaptiv læring pr. cluster fra incident-historikken → observe +
        flag degraderende clusters (trender mod nedbrud) + vurdér Jarvis' autonomi-modenhed.
        Deterministisk, read-only — akkumulerer over tid (fx overnight)."""
        from core.services.central_learning import observe_learning
        s = observe_learning()
        return {"status": "ok", "degrading": len(s.get("degrading") or []),
                "autonomy": (s.get("autonomy") or {}).get("verdict")}

    register_producer(ProducerSpec(
        name="central_learning",
        cooldown_minutes=60,  # hver time — lær kontinuerligt
        visible_grace_minutes=0,
        run_fn=_run_central_learning,
        priority=36,
    ))

    def _run_central_incident_retention(
        *, trigger: str, last_visible_at: str = ""
    ) -> dict[str, object]:
        """Hygiejne (10. sep 2026): luk governance-hændelser (kind='gate_enforce', severity !=
        'severe') der er ældre end vinduet. De er ØJEBLIKKE, ikke defekter — men uden udløb
        hobede de sig op (931 uløste 10. sep) og fyldte både panelet og root_causes med
        governance-støj. Vinduet er 2 timer og ikke 1: kadencen kører hver time, og en hændelse
        skal kunne ses i panelet i mere end én cyklus før den lukkes. Rører ALDRIG severe —
        en SECURITY-RED (ægte cross-user-lækage) skal stå åben indtil nogen håndterer den.

        Udvidet 25/9-2026: expire'en ramte KUN kind='gate_enforce'. Alle andre kinds — stall,
        flag, gate_fired, undefined_error, silent_cutoff — havde ingen ældning og hobede sig
        op for evigt. Målt: 583 uløste, hvoraf 22 med severity 'error', den ældste fra 19.
        august. Fordi status-beregningen farver Centralen gul ved blot ÉN uløst error, stod
        Centralen strukturelt gul — en stall fra 20/9 farvede «nu» fem dage senere.
        `expire_stale_incidents` lukker derfor resten ved 48 timer (ts = sidst set; en
        gentaget fejl bumpes og er frisk)."""
        from core.runtime.db_central_incidents import (
            expire_gate_enforce_incidents,
            expire_orphan_incidents,
            expire_run_bound_incidents,
            expire_stale_incidents,
        )
        expired = expire_gate_enforce_incidents(older_than_hours=2.0)
        stale = expire_stale_incidents(older_than_hours=48.0)
        # Livscyklus-udløb (25/9): run-bundne lukkes når runnet er terminalt (hændelse,
        # ikke timer); forældreløse efter 6t, fordi intet levende run bærer dem.
        run_bound = expire_run_bound_incidents()
        orphan = expire_orphan_incidents(older_than_hours=6.0)
        return {"status": "ok", "expired": expired, "stale": stale,
                "run_bound": run_bound, "orphan": orphan}

    register_producer(ProducerSpec(
        name="central_incident_retention",
        cooldown_minutes=60,  # hver time — hold incident-loggen fri for governance-støj
        visible_grace_minutes=0,
        run_fn=_run_central_incident_retention,
        priority=38,
    ))

    def _run_stream_stall_sweep(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """Stream-cluster (audit 2026-06-23): stream_stall sweepede FØR kun opportunistisk
        ved næste note_start → en zombie-stream i en HELT stille periode (ingen nye streams)
        blev aldrig flagget. Denne producer kalder sweep() på kadence så zombier fanges også
        i stilhed. Read-only (flagger, dropper aldrig)."""
        from core.services import stream_sentinel
        live = stream_sentinel.sweep()
        return {"status": "ok", "live_streams": int(live)}

    register_producer(ProducerSpec(
        name="stream_stall_sweep",
        cooldown_minutes=5,  # hvert 5. min — zombie skal fanges selv uden ny aktivitet
        visible_grace_minutes=0,
        run_fn=_run_stream_stall_sweep,
        priority=37,
    ))

    def _run_approval_sweep(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """Udloebne godkendelses-kort fejes periodisk, ikke kun ved API-startup.
        Maalt 1/12-2026: begge processer koerte 6,5+ timer uden fejning, saa doede kort
        laa i pending_approvals.json. Springer kort med approved/dispatching claim over."""
        from core.services.approval_runtime import sweep_expired
        return {"status": "ok", **sweep_expired()}

    register_producer(ProducerSpec(
        name="approval_sweep",
        cooldown_minutes=5,
        visible_grace_minutes=0,
        run_fn=_run_approval_sweep,
        priority=37,
    ))

    def _run_config_drift(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """§7 (2026-06-22): config↔runtime-drift-check (port). Fanger 8010/8011-typen — settings
        siger én port, API'en svarer på en anden → observe + incident. Read-only probe."""
        from core.services.config_drift import observe_config_drift
        rep = observe_config_drift()
        return {"status": "ok", "declared_port": rep.get("declared_port"),
                "actual_port": rep.get("actual_port"), "drift": rep.get("drift")}

    register_producer(ProducerSpec(
        name="config_drift_check",
        # 27/10-2026: var 1440 (dagligt) med begrundelsen «drift opstår kun ved
        # deploy/config-skift». Det er sandt for DRIFTEN, men ikke for FLAGET: auto-resolve
        # kører kun i denne producer, så et falsk positivt (transient stall, incident 15372)
        # holdt `system`-clusteret rødt i op til 24 timer efter at tilstanden var fin igen.
        # Proben koster nu 1 lokal GET (~2 ms) i sund tilstand, og kører i producer-tråden
        # med timeout — 15 min giver recovery inden for et kvarter uden at belaste loopet.
        cooldown_minutes=15,
        visible_grace_minutes=0,
        run_fn=_run_config_drift,
        priority=36,
    ))

    def _run_instrument_scan(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """Selv-instrumenterings-motor (2026-06-23): AST-scan af kodebasen for silent-failure-
        mønstre → score → observe → reviewbare proposals (score≥3). Incremental (kun ændrede
        filer). ALDRIG auto-merged, instrumenterer aldrig sig selv."""
        from core.services.central_instrument import run_instrument_scan
        rep = run_instrument_scan(trigger=trigger, changed_only=True)
        return {"status": "ok", "scanned": rep.get("scanned"), "changed": rep.get("changed"),
                "findings": rep.get("findings"), "new_proposals": rep.get("new_proposals")}

    register_producer(ProducerSpec(
        name="instrument_scan",
        cooldown_minutes=360,  # hver 6. time (Jarvis-spec); incremental → billigt
        visible_grace_minutes=0,
        run_fn=_run_instrument_scan,
        priority=38,
    ))

    def _run_provider_health(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """provider_health (2026-06-23, Jarvis-spec): proaktiv provider-ping → flag nede/
        degraderet/tør + model-drift. Bygger på config_drift-mekanik (observe+flag+auto-resolve).
        ALDRIG destruktiv — retter ikke config selv."""
        from core.services.provider_health_check import observe_and_flag
        rep = observe_and_flag()
        return {"status": "ok", "checked": rep.get("checked"), "down": rep.get("unreachable"),
                "degraded": rep.get("degraded"), "model_drift": rep.get("model_drift")}

    register_producer(ProducerSpec(
        name="provider_health_check",
        cooldown_minutes=5,  # hvert 5. min (Jarvis-spec) — proaktiv, fanger drift før kritisk
        visible_grace_minutes=0,
        run_fn=_run_provider_health,
        priority=37,
    ))

    def _run_db_health_scan(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """DB-cluster (2026-06-22): daglig table-census + vækst-flag via db_sentinel.observe.
        ALDRIG destruktiv — kun observe + flag (tom tabel = kandidat til review, ikke drop)."""
        from core.services.db_sentinel import observe
        report = observe()
        return {"status": "ok", "tables": report.get("tables"),
                "total_rows": report.get("total_rows"),
                "flagged_growth": len(report.get("flagged_growth") or []),
                "empty_candidates": len(report.get("empty") or [])}

    register_producer(ProducerSpec(
        name="db_health_scan",
        cooldown_minutes=1440,  # daily
        visible_grace_minutes=0,
        run_fn=_run_db_health_scan,
        priority=36,
    ))

    def _run_tool_usage_stats(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """Tools-cluster Phase 2 (2026-06-22): daglig forbrugs-statistik via tool_usage_store
        → central.observe (mest/ofte/nogle-gange/sjældent/aldrig) + flag antal døde tools.
        Grundlag for at ordne kataloget (mest-brugt først, døde sidst). Observe-only."""
        from core.services.tool_usage_store import observe_stats
        try:
            from core.tools.simple_tools import _TOOL_HANDLERS
            registered = list(_TOOL_HANDLERS.keys())
        except Exception:
            registered = []
        summary = observe_stats(registered)
        return {"status": "ok", "tracked": summary.get("tracked"),
                "never": summary.get("never"), "registered": len(registered)}

    register_producer(ProducerSpec(
        name="tool_usage_stats",
        cooldown_minutes=1440,  # daily
        visible_grace_minutes=0,
        run_fn=_run_tool_usage_stats,
        priority=36,
    ))

    def _run_endpoint_usage_stats(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """Tools-cluster (2026-06-22): daglig API-endpoint forbrugs-statistik → central.observe
        (mest/aldrig) + flag antal døde endpoints (registreret men aldrig kaldt). Observe-only."""
        from core.services.endpoint_usage_store import observe_stats
        summary = observe_stats()
        return {"status": "ok", "tracked": summary.get("tracked"),
                "registered": summary.get("registered"), "dead": summary.get("dead")}

    register_producer(ProducerSpec(
        name="endpoint_usage_stats",
        cooldown_minutes=1440,  # daily
        visible_grace_minutes=0,
        run_fn=_run_endpoint_usage_stats,
        priority=36,
    ))

    def _run_tmp_cleanup(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """Ryd gamle pytest-tempmapper i /tmp (22/11-2026).

        `/tmp` er en tmpfs paa 16 GB. pytest laver en `pytest-N/`-mappe pr.
        koersel og rydder den kun selv naar koerslen slutter normalt — en
        afbrudt eller timeoutet koersel efterlader sin mappe for evigt. Maalt
        22/11-2026: 25 mapper havde spist alle 16 GB, saa `/tmp` var 100 %
        fuld med 4 KB tilbage. Foelgen var ikke en pytest-fejl men en
        systemfejl: sampleren tog 148 s med 3 s CPU-tid (hver DB-skrivning
        ventede paa plads), codex-agenten doede med CLI_BACKEND_FAILED fordi
        den ikke kunne skrive sit svar, og 36 tests fejlede med Errno 28.

        Bevarer de NYESTE mapper: en koersel der er i gang lige nu skal ikke
        have slettet sit eget arbejdsomraade under sig.
        """
        import os
        import shutil
        import time
        from pathlib import Path

        rod = Path(_TMP_PYTEST_ROD)
        if not rod.is_dir():
            return {"status": "ok", "slettet": 0, "reason": "ingen pytest-mapper"}

        # Kun mapper der matcher pytest's eget moenster — aldrig en bred sletning.
        mapper = [p for p in rod.glob("pytest-*") if p.is_dir() and p.name != "pytest-current"]
        mapper.sort(key=lambda p: p.stat().st_mtime, reverse=True)

        # En mappe der er roert inden for de sidste 30 min kan vaere en aktiv
        # koersel. Aldersgraensen er den primaere vagt; de to nyeste er den
        # sekundaere, saa en netop startet koersel ogsaa er sikker.
        graense = time.time() - 30 * 60
        slettet, frigjort, fejl = 0, 0, 0
        for i, mappe in enumerate(mapper):
            if i < 2:
                continue
            try:
                if mappe.stat().st_mtime > graense:
                    continue
                # du foer sletning: vi vil kunne rapportere hvad vi frigjorde.
                storrelse = sum(
                    f.stat().st_size for f in mappe.rglob("*") if f.is_file()
                )
                shutil.rmtree(mappe)
                slettet += 1
                frigjort += storrelse
            except OSError:
                # En mappe der forsvinder under os eller ikke kan slettes maa
                # ikke standse sweepet — de oevrige skal stadig ryddes.
                fejl += 1

        if slettet:
            logger.info(
                "tmp_cleanup: slettede %d pytest-mapper, frigjorde %.1f MB, %d fejlede",
                slettet, frigjort / (1024 * 1024), fejl,
            )
        return {
            "status": "ok",
            "slettet": slettet,
            "frigjort_mb": round(frigjort / (1024 * 1024), 1),
            "fejl": fejl,
            "tilbage": len(mapper) - slettet,
        }

    register_producer(ProducerSpec(
        name="tmp_cleanup",
        cooldown_minutes=60,  # hourly — nok til at /tmp aldrig vokser ukontrolleret
        visible_grace_minutes=0,
        run_fn=_run_tmp_cleanup,
        priority=37,
    ))

    def _run_spild_cleanup(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """Ryd gamle spildfiler i `state/spild` (22/11-2026).

        `spild` er anti-cutoff-mekanismen: naar et vaerktoejsresultat er for
        stort, skrives HELE resultatet til en fil, og kalderen faar stien i
        stedet for et klip — intet gaar tabt, konteksten bliver alligevel lille.

        Modulet har haft `OPBEVARING_DAGE = 7` og en `ryd()` fra dag ét. Maalt
        22/11-2026 blev `ryd()` ALDRIG kaldt uden for sin egen test: 9.698 af
        11.171 filer var aeldre end retentionen (143 MB), og 56 af 64
        dagmapper var foraeldede. Det er husets klassiske fejl — koden skrives,
        og ingen kalder den. Uden denne producent vokser mappen til den fylder
        disken, praecis som `/tmp` gjorde samme dag.

        Retentionen ejes af `spild` selv: vi kalder `ryd()` uden argument, saa
        der er ÉN kilde til sandhed for hvor laenge en fil ligger.
        """
        from pathlib import Path

        from core.services import spild

        rod = Path(spild._rod())
        if not rod.is_dir():
            return {"status": "ok", "slettet": 0, "reason": "ingen spild-mappe"}

        def _storrelse() -> int:
            try:
                return sum(f.stat().st_size for f in rod.rglob("*") if f.is_file())
            except OSError:
                # En fil der forsvinder mellem rglob og stat (eller en vi ikke
                # maa laese) skal ikke vaelte oprydningen — tallet er til
                # rapportering, ikke til beslutningen om hvad der slettes.
                return 0

        foer = _storrelse()
        slettet = spild.ryd()
        frigjort = max(0, foer - _storrelse())

        if slettet:
            logger.info(
                "spild_cleanup: slettede %d filer, frigjorde %.1f MB",
                slettet, frigjort / (1024 * 1024),
            )
        return {
            "status": "ok",
            "slettet": slettet,
            "frigjort_mb": round(frigjort / (1024 * 1024), 1),
        }

    register_producer(ProducerSpec(
        name="spild_cleanup",
        cooldown_minutes=360,  # hver 6. time — spild vokser med turen, ikke sekundet
        visible_grace_minutes=0,
        run_fn=_run_spild_cleanup,
        priority=38,
    ))

    def _run_state_backup_cleanup(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        """Ryd doedvaegt i `state/` og `state/backups/` (22/11-2026).

        To rester havde ingen ejer. Maalt 22/11-2026:

        - 17 `.bak*`-filer (12 MB) i `state/`. Hver er en kopi af en levende
          fil, men ingen retention saa dem: `rg` efter `.bak` i al
          oprydningskode gav nul. Nogen skriver dem, ingen rydder dem.
        - Foraeldroese `.db-shm`/`.db-wal`-sidefiler i `backups/`: skrald fra
          backups der blev slettet, hvor SQLite-sidefilerne blev ladt tilbage.

        Reglen for `.bak` er med vilje konservativ: en bak-fil slettes KUN naar
        dens kilde stadig findes OG er stoerre eller lig bakken. Er bakken
        stoerre, baerer den historik kilden har mistet — maalt 22/11-2026
        gjaldt det 9 af 17 filer (`autonomous_goals.json` 10 MB mod 1,9 MB
        levende, `pending_approvals.json` 59 KB mod 2 bytes). Dem bevarer vi.
        En oprydning der ikke kan skelne doedvaegt fra unik historik er vaerre
        end ingen oprydning.
        """
        import time

        slettet, frigjort, fejl, bevaret = 0, 0, 0, 0
        # En bak-fil fra i gaar kan stadig vaere i brug; en uge er rigeligt.
        graense = time.time() - 7 * 86400

        state = Path(_STATE_ROD)
        if state.is_dir():
            for f in state.glob("*.bak*"):
                try:
                    if not f.is_file() or f.stat().st_mtime > graense:
                        continue
                    kilde = f.parent / f.name.split(".bak", 1)[0]
                    if not kilde.is_file() or kilde.stat().st_size < f.stat().st_size:
                        # Kilden er vaek, eller bakken baerer mere end den.
                        bevaret += 1
                        continue
                    storrelse = f.stat().st_size
                    f.unlink()
                    slettet += 1
                    frigjort += storrelse
                except OSError:
                    # En fil der forsvinder under os maa ikke standse sweepet.
                    fejl += 1

        backup = Path(_BACKUP_ROD)
        if backup.is_dir():
            for f in list(backup.glob("*.db-shm")) + list(backup.glob("*.db-wal")):
                try:
                    if not f.is_file():
                        continue
                    base = f.name.rsplit(".db-", 1)[0] + ".db"
                    if (f.parent / base).exists() or (f.parent / (base + ".zst")).exists():
                        continue
                    storrelse = f.stat().st_size
                    f.unlink()
                    slettet += 1
                    frigjort += storrelse
                except OSError:
                    fejl += 1

        if slettet:
            logger.info(
                "state_backup_cleanup: slettede %d doedvaegt-filer, frigjorde %.1f MB, "
                "bevarede %d unikke .bak",
                slettet, frigjort / (1024 * 1024), bevaret,
            )
        return {
            "status": "ok",
            "slettet": slettet,
            "frigjort_mb": round(frigjort / (1024 * 1024), 1),
            "bevaret_unik": bevaret,
            "fejl": fejl,
        }

    register_producer(ProducerSpec(
        name="state_backup_cleanup",
        cooldown_minutes=720,  # hver 12. time — doedvaegt vokser i dage, ikke minutter
        visible_grace_minutes=0,
        run_fn=_run_state_backup_cleanup,
        priority=39,
    ))
