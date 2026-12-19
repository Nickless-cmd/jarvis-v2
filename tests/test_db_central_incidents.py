"""Tests for central_incidents — persistent log af det Centralen griber."""
from __future__ import annotations


def test_record_list_resolve_count(isolated_runtime):
    from core.runtime.db_central_incidents import (
        record_central_incident, list_central_incidents,
        resolve_central_incident, count_unresolved,
    )
    rid = record_central_incident(cluster="truth", nerve="claim_scanner", kind="error",
                                  severity="severe", message="boom", run_id="r1")
    assert rid
    record_central_incident(cluster="loop", nerve="x", kind="error", severity="error",
                            message="mild", run_id="r2")
    rows = list_central_incidents(limit=10)
    assert any(r["nerve"] == "claim_scanner" and r["severity"] == "severe" for r in rows)
    # severity-filter
    sev = list_central_incidents(min_severity="severe")
    assert sev and all(r["severity"] == "severe" for r in sev)
    assert count_unresolved(min_severity="severe") >= 1
    # resolve fjerner fra unresolved
    assert resolve_central_incident(rid)
    assert all(r["id"] != rid for r in list_central_incidents(unresolved_only=True))


def test_record_is_self_safe_on_bad_input(isolated_runtime):
    from core.runtime.db_central_incidents import record_central_incident, list_central_incidents
    # ukendt severity → normaliseres til 'error', kaster ikke
    rid = record_central_incident(cluster="x", nerve="y", kind="error",
                                  severity="nonsense", message="m")
    assert rid
    assert next(row for row in list_central_incidents() if row['id'] == rid)['severity'] == 'error'


def test_warning_is_preserved_and_minimum_filters_follow_severity(isolated_runtime):
    from core.runtime.db_central_incidents import (
        record_central_incident, list_central_incidents, count_unresolved,
    )
    ids = {}
    for severity in ('info', 'warning', 'error', 'severe'):
        ids[severity] = record_central_incident(cluster='test', nerve=severity, kind='test',
                                                 severity=severity, message=severity)
    rows = {r['id']: r for r in list_central_incidents()}
    assert rows[ids['warning']]['severity'] == 'warning'
    assert {r['id'] for r in list_central_incidents(min_severity='warning')} == {
        ids['warning'], ids['error'], ids['severe']}
    assert count_unresolved(min_severity='warning') == 3
    assert {r['id'] for r in list_central_incidents(min_severity='error')} == {
        ids['error'], ids['severe']}


def test_resolve_central_incidents_batch(isolated_runtime):
    from core.runtime.db_central_incidents import (
        record_central_incident, resolve_central_incidents, list_central_incidents,
    )
    for i in range(3):
        record_central_incident(cluster="system", nerve="config_drift", kind="drift",
                                severity="severe", message=f"drift {i}")
    record_central_incident(cluster="other", nerve="x", kind="error", message="keep")
    n = resolve_central_incidents(cluster="system", nerve="config_drift")
    assert n == 3
    unresolved = list_central_incidents(unresolved_only=True)
    # config_drift væk, men 'keep' fra andet cluster står
    assert all(r["nerve"] != "config_drift" for r in unresolved)
    assert any(r["nerve"] == "x" for r in unresolved)


def test_record_dedup_bumps_open_instead_of_duplicate(isolated_runtime):
    from core.runtime.db_central_incidents import (
        record_central_incident, list_central_incidents,
    )
    a = record_central_incident(cluster="netX", nerve="healthX", kind="network_degraded",
                                message="latens 900ms", dedup=True)
    assert a is not None  # første → ægte række
    b = record_central_incident(cluster="netX", nerve="healthX", kind="network_degraded",
                                message="latens 4000ms", dedup=True)
    assert b is None  # bumpede den åbne → ingen ny række
    open_inc = [i for i in list_central_incidents(unresolved_only=True, limit=500)
                if i["cluster"] == "netX" and i["nerve"] == "healthX"]
    assert len(open_inc) == 1
    assert "gentaget ×2" in open_inc[0]["message"]


