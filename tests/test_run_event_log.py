import logging
import sys
import time
import json
import core.services.run_event_log as rel


def setup_function():
    rel._RUNS.clear()
    rel._DURABLE_PENDING.clear()
    rel._UNPERSISTED.clear()
    # 3/10-2026: alias-tabellerne blev ikke ryddet — en alias-post fra en
    # tidligere test kunne baere ind i den naeste.
    rel._ALIASER.clear()
    rel._ALIASER_OMVENDT.clear()


def test_append_read_offset_and_done():
    rel.create("r1", "s1")
    rel.append("r1", "f0")
    rel.append("r1", "f1")
    frames, done = rel.read("r1", 0)
    assert frames == ["f0", "f1"] and done is False
    frames, done = rel.read("r1", 1)
    assert frames == ["f1"] and done is False
    rel.mark_done("r1")
    _, done = rel.read("r1", 2)
    assert done is True


def test_surface_release_is_not_success_when_durable_write_fails(
    isolated_runtime, monkeypatch,
):
    from core.services import in_flight_runs as ifr
    from core.services import run_stream_replay_store as replay_store
    from core.services.flade_surface_provenance import provenance

    run_id, session_id, surface_id = "persist-failure", "s-persist", "surface-persist"
    item = {"surface_id": surface_id, "revision": 1, "block_index": 0, "start": 0, "end": 4}
    assert provenance.remember(run_id, surface_id, "abcd")
    assert provenance.bind(
        run_id, run_id, "abcd",
        [{"surface_id": surface_id, "revision": 1, "start": 0, "end": 4}],
        [item],
    )
    ifr.mark_started(run_id=run_id, session_id=session_id, user_message="x")
    rel.create(run_id, session_id)
    release = "event: system_event\ndata: " + json.dumps({
        "type": "system_event", "kind": "flade_surface_release",
        "payload": {"run_id": run_id, "surfaces": [item]},
    }) + "\n\n"
    def fail_write(*args, **kwargs):
        raise OSError("disk unavailable")

    monkeypatch.setattr(replay_store, "record_frame", fail_write)

    assert rel.append(run_id, release) is False
    assert rel.read(run_id, 0) == ([], False)


def test_terminal_append_reports_failed_durable_commit(isolated_runtime, monkeypatch):
    from core.services import in_flight_runs as ifr
    from core.services import run_stream_replay_store as replay_store
    from core.services.flade_surface_provenance import provenance

    run_id, session_id, surface_id = "terminal-persist-failure", "s-terminal", "surface-terminal"
    item = {"surface_id": surface_id, "revision": 1, "block_index": 0, "start": 0, "end": 4}
    assert provenance.remember(run_id, surface_id, "abcd")
    assert provenance.bind(
        run_id, run_id, "abcd",
        [{"surface_id": surface_id, "revision": 1, "start": 0, "end": 4}],
        [item],
    )
    ifr.mark_started(run_id=run_id, session_id=session_id, user_message="x")
    rel.create(run_id, session_id)
    release = "event: system_event\ndata: " + json.dumps({
        "type": "system_event", "kind": "flade_surface_release",
        "payload": {"run_id": run_id, "surfaces": [item]},
    }) + "\n\n"
    outcomes = iter((True, False))
    monkeypatch.setattr(replay_store, "record_frame", lambda *args, **kwargs: next(outcomes))

    assert rel.append(run_id, release) is True
    assert rel.append(run_id, rel.SYNTHETIC_MESSAGE_STOP) is False


def test_read_unknown_run():
    assert rel.read("nope", 0) == ([], False)


def test_active_run_for_session_returns_latest_not_done():
    rel.create("r1", "s1")
    rel.mark_done("r1")
    rel.create("r2", "s1")
    assert rel.active_run_for_session("s1") == "r2"


def test_is_live_and_live_run_ids():
    rel.create("r1", "s1")
    rel.append("r1", "f")
    assert rel.is_live("r1") is True
    assert rel.live_run_ids() == ["r1"]
    rel.mark_done("r1")
    assert rel.is_live("r1") is False
    assert rel.live_run_ids() == []


