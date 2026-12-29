"""Regnskabet skal kunne bære en dom — og sige fra når det ikke kan."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from core.services import decision_evidence as DE


# ---------------------------------------------------------------------------
# Porten — kernen i C3
# ---------------------------------------------------------------------------


def test_kept_uden_ydre_spor_bliver_unknown():
    """Junis fejl i én linje: modellen sagde kept, intet var sket, scoren steg."""
    assert DE.evidence_permits_verdict("kept", {"has_evidence": False}) == "unknown"


def test_partial_uden_ydre_spor_bliver_ogsaa_unknown():
    """partial giver 0.5 i gennemsnittet og løfter altså også scoren."""
    assert DE.evidence_permits_verdict("partial", {"has_evidence": False}) == "unknown"


def test_kept_med_ydre_spor_staar_ved_magt():
    ev = {"has_evidence": True, "summary": "Værktøjer kørt (2 kald): bash×2"}
    assert DE.evidence_permits_verdict("kept", ev, anchor="bash×2") == "kept"
    assert DE.evidence_permits_verdict("partial", ev, anchor="bash×2") == "partial"


def test_broken_uden_kanaler_bliver_unknown():
    """Et brud kræver at der findes en kanal at være tavs i.

    Målt 26/9-2026: `dec_6f312de09c` stod på 0,0 efter to domme der begge
    konstaterede at «ingen af loggenstrekkene» viste noget — på et regnskab der
    pr. konstruktion ikke kunne indeholde den slags spor. Tavshed i et tomt
    instrument er ikke et brud; det er et hul i målingen.
    """
    assert DE.evidence_permits_verdict("broken", {"has_evidence": False}) == "unknown"
    assert DE.evidence_permits_verdict("broken", {}) == "unknown"


def test_broken_med_en_kanal_staar_ved_magt():
    """Er der noget at være tavs i, ER tavsheden et udsagn."""
    assert DE.evidence_permits_verdict("broken", {"has_evidence": True}) == "broken"
    assert DE.evidence_permits_verdict(
        "broken", {"has_any_channel": True, "channels": {"words": True}},
    ) == "broken"


def test_broken_on_named_empty_channel_is_unknown():
    evidence = {"has_any_channel": True, "channels": {"tools": True, "words": False}}
    assert DE.evidence_permits_verdict("broken", evidence, channel="words") == "unknown"
    assert DE.evidence_permits_verdict("broken", evidence, channel="tools") == "broken"


def test_ukendt_dom_falder_tilbage_til_unknown():
    assert DE.evidence_permits_verdict("", {"has_evidence": True}) == "unknown"
    assert DE.evidence_permits_verdict("vrøvl", {"has_evidence": True}) == "vrøvl"


# ---------------------------------------------------------------------------
# Indsamlingen
# ---------------------------------------------------------------------------


def test_tomt_vindue_giver_intet_bevis(monkeypatch):
    _tomme_kanaler(monkeypatch)
    ud = DE.gather_evidence(since=datetime.now(UTC) - timedelta(hours=24))
    assert ud["has_evidence"] is False
    assert ud["has_any_channel"] is False
    assert ud["tool_calls_total"] == 0
    assert "Værktøjer kørt: ingen" in ud["summary"]
    assert "Commits: ingen" in ud["summary"]


def test_vaerktoejer_alene_er_nok_bevis(monkeypatch):
    monkeypatch.setattr(DE, "_tool_names_since", lambda s, u, **_k: {"bash": 3, "read_file": 1})
    monkeypatch.setattr(DE, "_commits_since", lambda s, u, **_k: [])
    ud = DE.gather_evidence(since=datetime.now(UTC) - timedelta(hours=6))
    assert ud["has_evidence"] is True
    assert ud["tool_calls_total"] == 4
    assert "bash×3" in ud["summary"]


def test_commits_alene_er_nok_bevis(monkeypatch):
    monkeypatch.setattr(DE, "_tool_names_since", lambda s, u, **_k: {})
    monkeypatch.setattr(DE, "_commits_since", lambda s, u, **_k: ["abc1234 fix: noget"])
    ud = DE.gather_evidence(since=datetime.now(UTC) - timedelta(hours=6))
    assert ud["has_evidence"] is True
    assert "abc1234" in ud["summary"]


def test_naive_tidsstempler_taales(monkeypatch):
    """Kalderen må ikke skulle huske tidszone for at få et regnskab."""
    monkeypatch.setattr(DE, "_tool_names_since", lambda s, u, **_k: {})
    monkeypatch.setattr(DE, "_commits_since", lambda s, u, **_k: [])
    ud = DE.gather_evidence(since=datetime(2026, 9, 5, 8, 0, 0))
    assert ud["window_hours"] >= 0


def test_indsamling_er_selvsikker_mod_doed_db(monkeypatch):
    """Kan DB'en ikke læses, er svaret 'ingen bevis' — ikke en exception."""
    def _sprang(*_a, **_k):
        raise RuntimeError("db nede")

    monkeypatch.setattr("core.runtime.db.connect", _sprang)
    monkeypatch.setattr(DE, "_commits_since", lambda s, u, **_k: [])
    ud = DE.gather_evidence(since=datetime.now(UTC) - timedelta(hours=1))
    assert ud["has_evidence"] is False