def test_record_dedup_false_preserves_distinct_rows(isolated_runtime):
    from core.runtime.db_central_incidents import (
        record_central_incident, list_central_incidents,
    )
    a = record_central_incident(cluster="netY", nerve="healthY", kind="k", message="1")
    b = record_central_incident(cluster="netY", nerve="healthY", kind="k", message="2")
    assert a is not None and b is not None and a != b  # default: distinkte rækker bevaret


def test_expire_gate_enforce_incidents_closes_only_old_cognitive(isolated_runtime):
    """Kognitive governance-hændelser (gate_enforce/info) er ØJEBLIKKE, ikke defekter: gamle
    lukkes, ferske bevares — men en SECURITY-RED (severe) og ægte fejl røres ALDRIG."""
    from datetime import UTC, datetime, timedelta

    from core.runtime.db_central_incidents import (
        expire_gate_enforce_incidents, list_central_incidents, record_central_incident,
    )
    from core.runtime.db_core import connect

    old = record_central_incident(cluster="proactivity", nerve="verification",
                                  kind="gate_enforce", severity="info", message="gammel")
    # historisk række fra FØR severity-fixet 10. sep: severity='error', samme klasse → lukkes også
    old_err = record_central_incident(cluster="proactivity", nerve="verification",
                                      kind="gate_enforce", severity="error", message="gammel error")
    fresh = record_central_incident(cluster="proactivity", nerve="verification",
                                    kind="gate_enforce", severity="info", message="fersk")
    # SECURITY-RED = ægte cross-user-lækage → må ALDRIG forsvinde af sig selv
    sec = record_central_incident(cluster="privacy", nerve="cross_user_share",
                                  kind="gate_enforce", severity="severe", message="lækage")
    # ægte fejl (anden kind) → urørt
    err = record_central_incident(cluster="stream", nerve="provider_error",
                                  kind="error", severity="error", message="ægte fejl")

    old_ts = (datetime.now(UTC) - timedelta(hours=5)).isoformat()
    with connect() as conn:
        conn.execute("UPDATE central_incidents SET ts = ? WHERE id IN (?, ?, ?, ?)",
                     (old_ts, old, old_err, sec, err))

    assert expire_gate_enforce_incidents(older_than_hours=2.0) == 2

    unresolved = {r["id"] for r in list_central_incidents(unresolved_only=True, limit=100)}
    assert old not in unresolved      # gammel kognitiv governance → lukket
    assert old_err not in unresolved  # historisk error-gate_enforce → samme klasse, lukket
    assert fresh in unresolved        # fersk → stadig synlig
    assert sec in unresolved          # SECURITY-RED → ALDRIG auto-lukket
    assert err in unresolved          # ægte fejl → urørt


def test_expire_stale_incidents_closes_unseen_keeps_severe(isolated_runtime):
    """En incident der ikke er SET i 48 timer er ikke en ÅBEN sag — uanset kind. Målt 25/9:
    den ældste uløste error var 37 dage (19/8), og fordi status-beregningen farver Centralen
    gul ved blot ÉN, stod den strukturelt gul. Men 'severe' er en SECURITY-RED og må ALDRIG
    forsvinde af sig selv, og en fersk fejl skal stadig være synlig."""
    from datetime import UTC, datetime, timedelta

    from core.runtime.db_central_incidents import (
        expire_stale_incidents, list_central_incidents, record_central_incident,
    )
    from core.runtime.db_core import connect

    old_stall = record_central_incident(cluster="stream", nerve="stream_stall",
                                        kind="stall", severity="error", message="gammel stall")
    old_flag = record_central_incident(cluster="infra", nerve="reach_webservice",
                                       kind="flag", severity="error", message="gammel flag")
    old_acted = record_central_incident(cluster="learning", nerve="regime",
                                        kind="acted", severity="info", message="[LIVE] gammel")
    fresh = record_central_incident(cluster="stream", nerve="stream_stall",
                                    kind="stall", severity="error", message="fersk stall")
    sec = record_central_incident(cluster="privacy", nerve="cross_user_share",
                                  kind="gate_enforce", severity="severe", message="lækage")

    old_ts = (datetime.now(UTC) - timedelta(hours=72)).isoformat()
    with connect() as conn:
        # `sec` får OGSÅ gammel ts: ellers ville den aldrig være kandidat til ældning, og
        # testen ville bestå selv om severe-værnet blev fjernet. Nu er severe-værnet det
        # ENESTE der holder den åben — det er den ægte prøve.
        conn.execute("UPDATE central_incidents SET ts = ? WHERE id IN (?, ?, ?, ?)",
                     (old_ts, old_stall, old_flag, old_acted, sec))

    assert expire_stale_incidents(older_than_hours=48.0) == 3

    unresolved = {r["id"] for r in list_central_incidents(unresolved_only=True, limit=100)}
    assert old_stall not in unresolved   # gammel error, ingen selv-løsende modpart → lukket
    assert old_flag not in unresolved    # anden kind, samme klasse → lukket
    assert old_acted not in unresolved   # info-log fra august → lukket
    assert fresh in unresolved           # fersk → stadig synlig
    assert sec in unresolved             # SECURITY-RED → ALDRIG auto-lukket