def test_is_live_false_when_stale():
    rel.create("r1", "s1")
    # Stale kraever BAADE gammelt append OG gammel oprettelse (create-grace
    # holder et nyt run live i det synkrone assembly-vindue).
    rel._RUNS["r1"]["last_append_at"] = time.monotonic() - 999
    rel._RUNS["r1"]["created_at"] = time.monotonic() - 999
    assert rel.is_live("r1") is False


def test_stale_but_open_run_is_still_authoritative():
    rel.create("r-open", "s-open")
    rel._RUNS["r-open"]["last_append_at"] = time.monotonic() - 999
    rel._RUNS["r-open"]["created_at"] = time.monotonic() - 999

    assert rel.is_live("r-open") is False
    assert rel.is_open("r-open") is True


def test_claim_or_create_never_replaces_an_open_run_based_on_age():
    run_id, is_new = rel.claim_or_create("s-single")
    assert is_new is True
    rel._RUNS[run_id]["last_append_at"] = time.monotonic() - 999
    rel._RUNS[run_id]["created_at"] = time.monotonic() - 999

    claimed, is_new = rel.claim_or_create("s-single", stale_cap_s=1.0)

    assert claimed == run_id
    assert is_new is False
    assert len([st for st in rel._RUNS.values() if st["session_id"] == "s-single"]) == 1


def test_create_grace_keeps_new_run_live_without_appends():
    # Et frisk-oprettet run uden appends (det 14-19s sync assembly blokerer
    # ping-loopet) skal taelle som live i grace-vinduet, ellers flakker
    # /active-runs + /live og desktop-follow trigger ikke.
    rel.create("r1", "s1")
    rel._RUNS["r1"]["last_append_at"] = time.monotonic() - 999  # ingen nylig append
    assert rel.is_live("r1") is True
    assert "r1" in rel.live_run_ids()


def test_frame_cap():
    """2026-08-19: cap'en er nu et RING-VINDUE, ikke et hårdt drop. Nye frames
    lander altid (live læsere sultes aldrig); de ældste rulles ud og base rykker."""
    rel.create("r1", "s1")
    total = rel._MAX_FRAMES + 50
    for i in range(total):
        rel.append("r1", f"f{i}")
    st = rel._RUNS["r1"]
    assert len(st["frames"]) <= rel._MAX_FRAMES          # hukommelsesværnet består
    assert st["frames"][-1] == f"f{total-1}"             # den NYESTE frame er der
    assert st["base"] > 0                                # de ældste blev rullet ud
    frames, _ = rel.read("r1", 0)
    assert frames[-1] == f"f{total-1}"


def test_prune_keeps_latest_per_session():
    rel.create("r1", "s1")
    rel.mark_done("r1")
    rel.create("r2", "s1")
    rel.mark_done("r2")
    rel.prune()
    assert "r1" not in rel._RUNS
    assert "r2" in rel._RUNS


def test_subscriber_tracking_and_consumed():
    rel.create("rsub1", "s1")
    assert rel.was_consumed_or_active("rsub1") is False
    rel.subscriber_opened("rsub1")
    assert rel.was_consumed_or_active("rsub1") is True
    rel.subscriber_closed("rsub1")
    assert rel.was_consumed_or_active("rsub1") is False
    rel.mark_consumed("rsub1")
    assert rel.was_consumed_or_active("rsub1") is True


def test_consumed_unknown_run_is_false():
    assert rel.was_consumed_or_active("ukendt-run") is False


# ── REGRESSION (2026-06-22): tool-kald bryder SSE pa runde 2-3 ───────────────
# Bjorn-symptom: pa glm-5.2 via ollama (alle providers) bryder followup-loopet —
# hvert tool-kald dropper SSE-sessionen, nogen gange efter 1 kald, andre 2-3.
# Server-side fuldforer runnet (status=completed), sa det er IKKE followup der
# crasher: klientens hang-detektor (ChatView staleMisses>=3, ~4.5s) aborterer
# sin EGEN stream fordi /chat/active-runs (= live_run_ids) transient dropper
# sessionen. Drop sker nar ping-loopet sultes >20s pa det detached event-loop
# (synkront arbejde blokerer det) OG create-grace (60s) er udlobet.
#
# create-grace (commit b7cf3992) daekker KUN forste assembly-vindue via
# created_at<60s. Efter grace afhaenger liveness 100% af en frame <20s. Disse
# tests pinner praecist hvornar et langt tool-run dropper ud.