def test_kun_udfoerte_vaerktoejer_taeller():
    """tool.invoked alene beviser intet — et kald kan afvises af en gate."""
    assert "tool.completed" in DE._TOOL_EVENT_KINDS
    assert "tool.invoked" not in DE._TOOL_EVENT_KINDS


# ---------------------------------------------------------------------------
# Det indre instrument (26/9-2026) — de tre kanaler der gjorde det umålelige måleligt
# ---------------------------------------------------------------------------


def _tomme_kanaler(monkeypatch):
    """Hermetisk indsamling: ingen af de seks kanaler rører en rigtig DB.

    `messages` kom til 26/9-2026 og hører med her af samme grund som de andre:
    en kanal der ikke patches læser hvad der nu ligger i den DB testen kører
    mod. Den ægte beskyttelse mod prod er dog conftest'ens autouse-DB-shield —
    mutationstest 26/9 viste at testen består selv uden denne patch, fordi
    shield'en giver en frisk base. Patchen er altså konsistens og determinisme,
    ikke den sidste forsvarslinje; det står her så ingen tror den bærer mere,
    end den gør.
    """
    monkeypatch.setattr(DE, "_tool_names_since", lambda s, u, **_k: {})
    monkeypatch.setattr(DE, "_commits_since", lambda s, u, **_k: [])
    monkeypatch.setattr(DE, "_own_words_since", lambda s, u, *_a: {"count": 0, "samples": []})
    monkeypatch.setattr(
        DE, "_messages_since",
        lambda s, u, *_a: {"count": 0, "samples": [], "citat_hit_count": 0, "citat_hits": []},
    )
    monkeypatch.setattr(DE, "_signals_since", lambda s, u, **_k: {"count": 0, "items": []})
    monkeypatch.setattr(DE, "_inner_state_since", lambda s, u, **_k: {"count": 0, "samples": []})


def test_egne_ord_er_en_kanal(monkeypatch):
    """En beslutning om at SIGE noget kan kun måles i ord-kanalen.

    Det var hele fejlen: regnskabet indeholdt pr. konstruktion ikke et ord, så
    `dec_6f312de09c` («sig uroen højt») blev dømt på sin egen tavshed — 0,0
    efter to domme der begge savnede præcis det spor de ledte efter.
    """
    _tomme_kanaler(monkeypatch)
    monkeypatch.setattr(
        DE, "_own_words_since",
        lambda s, u, *_a: {"count": 3, "samples": ["jeg er urolig for det her"]},
    )
    ud = DE.gather_evidence(since=datetime.now(UTC) - timedelta(hours=6))
    assert ud["channels"]["words"] is True
    assert ud["has_evidence"] is False, "handling-kanalerne skal være urørte"
    assert ud["has_any_channel"] is True
    assert "jeg er urolig" in ud["summary"]


def test_beslutnings_signaler_er_en_kanal(monkeypatch):
    """Trigger-fyringen er den eneste kanal der kan svare på «indtraf den?»."""
    _tomme_kanaler(monkeypatch)
    monkeypatch.setattr(
        DE, "_signals_since",
        lambda s, u, **_k: {"count": 1, "items": [
            {"decision_id": "dec_x", "trigger_name": "loop_nudge_5_rounds", "at": "t"}]},
    )
    ud = DE.gather_evidence(since=datetime.now(UTC) - timedelta(hours=6))
    assert ud["channels"]["signals"] is True
    assert "dec_x via loop_nudge_5_rounds" in ud["summary"]