def test_expire_gate_enforce_incidents_is_self_safe(monkeypatch):
    from core.runtime.db_central_incidents import expire_gate_enforce_incidents
    monkeypatch.setattr("core.runtime.db_central_incidents.connect",
                        lambda: (_ for _ in ()).throw(RuntimeError("db nede")))
    assert expire_gate_enforce_incidents() == 0


def test_expire_stale_incidents_is_self_safe(monkeypatch):
    from core.runtime.db_central_incidents import expire_stale_incidents
    monkeypatch.setattr("core.runtime.db_central_incidents.connect",
                        lambda: (_ for _ in ()).throw(RuntimeError("db nede")))
    assert expire_stale_incidents() == 0


def test_expire_run_bound_incidents_closes_terminal_runs(isolated_runtime):
    """En gate der fyrede i et AFSLUTTET run er et ØJEBLIK, ikke en åben sag. Målt 25/9-2026:
    alle fire run-bundne error-incidents pegede på runs med `finished_at` sat — de farvede
    «nu» for forløb der var slut for timer siden. Lukningen er knyttet til runnets livscyklus,
    ikke til et tidsvindue."""
    from core.runtime.db_central_incidents import (
        expire_run_bound_incidents, list_central_incidents, record_central_incident,
    )
    from core.runtime.db_core import connect

    done = record_central_incident(cluster="proactivity", nerve="r2_5_gate",
                                   kind="gate_fired", severity="error",
                                   message="gate i afsluttet run", run_id="r-done")
    running = record_central_incident(cluster="proactivity", nerve="r2_5_gate",
                                      kind="gate_fired", severity="error",
                                      message="gate i kørende run", run_id="r-live")
    sec = record_central_incident(cluster="privacy", nerve="leak", kind="gate_fired",
                                  severity="severe", message="lækage", run_id="r-done")
    orphan = record_central_incident(cluster="loop", nerve="x", kind="looped",
                                     severity="error", message="intet run")

    with connect() as conn:
        # `isolated_runtime` opretter allerede visible_runs med det RIGTIGE skema (11
        # kolonner, `ensure_visible_tables`) — vi indsætter derfor med kolonnenavne.
        conn.execute(
            "INSERT INTO visible_runs (run_id, lane, provider, model, status, finished_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("r-done", "visible", "p", "m", "completed", "2026-09-25T10:00:00+00:00"))
        # KØRENDE run har finished_at = '' i virkeligheden (kolonnen er NOT NULL) — ikke
        # NULL. Testen skal matche virkeligheden, ellers passerer den selv om et `IS NOT
        # NULL`-predikat ville lukke sager midt i et levende forløb. Målt 25/9-2026.
        conn.execute(
            "INSERT INTO visible_runs (run_id, lane, provider, model, status, finished_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("r-live", "visible", "p", "m", "running", ""))

    assert expire_run_bound_incidents() == 1

    unresolved = {r["id"] for r in list_central_incidents(unresolved_only=True, limit=100)}
    assert done not in unresolved     # runnet er slut → lukket
    assert running in unresolved      # runnet kører stadig → står
    assert sec in unresolved          # SECURITY-RED → ALDRIG auto-lukket
    assert orphan in unresolved       # intet run_id → urørt af denne funktion


def test_expire_orphan_incidents_closes_old_keeps_fresh_and_run_bound(isolated_runtime):
    """En incident UDEN run-tilknytning kan ikke knyttes til noget levende. Målt 25/9-2026:
    `turn_without_reply` — en kind der ikke længere skrives af nogen kode — stod fra i går
    og farvede «nu». En gentaget fejl bumpes og er frisk; derfor et kort vindue."""
    from datetime import UTC, datetime, timedelta

    from core.runtime.db_central_incidents import (
        expire_orphan_incidents, list_central_incidents, record_central_incident,
    )
    from core.runtime.db_core import connect

    old = record_central_incident(cluster="runtime", nerve="silent_cutoff",
                                  kind="turn_without_reply", severity="error",
                                  message="tavs tur i går")
    fresh = record_central_incident(cluster="runtime", nerve="silent_cutoff",
                                    kind="turn_without_reply", severity="error",
                                    message="tavs tur nu")
    bound = record_central_incident(cluster="loop", nerve="x", kind="looped",
                                    severity="error", message="har run", run_id="r1")
    sec = record_central_incident(cluster="privacy", nerve="leak", kind="flag",
                                  severity="severe", message="lækage")

    old_ts = (datetime.now(UTC) - timedelta(hours=9)).isoformat()
    with connect() as conn:
        # `sec` får OGSÅ gammel ts: så severe-værnet er det ENESTE der holder den åben, og
        # testen fejler hvis værnet fjernes. Ellers målte den det lette.
        conn.execute("UPDATE central_incidents SET ts = ? WHERE id IN (?, ?)",
                     (old_ts, old, sec))

    assert expire_orphan_incidents(older_than_hours=6.0) == 1

    unresolved = {r["id"] for r in list_central_incidents(unresolved_only=True, limit=100)}
    assert old not in unresolved      # forældreløs og gammel → lukket
    assert fresh in unresolved        # fersk → stadig synlig
    assert bound in unresolved        # har run_id → urørt af denne funktion
    assert sec in unresolved          # SECURITY-RED → ALDRIG auto-lukket


def test_expire_lifecycle_incidents_are_self_safe(monkeypatch):
    from core.runtime.db_central_incidents import (
        expire_orphan_incidents, expire_run_bound_incidents,
    )
    monkeypatch.setattr("core.runtime.db_central_incidents.connect",
                        lambda: (_ for _ in ()).throw(RuntimeError("db nede")))
    assert expire_run_bound_incidents() == 0
    assert expire_orphan_incidents() == 0


def test_has_unresolved_message_dedup(isolated_runtime):
    from core.runtime.db_central_incidents import (
        record_central_incident, has_unresolved_message, resolve_central_incidents,
    )
    msg = "config-drift: settings.port=8010 men API svarer på 8080"
    assert has_unresolved_message(cluster="system", nerve="config_drift", message=msg) is False
    record_central_incident(cluster="system", nerve="config_drift", kind="drift",
                            severity="severe", message=msg)
    assert has_unresolved_message(cluster="system", nerve="config_drift", message=msg) is True
    # andre beskeder matcher ikke
    assert has_unresolved_message(cluster="system", nerve="config_drift",
                                  message="anden besked") is False
    # når resolved → ikke længere en dublet-blokering
    resolve_central_incidents(cluster="system", nerve="config_drift")
    assert has_unresolved_message(cluster="system", nerve="config_drift", message=msg) is False


# ── Sande tal: tæl i DB, ikke i den klippede visnings-liste (målt 4/10-2026) ──
#
# Panelet viste altid 12 uløste, uanset hvor mange der stod åbne: `snap["incidents"]`
# klippes til 12 for VISNING, og `unresolved_incidents` blev talt med `len()` af den
# klippede liste. `unresolved_errors` blev talt i samme vindue, så en ægte fejl uden
# for top-12 var usynlig — mens status-farven (regnet på den fulde liste) var gul.
# Tal og farve modsagde hinanden.

def test_count_open_incidents_opdeler_de_aabne(isolated_runtime):
    """Tællingen skal komme fra DB — ikke fra en liste der klippes til 12.

    Med 16 åbne er det sande tal 16; `len(visnings-listen)` ville sige 12."""
    from core.runtime.db_central_incidents import (
        record_central_incident, count_open_incidents, resolve_central_incident,
    )
    for i in range(15):
        record_central_incident(cluster="proactivity", nerve="verification",
                                kind="gate_enforce", severity="info", message=f"g{i}")
    fejl = record_central_incident(cluster="runtime", nerve="silent_cutoff",
                                   kind="turn_without_reply", severity="error",
                                   message="cut")
    c = count_open_incidents()
    assert c["unresolved"] == 16
    assert c["errors"] == 1
    assert c["governance"] == 15
    assert c["severe"] == 0
    assert c["fail_open"] == 0
    # en LUKKET fejl tælles ikke med
    assert resolve_central_incident(fejl)
    assert count_open_incidents()["errors"] == 0
    assert count_open_incidents()["unresolved"] == 15


def test_count_open_incidents_er_self_safe(monkeypatch, isolated_runtime):
    """DB nede → {} (kalderen falder tilbage til listen), aldrig en exception."""
    from core.runtime import db_central_incidents as dci
    monkeypatch.setattr(dci, "connect",
                        lambda: (_ for _ in ()).throw(RuntimeError("db nede")))
    assert dci.count_open_incidents() == {}


def test_record_central_incident_uses_event_ts(isolated_runtime):
    """En genstart opdages først ved næste heartbeat-tik (~15 min), men
    incidenten skal bære hændelsens faktiske tid, ikke registreringens."""
    from datetime import UTC, datetime, timedelta

    from core.runtime.db_central_incidents import (
        list_central_incidents, record_central_incident,
    )
    event = datetime.now(UTC) - timedelta(minutes=12)
    rid = record_central_incident(
        cluster="runtime", nerve="reboot", kind="restart_unexpected",
        severity="error", message="genstart", ts=event)
    row = next(r for r in list_central_incidents(limit=10) if r["id"] == rid)
    assert row["ts"] == event.isoformat()


def test_record_central_incident_bad_ts_falls_back(isolated_runtime):
    """Et ulæseligt ts opfinder ikke en tid — registreringstiden bruges."""
    from datetime import UTC, datetime

    from core.runtime.db_central_incidents import (
        list_central_incidents, record_central_incident,
    )
    rid = record_central_incident(
        cluster="runtime", nerve="reboot", kind="restart_planned",
        severity="info", message="genstart", ts="ikke en tid")
    row = next(r for r in list_central_incidents(limit=10) if r["id"] == rid)
    delta = abs((datetime.now(UTC)
                 - datetime.fromisoformat(row["ts"])).total_seconds())
    assert delta < 60


def test_event_id_replay_returnerer_samme_raekke(isolated_runtime):
    """GPT-review R03/krav 25: crash efter commit før kvittering må ikke
    give dublet. Replay med samme event_id returnerer eksisterende id,
    mens forskellige event_id'er forbliver distinkte rækker."""
    from core.runtime.db_central_incidents import (
        list_central_incidents, record_central_incident,
    )
    a = record_central_incident(cluster="runtime", nerve="reboot",
                                kind="restart_unexpected", severity="error",
                                message="genstart", event_id="restart-abc")
    b = record_central_incident(cluster="runtime", nerve="reboot",
                                kind="restart_unexpected", severity="error",
                                message="genstart (replay)", event_id="restart-abc")
    c = record_central_incident(cluster="runtime", nerve="reboot",
                                kind="restart_unexpected", severity="error",
                                message="anden genstart", event_id="restart-def")
    assert a is not None and b == a
    assert c is not None and c != a
    rows = [r for r in list_central_incidents(limit=50)
            if r["nerve"] == "reboot"]
    assert len(rows) == 2
