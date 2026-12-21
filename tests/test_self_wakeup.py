"""Unit tests for self_wakeup."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest

import core.services.self_wakeup as sw
from tests.inbox_admission_support import world  # noqa: F401

# rev3-kontrakten: en booking kræver en AUTENTIFICERET kontekst (scope + kanonisk
# ejer + en ægte Chat/Code-session). Scopede operationer (consume/cancel/extra/
# awareness-sektionen) kræver desuden poster med en ægte, uforanderlig binding —
# håndlavede dicts uden `m1_binding` er "unbound" og usynlige. Derfor bookes
# testposterne gennem den rigtige booking-vej (`_rec`) i stedet for at blive
# skrevet i hånden, og `ctx` sætter den autentificerede kontekst.


class _Ctx:
    def __init__(self, code: str, chat: str):
        self.code = code
        self.chat = chat


@pytest.fixture
def ctx(world):  # noqa: F811
    from core.identity.workspace_context import reset_context, set_context

    _db, _db_inbox, _binding, code_sid, chat_sid, _state, _add = world
    token = set_context(
        workspace_name="owner", user_id="owner", role="owner", session_id=code_sid,
    )
    try:
        yield _Ctx(code_sid, chat_sid)
    finally:
        reset_context(token)


def _rec(prompt: str = "p", *, status: str = "pending", delay: int = 120,
         reason: str = "", **over) -> dict:
    """En ægte, bundet post fra den rigtige booking-vej (i en privat liste)."""
    import core.services.self_wakeup_inbox_adapter as adapter

    scratch: list = []
    # Selve bindingen er det testene måler; den kanoniske indbakke-projektion
    # (DB) er dækket af test_self_wakeup_m2_inbox.py og ville gøre hver post dyr.
    with patch.object(sw, "_load", lambda: list(scratch)), \
            patch.object(sw, "_save", lambda r: scratch.clear() or scratch.extend(r)), \
            patch.object(adapter, "register_self_wakeup_occurrence", lambda rec: {}):
        res = sw.schedule_self_wakeup(delay_seconds=delay, prompt=prompt, reason=reason)
    assert res["status"] == "ok", res
    rec = res["wakeup"]
    rec["status"] = status
    rec.update(over)
    return rec


def test_schedule_validates_prompt(monkeypatch):
    monkeypatch.setattr(sw, "_load", lambda: [])
    monkeypatch.setattr(sw, "_save", lambda r: None)
    result = sw.schedule_self_wakeup(delay_seconds=120, prompt="")
    assert result["status"] == "error"


def test_schedule_clamps_delay(monkeypatch, ctx):
    state: list = []
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    # Below min
    result = sw.schedule_self_wakeup(delay_seconds=10, prompt="x")
    assert result["wakeup"]["delay_seconds"] == 60
    # Above max
    state.clear()
    result = sw.schedule_self_wakeup(delay_seconds=999999, prompt="x")
    assert result["wakeup"]["delay_seconds"] == 86400


def test_schedule_persists(monkeypatch, ctx):
    state: list = []
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    result = sw.schedule_self_wakeup(delay_seconds=120, prompt="resume X", reason="test")
    assert result["status"] == "ok"
    assert result["wakeup"]["status"] == "pending"
    assert "resume X" in result["wakeup"]["prompt"]
    assert len(state) == 1


def test_schedule_uden_autentificeret_kontekst_afvises(monkeypatch):
    """rev3: en booking uden scope/ejer/session afvises med en årsag — den gætter ikke."""
    state: list = []
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    result = sw.schedule_self_wakeup(delay_seconds=120, prompt="resume X")
    assert result["status"] == "error"
    assert result["reason"] == "unauthenticated_context"
    assert state == []


def test_tool_schedule_binds_current_session_and_user(monkeypatch, world):  # noqa: F811
    """Regression: a wakeup must return to the visible session that created it."""
    from core.identity.workspace_context import reset_context, set_context

    _db, _db_inbox, _binding, _code_sid, chat_sid, _state, _add = world
    state: list = []
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    # rev3: identiteten er den kanoniske ejer og en ægte session — ikke frie strenge.
    token = set_context(
        workspace_name="owner",
        user_id="owner",
        user_display_name="Bjoern",
        role="owner",
        channel="jarvisx-electron",
        session_id=chat_sid,
    )
    try:
        result = sw._exec_schedule_self_wakeup({
            "delay_seconds": 120,
            "prompt": "resume X",
            "reason": "test",
        })
    finally:
        reset_context(token)

    wakeup = result["wakeup"]
    assert wakeup["session_id"] == chat_sid
    assert wakeup["user_id"] == "owner"
    assert wakeup["workspace_name"] == "owner"
    assert wakeup["user_display_name"] == "Bjoern"
    assert wakeup["role"] == "owner"
    assert wakeup["context_channel"] == "jarvisx-electron"
    assert wakeup["domain"] == "chat"


def test_tool_schedule_baerer_peak_varsel_naar_den_lander_i_vinduet(monkeypatch):
    """Peak-værnet skal sidde på BOOKING-VEJEN, ikke kun i hjælperen (7/10-2026).

    Hjælperen alene beviser intet: en funktion der virker og aldrig bliver kaldt
    er husets dyreste fejlform. Denne test går gennem exec-funktionen og beviser
    at svaret fra et rigtigt booking-forsøg bærer varslet.
    """
    from core.identity.workspace_context import reset_context, set_context

    monkeypatch.setattr(sw, "_load", lambda: [])
    monkeypatch.setattr(sw, "_save", lambda r: None)
    # Onsdag 06:00 UTC = 08:00 dansk — inde i dagvinduet (06-10 UTC).
    peak_tid = "2026-10-07T06:00:00+00:00"
    monkeypatch.setattr(
        sw, "schedule_self_wakeup",
        lambda **kw: {"status": "ok",
                      "wakeup": {"wakeup_id": "w1", "fire_at": peak_tid}},
    )
    token = set_context(
        workspace_name="bjorn",
        user_id="owner-123",
        user_display_name="Bjoern",
        role="owner",
        channel="jarvisx-electron",
        session_id="chat-origin",
    )
    try:
        result = sw._exec_schedule_self_wakeup({"delay_seconds": 120, "prompt": "x"})
    finally:
        reset_context(token)

    assert result["status"] == "ok"
    assert "peak_varsel" in result, "bookingen landede i vinduet — det skal stå i svaret"
    assert "MYLDRETIDEN" in result["peak_varsel"]


def test_tool_schedule_er_tav_naar_den_lander_i_off_peak(monkeypatch):
    """Modprøven: uden for vinduet skal svaret være som før — intet nyt felt."""
    from core.identity.workspace_context import reset_context, set_context

    monkeypatch.setattr(sw, "_load", lambda: [])
    monkeypatch.setattr(sw, "_save", lambda r: None)
    # Onsdag 14:00 UTC = 16:00 dansk — mellem de to vinduer.
    fri_tid = "2026-10-07T14:00:00+00:00"
    monkeypatch.setattr(
        sw, "schedule_self_wakeup",
        lambda **kw: {"status": "ok",
                      "wakeup": {"wakeup_id": "w2", "fire_at": fri_tid}},
    )
    token = set_context(
        workspace_name="bjorn",
        user_id="owner-123",
        user_display_name="Bjoern",
        role="owner",
        channel="jarvisx-electron",
        session_id="chat-origin",
    )
    try:
        result = sw._exec_schedule_self_wakeup({"delay_seconds": 120, "prompt": "x"})
    finally:
        reset_context(token)

    assert result["status"] == "ok"
    assert "peak_varsel" not in result


def test_max_pending_limit(monkeypatch, ctx):
    """Loftet paa 20 ventende staar stadig — og beskeden siger HVORFOR.

    Rettet 8/11-2026: teksten er nu «ventende vækninger … loftet er 20», fordi
    loftet ikke længere evakuere nogen (se testen nedenfor).
    """
    state = [{"wakeup_id": f"w{i}", "status": "pending"} for i in range(20)]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: None)
    result = sw.schedule_self_wakeup(delay_seconds=120, prompt="x")
    assert result["status"] == "error"
    assert "loftet er 20" in result["error"]
    assert result["pending"] == 20


def test_ventende_falder_ALDRIG_ud_automatisk(monkeypatch, ctx):
    """Bjørn 8/11-2026: «De må kun falde ud hvis de er markeret færdige».

    Min første version evakuerede den ældste VENTENDE for at gøre plads. Det
    smed levende arbejde væk: en paamindelse der forsvinder i stilhed opdager
    man foerst naar den ikke fyrer — og saa er fristen maaske passeret.
    """
    state = [{"wakeup_id": f"w{i}", "status": "pending",
              "scheduled_at": f"2026-11-08T10:{i:02d}:00+00:00",
              "fire_at": f"2026-11-08T11:{i:02d}:00+00:00",
              "prompt": f"p{i}"} for i in range(20)]
    skrevet: list = []
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: skrevet.extend(r))
    result = sw.schedule_self_wakeup(delay_seconds=120, prompt="ny")

    assert result["status"] == "error"
    assert not skrevet, "der blev skrevet til lageret — en ventende blev fjernet"
    assert all(r["status"] == "pending" for r in state), "en ventende blev annulleret"


def test_ringen_toemmes_af_FAERDIGE_poster(monkeypatch, ctx):
    """Ringen er drevet af faerdiggoerelse: færdige poster optager ingen plads.

    Tyve poster i lageret, men kun tre ventende — der ER plads til en ny, fordi
    de sytten forbrugte allerede har givet deres plads videre.
    """
    poster = ([{"wakeup_id": f"p{i}", "status": "pending",
                "fire_at": f"2026-11-08T11:{i:02d}:00+00:00", "prompt": f"p{i}"}
               for i in range(3)]
              + [{"wakeup_id": f"c{i}", "status": "consumed"} for i in range(17)])
    monkeypatch.setattr(sw, "_load", lambda: list(poster))
    monkeypatch.setattr(sw, "_save", lambda r: None)
    res = sw.schedule_self_wakeup(delay_seconds=120, prompt="ny")
    assert res["status"] == "ok"


# ── Dublet-tjek (8/11-2026) ────────────────────────────────────────────────
#
# Bjoern: «dine bookninger uanset hvad det er kraever du eller systemet laeser
# de eksisterende foerst saa du ikk ender med dobbelt bookninger». Den konkrete
# anledning: to opfoelgninger til samme dato, 17 minutter fra hinanden.

def test_dublet_bookes_ikke_to_gange(monkeypatch, ctx):
    """Samme indhold til nogenlunde samme tid er ÉN booking."""
    # rev3: dublet-tjekket ser kun poster i samme scope, så den eksisterende er
    # en ægte bundet booking i denne samtale.
    eksisterende = _rec("tjek deploy", delay=120)
    state = [eksisterende]
    skrevet: list = []
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: skrevet.extend(r))

    result = sw.schedule_self_wakeup(delay_seconds=120, prompt="TJEK: deploy!")

    assert result["status"] == "ok"
    assert result["deduplicated"] is True
    assert result["wakeup"]["wakeup_id"] == eksisterende["wakeup_id"]
    assert not skrevet, "der blev booket en dublet"


def test_samme_indhold_paa_en_ANDEN_tid_er_ikke_en_dublet(monkeypatch, ctx):
    """Modprøven: to bevidste kontrolpunkter med samme tekst skal BEGGE bookes.

    Vinduet er 60 minutter. Her ligger den eksisterende tre timer ude, saa det
    er to forskellige kontroller — ikke en dublet.
    """
    state = [_rec("tjek deploy", delay=3 * 3600)]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: None)

    result = sw.schedule_self_wakeup(delay_seconds=120, prompt="tjek deploy")

    assert result["status"] == "ok"
    assert "deduplicated" not in result


def test_due_wakeups_marks_fired(monkeypatch):
    past = (datetime.now(UTC) - timedelta(seconds=10)).isoformat()
    future = (datetime.now(UTC) + timedelta(seconds=300)).isoformat()
    state = [
        {"wakeup_id": "w1", "status": "pending", "fire_at": past, "prompt": "p1", "reason": "r1"},
        {"wakeup_id": "w2", "status": "pending", "fire_at": future, "prompt": "p2", "reason": ""},
    ]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    due = sw.due_wakeups()
    ids = [r["wakeup_id"] for r in due]
    assert "w1" in ids
    assert "w2" not in ids
    # w1 should now be marked fired in state
    w1 = next(r for r in state if r["wakeup_id"] == "w1")
    assert w1["status"] == "fired"


def test_mark_consumed(monkeypatch, ctx):
    state = [_rec("p", status="fired")]
    wid = state[0]["wakeup_id"]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    result = sw.mark_wakeup_consumed(wid)
    assert result["status"] == "ok"
    assert state[0]["status"] == "consumed"


def test_cancel_pending(monkeypatch, ctx):
    state = [_rec("p")]
    wid = state[0]["wakeup_id"]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    result = sw.cancel_wakeup(wid)
    assert result["status"] == "ok"
    assert state[0]["status"] == "cancelled"


def test_cancel_fired_fails(monkeypatch):
    state = [{"wakeup_id": "w1", "status": "fired"}]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: None)
    result = sw.cancel_wakeup("w1")
    assert result["status"] == "error"


def test_section_returns_none_when_no_fired(monkeypatch):
    monkeypatch.setattr(sw, "due_wakeups", lambda **kw: [])
    assert sw.self_wakeup_section() is None


def test_cleanup_removes_old_consumed(monkeypatch):
    now = datetime.now(UTC)
    old = (now - timedelta(hours=200)).isoformat()  # > 7 dage
    fresh = (now - timedelta(hours=24)).isoformat()  # < 7 dage
    state = [
        {"wakeup_id": "w1", "status": "consumed", "consumed_at": old, "prompt": "old"},
        {"wakeup_id": "w2", "status": "consumed", "consumed_at": fresh, "prompt": "fresh"},
        {"wakeup_id": "w3", "status": "pending", "fire_at": (now + timedelta(hours=1)).isoformat(), "prompt": "future"},
    ]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    result = sw.cleanup_old_wakeups()
    assert result["removed"] == 1  # kun w1 (gammel consumed)
    assert result["remaining"] == 2
    ids = [r["wakeup_id"] for r in state]
    assert "w1" not in ids
    assert "w2" in ids
    assert "w3" in ids


def test_cleanup_removes_old_cancelled(monkeypatch):
    now = datetime.now(UTC)
    state = [
        {"wakeup_id": "w1", "status": "cancelled", "scheduled_at": (now - timedelta(hours=200)).isoformat(), "prompt": "old"},
        {"wakeup_id": "w2", "status": "cancelled", "scheduled_at": (now - timedelta(hours=24)).isoformat(), "prompt": "fresh"},
    ]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    result = sw.cleanup_old_wakeups()
    assert result["removed"] == 1  # kun w1
    assert result["remaining"] == 1
    assert state[0]["wakeup_id"] == "w2"


def test_cleanup_removes_stale_fired(monkeypatch):
    now = datetime.now(UTC)
    state = [
        {"wakeup_id": "w1", "status": "fired", "fired_at": (now - timedelta(hours=48)).isoformat(), "prompt": "stale", "consumed_at": None},
        {"wakeup_id": "w2", "status": "fired", "fired_at": (now - timedelta(hours=2)).isoformat(), "prompt": "recent", "consumed_at": None},
    ]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    result = sw.cleanup_old_wakeups()
    assert result["removed"] == 1  # kun w1 (stale > 24h)
    assert result["remaining"] == 1
    assert state[0]["wakeup_id"] == "w2"


def test_cleanup_noop_when_nothing_old(monkeypatch):
    now = datetime.now(UTC)
    state = [
        {"wakeup_id": "w1", "status": "consumed", "consumed_at": (now - timedelta(hours=2)).isoformat(), "prompt": "recent"},
        {"wakeup_id": "w2", "status": "fired", "fired_at": (now - timedelta(hours=2)).isoformat(), "prompt": "recent", "consumed_at": None},
        {"wakeup_id": "w3", "status": "pending", "fire_at": (now + timedelta(hours=1)).isoformat(), "prompt": "future"},
    ]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    result = sw.cleanup_old_wakeups()
    assert result["removed"] == 0
    assert result["remaining"] == 3


def test_section_lists_fired_wakeups(monkeypatch, ctx):
    rec = _rec("Tjek om brugeren er klar", status="fired", reason="follow-up")
    monkeypatch.setattr(sw, "due_wakeups", lambda **kw: [rec])
    section = sw.self_wakeup_section()
    assert section is not None
    assert "Tjek om brugeren er klar" in section
    assert "follow-up" in section


# ── Vækningen hører til ÉN samtale (målt 16/10-2026) ─────────────────────


@contextmanager
def _i_samtale(sid: str):
    """Sæt den aktuelle samtale for blokken — og ryd op bagefter."""
    from core.identity import workspace_context as ws

    tok = ws.set_session_id(sid)
    try:
        yield
    finally:
        ws._current_state.reset(tok)


def _sektion(monkeypatch, records: list[dict]) -> str | None:
    monkeypatch.setattr(sw, "due_wakeups", lambda **kw: records)
    return sw.self_wakeup_section()


def test_sektionen_skjuler_vaekninger_fra_en_ANDEN_samtale(monkeypatch, ctx):
    """Målt 16/10-2026: `wake-0352149b73` pegede på `chat-f6b595cd…`, men
    dukkede op i awareness i en ANDEN samtale — og svaret landede dér. Bjørn:
    «du kom ikk tilbage?», mens arbejdet var gjort et andet sted.

    En vækning der peger på en fremmed samtale må ikke vises her: dens svar
    hører hjemme der nogen venter, og awareness her ville flytte det væk.
    """
    from core.identity.workspace_context import reset_context, set_context

    # Vækningen er booket i chat-fanen; vi læser fra code-fanen (ctx.code).
    t = set_context(workspace_name="owner", user_id="owner", role="owner",
                    session_id=ctx.chat)
    try:
        rec = _rec("tjek CI", status="fired")
    finally:
        reset_context(t)
    assert rec["session_id"] == ctx.chat
    assert _sektion(monkeypatch, [rec]) is None


def test_sektionen_viser_vaekningen_i_sit_eget_hjem(monkeypatch, ctx):
    """Samme vækning, men i den samtale den peger på — der SKAL den vises."""
    rec = _rec("tjek CI", status="fired")
    assert rec["session_id"] == ctx.code
    sektion = _sektion(monkeypatch, [rec])
    assert sektion is not None
    assert "tjek CI" in sektion


def test_hjemloes_vaekning_vises_i_enhver_samtale(monkeypatch, ctx):
    """rev3 ÆNDRET: en vækning uden binding/`session_id` har intet hjem og
    vises IKKE — den gamle «vis den overalt» er væk. Kontrakten er nu at en
    post uden uforanderlig binding aldrig matcher et scope (`record_matches_scope`
    kræver en gyldig `m1_binding`), så den kan ikke lække ind i en fremmed fane.
    """
    rec = [{"wakeup_id": "w1", "status": "fired", "prompt": "hjemloes"}]
    assert _sektion(monkeypatch, rec) is None


def test_ukendt_samtale_viser_ALT(monkeypatch, ctx):
    """rev3 ÆNDRET: kan hjemmet ikke afgøres (`""`, fx et heartbeat-tick), viser
    sektionen NUL — ikke alt. `capture_current_scope_strict` gætter ikke, så uden
    en autentificeret session er der intet scope at matche mod.
    """
    rec = _rec("x", status="fired")
    with _i_samtale(""):
        assert _sektion(monkeypatch, [rec]) is None


# ── Sjette fejl: kilden kan være terminal på en måde lukkeren ikke genkendte ──

def _komplet(wakeup_id: str, status: str) -> dict:
    """En record med de felter `schedule_self_wakeup` selv skriver.

    Uden dem måler testen sin egen mangel på felter i stedet for sit emne.
    """
    return {
        "wakeup_id": wakeup_id, "status": status, "prompt": "p", "reason": "",
        "extra": None, "scheduled_at": "2026-10-04T06:17:50+00:00",
        "fire_at": "2026-10-04T06:27:50+00:00", "delay_seconds": 600,
        "fired_at": None, "consumed_at": "2026-10-04T06:25:28+00:00",
        "channel": "app", "session_id": None, "user_id": "bjorn",
        "workspace_name": None, "user_display_name": None, "role": None,
        "context_channel": None,
    }


def test_mark_consumed_paa_en_ALLEREDE_consumed_er_idempotent(monkeypatch, ctx):
    """At kvittere en allerede kvitteret vækning er en NO-OP, ikke en fejl.

    Målt live 4/10-2026: `inbox_done(wake-558ac30db3)` svarede «wakeup
    status=consumed, can't consume» — og den durable række stod stadig
    `aaben` med `kraever_handling=1`, så den gatede permanent. Posten kunne
    ikke lukkes med det værktøj der findes til at lukke den.

    `_luk_kilden` i inbox_state accepterer ALLEREDE svaret «already» som
    succes. Det er kilden her der aldrig svarede det.
    """
    state = [_rec("p", status="consumed", consumed_at="2026-10-04T06:25:28+00:00")]
    wid = state[0]["wakeup_id"]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    result = sw.mark_wakeup_consumed(wid)
    assert result["status"] == "already", f"en kvitteret vaekning blev en fejl: {result}"
    assert state[0]["status"] == "consumed", "en no-op aendrede tilstanden"


def test_mark_consumed_paa_en_CANCELLED_er_idempotent(monkeypatch, ctx):
    """Samme form, anden terminal tilstand.

    `cancel_wakeup` lukker vækningen, ikke dens durable række — målt
    4/10-2026 på `wake-99ac19041a`, hvor posten stod åben efter annulleringen.
    """
    state = [_rec("p", status="cancelled")]
    wid = state[0]["wakeup_id"]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: None)
    result = sw.mark_wakeup_consumed(wid)
    assert result["status"] == "already", f"en annulleret vaekning blev en fejl: {result}"


def test_mark_consumed_paa_en_UKENDT_tilstand_er_STADIG_en_fejl(monkeypatch, ctx):
    """Modprøven. Rettelsen må ikke gøre kvitteringen blind.

    En tilstand vi ikke kender er ikke det samme som en terminal tilstand —
    og en post man ikke kan afgøre er værre end ingen post.
    """
    state = [_rec("p", status="noget-nyt")]
    wid = state[0]["wakeup_id"]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: None)
    assert sw.mark_wakeup_consumed(wid)["status"] == "error"


# ── Kaede-loftet (5/10-2026) ────────────────────────────────────────────────
#
# Bjoern: «Hvorfor for jeg 3 til 5 beskeder på et svar??» Hver kvitteret
# vaekning bookede en ny. `_MAX_PENDING` kunne ikke se det: en kaede forbruger
# hvert led foer den booker det naeste, saa de ventende er altid 0 eller 1.
# Maalt i `self_wakeups.json`: 140 poster, 116 consumed, NUL ventende.

def _poster(n: int, *, sid: str | None = None, status: str = "consumed",
            timer_siden: float = 1.0) -> list[dict]:
    """`n` ÆGTE bundne bookinger i `sid` (default: den aktuelle samtale)."""
    stamp = (datetime.now(UTC) - timedelta(hours=timer_siden)).isoformat()
    out = []
    for i in range(n):
        r = _rec(f"kæde-led {i}", status=status, scheduled_at=stamp)
        if sid is not None:
            assert r["session_id"] == sid
        out.append(r)
    return out


def test_kaede_loftet_AFVISER_ved_graensen(monkeypatch, ctx):
    """Den test hooken kraever: vagten skal ses afvise."""
    poster = _poster(sw._MAX_PR_SAMTALE_PR_DOEGN, sid=ctx.code)
    monkeypatch.setattr(sw, "_load", lambda: list(poster))
    monkeypatch.setattr(sw, "_save", lambda r: None)
    res = sw.schedule_self_wakeup(delay_seconds=900, prompt="tjek igen")
    assert res["status"] == "error"
    assert "chain" in res["error"]
    assert res["bookinger_seneste_doegn"] == sw._MAX_PR_SAMTALE_PR_DOEGN


def test_loftet_taeller_FORBRUGTE_med(monkeypatch, ctx):
    """Det er hele pointen — og praecis det `_MAX_PENDING` ikke kunne.

    Nul ventende, tyve forbrugte: den gamle vagt ville slippe det igennem.
    """
    poster = _poster(sw._MAX_PR_SAMTALE_PR_DOEGN, status="consumed")
    assert not [p for p in poster if p["status"] == "pending"]
    monkeypatch.setattr(sw, "_load", lambda: poster)
    monkeypatch.setattr(sw, "_save", lambda r: None)
    res = sw.schedule_self_wakeup(delay_seconds=900, prompt="x")
    assert res["status"] == "error", "forbrugte led ER kaeden"


def test_loftet_er_pr_samtale(monkeypatch, ctx):
    """En anden samtale maa ikke blokeres af denne samtales kaede."""
    from core.identity.workspace_context import reset_context, set_context

    poster = _poster(sw._MAX_PR_SAMTALE_PR_DOEGN)  # alle i code-samtalen
    monkeypatch.setattr(sw, "_load", lambda: list(poster))
    monkeypatch.setattr(sw, "_save", lambda r: None)
    # rev3: «den anden samtale» er en ægte chat-fane (kontekstens session),
    # ikke en frit angivet streng.
    t = set_context(workspace_name="owner", user_id="owner", role="owner",
                    session_id=ctx.chat)
    try:
        res = sw.schedule_self_wakeup(delay_seconds=900, prompt="x")
    finally:
        reset_context(t)
    assert res["status"] == "ok"


def test_poster_aeldre_end_et_doegn_taeller_ikke(monkeypatch, ctx):
    """Vinduet ruller. 25 timer gamle led er ikke en aktiv kaede."""
    poster = _poster(sw._MAX_PR_SAMTALE_PR_DOEGN * 2, timer_siden=25.0)
    monkeypatch.setattr(sw, "_load", lambda: list(poster))
    monkeypatch.setattr(sw, "_save", lambda r: None)
    res = sw.schedule_self_wakeup(delay_seconds=900, prompt="x")
    assert res["status"] == "ok"


def test_uden_samtale_blokerer_loftet_ikke(monkeypatch, ctx):
    """rev3 ÆNDRET: en vækning uden session kan ikke længere bookes overhovedet
    (ingen auto-oprettet/«seneste» samtale) — den afvises med en årsag. Og
    optællingen for en tom samtale er stadig 0, så den kan aldrig ramme loftet.
    """
    from core.identity.workspace_context import reset_context, set_context

    poster = _poster(sw._MAX_PR_SAMTALE_PR_DOEGN)
    assert sw.bookinger_seneste_doegn(poster, "") == 0
    monkeypatch.setattr(sw, "_load", lambda: list(poster))
    monkeypatch.setattr(sw, "_save", lambda r: None)
    t = set_context(workspace_name="owner", user_id="owner", role="owner", session_id="")
    try:
        res = sw.schedule_self_wakeup(delay_seconds=900, prompt="x")
    finally:
        reset_context(t)
    assert res["status"] == "error"
    assert "bookinger_seneste_doegn" not in res, "afvist af kontekst, ikke af kæde-loftet"


def test_svaret_baerer_taellingen_saa_han_ser_den(monkeypatch, ctx):
    """Tallet skal staa i SVARET, ikke kun i afvisningen — beslutningen om et
    led mere tages naar han booker, ikke naar loftet rammer."""
    state = _poster(3)
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: None)
    res = sw.schedule_self_wakeup(delay_seconds=900, prompt="x")
    assert res["status"] == "ok"
    assert res["bookinger_seneste_doegn"] == 4, "de tre plus denne"
    assert res["loft_pr_samtale_pr_doegn"] == sw._MAX_PR_SAMTALE_PR_DOEGN


def test_taelleren_ignorerer_uparselige_tidsstempler(monkeypatch, ctx):
    """En raekke med skraldet tidsstempel maa hverken taelle med eller kaste."""
    poster = _poster(2) + [{"wakeup_id": "x", "session_id": ctx.code,
                            "status": "consumed", "scheduled_at": "ikke-en-dato"}]
    assert sw.bookinger_seneste_doegn(poster, ctx.code) == 2


def test_vinduet_kan_ankres_saa_vagten_kan_afspilles():
    """Uden et anker svarer en afspilning mod historikken ALTID «nul afvist».

    Posterne nedenfor er 40 dage gamle. Maalt fra nu er de uden for vinduet;
    maalt fra deres egen tid er de en kaede paa tre.
    """
    da = datetime.now(UTC) - timedelta(days=40)
    poster = [{"wakeup_id": f"w{i}", "session_id": "chat-A", "status": "consumed",
               "scheduled_at": (da + timedelta(hours=i)).isoformat()} for i in range(3)]
    assert sw.bookinger_seneste_doegn(poster, "chat-A") == 0
    assert sw.bookinger_seneste_doegn(poster, "chat-A", nu=da + timedelta(hours=3)) == 3


# ── Laasen om lageret (17/10-2026) ─────────────────────────────────────────
#
# Maalt forud for fixet: `wake-cf45dfee74` fandtes 11 gange i `events` —
# scheduled, registreret i indbakken, gatede et vaerktoej — og NUL gange i
# `self_wakeups.json`. Syv skrivesteder gjorde alle `_load()` -> mutér ->
# `_save()`, og hver `_save()` skriver HELE filen. `jarvis-api` og
# `jarvis-runtime` deler den, saa den ene skrev sin gamle liste tilbage over
# den andens. Dispatcheren gjorde vinduet ekstra bredt: den holdt et snapshot
# gennem hele loekken, der starter autonome runs, og gemte til sidst.


def _laase_observatoer(monkeypatch):
    """Registrer om `_load` blev kaldt INDE i laasen."""
    tilstand: dict = {"inde": False, "kald": [], "records": []}

    @contextmanager
    def _fake_laas(_navn):
        tilstand["inde"] = True
        try:
            yield
        finally:
            tilstand["inde"] = False

    monkeypatch.setattr(sw, "med_laas", _fake_laas)
    monkeypatch.setattr(sw, "er_ulaesbar", lambda _navn: False)

    def _load():
        tilstand["kald"].append(tilstand["inde"])
        return list(tilstand["records"])

    monkeypatch.setattr(sw, "_load", _load)
    monkeypatch.setattr(sw, "_save", lambda r: None)
    return tilstand


def test_alle_skrivestier_laeser_inde_i_laasen(monkeypatch, ctx):
    """Laasen skal ligge om LAESNINGEN — ikke kun om skrivningen.

    Blev der laest udenfor, ville to processer laese samme liste, og den sidste
    gemning vinde. Det er praecis det tab der blev maalt.
    """
    # rev3: scopede skrivestier kræver ægte bundne poster (`_rec`), bygget FØR
    # observatøren sættes op.
    fyret = _rec("p", status="fired")
    ventende = _rec("p", status="pending")
    obs = _laase_observatoer(monkeypatch)
    # rev3: efter at booking-skrivningen er sluppet registrerer `schedule` posten
    # i den kanoniske indbakke, og den vej slår posten op med en ren læsning
    # UDEN for laasen (`self_wakeup_inbox_adapter` ~l.1151, ingen skrivning
    # bygger på den). Den ville forskyde «sidste læsning»-antagelsen nedenfor,
    # så registreringen stubbes: testen måler SKRIVE-stierne.
    import core.services.self_wakeup_inbox_adapter as adapter
    monkeypatch.setattr(adapter, "register_self_wakeup_occurrence", lambda rec: {})
    forfaldne = [{"wakeup_id": "w1", "status": "pending",
                  "fire_at": "2020-01-01T00:00:00+00:00"}]
    tilfaelde = [
        ("schedule", lambda: sw.schedule_self_wakeup(delay_seconds=60, prompt="x"), []),
        ("due", lambda: sw.due_wakeups(), forfaldne),
        ("consumed", lambda: sw.mark_wakeup_consumed(fyret["wakeup_id"]), [fyret]),
        ("cancel", lambda: sw.cancel_wakeup(ventende["wakeup_id"]), [ventende]),
        ("extra", lambda: sw.add_wakeup_extra(ventende["wakeup_id"], "til"), [ventende]),
        ("cleanup", lambda: sw.cleanup_old_wakeups(), []),
        # rev3: `dispatched=True` afvises uden at røre lageret (kun M1-livscyklussen
        # må committe accept) — skip-stien er den der stadig skriver.
        ("marker", lambda: sw.marker_dispatch("w1", dispatched=False, skip_reason="t"),
         [{"wakeup_id": "w1", "status": "fired"}]),
    ]
    for navn, kald, records in tilfaelde:
        obs["records"] = records
        obs["kald"].clear()
        kald()
        assert obs["kald"], f"{navn}: _load blev slet ikke kaldt"
        # Den SIDSTE laesning er den der foeder skrivningen, og den skal ligge
        # inde i laasen. `due_wakeups` maa gerne kigge laasefrit FOERST: det er
        # saadan den undgaar at tage en skrive-laas paa hver prompt-bygning.
        assert obs["kald"][-1] is True, (
            f"{navn}: skrive-laesningen laa UDEN FOR laasen — {obs['kald']}"
        )


def test_to_samtidige_skrivere_taber_ikke_hinanden(monkeypatch, tmp_path, ctx):
    """Det oprindelige tab, reproduceret: to skrivere, samme fil.

    Uden laasen laeser begge traade den samme liste, og den sidste gemning
    vinder — den andens post er vaek. Fjernes `med_laas` fra
    `schedule_self_wakeup`, fejler denne test.
    """
    import threading
    import time

    import core.runtime.state_store as ss

    monkeypatch.setattr(ss, "_STATE_DIR", tmp_path)
    ægte_load = sw._load

    def _langsom_load():
        data = ægte_load()
        time.sleep(0.05)  # vinduet hvor den anden traad naar at laese det samme
        return data

    monkeypatch.setattr(sw, "_load", _langsom_load)

    def _book(sid):
        # contextvars følger ikke med ind i en ny tråd: hver skriver får sin
        # egen autentificerede kontekst (samme ejer, to forskellige samtaler).
        from core.identity.workspace_context import reset_context, set_context
        t = set_context(workspace_name="owner", user_id="owner", role="owner",
                        session_id=sid)
        try:
            sw.schedule_self_wakeup(delay_seconds=3600, prompt="x")
        finally:
            reset_context(t)

    traade = [threading.Thread(target=_book, args=(sid,)) for sid in (ctx.code, ctx.chat)]
    for t in traade:
        t.start()
    for t in traade:
        t.join()

    gemt = ss.load_json("self_wakeups", [])
    hjem = sorted(str(r.get("session_id")) for r in gemt)
    assert hjem == sorted([ctx.code, ctx.chat]), f"en booking forsvandt i kaploebet: {hjem}"


def test_marker_dispatch_overskriver_ikke_en_post_der_kom_til_imellem(monkeypatch, tmp_path):
    """Det BREDE tab: dispatcheren gemte hele sit snapshot tilbage til sidst.

    rev3: markeringen er nu skip-stien (`dispatched=False`); `dispatched=True`
    afvises (se testen nedenfor).
    """
    import core.runtime.state_store as ss

    monkeypatch.setattr(ss, "_STATE_DIR", tmp_path)
    ss.save_json("self_wakeups", [{"wakeup_id": "w1", "status": "fired", "prompt": "p"}])
    # Den anden proces booker en post mens dispatcheren arbejder.
    ss.save_json("self_wakeups", ss.load_json("self_wakeups", []) + [
        {"wakeup_id": "w2", "status": "pending", "prompt": "ny"},
    ])

    sw.marker_dispatch("w1", dispatched=False, skip_reason="test")

    poster = ss.load_json("self_wakeups", [])
    ids = [r.get("wakeup_id") for r in poster]
    assert ids == ["w1", "w2"], f"den anden proces' post blev overskrevet: {ids}"
    assert poster[0]["dispatch_skipped"] is True
    assert poster[0]["dispatch_skipped_reason"] == "test"


def test_marker_dispatch_afviser_dispatched_true_uden_m1_claim(monkeypatch, tmp_path):
    """rev3 NY KONTRAKT: `marker_dispatch(dispatched=True)` kan ikke længere
    markere en vækning leveret — M1-accept committes udelukkende af
    `source_event(post, 'accepted')` med et friskt durable claim."""
    import core.runtime.state_store as ss

    monkeypatch.setattr(ss, "_STATE_DIR", tmp_path)
    ss.save_json("self_wakeups", [{"wakeup_id": "w1", "status": "fired", "prompt": "p"}])

    svar = sw.marker_dispatch("w1", dispatched=True)

    assert svar["status"] == "error"
    assert svar["reason"] == "m1_claim_required"
    assert "dispatched" not in ss.load_json("self_wakeups", [])[0]


def test_marker_dispatch_roerer_ikke_en_allerede_lukket_vaekning(monkeypatch, tmp_path):
    """Et dispatch-flag paa en kvitteret vaekning ville modsige
    `consumed_without_dispatch`, som netop findes for at kunne sige
    «naaede aldrig frem»."""
    import core.runtime.state_store as ss

    monkeypatch.setattr(ss, "_STATE_DIR", tmp_path)
    ss.save_json("self_wakeups", [
        {"wakeup_id": "w1", "status": "consumed",
         "consumed_at": "2026-10-17T00:00:00+00:00"},
    ])

    svar = sw.marker_dispatch("w1", dispatched=False, skip_reason="test")

    assert svar["status"] == "no-op"
    post = ss.load_json("self_wakeups", [])[0]
    assert "dispatched" not in post
    assert "dispatch_skipped" not in post


def test_korrupt_lager_bliver_ikke_overskrevet_med_en_tom_liste(monkeypatch, tmp_path, ctx):
    """`load_json` svarer `[]` for baade «filen mangler» og «filen er korrupt».

    Skrev en skrive-sti den tomme liste tilbage, var posterne vaek — og der stod
    intet i svaret, for der var ingen fejl at se.
    """
    import core.runtime.state_store as ss

    monkeypatch.setattr(ss, "_STATE_DIR", tmp_path)
    raa = "{ ikke json"
    (tmp_path / "self_wakeups.json").write_text(raa, encoding="utf-8")

    svar = sw.schedule_self_wakeup(delay_seconds=60, prompt="x")

    assert svar["status"] == "error"
    assert "kan ikke laeses" in svar["error"]
    assert (tmp_path / "self_wakeups.json").read_text(encoding="utf-8") == raa


def test_er_ulaesbar_skelner_manglende_fra_korrupt(monkeypatch, tmp_path):
    import core.runtime.state_store as ss

    monkeypatch.setattr(ss, "_STATE_DIR", tmp_path)
    assert ss.er_ulaesbar("self_wakeups") is False          # findes ikke
    (tmp_path / "self_wakeups.json").write_text("[]", encoding="utf-8")
    assert ss.er_ulaesbar("self_wakeups") is False          # tom, men gyldig
    (tmp_path / "self_wakeups.json").write_text("{", encoding="utf-8")
    assert ss.er_ulaesbar("self_wakeups") is True           # korrupt


# ── KRONE-LOFTET (12/11-2026) ────────────────────────────────────────────────
# `_MAX_PR_SAMTALE_PR_DOEGN` tæller bookinger. Efter `4ee97b863` kører en
# vækning på samtalens model, så kvoten er ikke et loft over udgiften.


def test_booking_afvises_over_krone_loftet(monkeypatch, ctx):
    state: list = []
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    monkeypatch.setattr(
        sw, "_vaeknings_forbrug_sidste_doegn",
        lambda uid: {"usd": 2.10, "runs": 24, "usd_kendt": True},
    )

    svar = sw.schedule_self_wakeup(
        delay_seconds=120, prompt="x", session_id=ctx.code, user_id="owner",
    )

    assert svar["status"] == "error", svar
    assert svar["vaeknings_forbrug_usd"] == 2.1
    assert state == [], "en afvist booking maa ikke ligge i lageret"


def test_booking_over_varsel_gaar_igennem_men_logges(monkeypatch, caplog, ctx):
    import logging

    state: list = []
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    monkeypatch.setattr(
        sw, "_vaeknings_forbrug_sidste_doegn",
        lambda uid: {"usd": 1.00, "runs": 12, "usd_kendt": True},
    )

    with caplog.at_level(logging.WARNING, logger=sw.logger.name):
        svar = sw.schedule_self_wakeup(
            delay_seconds=120, prompt="x", session_id=ctx.code, user_id="owner",
        )

    assert svar["status"] == "ok", svar
    assert any("varsel" in r.getMessage() for r in caplog.records), caplog.text


def test_laasefejl_paa_costs_afviser_IKKE_bookingen(monkeypatch):
    """Fail-open, målt gennem den RIGTIGE helper — ikke gennem en stub.

    Kan `costs` ikke læses, må en vækning ikke forsvinde: `usd_kendt=False` er
    «intet målt», ikke «nul forbrug». Samme princip som `8758cd4b1`.
    """
    from core.runtime import db_inbox

    def _braender(**kw):
        raise RuntimeError("db nede")

    monkeypatch.setattr(db_inbox, "vaeknings_forbrug_siden", _braender)

    r = sw._vaeknings_forbrug_sidste_doegn("bjorn")

    assert r["usd_kendt"] is False, r
    assert r["usd"] == 0.0