def test_drops_when_ping_starved_after_grace_expires():
    """Roden: efter 60s create-grace dropper et run UD af live_run_ids hvis
    ping-loopet har varet sultet >20s (synkront arbejde blokerede det detached
    loop under en tool-runde). Det er praecis det /active-runs-drop der far
    desk-klienten til at aborte sin egen stream pa runde 2-3."""
    rel.create("r-long", "s1")
    now = time.monotonic()
    # Run har koert > grace-vindue (flere tool-runder) ...
    rel._RUNS["r-long"]["created_at"] = now - (rel._CREATE_GRACE_S + 30.0)
    # ... og ping-loopet har ikke appendet i > idle-vindue (sultet under sync-blok).
    rel._RUNS["r-long"]["last_append_at"] = now - (rel._LIVE_IDLE_S + 5.0)
    assert rel.is_live("r-long") is False
    assert "r-long" not in rel.live_run_ids()


def test_stays_live_after_grace_when_pings_keep_flowing():
    """Kontrast: samme gamle run, men ping-loopet HAR appendet for nylig (5s
    pings naar igennem) → forbliver live. Beviser at fejlen er ping-sult, ikke
    runnets alder i sig selv."""
    rel.create("r-long2", "s1")
    now = time.monotonic()
    rel._RUNS["r-long2"]["created_at"] = now - (rel._CREATE_GRACE_S + 30.0)
    rel._RUNS["r-long2"]["last_append_at"] = now - 3.0  # frisk ping
    assert rel.is_live("r-long2") is True
    assert "r-long2" in rel.live_run_ids()


# ── BUG2 server-mitigation (2026-06-29): _LIVE_IDLE_S hævet 20→45s ──────────
def test_live_idle_floor_raised_to_safe_floor():
    """Liveness-gulvet skal være >= 45s så en realistisk blokerende tool-runde
    (der sulter ping-loopet) ikke falsk-dropper runnet ud af live_run_ids →
    desk aborterer sin egen levende stream ('mobil tog over')."""
    assert rel._LIVE_IDLE_S >= 45.0


def test_run_stays_live_through_long_tool_round_within_floor():
    """Et run hvis sidste frame er ~40s gammelt (lang sync tool-runde, ping-loop
    sultet) skal STADIG regnes live efter create-grace — under det nye 45s-gulv."""
    rel.create("r-tool", "s1")
    now = time.monotonic()
    rel._RUNS["r-tool"]["created_at"] = now - (rel._CREATE_GRACE_S + 30.0)
    rel._RUNS["r-tool"]["last_append_at"] = now - 40.0  # 40s siden sidste ping
    assert rel.is_live("r-tool") is True
    assert "r-tool" in rel.live_run_ids()


# ── touch_liveness helper ───────────────────────────────────────────────────
def test_touch_liveness_revives_stale_run_without_frame():
    """touch_liveness opdaterer last_append_at uden at persistere en frame →
    et ellers-stale run regnes igen live, og buffer-længden er uændret."""
    rel.create("r-touch", "s1")
    now = time.monotonic()
    rel._RUNS["r-touch"]["created_at"] = now - (rel._CREATE_GRACE_S + 30.0)
    rel._RUNS["r-touch"]["last_append_at"] = now - (rel._LIVE_IDLE_S + 10.0)
    assert rel.is_live("r-touch") is False
    rel.touch_liveness("r-touch")
    assert rel.is_live("r-touch") is True
    frames, _ = rel.read("r-touch", 0)
    assert frames == []  # ingen frame persisteret


def test_touch_liveness_noop_on_done_or_unknown():
    """Selv-sikker: done eller ukendt run påvirkes ikke (og kaster ikke)."""
    rel.create("r-done", "s1")
    rel.mark_done("r-done")
    rel.touch_liveness("r-done")
    assert rel.is_live("r-done") is False
    rel.touch_liveness("nope")  # ukendt → ingen exception


# ── Ring-buffer (2026-08-19): "streaming stopper pludselig i chatview, liveness
# fortsætter… klipper gerne midt i runde 5". FØR var _MAX_FRAMES en HÅRD cap der
# droppede frame 4001+ — og den LIVE subscriber læser fra samme buffer, så
# chatview frøs midt i runden. Lange agentiske runs rammer 4000 omkring runde
# 4-6 (thinking-deltas + text-deltas + tool-frames tæller alle). ─────────────