def test_indre_tilstand_er_en_kanal(monkeypatch):
    """Uden den kan en indre tilstand ikke skelnes fra at tie om den."""
    _tomme_kanaler(monkeypatch)
    monkeypatch.setattr(
        DE, "_inner_state_since",
        lambda s, u, **_k: {"count": 2, "samples": ["valens -0.7, urolig"]},
    )
    ud = DE.gather_evidence(since=datetime.now(UTC) - timedelta(hours=6))
    assert ud["channels"]["inner"] is True
    assert "valens -0.7" in ud["summary"]


def test_bjoerns_besked_er_en_kanal(monkeypatch):
    """En beslutning om at CITERE nogen kan ikke måles uden modpartens ord.

    `dec_9ddb5bc6f7df` («citér hans ord») stod på 0,30 efter 18 domme, hvoraf
    flere ordret klagede over at regnskabet manglede spor af at have citeret
    Bjørn — i et regnskab der pr. konstruktion ikke kunne indeholde ham. Uden
    kanalen kunne portens unknown-regel heller ikke bruges: der var ingen
    besked-kanal at være tavs i, så dommeren dømte på tools/commits.
    """
    _tomme_kanaler(monkeypatch)
    monkeypatch.setattr(
        DE, "_messages_since",
        lambda s, u, *_a: {
            "count": 1, "samples": ["Skær triggeren ned"],
            "citat_hit_count": 1, "citat_hits": ["Skær triggeren ned"],
        },
    )
    ud = DE.gather_evidence(since=datetime.now(UTC) - timedelta(hours=6))
    assert ud["channels"]["messages"] is True
    assert ud["has_evidence"] is False, "handling-kanalerne skal være urørte"
    assert ud["has_any_channel"] is True
    assert "Bjørns beskeder" in ud["summary"]
    assert "Citat-traf" in ud["summary"]


def test_citat_proben_fanger_et_aegte_citat():
    """Ren funktion: ordene står der — det er hvad proben måler, ikke mere."""
    assert DE._citat_traef(
        ["Skær triggeren ned — og lad eskalering erstatte revoke"],
        ["Jeg har skåret triggeren ned, og lad eskalering erstatte revoke er nu i koden."],
    )


def test_citat_proben_giver_ikke_falsk_hit_paa_kort_besked():
    """«ja» og «ok» kan ikke citeres meningsfuldt — et hit ville være støj."""
    assert DE._citat_traef(["ja"], ["ja, det gør jeg"]) == []
    assert DE._citat_traef(["ok tak"], ["ok tak, jeg kigger"]) == []


def test_citat_proben_uden_mine_svar_giver_ingen_traef():
    """Ingen svar i vinduet → ingen traf, uanset hvad Bjørn skrev."""
    assert DE._citat_traef(["Skær triggeren ned"], []) == []


def test_positiv_dom_paa_tom_kanal_er_ikke_en_dom():
    """Dommen skal navngive sin kanal — og kanalen skal have data."""
    ev = {
        "channels": {"tools": True, "commits": False, "words": False,
                     "signals": False, "inner": False},
        "has_evidence": True, "has_any_channel": True,
        "tools": {"bash": 2},
        "summary": "Værktøjer kørt (2 kald): bash×2",
    }
    assert DE.evidence_permits_verdict(
        "kept", ev, channel="tools", anchor="bash×2"
    ) == "kept"
    assert DE.evidence_permits_verdict("kept", ev, channel="words") == "unknown"
    assert DE.evidence_permits_verdict("partial", ev, channel="inner") == "unknown"


def test_foelelses_proben_loefter_det_kanalen_findes_for():
    """Kanalen skal kunne SVARE, ikke bare være til stede.

    ~150 af mine svar i et døgn gør «de nyeste fire» vilkårligt for netop den
    beslutning kanalen findes for: «sig uroen højt». Proben løfter de svar frem
    hvor der står noget om en indre tilstand.
    """
    uddrag = [
        "Jeg har rettet commit-attribution i hooken.",
        "Jeg er urolig for at jeg har efterladt noget uverificeret.",
        "Inspektionen er færdig, alt grønt.",
        "Jeg tog fejl om hvem der ejede commit'en.",
    ]
    traef = DE._foelelses_traef(uddrag)
    assert len(traef) == 2
    assert "urolig" in traef[0]
    assert "tog fejl" in traef[1]


