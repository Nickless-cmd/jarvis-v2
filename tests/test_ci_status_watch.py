"""Tester for CI-vagtposten — hullet der blev lukket 3/10-2026.

Kernen er ikke at den kan læse en liste af kørsler. Det er to ting:

1. Den skal SKELNE mellem «der var ingen nye røde» og «vi kunne ikke se CI».
   En vagt der siger «alt fint» når API'et tier, er samme fejlklasse som
   `test_publish_scan` blev skrevet for at fange.

2. Den skal have en GRUNDLINJE. Der er historik her, i modsætning til
   baggrunds-shellene: et rødt run fra i går er ikke nyt. En vagtpost der
   råber op om 30 gamle fejl ved første kørsel bliver slukket igen.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest

from core.services import ci_status_watch as w


def _run(rid: str = "1", *, konklusion: str = "failure", status: str = "completed",
         oprettet: datetime | None = None, titel: str = "fix: et eller andet",
         sha: str = "3b10ee5caa6e76018809b0fcf46bd53f8da8398d") -> dict:  # pragma: allowlist secret
    return {
        "id": int(rid),
        "status": status,
        "conclusion": konklusion,
        "created_at": (oprettet or w._nu()).isoformat().replace("+00:00", "Z"),
        "display_title": titel,
        "head_sha": sha,
        "html_url": f"https://github.com/x/y/actions/runs/{rid}",
    }


@pytest.fixture
def isoleret_state(monkeypatch):
    """state_store i hukommelsen. Filen er delt mellem to processer i drift;
    i testen ville den bare lække mellem kørsler."""
    from core.runtime import state_store

    gemt: dict = {}
    monkeypatch.setattr(state_store, "load_json", lambda n, d: gemt.get(n, d))
    monkeypatch.setattr(state_store, "save_json", lambda n, d: gemt.__setitem__(n, d))

    @contextmanager
    def _laas(_navn):
        yield

    monkeypatch.setattr(state_store, "med_laas", _laas)
    return gemt


@pytest.fixture
def api(monkeypatch):
    """Stub for `_hent_runs` — holder svar og kast i hånden."""
    kasse: dict = {"runs": [], "kast": None}
    monkeypatch.setattr(w, "_hent_runs",
                        lambda: (_ for _ in ()).throw(kasse["kast"]) if kasse["kast"] else kasse["runs"])
    return kasse


@pytest.fixture
def followups(monkeypatch):
    """Stub for notification_bridge — samme skift som i
    `test_background_job_watch`: CI-alarmen gik foer til trigger-koeen, som
    aldrig toemmes, og gaar nu gennem den vej der faktisk leverer.

    OBS: `test_roed_koersel_giver_en_followup` laeser `followups[0]["reason"]`
    og skal skifte til `["source"]`;
    `test_trigger_der_returnerer_none_meldes_som_fejl` skal omskrives til at
    stubbe en leveringsfejl.
    """
    lagt: list = []
    from core.services import inbox_state

    def _registrer(*, bruger_id, kildetype, kilde_id, beskrivelse="", **_kw):
        lagt.append({"source": kildetype, "text": beskrivelse, "kilde_id": kilde_id})
        return {"status": "ok", "post": {"post_id": "ci-test"}}

    monkeypatch.setattr(inbox_state, "registrer_kilde", _registrer)
    monkeypatch.setattr(inbox_state, "laese_bruger", lambda: "bjorn")
    return lagt


# ── hvad tæller som rødt ────────────────────────────────────────────────


def test_groen_koersel_taelles_ikke(isoleret_state, api):
    api["runs"] = [_run(konklusion="success")]
    assert w.scan_roede() == []


def test_igangvaerende_koersel_er_ikke_roed(isoleret_state, api):
    """`status != completed` betyder «kører endnu», ikke «rød»."""
    api["runs"] = [_run(status="in_progress", konklusion=None)]
    assert w.scan_roede() == []


def test_afbrudt_koersel_alarmerer_ikke(isoleret_state, api):
    """`cancelled` er med vilje ikke en fejl — et afbrudt run kan være et
    bevidst valg, og en alarm der råber op om det bliver ignoreret."""
    api["runs"] = [_run(konklusion="cancelled")]
    assert w.scan_roede() == []


def test_roed_koersel_efter_grundlinjen_fanges(isoleret_state, api):
    """Grundlinjen er sat nu; et run oprettet om lidt er nyt."""
    w._grundlinje()
    api["runs"] = [_run(oprettet=w._nu() + timedelta(seconds=30))]
    nye = w.scan_roede()
    assert len(nye) == 1


def test_historisk_roed_koersel_tier(isoleret_state, api):
    """Det afgørende: 30 gamle fejl er ikke 30 nye. Vagten må ikke råbe op om
    historik ved første kørsel — så bliver den slukket igen."""
    w._grundlinje()
    api["runs"] = [_run(oprettet=w._nu() - timedelta(days=1))]
    assert w.scan_roede() == []


def test_samme_koersel_siges_kun_en_gang(isoleret_state, api):
    w._grundlinje()
    api["runs"] = [_run(oprettet=w._nu() + timedelta(seconds=30))]
    assert len(w.scan_roede()) == 1
    assert w.scan_roede() == []


def test_groenne_i_vinduet_huskes_ogsaa(isoleret_state, api):
    """Uden det ville et run vi allerede har vurderet blive vurderet igen hver
    gang — og et gammelt rødt run i vinduet kunne dukke op som «nyt»."""
    w._grundlinje()
    api["runs"] = [_run(rid="7", konklusion="success")]
    w.scan_roede()
    assert "7" in w._rapporterede()


def test_koerende_run_huskes_ikke_og_fanges_naar_det_bliver_roedt(isoleret_state, api):
    """Målt 9/12-2026: et run der blev set mens det kørte, blev husket som set.

    `sete` blev fyldt FØR `status != completed`-tjekket, så vagten tavsgjorde
    netop den fejl den findes for: ved næste scanning stod id'et i huske-listen,
    og `if rid in kendte: continue` sprang det over inden nogen så på status.
    Et run der bliver rødt bagefter må aldrig være usynligt.
    """
    w._grundlinje()
    oprettet = w._nu() + timedelta(seconds=30)
    api["runs"] = [_run(rid="9", status="in_progress", konklusion="", oprettet=oprettet)]
    assert w.scan_roede() == []
    assert "9" not in w._rapporterede(), "et kørende run må ikke huskes som set"

    # Samme run, nu afgjort rødt — det SKAL meldes.
    api["runs"] = [_run(rid="9", konklusion="failure", oprettet=oprettet)]
    nye = w.scan_roede()
    assert len(nye) == 1, "det røde run blev tavsgjort af en for tidlig huskning"
    assert w.scan_roede() == []


# ── tik: beskeden må kun komme når vi VED det ───────────────────────────


def test_roed_koersel_giver_en_followup(isoleret_state, api, followups):
    w._grundlinje()
    api["runs"] = [_run(oprettet=w._nu() + timedelta(seconds=30), titel="fix: mobile")]
    ud = w.tik()
    assert ud["status"] == "ok" and ud["nye"] == 1
    assert len(followups) == 1
    assert followups[0]["source"] == "ci_alarm"
    assert "fix: mobile" in followups[0]["text"]


def test_api_der_tier_giver_ingen_besked(isoleret_state, api, followups):
    """Det afgørende: et tysk API er ikke «CI er grøn». Vi ved det ikke — og så
    siger vi ingenting frem for at sige alt er fint."""
    w._grundlinje()
    api["kast"] = w.ApiUkendt("http_403")
    ud = w.tik()
    assert ud["status"] == "ukendt"
    assert followups == []


def test_blindhed_roerer_ikke_tidsstemplet(isoleret_state, api):
    """Ellers ville et rate-limit kunne udsætte næste forsøg med 4 minutter
    oveni den ventetid loftet selv giver."""
    w._grundlinje()
    api["kast"] = w.ApiUkendt("http_403")
    w.tik()
    from core.runtime import state_store
    assert state_store.load_json(w._GRUNDLINJE, {}).get("foerste_ved")  # grundlinjen står
    assert state_store.load_json(w._SIDSTE_TJEK, None) is None  # men vi målte ikke


def test_throttle_springer_andet_kald_over(isoleret_state, api, followups):
    api["runs"] = []
    assert w.tik()["status"] == "ok"
    andet = w.tik()
    assert andet["status"] == "skip" and andet["grund"] == "for-tidligt"


def test_levering_der_fejler_meldes_som_fejl(isoleret_state, api, monkeypatch):
    """`send_session_notification` kan svare uden at beskeden blev leveret.
    Uden `delivery_succeeded`-tjekket ville vi melde «sendt» om en alarm der
    ikke findes — og runnene er allerede markeret sete, saa den kom aldrig
    igen."""
    from core.services import inbox_state
    monkeypatch.setattr(inbox_state, "registrer_kilde",
                        lambda **kw: {"status": "error", "error": "skriv-fejlede"})
    monkeypatch.setattr(inbox_state, "laese_bruger", lambda: "bjorn")
    w._grundlinje()
    api["runs"] = [_run(oprettet=w._nu() + timedelta(seconds=30))]
    ud = w.tik()
    assert ud["status"] == "fejl"
    assert ud["grund"] == "levering-error"


# ── beskrivelsen ────────────────────────────────────────────────────────


def test_hent_runs_henter_baade_main_og_desk_release(monkeypatch):
    """Maalt 15/10-2026: vagten spurgte kun `?branch=main`, og desk-releasen
    koerer paa et TAG — saa 0.6.237's fejlede build var usynlig. Begge kilder
    skal hentes, og et run der optraeder i begge lister taelles kun én gang."""
    kaldte: list[str] = []

    def _stub(url: str):
        kaldte.append(url)
        if "desk-release" in url:
            return [_run(rid="2", konklusion="failure")]
        return [_run(rid="1", konklusion="success"), _run(rid="2", konklusion="failure")]

    monkeypatch.setattr(w, "_hent_url", _stub)
    runs = w._hent_runs()
    assert any("desk-release" in u for u in kaldte), kaldte
    assert any("branch=main" in u for u in kaldte), kaldte
    assert sorted(str(r["id"]) for r in runs) == ["1", "2"]


def test_beskrivelsen_viser_sha_konklusion_og_link():
    linje = w._beskriv(_run(rid="42", konklusion="failure", titel="fix: noget"))
    assert "3b10ee5ca" in linje
    assert "failure" in linje
    assert "fix: noget" in linje
    assert "runs/42" in linje


def test_beskrivelsen_klipper_lange_titler():
    linje = w._beskriv(_run(titel="x" * 400))
    assert len(linje) < 200