def test_live_laeser_sultes_aldrig_over_vinduet():
    """Regressionstesten for det Bjørn så: en læser der følger med skal modtage
    ALLE frames, også efter frame 4000."""
    rel.create("r-ring", "s1")
    idx = 0
    received = []
    total = rel._MAX_FRAMES + 500
    for i in range(total):
        rel.append("r-ring", f"f{i}")
        if i % 100 == 0:  # læseren følger med undervejs
            frames, _done, idx = rel.read_from("r-ring", idx)
            received.extend(frames)
    frames, _done, idx = rel.read_from("r-ring", idx)
    received.extend(frames)
    assert received == [f"f{i}" for i in range(total)], \
        "en live læser må ALDRIG miste frames — det var chatview-frysningen"


def test_efternoeler_faar_gap_markoer_ikke_tavshed_eller_duplikater():
    rel.create("r-lag", "s1")
    total = rel._MAX_FRAMES + rel._ROLL_CHUNK * 2
    for i in range(total):
        rel.append("r-lag", f"f{i}")
    # Efternøler starter fra 0 — positionen er rullet ud af vinduet.
    frames, _done, idx = rel.read_from("r-lag", 0)
    assert rel.er_gap_frame(frames[0]), "efternøleren skal SE at der mangler et stykke"
    # Og markoeren siger hvor rammerne efter den starter — klienten kan ikke
    # selv regne det ud (16/9-2026).
    base = total - len(frames[1:])
    assert f'"resume_idx": {base}' in frames[0]
    assert frames[-1] == f"f{total-1}"
    assert idx == total
    # Næste læsning må IKKE gen-levere noget (duplikat-værnet).
    frames2, _d, idx2 = rel.read_from("r-lag", idx)
    assert frames2 == [] and idx2 == total


def test_hukommelsesvinduet_holder():
    rel.create("r-mem", "s1")
    for i in range(rel._MAX_FRAMES * 3):
        rel.append("r-mem", f"f{i}")
    assert len(rel._RUNS["r-mem"]["frames"]) <= rel._MAX_FRAMES, \
        "runaway-værnet skal bestå — ring, ikke ubegrænset vækst"


def test_frame_storage_measurement_tracks_ring_roll_without_logging_content(caplog):
    rel.create("r-size", "s1")
    frames = [f"private-frame-{i}-æ" for i in range(rel._MAX_FRAMES + 1)]
    for frame in frames:
        rel.append("r-size", frame)
    st = rel._RUNS["r-size"]
    assert st["total_py_bytes"] == sum(sys.getsizeof(frame) for frame in frames)
    assert st["retained_py_bytes"] == sum(sys.getsizeof(frame) for frame in st["frames"])
    assert st["max_frame_py_bytes"] == max(sys.getsizeof(frame) for frame in frames)
    with caplog.at_level(logging.INFO, logger=rel.__name__):
        assert rel.mark_done("r-size")
    messages = [record.message for record in caplog.records if record.message.startswith("run-stream-buffer")]
    assert len(messages) == 1
    assert f"retained_py_bytes={st['retained_py_bytes']}" in messages[0]
    assert "private-frame" not in messages[0]


def test_terminal_frame_naar_frem_selv_over_vinduet():
    rel.create("r-term", "s1")
    for i in range(rel._MAX_FRAMES + 100):
        rel.append("r-term", f"f{i}")
    rel.append("r-term", rel.SYNTHETIC_MESSAGE_STOP)
    frames, _done, _idx = rel.read_from("r-term", 0)
    assert any("message_stop" in f for f in frames), \
        "klienten forlader kun 'working' på message_stop — den må aldrig tabes"


def test_gammel_read_er_uaendret_for_normale_runs():
    """Bagudkompatibilitet: base=0-runs (langt de fleste) → read() som altid."""
    rel.create("r-compat", "s1")
    rel.append("r-compat", "a")
    rel.append("r-compat", "b")
    assert rel.read("r-compat", 0) == (["a", "b"], False)
    assert rel.read("r-compat", 1) == (["b"], False)


