# tests/test_proactivity_bridge.py
from core.services import proactivity_bridge as pb


def _cand(kind="initiative", text="fix the thing", priority="medium", source_id="a", ts="2026-07-09T00:00:00+00:00"):
    return {"kind": kind, "text": text, "priority": priority, "source": "initiative_queue",
            "source_id": source_id, "ts": ts}


def test_classify_urgent_vs_normal():
    assert pb.classify(_cand(priority="high")) == "urgent"
    assert pb.classify(_cand(kind="critical_impulse", priority="low")) == "urgent"
    assert pb.classify(_cand(priority="medium")) == "normal"


def test_select_dedup_and_split_and_cap():
    cands = [_cand(source_id="a", priority="high"), _cand(source_id="a", priority="high"),  # dup
             *[_cand(source_id=f"n{i}", priority="medium") for i in range(8)]]
    out = pb.select(cands)
    assert len(out["urgent"]) == 1                       # dedup on source_id
    assert 1 <= len(out["normal"]) <= pb._DIGEST_MAX     # normal capped


def test_should_reach_owner_present_blocks():
    ok, reason = pb.should_reach_owner(owner_present=True, is_quiet=False, sent_today=0,
                                       cap=3, within_cooldown=False, urgent=False)
    assert ok is False and reason == "owner_present"


def test_should_reach_owner_quiet_blocks_normal_not_urgent():
    assert pb.should_reach_owner(owner_present=False, is_quiet=True, sent_today=0, cap=3,
                                 within_cooldown=False, urgent=False) == (False, "quiet_hours")
    ok, _ = pb.should_reach_owner(owner_present=False, is_quiet=True, sent_today=0, cap=3,
                                  within_cooldown=False, urgent=True)
    assert ok is True                                    # urgent bypasses quiet


def test_should_reach_owner_cap_and_cooldown_block():
    assert pb.should_reach_owner(owner_present=False, is_quiet=False, sent_today=3, cap=3,
                                 within_cooldown=False, urgent=False) == (False, "daily_cap")
    assert pb.should_reach_owner(owner_present=False, is_quiet=False, sent_today=0, cap=3,
                                 within_cooldown=True, urgent=False) == (False, "cooldown")


def test_should_reach_owner_ok():
    ok, reason = pb.should_reach_owner(owner_present=False, is_quiet=False, sent_today=0,
                                       cap=3, within_cooldown=False, urgent=False)
    assert ok is True and reason == "ok"


def test_build_digest_and_urgent_contain_text():
    d = pb.build_digest([_cand(text="ryd op i cachen"), _cand(text="spørg om X", source_id="b")])
    assert "ryd op i cachen" in d and "spørg om X" in d and d.strip()
    assert "tænkte jeg på" not in d
    assert d.count("[initiative_queue/initiative]") == 2
    u = pb.build_urgent(_cand(text="noget vigtigt"))
    assert "noget vigtigt" in u and u.strip()


def test_digest_baerer_kildetype_for_hvert_punkt():
    d = pb.build_digest([
        _cand(kind="initiative", text="Kør git log"),
        {**_cand(kind="outreach", text="Følg op", source_id="b"),
         "source": "proactive_candidates"},
    ])
    bullets = [line for line in d.splitlines() if line.strip().startswith("•")]
    assert bullets == [
        "  • [initiative_queue/initiative] Kør git log",
        "  • [proactive_candidates/outreach] Følg op",
    ]


def test_existential_wonder_kommer_ikke_i_fravaers_digest(monkeypatch):
    monkeypatch.setattr(
        "core.services.initiative_queue.get_pending_initiatives", lambda: [],
    )
    monkeypatch.setattr(
        "core.services.proactive_candidates.bridge_candidates", lambda _uid: [],
    )
    monkeypatch.setattr(pb, "_owner_uid", lambda: "owner")
    monkeypatch.setattr(
        "core.services.existential_wonder_daemon.get_latest_wonder",
        lambda: "Hvem er jeg, når ingen ser?",
    )

    assert pb.collect_candidates() == []


def test_digest_is_repeat_detects_last_identical(monkeypatch):
    """Digest der matcher sidste assistant-post i sessionen = gentagelse (whitespace/case-robust)."""
    text = pb.build_digest([_cand(text="er jeg blot en proces?")])
    # broen importerer recent_chat_session_messages lokalt fra chat_sessions
    import core.services.chat_sessions as cs
    monkeypatch.setattr(cs, "recent_chat_session_messages",
                        lambda *_a, **_k: [{"role": "assistant", "content": "  " + text.upper() + "  "}])
    assert pb._digest_is_repeat(text) is True


def test_digest_is_repeat_false_when_new(monkeypatch):
    import core.services.chat_sessions as cs
    monkeypatch.setattr(cs, "recent_chat_session_messages",
                        lambda *_a, **_k: [{"role": "assistant", "content": "en helt anden tanke"}])
    assert pb._digest_is_repeat(pb.build_digest([_cand(text="ny undren i dag")])) is False


def test_digest_is_repeat_false_when_empty_history(monkeypatch):
    import core.services.chat_sessions as cs
    monkeypatch.setattr(cs, "recent_chat_session_messages", lambda *_a, **_k: [])
    assert pb._digest_is_repeat(pb.build_digest([_cand(text="noget")])) is False


# ---------------------------------------------------------------------------
# Proaktive beskeder lander hos ham, ikke i en silo (8/9-2026)
#
# Bjørn: «de ligger i en session for sig selv så ser dem ikke rigtigt... de
# burde komme i den aktive og sidste aktive session».
#
# Autonome kørsler flyttes bevidst IKKE med: målt samme dag fyldte
# auto-recurring-20260907 **168 beskeder, hvoraf 155 var tool-resultater**. De
# ville både drukne samtalen og æde hans prompt-kontekst. Deres resultat når
# ham allerede gennem denne kanal.
# ---------------------------------------------------------------------------

