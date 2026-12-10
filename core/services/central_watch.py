"""core/services/central_watch.py

Det AKTIVE lag (Bjørn 1. jul: "centralen skal kunne flagge, notificere, logge, debug,
fuld trace live begge veje ... og faktisk lære, ikke bare observere").

Fase 0-2 fodrede Centralen med rå observe-data. Denne vagt gør data HANDLINGSBAR: den
læser de fodrede streams, kører hvert signal gennem støjfangeren, og for ægte signaler:
  * FLAGGER   → observe(kind=flag) i trace (synligt begge veje: owner-HUD + Jarvis)
  * LÆRER     → record_central_incident → som central_learning LÆSER (degrading/root_causes/
                propose_adjustments) → adaptiv læring fodres med det der kommer ind
  * NOTIFICERER → route_proactive_notification til owner ved high/critical (begge veje)
  * LOGGER    → per-nerve tidsserie (debugbar trend)

GRÆNSER (aktiv ÆNDRING kommer til sidst — Bjørn):
  * Vagten LÆRER + FLAGGER + NOTIFICERER, men MUTERER ALDRIG adfærd (ingen threshold-adjust,
    ingen heling, ingen self-modifikation). Forslag er reviewbare (poll_proposals), ikke handlinger.
  * §24.5: Centralens EGEN meta (decide-latency-drift) flagges+notificeres men skaber INGEN
    lærings-incident (selv-refererende incident → learning-feedback-loop). Kun observe+notify.
  * Alt gated af støjfangeren (central_noise_filter) → ingen flag/læring på blips.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from core.services import central_noise_filter, central_timeseries
from core.services.central_core import central

# Vindues-alder for tælle-baserede detektorer. Jarvis kalder FÅ værktøjer autonomt,
# så et rent "seneste N events"-vindue kan spænde over DØGN → en gammel byge (fx
# test-seed-data eller én udforsknings-session) bliver aldrig ældet ud og gen-fyrer
# identiske flag i det uendelige. Kombinér altid antal-vindue MED en alders-grænse.
_EVENT_MAX_AGE_MIN = 180  # kun events nyere end dette tæller med i sundheds-flag

# Tærskler (bevidst konservative — støjfangeren kræver desuden persistens oveni).
_LATENCY_DRIFT_MS = 250.0     # decide-latency-drift der tæller som ægte regression
_INNER_SILENCE_MIN = 3        # inner-daemon-fejl/tomme i træk før det er en bekymring
_CACHE_COLD_PCT = 10.0        # prefix-cache hit-rate under dette (vedvarende) = brækket cache
_INFRA_DISK_PCT = 90.0        # disk-brug over dette på en infra-host = pres/flag
_TOOL_ERROR_RATE = 0.35       # tool-fejlrate over dette (vedvarende) = tools i problemer
_TOOL_MIN_SAMPLE = 8          # min tool-kald før fejlrate er meningsfuld
_HEED_MIN_SAMPLE = 5          # min advarsler før heed_rate er meningsfuld
_CHEAP_FAIL_RATE = 0.50       # cheap-lane-failover over dette = gratis-økologi degraderer
_CHEAP_MIN_SAMPLE = 6         # min cheap-lane-kald før failover-rate er meningsfuld
_COUNCIL_FORCED_MIN = 3       # forced-conclusions nyligt over dette = deliberation sidder fast


def _owner_uid() -> str:
    try:
        from core.identity.owner_resolver import get_owner_discord_id
        return (get_owner_discord_id() or "").strip()
    except Exception:
        return ""


# Afkøling pr. flag. En tilstand som "disk 94% brugt" eller "host svarer ikke"
# er sand ved HVERT tick indtil nogen retter den — og et flag der er sandt hele
# tiden må ikke ringe hele tiden. Incidenten dedupede allerede (record_central_
# incident(dedup=True)), men notifikationen gjorde ikke: Bjørn fik samme to flag
# hver halve time i døgndrift (målt 2026-09-02).
#
# Afkølingen ligger i runtime-state, ikke i en modul-variabel, fordi api'en
# genstartes jævnligt — en hukommelses-cache ville nulstilles og begynde forfra.
_NOTIFY_COOLDOWN_H = 6
_NOTIFY_STATE_KEY = "central_watch.notified_flags"


def _notify_cooldown_active(key: str, now: datetime) -> bool:
    """True hvis samme flag allerede har ringet inden for afkølingsvinduet.

    Nøglen er cluster/nerve/besked: ÆNDRER beskeden sig — fx fra 94% til 97% —
    er det et nyt flag og må ringe igen. Det er med vilje: en tilstand der
    forværres skal kunne trænge igennem sin egen afkøling.
    """
    try:
        from core.runtime.db_core import get_runtime_state_value
        seen = get_runtime_state_value(_NOTIFY_STATE_KEY, {}) or {}
        if not isinstance(seen, dict):
            return False
        prev = seen.get(key)
        if not prev:
            return False
        last = datetime.fromisoformat(str(prev).replace("Z", "+00:00"))
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        return (now - last) < timedelta(hours=_NOTIFY_COOLDOWN_H)
    except Exception:
        return False  # kan vi ikke afgøre det, hellere notificere end tie


def _notify_cooldown_mark(key: str, now: datetime) -> None:
    try:
        from core.runtime.db_core import get_runtime_state_value, set_runtime_state_value
        seen = get_runtime_state_value(_NOTIFY_STATE_KEY, {}) or {}
        if not isinstance(seen, dict):
            seen = {}
        seen[key] = now.isoformat()
        # Hold kortet lille: smid poster ud der er ældre end to afkølingsvinduer.
        cutoff = now - timedelta(hours=_NOTIFY_COOLDOWN_H * 2)
        pruned = {}
        for k, v in seen.items():
            try:
                t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
                if t.tzinfo is None:
                    t = t.replace(tzinfo=timezone.utc)
                if t >= cutoff:
                    pruned[k] = v
            except Exception:
                continue
        set_runtime_state_value(_NOTIFY_STATE_KEY, pruned)
    except Exception:
        pass


def _notify_owner(title: str, message: str, importance: str) -> bool:
    uid = _owner_uid()
    if not uid:
        return False
    now = datetime.now(timezone.utc)
    key = f"{title}|{message}"[:300]
    if _notify_cooldown_active(key, now):
        return False
    try:
        from core.services.notification_router import route_proactive_notification
        res = route_proactive_notification(
            uid, "central_flag",
            {"title": title, "message": message}, importance=importance)
        delivered = bool(res.get("delivered"))
    except Exception:
        return False
    # Markér KUN når den faktisk gik igennem — ellers ville en fejlet levering
    # tie flaget i seks timer uden at Bjørn nogensinde havde set det.
    if delivered:
        _notify_cooldown_mark(key, now)
    return delivered


def _raise_flag(cluster: str, nerve: str, *, severity: str, message: str,
                importance: str = "medium", make_incident: bool = True) -> dict:
    """Ét flag → trace + (læring via incident) + (notifikation) + tidsserie. Self-safe."""
    out: dict[str, Any] = {"cluster": cluster, "nerve": nerve, "severity": severity,
                           "message": message, "notified": False, "incident": False}
    # 1. FLAG i trace (begge veje: owner-HUD + Jarvis' feed)
    try:
        central().observe({"cluster": cluster, "nerve": nerve, "kind": "flag",
                           "severity": severity, "message": message[:400]})
    except Exception:
        pass
    # 2. LÆR: incident → central_learning læser central_incidents (fodrer adaptiv læring).
    #    IKKE for Centralens egen meta (§24.5: selv-refererende → feedback-loop).
    if make_incident:
        try:
            from core.runtime.db_central_incidents import record_central_incident
            record_central_incident(cluster=cluster, nerve=nerve, kind="flag",
                                    severity=severity, message=message[:400],
                                    dedup=True)  # gentagne flags (failover/tool-fejl) → bump
            out["incident"] = True
        except Exception:
            pass
    # 3. NOTIFICÉR owner ved høj alvor (begge veje)
    if importance in ("high", "critical"):
        out["notified"] = _notify_owner(f"Central-flag: {cluster}/{nerve}", message, importance)
    # 4. LOG: tidsserie (debugbar)
    try:
        central_timeseries.record(cluster, f"{nerve}__flag", value=1.0,
                                  meta={"severity": severity})
    except Exception:
        pass
    return out


def _latest(cluster: str, nerve: str):
    rec = central_timeseries.recent(cluster, nerve, limit=1)
    return rec[-1] if rec else None


def _clear_flag(cluster: str, nerve: str) -> int:
    """Luk en ÅBEN flag-incident når TILSTANDEN er væk. Returnerer antal lukkede.

    MAALT 25/9-2026: `reach_webservice` stod uløst fra 24/9 kl. 17:07 — mens port 22
    svarede fint fra både serveren og containeren. Årsagen var ikke at flaget var
    forkert; det var at det aldrig fik en vej UD.

    `_raise_flag` SKRIVER en incident, men havde ingen modpart der lukker den når
    tilstanden forsvinder. Et flag blev derfor permanent indtil nogen ryddede op — og
    én forældet række farver Centralen gul i dagevis (`_status_from` bliver gul ved
    BLOT én uløst error). config_drift, central_health og provider_health har alle en
    selv-løsende modpart; flag-nerverne havde ingen. Det er den.

    Self-sikker → 0.
    """
    from core.runtime.db_central_incidents import resolve_central_incidents
    try:
        return resolve_central_incidents(cluster=cluster, nerve=nerve)
    except Exception:  # self-safe: en fejlet lukning må aldrig vælte vagten
        return 0


def run_watch_tick(*, trigger: str = "cadence", last_visible_at: str = "") -> dict[str, object]:
    """Evaluér de fodrede streams; flag ægte (støjfangede) signaler. Self-safe."""
    flags: list[dict] = []

    # ── A. Bro-observe-fejl (§24.3: må aldrig sluges stille) ──
    try:
        s = _latest("system", "bridge_observe_failures")
        breached = bool(s) and float(s.value or 0) > 0
        if not breached:
            _clear_flag("system", "eventbus_bridge")  # broen fører igen → luk sagen
        elif central_noise_filter.is_real_signal("bridge_failures", breached):
            n = int(s.value)
            flags.append(_raise_flag(
                "system", "eventbus_bridge", severity="error",
                message=f"Bro-observe fejlede for {n} events (streams når ikke Centralen)",
                importance="high"))
    except Exception:
        pass

    # ── B. Centralens EGEN decide-latency-drift (§24.5: notify+observe, INGEN incident) ──
    try:
        s = _latest("system", "central_meta")
        drift = float((s.meta or {}).get("drift_ms") or 0) if s else 0.0
        breached = abs(drift) > _LATENCY_DRIFT_MS
        if central_noise_filter.is_real_signal("central_latency_drift", breached):
            flags.append(_raise_flag(
                "system", "central_meta", severity="error",
                message=f"Centralens decide-latency drifter {drift:+.0f}ms fra baseline",
                importance="high", make_incident=False))  # §24.5: ingen selv-incident
    except Exception:
        pass

    # ── C. Åbne circuit-breakers ──
    try:
        s = _latest("system", "central_meta")
        opb = int((s.meta or {}).get("open_breakers") or 0) if s else 0
        breached = opb > 0
        if central_noise_filter.is_real_signal("open_breakers", breached):
            flags.append(_raise_flag(
                "system", "breaker", severity="severe",
                message=f"{opb} circuit-breaker(e) åbne — nerve(r) isoleret",
                importance="critical"))
    except Exception:
        pass

    # ── D. Inner-life-daemons der fejler/tier (Jarvis' metakognition stagnerer) ──
    try:
        for (cl, nv) in central_timeseries.nerves():
            if cl != "inner":
                continue
            recent = central_timeseries.recent(cl, nv, limit=_INNER_SILENCE_MIN)
            if len(recent) < _INNER_SILENCE_MIN:
                continue
            all_down = all((r.value or 0) == 0.0 for r in recent)
            if not all_down:
                _clear_flag("inner", nv)  # daemonen tikker igen → luk sagen
            elif central_noise_filter.is_real_signal(f"inner:{nv}", all_down):
                # inner-life fodrer læring (legitimt signal) men notificeres ikke som push
                # (medium) — undgår at spamme owner på indre udsving.
                flags.append(_raise_flag(
                    "inner", nv, severity="error",
                    message=f"Inner-life-daemon '{nv}' har fejlet/tiet {_INNER_SILENCE_MIN} tick i træk",
                    importance="medium"))
    except Exception:
        pass

    # ── E. Cache kold (spec §3.2): prefix-cache hit-rate kollapset = ~10x omkostning ──
    # VIGTIGT (cross-proces): cache produceres i api-processen (record_visible_cache), men
    # vagten kører i runtime-processen. In-process-tidsserien ser den derfor IKKE. Vi læser
    # i stedet cache.telemetry fra EVENTBUSSEN (DB-backet = cross-proces sandhed).
    try:
        pcts = _recent_cache_pcts(limit=6)
        if pcts:
            # Flag kun hvis SELV de varmeste kald er kolde (max<tærskel = caching reelt død;
            # første-kald-miss er normalt og skal ikke flagge en sund cache).
            breached = max(pcts) < _CACHE_COLD_PCT
            if central_noise_filter.is_real_signal("cache_cold", breached):
                flags.append(_raise_flag(
                    "cost", "prefix_cache", severity="error",
                    message=f"Cache kold: bedste hit-rate {max(pcts):.0f}% over {len(pcts)} kald "
                            f"(prefix-cache brækket → ~10x omkostning)",
                    importance="medium"))  # incident+læring, ingen push (undgå cache-spam)
    except Exception:
        pass

    # ── F. Recall: BEVIDST INGEN flag (rettet 1. jul — var false-positive). Recall der
    # returnerer 0 er NORMALT (berigelse, ikke load-bearing; springes over hvis den hænger,
    # jf. _RECALL_DEADLINE). Vi kan ikke skelne "kørte, fandt intet" (normalt) fra "brudt" ud
    # fra counts alene → ingen incident. Recall-kvalitet observeres i memory_recall_engine;
    # ægte recall-FEJL fanges som central-error/anomali.

    # ── G. Tool-fejlrate (§23.3 #5 outcome): tools fejler vedvarende ──
    # Cross-proces (tools kører i api-processen) → læs tool.completed fra eventbus.
    try:
        total, errors = _tool_outcome_counts(limit=40)
        if total >= _TOOL_MIN_SAMPLE:
            rate = errors / total
            # observe outcome-summary (synligt + læringsbart) hver tick
            try:
                central().observe({"cluster": "tools", "nerve": "outcome", "kind": "telemetry",
                                   "total": total, "errors": errors, "error_rate": round(rate, 3)})
            except Exception:
                pass
            central_timeseries.record("tools", "outcome", value=round(rate, 3),
                                      meta={"total": total, "errors": errors})
            if rate <= _TOOL_ERROR_RATE:
                # SELV-LØSENDE MODPART (25/9-2026): fejlraten er under tærsklen igen → luk
                # sagen. Uden den stod `tools/outcome` uløst fra 17:24 mens den målte rate
                # var 0,00% — samme hul som sektion A/D/K havde, og samme fejlklasse: en
                # TILSTAND der er væk, men en sag der bliver stående og farver Centralen gul.
                _clear_flag("tools", "outcome")
            elif central_noise_filter.is_real_signal("tool_error_rate", True):
                flags.append(_raise_flag(
                    "tools", "outcome", severity="error",
                    message=f"Tool-fejlrate {rate*100:.0f}% ({errors}/{total} seneste kald)",
                    importance="high"))
    except Exception:
        pass

    # ── H. Verification-heed (§23.3 #5): advarsler ignoreres (heed_rate<40%) ──
    try:
        summary = _heed_summary()
        surfaced = int(summary.get("measurable_total") or 0)
        strict = float(summary.get("strict_heed_rate") or 0.0)
        if surfaced >= _HEED_MIN_SAMPLE:
            try:
                central().observe({"cluster": "tools", "nerve": "verification_heed",
                                   "kind": "telemetry", "surfaced": surfaced,
                                   "strict_heed_rate": round(strict, 3)})
            except Exception:
                pass
            central_timeseries.record("tools", "verification_heed", value=round(strict, 3),
                                      meta={"surfaced": surfaced})
            # BEVIDST INGEN flag (rettet 1. jul): heed_rate er en LANGSOM behavioral kvalitets-
            # metrik i steady-state, ikke en akut fejl → observe/trend, ikke incident. En
            # REGRESSION i heed (fald) kan fanges af det prædiktive skygge-lag senere.
    except Exception:
        pass

    # ── I. Cost-økologi (§23.3 #8): aggregeret spend (observe) + cheap-lane-failover (flag) ──
    # Cost pr. kald er for hot til per-kald-observe → aggregér fra ledger (DB=cross-proces).
    try:
        usd = _today_cost_usd()
        if usd is not None:
            try:
                central().observe({"cluster": "cost", "nerve": "ledger", "kind": "telemetry",
                                   "usd_today": round(usd, 4)})
            except Exception:
                pass
            central_timeseries.record("cost", "ledger", value=round(usd, 4))
    except Exception:
        pass
    try:
        completed, exhausted = _cheap_lane_stats(limit=40)
        tot = completed + exhausted
        if tot >= _CHEAP_MIN_SAMPLE:
            rate = exhausted / tot
            if central_noise_filter.is_real_signal("cheap_lane_failover", rate > _CHEAP_FAIL_RATE):
                flags.append(_raise_flag(
                    "cost", "cheap_lane", severity="error",
                    message=f"Cheap-lane udtømt {rate*100:.0f}% ({exhausted}/{tot}) — den "
                            f"kuraterede gratis-pool kunne ikke betjene (faldt til floor/rejste)",
                    importance="medium"))
    except Exception:
        pass

    # ── J. Council deadlock-frekvens (§23.3 #7): multi-agent-laget sidder fast ──
    try:
        forced = _council_forced_count(limit=40)
        if central_noise_filter.is_real_signal("council_deadlock", forced >= _COUNCIL_FORCED_MIN):
            flags.append(_raise_flag(
                "agents", "council", severity="error",
                message=f"Council nåede forced-conclusion {forced} gange nyligt "
                        f"(deliberation sidder fast — multi-agent-lag usundt)",
                importance="medium"))
    except Exception:
        pass

    # ── K. Infra host unreachable (husets puls) — en host svarer ikke ──
    # infra_sense kører i samme proces (cadence) → in-process tidsserie.
    try:
        for (cl, nv) in central_timeseries.nerves():
            if cl != "infra" or not nv.startswith("reach_"):
                continue
            recent = central_timeseries.recent(cl, nv, limit=2)
            if len(recent) < 2:
                continue
            down = all((r.value if r.value is not None else -1.0) < 0 for r in recent)
            host = nv[len("reach_"):]
            if not down:
                # SELV-LØSENDE MODPART: hosten svarer igen → luk den åbne sag med det samme.
                # Uden den stod `reach_webservice` uløst fra 24/9 mens port 22 svarede fint.
                _clear_flag("infra", nv)
            elif central_noise_filter.is_real_signal(f"infra_down:{host}", down):
                tgt = (recent[-1].meta or {}).get("target", "")
                flags.append(_raise_flag(
                    "infra", nv, severity="error",
                    message=f"Host '{host}' er UNREACHABLE ({tgt}) — en del af huset svarer ikke",
                    importance="high"))
    except Exception:
        pass

    # ── L. Infra dyb-health: disk-pres eller services nede (ingen blinde vinkler) ──
    try:
        for (cl, nv) in central_timeseries.nerves():
            if cl != "infra":
                continue
            if nv.endswith("_disk"):
                s = central_timeseries.recent(cl, nv, limit=1)
                if s and (s[-1].value or 0) >= _INFRA_DISK_PCT:
                    host = nv[:-len("_disk")]
                    if central_noise_filter.is_real_signal(f"infra_disk:{host}", True):
                        flags.append(_raise_flag("infra", nv, severity="error",
                            message=f"Disk-pres på '{host}': {int(s[-1].value)}% brugt",
                            importance="high"))
            elif nv.endswith("_svc_down"):
                s = central_timeseries.recent(cl, nv, limit=1)
                if s and (s[-1].value or 0) > 0:
                    host = nv[:-len("_svc_down")]
                    if central_noise_filter.is_real_signal(f"infra_svc:{host}", True):
                        flags.append(_raise_flag("infra", nv, severity="error",
                            message=f"{int(s[-1].value)} service(s) nede på '{host}'",
                            importance="high"))
    except Exception:
        pass

    return {"status": "ok", "flags": flags, "flag_count": len(flags)}


def _event_is_recent(r: dict, *, max_age_min: int = _EVENT_MAX_AGE_MIN) -> bool:
    """True hvis event-record er nyere end max_age_min. Fail-open ved ukendt/uparsbar
    tid (skjul aldrig et muligt live-signal pga. manglende tidsstempel)."""
    raw = r.get("created_at") or r.get("ts") or r.get("time") or ""
    if not raw:
        return True
    try:
        t = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - t) <= timedelta(minutes=max_age_min)
    except Exception:
        return True


def _council_forced_count(*, limit: int = 40) -> int:
    """Antal council.deadlock_forced_conclusion på eventbussen NYLIGT. Cross-proces.
    Alders-bundet: en gammel deadlock-byge ældes ud i stedet for at gen-fyre evigt."""
    n = 0
    try:
        from core.eventbus.bus import event_bus
        for r in event_bus.recent_by_family("council", limit=limit):
            if r.get("kind") == "council.deadlock_forced_conclusion" and _event_is_recent(r):
                n += 1
    except Exception:
        pass
    return n


def _today_cost_usd() -> float | None:
    try:
        from core.costing.ledger import today_cost
        return float(today_cost())
    except Exception:
        return None


def _cheap_lane_stats(*, limit: int = 40) -> tuple[int, int]:
    """(completed, exhausted) fra seneste cheap-lane-events på eventbussen (cross-proces).

    2026-07-16 (fix): tidligere tællede vi `cheap_lane_provider_failed`/`_failed_over` som
    "failure der presser dyr lane". Det var forkert: en failover er en SUND intra-gratis
    retry (provider A fejler → B betjener stadig gratis) og pressede aldrig den dyre lane —
    derfor false-alarmede metrikken 59-100% mens den faktiske cost var ~$1/dag. Den ÆGTE
    "gratis-økologi degraderer"-tilstand er `cheap_lane_exhausted`: den kuraterede gratis-
    pool kunne slet ikke betjene (faldt til floor eller rejste). Kun DET tælles nu."""
    completed = exhausted = 0
    try:
        from core.eventbus.bus import event_bus
        for r in event_bus.recent_by_family("runtime", limit=limit):
            k = r.get("kind") or ""
            if k == "runtime.cheap_lane_provider_completed":
                completed += 1
            elif k == "runtime.cheap_lane_exhausted":
                exhausted += 1
    except Exception:
        pass
    return completed, exhausted


def _tool_outcome_counts(*, limit: int = 40) -> tuple[int, int]:
    """(total, errors) fra NYLIGE tool.completed-events på eventbussen. Cross-proces.
    Alders-bundet: gamle enkelt-sessioner (fx en udforsknings-byge) ældes ud i stedet
    for at holde fejlraten kunstigt oppe når der ikke er kaldt værktøjer længe."""
    total = errors = 0
    try:
        from core.eventbus.bus import event_bus
        for r in event_bus.recent_by_family("tool", limit=limit):
            if r.get("kind") != "tool.completed" or not _event_is_recent(r):
                continue
            total += 1
            if str((r.get("payload") or {}).get("status")) == "error":
                errors += 1
    except Exception:
        pass
    return total, errors


def _heed_summary() -> dict:
    """Verification-heed-aggregat (fil-backet = cross-proces). Self-safe."""
    try:
        from core.services.verification_gate_telemetry import get_telemetry_summary
        return get_telemetry_summary(hours=24)
    except Exception:
        return {}


def _recent_cache_pcts(*, limit: int = 6) -> list[float]:
    """Læs seneste cache-hit-rater fra eventbussen (cross-proces). Self-safe."""
    out: list[float] = []
    try:
        from core.eventbus.bus import event_bus
        for r in event_bus.recent_by_family("cache", limit=limit):
            pct = (r.get("payload") or {}).get("pct")
            if pct is not None:
                out.append(float(pct))
    except Exception:
        pass
    return out


def register_watch_producer() -> None:
    """Registrér vagten som cadence-producer (~hvert 2 min). Læser tidsserie + flagger."""
    from core.services.internal_cadence import ProducerSpec, register_producer
    register_producer(ProducerSpec(
        name="central_watch",
        cooldown_minutes=2,
        visible_grace_minutes=0,
        run_fn=run_watch_tick,
        priority=4,
    ))