# ── Aliaser (17/9-2026) ──────────────────────────────────────────────────
# Loggen oprettes under claim_or_create's id; runnet sender sit EGET id til
# klienten. Genoptagelse med det id gav 404 midt i et levende run.
def test_runnets_eget_id_finder_loggen():
    log_id, _ = rel.claim_or_create("s-alias")
    rel.append(log_id, "f0")
    rel.append(log_id, "f1")
    rel.alias("visible-eget", log_id)
    assert rel.session_for_run("visible-eget") == "s-alias"
    frames, done, idx = rel.read_from("visible-eget", 1)
    assert frames == ["f1"] and done is False and idx == 2
    rel.mark_done("visible-eget")
    assert rel.read_from(log_id, 2)[1] is True


def test_klient_run_id_giver_runnets_eget_id():
    """Endpointet skal svare med det id KLIENTEN kender (3/10-2026).

    /chat/active-runs svarede med LOG-id'et. Klientens guard sammenligner med
    det id den fik i system_event(kind=run) — så de matchede aldrig, og
    liveness-linjen tændte på klientens EGEN efterbehandling (5-20 s blink).
    """
    log_id, _ = rel.claim_or_create("s-klient-id")
    rel.alias("visible-klientens-eget", log_id)
    assert rel.klient_run_id(log_id) == "visible-klientens-eget"


def test_klient_run_id_er_fail_open():
    """Uden alias (endnu ikke sat) eller for et ukendt id: id'et selv, som før."""
    log_id, _ = rel.claim_or_create("s-uden-alias")
    assert rel.klient_run_id(log_id) == log_id
    assert rel.klient_run_id("visible-findes-ikke") == "visible-findes-ikke"
    assert rel.klient_run_id("") == ""


def test_run_id_fra_den_aegte_run_ramme():
    from apps.api.jarvis_api.sse_v2_events import SystemEvent
    ramme = SystemEvent(kind="run", payload={"run_id": "visible-936e", "status": "running"}).to_sse_line()
    assert rel.run_id_fra_ramme(ramme) == "visible-936e"
    andet = SystemEvent(kind="working_step", payload={"run_id": "visible-x"}).to_sse_line()
    assert rel.run_id_fra_ramme(andet) is None


def test_ukendt_id_er_stadig_ukendt():
    assert rel.session_for_run("visible-findes-ikke") is None


def test_detached_run_registrerer_aliaset():
    import inspect
    from core.services.visible_runs_sections import detached_run
    kilde = inspect.getsource(detached_run)
    assert "rel.run_id_fra_ramme(frame)" in kilde
    assert "rel.alias(eget, run_id)" in kilde


def test_subscribe_med_runnets_eget_id_svarer_ikke_404():
    import asyncio
    from apps.api.jarvis_api.routes.chat import chat_run_subscribe
    log_id, _ = rel.claim_or_create("s-sub-alias")
    rel.append(log_id, "event: x\ndata: {}\n\n")
    rel.alias("visible-klientens", log_id)
    rel.mark_done(log_id)
    svar = asyncio.run(chat_run_subscribe("visible-klientens", from_idx=0))
    assert svar.status_code == 200


# ── Fladen turen blev skrevet fra (Bjørn 20/9-2026) ──────────────────────────
def test_surface_roundtrip_and_empty_never_clears():
    rel.create("r-flade", "s1", surface="desk")
    assert rel.surface_for_run("r-flade") == "desk"
    rel.set_surface("r-flade", "")          # tomt må ALDRIG slette en kendt flade
    assert rel.surface_for_run("r-flade") == "desk"
    rel.set_surface("r-flade", "MOBIL")     # normaliseres
    assert rel.surface_for_run("r-flade") == "mobil"
    assert rel.surface_for_run("findes-ikke") == ""


def test_claimed_run_can_be_given_a_surface_afterwards():
    """`claim_or_create` opretter loggen før kalderen kender fladen."""
    rid, is_new = rel.claim_or_create("s-claim")
    assert is_new and rel.surface_for_run(rid) == ""
    rel.set_surface(rid, "desk")
    assert rel.surface_for_run(rid) == "desk"


def test_surface_follows_an_alias():
    """Runnet har sit eget id; loggen har et andet. Fladen skal findes via begge."""
    rel.create("log-1", "s2", surface="desk")
    rel.alias("visible-extern", "log-1")
    assert rel.surface_for_run("visible-extern") == "desk"