def test_proben_rammer_ikke_teknisk_jargon():
    """En probe der fanger alt, fanger ingenting — den skal ikke lyve positivt."""
    assert DE._foelelses_traef([
        "Tests grønne, 73 passed.",
        "Commits pushet til origin, divergens 0 0.",
    ]) == []


def test_proben_soeger_i_den_fulde_tekst_ikke_i_visningen():
    """Regression, målt 26/9-2026: proben målte en kopi i stedet for kilden.

    Mine svar er 3.000–6.000 tegn, og da den først klippede til 200 tegn og
    derefter søgte, fandt den **0** ramte i et døgn hvor 11 svar indeholdt
    «tog fejl». Klipningen hører til visningen, ikke til målingen.
    """
    langt = ("Teknisk gennemgang af commit-attribution og hookens seks trailere. " * 20) \
        + "Og så tog fejl-erkendelsen: det var min commit, ikke codex'."
    assert len(langt) > DE._OWN_WORDS_CHARS, "forudsætning: teksten er længere end visningen"
    assert DE._foelelses_traef([langt]), (
        "proben søger i den klippede kopi — markøren står uden for visningen"
    )


def test_proben_viser_vinduet_omkring_markoeren():
    """Et spor der vises forkert er værre end intet spor — det ser ud som støj."""
    tekst = "A" * 1500 + " jeg er urolig for det her " + "B" * 1500
    uddrag = DE._foelelses_uddrag(tekst)
    assert "urolig" in uddrag, "citatet skal indeholde markøren, ikke svarets start"
    assert len(uddrag) < 400, "det skal være et uddrag, ikke hele svaret"


def test_kanal_funktionerne_er_selvsikre_mod_doed_db(monkeypatch):
    """Samme kontrakt som resten: fejler DB'en, er svaret tomt — ikke en exception."""
    def _sprang(*_a, **_k):
        raise RuntimeError("db nede")

    monkeypatch.setattr("core.runtime.db.connect", _sprang)
    nu = datetime.now(UTC)
    assert DE._own_words_since(nu, nu)["count"] == 0
    assert DE._messages_since(nu, nu)["count"] == 0
    assert DE._signals_since(nu, nu)["count"] == 0
    assert DE._inner_state_since(nu, nu)["count"] == 0


# ---------------------------------------------------------------------------
# Lækket — ord-kanalerne hentede på tværs af ALLE workspaces (26/9-2026)
# ---------------------------------------------------------------------------


def _to_workspaces_base():
    """En base med to brugeres samtaler — som den rigtige `chat_messages`."""
    import sqlite3
    from contextlib import contextmanager

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE chat_messages (id INTEGER PRIMARY KEY, role TEXT, "
        "content TEXT, created_at TEXT, workspace_name TEXT)"
    )
    # RELATIVT til nu, ikke et literal. Vagten blev skrevet 26/9-2026 kl. ~14
    # med `t = "2026-09-26T14:00:00+00:00"` og spørger på «den seneste time».
    # Den bestod i den time den blev skrevet i og har fejlet lige siden — en
    # rød vagt der måler ingenting er værre end ingen vagt, for den lærer
    # folk at se bort fra suiten. (Målt live på CT105: selve filteret VIRKER
    # — bjorn 200, michelle 1, tom workspace 0. Det var testen, ikke koden.)
    t = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    conn.executemany(
        "INSERT INTO chat_messages (role, content, created_at, workspace_name) "
        "VALUES (?,?,?,?)",
        [
            ("user", "Skær triggeren ned", t, "bjorn"),
            ("assistant", "Ja, det gør jeg", t, "bjorn"),
            ("user", "450g kylling inderfilet", t, "michelle"),
            ("assistant", "Her er tre bud", t, "michelle"),
            ("user", "Hej fra Lotte", t, "lotte"),
        ],
    )

    @contextmanager
    def _fake_connect():
        yield conn

    return _fake_connect