def test_beskeden_lander_i_hans_sidst_aktive_samtale(monkeypatch):
    import core.services.proactivity_bridge as B

    skrevet: list = []
    monkeypatch.setattr(B, "_owner_uid", lambda: "u1")
    monkeypatch.setattr(B, "_sidst_aktive_samtale", lambda *_: "chat-abc")
    monkeypatch.setattr(
        "core.services.chat_sessions.append_chat_message",
        lambda **kw: skrevet.append(kw) or {"id": "m1"},
    )
    # 2/10-2026: vejen gaar nu gennem daemon-vagten i notification_bridge.
    # Den validerer at sessionen FINDES, og den koeer hvis den er aktiv.
    # Denne test maaler DESTINATIONEN paa den direkte vej, saa begge siges
    # eksplicit — ellers kunne den stille skifte til koe-vejen.
    monkeypatch.setattr(
        "core.services.chat_sessions.get_chat_session", lambda sid: {"id": sid},
    )
    monkeypatch.setattr(
        "core.services.session_inbox.is_session_active", lambda sid, **k: False,
    )
    assert B._persist_as_chat("u1", "💭 en tanke") == "chat-abc"
    assert skrevet[0]["session_id"] == "chat-abc"
    assert skrevet[0]["user_id"] == "u1", "afsenderens user_id gik tabt i flytningen"
    assert skrevet[0]["workspace_name"] == "default"


def test_uden_en_frisk_ejerstemplet_samtale_skriver_den_intet(monkeypatch):
    """Har han ikke skrevet i et døgn, hører beskeden ikke hjemme i en samtale
    han for længst har lukket."""
    import core.services.proactivity_bridge as B

    monkeypatch.setattr(B, "_owner_uid", lambda: "u1")
    monkeypatch.setattr(B, "_sidst_aktive_samtale", lambda *_: "")
    skrevet = []
    monkeypatch.setattr(
        "core.services.notification_bridge.send_session_notification",
        lambda *a, **kw: skrevet.append((a, kw)),
    )
    assert B._persist_as_chat("u1", "💭 en tanke") == ""
    assert skrevet == []


def test_kun_HANS_samtaler_taeller_som_sidst_aktive():
    """En autonom eller proaktiv session må aldrig blive målet — så ville
    beskeden lande i siloen igen ad bagvejen."""
    import inspect

    import core.services.proactivity_bridge as B

    src = inspect.getsource(B._sidst_aktive_samtale)
    assert "chat-%" in src, "forespørgslen begrænser ikke til hans egne samtaler"


def test_gentagelses_vaernet_kigger_samme_sted_som_beskeden_lander(monkeypatch):
    """Et værn der kigger det forkerte sted er ikke et værn."""
    import core.services.proactivity_bridge as B

    set_: list = []
    monkeypatch.setattr(B, "_sidst_aktive_samtale", lambda: "chat-abc")
    monkeypatch.setattr(
        "core.services.chat_sessions.recent_chat_session_messages",
        lambda sid, limit=8: set_.append(sid) or [],
    )
    B._digest_is_repeat("en digest")
    assert set_ == ["chat-abc"]


def test_opslaget_kaster_aldrig():
    import core.services.proactivity_bridge as B

    assert isinstance(B._sidst_aktive_samtale(), str)


# ── K4 (2026-09-22): _route skrev altid outcome="sent" i cap-ledger'en, uanset
# hvad routeren rent faktisk svarede. En "reach_out" der aldrig blev leveret
# (fx fordi kanal_for() slog den fra) blev derfor bogfoert som en succes —
# regressionen var TAVS, netop fordi ledger'en loej. `outcome` skal foelge
# `delivered`, ikke vaere en konstant.
def test_route_logger_sent_naar_leveret(monkeypatch):
    import core.services.proactivity_bridge as B

    logget = []
    monkeypatch.setattr(
        "core.services.notification_router.route_proactive_notification",
        lambda *a, **k: {"delivered": True, "channel": "push"},
    )
    monkeypatch.setattr(
        "core.services.action_router._append_proactive",
        lambda entry: logget.append(entry),
    )

    B._route("bjorn", "hej", "normal")

    assert logget and logget[0]["outcome"] == "sent"


def test_route_logger_IKKE_sent_naar_fravalgt(monkeypatch):
    """Den ægte fejl: kanal_for() sagde "ingen" → routeren returnerede
    delivered=False, channel="fravalgt" — og ledger'en skrev "sent" alligevel."""
    import core.services.proactivity_bridge as B

    logget = []
    monkeypatch.setattr(
        "core.services.notification_router.route_proactive_notification",
        lambda *a, **k: {"delivered": False, "channel": "fravalgt"},
    )
    monkeypatch.setattr(
        "core.services.action_router._append_proactive",
        lambda entry: logget.append(entry),
    )

    B._route("bjorn", "hej", "normal")

    assert logget and logget[0]["outcome"] != "sent"


def test_quiet_hours_laesefejl_er_fail_closed(monkeypatch):
    import core.services.notification_router as nr
    monkeypatch.setattr(nr, "get_preferences", lambda uid: (_ for _ in ()).throw(RuntimeError("db down")))
    from core.services import proactivity_bridge as B
    import inspect
    src = inspect.getsource(B)
    assert "is_quiet = True" in src and "bridge_quiet_read_failed" in src