def test_fremmed_workspace_laekker_ikke_ind(monkeypatch):
    """LÆKKET 26/9-2026: ord-kanalerne hentede på tværs af alle workspaces.

    `chat_messages` rummer ALLE brugeres samtaler (målt: bjorn 3381, default
    1165, mikkel 231, public 75, michelle 54, lotte 43). Uden filter blandede
    regnskabet fire andre personers private beskeder ind i dommen — og
    review-prompten sender regnskabet videre til en ekstern LLM. Vagten her
    pinner at kun beslutningens egen workspace kommer med.
    """
    monkeypatch.setattr("core.runtime.db.connect", _to_workspaces_base())
    nu = datetime.now(UTC)
    ud = DE._messages_since(nu - timedelta(hours=1), nu, workspace="bjorn")
    assert ud["count"] == 1, "kun Bjørns besked må tælles"
    assert "kylling" not in " ".join(ud["samples"])
    assert "Lotte" not in " ".join(ud["samples"])

    egne = DE._own_words_since(nu - timedelta(hours=1), nu, workspace="bjorn")
    assert egne["count"] == 1, "kun mine svar i Bjørns workspace"
    assert "tre bud" not in " ".join(egne["samples"])


def test_ukendt_workspace_laeser_intet(monkeypatch):
    """Fail-closed: kan workspace ikke bestemmes, hentes INTET — aldrig «alt».

    Et tomt regnskab giver `unknown`. Det er altid bedre end en fremmeds ord.
    """
    monkeypatch.setattr("core.runtime.db.connect", _to_workspaces_base())
    nu = datetime.now(UTC)
    for tom in ("", "   "):
        assert DE._messages_since(nu - timedelta(hours=1), nu, workspace=tom)["count"] == 0
        assert DE._own_words_since(nu - timedelta(hours=1), nu, workspace=tom)["count"] == 0


def test_breach_praemissen_er_workspace_afgraenset(monkeypatch):
    """Samme læk i breach-dommeren: den hentede den allerseneste besked i HELE
    basen — også når den kom fra en anden brugers samtale."""
    from core.services import decision_enforcement as DE_

    monkeypatch.setattr("core.runtime.db.connect", _to_workspaces_base())
    assert DE_._seneste_bruger_besked(workspace="") == []
    ud = DE_._seneste_bruger_besked(workspace="bjorn")
    assert ud == ["Skær triggeren ned"], ud


# ---------------------------------------------------------------------------
# Anker-kravet (29/12-2026)
# ---------------------------------------------------------------------------

def test_kept_med_kanaldata_men_uden_anker_er_unknown():
    """En fyldt kanal er ikke et anker.

    Målt 29/12-2026: dec_3266ea0f49e6 blev oprettet 14:42:04 og reviewet
    14:50:04 med et 24-timers vindue. 10.487 kald og 65 commits fra FØR
    forpligtelsen blev brugt som bevis for at den blev holdt. Porten krævede
    kun at en kanal havde data.
    """
    ev = {
        "channels": {"tools": True, "words": False},
        "has_evidence": True, "has_any_channel": True,
        "signals_for_decision": 0,
        "summary": "Værktøjer kørt (10487 kald): bash×4213, run_code×3366",
    }
    assert DE.evidence_permits_verdict("kept", ev, channel="tools") == "unknown"
    assert DE.evidence_permits_verdict("partial", ev, channel="tools") == "unknown"


def test_kept_med_anker_i_regnskabet_staar():
    ev = {
        "channels": {"tools": True},
        "has_evidence": True, "has_any_channel": True,
        "signals_for_decision": 0,
        "tools": {"bash": 2, "read_file": 1},
        "summary": "Værktøjer kørt (3 kald): bash×2, read_file×1 · Commits: ingen",
    }
    assert DE.evidence_permits_verdict(
        "kept", ev, channel="tools", anchor="bash×2"
    ) == "kept"


def test_anker_fra_overskriften_taeller_ikke():
    """ChatGPTs modprøve (29/12-2026, PR #71): «kald» og «ingen» fra overskriften."""
    ev = {
        "channels": {"tools": True},
        "has_evidence": True, "has_any_channel": True,
        "signals_for_decision": 0, "decision_id": "decision-A",
        "tools": {"bash": 2},
        "summary": "Værktøjer kørt (2 kald): bash×2 · Commits (0): ingen",
    }
    for anker in ("kald", "ingen"):
        assert DE.evidence_permits_verdict(
            "kept", ev, channel="tools", anchor=anker
        ) == "unknown"
        assert DE.evidence_permits_verdict(
            "partial", ev, channel="tools", anchor=anker
        ) == "unknown"
    assert DE.evidence_permits_verdict(
        "kept", ev, channel="tools", anchor="bash×2"
    ) == "kept"


def test_kept_med_anker_der_ikke_findes_i_regnskabet_er_unknown():
    ev = {
        "channels": {"tools": True},
        "has_evidence": True, "has_any_channel": True,
        "signals_for_decision": 0,
        "summary": "Værktøjer kørt (3 kald): bash×2, read_file×1",
    }
    assert DE.evidence_permits_verdict(
        "kept", ev, channel="tools", anchor="git push origin main"
    ) == "unknown"


def test_signal_for_beslutningen_er_et_anker():
    ev = {
        "channels": {"signals": True},
        "has_evidence": False, "has_any_channel": True,
        "signals_for_decision": 1,
        "summary": "Beslutnings-signaler (1 fyringer): dec_x via trigger",
    }
    assert DE.evidence_permits_verdict("kept", ev, channel="signals") == "kept"


def test_gather_evidence_taeller_signaler_for_beslutningen(monkeypatch):
    _tomme_kanaler(monkeypatch)
    monkeypatch.setattr(
        DE, "_signals_since",
        lambda s, u, **_k: {"count": 2, "items": [
            {"decision_id": "dec_x", "trigger_name": "t1", "at": "x"},
            {"decision_id": "dec_y", "trigger_name": "t2", "at": "y"},
        ]},
    )
    ud = DE.gather_evidence(
        since=datetime.now(UTC) - timedelta(hours=1), decision_id="dec_x",
    )
    assert ud["signals_for_decision"] == 1
    assert ud["decision_id"] == "dec_x"


def test_scope_kraever_fuldt_vaerktoejsnavn():
    """ChatGPTs modprøve (29/12/2026, PR #71): scope ['bash'] må ikke godkende
    bash_session_run — hverken på navn eller på «navn×antal»-formen."""
    ev = {
        "channels": {"tools": True},
        "has_evidence": True, "has_any_channel": True,
        "signals_for_decision": 0,
        "tools": {"bash_session_run": 2},
        "summary": "Værktøjer kørt (2 kald): bash_session_run×2",
    }
    for anker in ("bash", "bash_session_run×2", "bash_session_run"):
        assert DE.evidence_permits_verdict(
            "kept", ev, channel="tools", anchor=anker, scope_tools=["bash"]
        ) == "unknown"
    assert DE.evidence_permits_verdict(
        "kept", ev, channel="tools", anchor="bash_session_run×2",
        scope_tools=["bash_session_run"],
    ) == "kept"
    ev_bash = dict(ev, tools={"bash": 2})
    assert DE.evidence_permits_verdict(
        "kept", ev_bash, channel="tools", anchor="bash×2", scope_tools=["bash"]
    ) == "kept"


def test_task_id_filtrerer_vaerktoejstal(tmp_path, monkeypatch):
    """Codex' modprøve (29/12-2026, PR #71): samme værktøj fra en anden opgave
    er ikke samme opgave — filtrér på beslutningens opgave-id før aggregering."""
    import json
    import sqlite3

    import core.runtime.db as db_mod

    sti = tmp_path / "ev.db"
    c = sqlite3.connect(str(sti))
    c.execute(
        "CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, "
        "payload_json TEXT, created_at TEXT)"
    )
    nu = datetime.now(UTC)
    c.execute(
        "INSERT INTO events (kind, payload_json, created_at) VALUES (?,?,?)",
        ("tool.completed", json.dumps({"tool": "map_probe", "task_id": "task-b"}),
         nu.isoformat()),
    )
    c.commit()
    c.close()

    class _Forb:
        def __enter__(self):
            self.conn = sqlite3.connect(str(sti))
            self.conn.row_factory = sqlite3.Row
            return self.conn

        def __exit__(self, *a):
            self.conn.close()

    monkeypatch.setattr(db_mod, "connect", lambda: _Forb())
    start = nu - timedelta(hours=1)
    slut = nu + timedelta(hours=1)
    assert DE._tool_names_since(start, slut, task_id="task-a") == {}
    assert DE._tool_names_since(start, slut, task_id="task-b") == {"map_probe": 1}
    assert DE._tool_names_since(start, slut) == {"map_probe": 1}
