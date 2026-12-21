"""Ét værktøjssæt for hele turen — begge trin ser det samme.

Målt 30/9-2026: første pas havde 48 værktøjer, de agentiske runder ~119, og
sættene var ikke indlejrede — 77 kunne kun kaldes i runderne, 6 kun i første
pas (heriblandt `read_tool_result`, som læser resultater fra andre værktøjer og
manglede i de runder hvor resultater læses). 95 % af alle ture har mere end én
runde, så den lille første kasse tvang en omvej i næsten alle ture.
"""
from __future__ import annotations

import types

import core.tools.copilot_tool_pruning as ctp
from core.services.session_tool_pin import clear, get_pinned, resolve
from core.services.turens_vaerktoejer import vaerktoejer_for_session, vaerktoejer_for_turen
from core.tools.simple_tools import get_tool_definitions


def _navne(defs) -> set[str]:
    return {(d.get("function") or d).get("name") for d in defs}


def test_begge_trin_faar_SAMME_saet():
    alle = get_tool_definitions()
    kendte = _navne(alle) | {"call_loaded_tool"}
    clear("tv-forening")
    try:
        foerste = _navne(vaerktoejer_for_turen(
            alle, user_message="hej", session_id="tv-forening"))
        agentisk = {n for n in resolve("tv-forening", list(get_pinned("tv-forening")))[0]
                    if n in kendte}
        assert foerste == agentisk, (
            f"kun i foerste pas: {sorted(foerste - agentisk)[:6]}; "
            f"kun i runderne: {sorted(agentisk - foerste)[:6]}")
    finally:
        clear("tv-forening")


def test_foreningen_gaar_mod_ROUTEREN_ikke_mod_de_48():
    """RETNINGEN er hele pointen. Gik den omvendt, satte foerste pas laasen til
    sine 48, og saa fik de agentiske runder ogsaa kun 48 i stedet for ~119 — en
    tavs kapabilitets-nedskaering."""
    clear("tv-retning")
    try:
        egne = _navne(ctp.select_tools_for_visible(
            get_tool_definitions(), user_message="hej", session_id=None))
        vaerktoejer_for_turen(get_tool_definitions(),
                              user_message="hej", session_id="tv-retning")
        laast = set(get_pinned("tv-retning"))
        assert laast, "laasen blev ikke sat"
        assert laast != egne, (
            "laasen bar foerste pas' eget 48-valg — foreningen gaar forkert vej")
    finally:
        clear("tv-retning")


def test_dispatcheren_overlever_foreningen():
    """`call_loaded_tool` har ingen definition i katalogets liste — pruneren
    injicerer den. Tabte foreningen den, kunne et hentet vaerktoej ikke kaldes."""
    clear("tv-disp")
    try:
        n = _navne(vaerktoejer_for_turen(
            get_tool_definitions(), user_message="hej", session_id="tv-disp"))
        assert "call_loaded_tool" in n
    finally:
        clear("tv-disp")


def test_indbakke_vaerktoejerne_er_i_det_array_turen_sender():
    """`test_pinned_inbox_vaerktoejer` maaler pin-FILEN, ikke arrayet.

    Maalt 10/11-2026: de tre navne stod i `state/tool_tags.pinned.json` mens
    ingen test spurgte om de faktisk blev sendt. Det er samme fejlform som
    `call_loaded_tool`, der faldt ud af arrayet mens testene var groenne — en
    vagt der maaler en proxy i stedet for maalet.

    Denne maaler den funktion turen kalder, MED session: det er den vej en
    rigtig tur gaar. Uden session er svaret prunerens eget valg, og
    cache-warmeren har ikke brug for indbakken.
    """
    clear("tv-inbox")
    try:
        n = _navne(vaerktoejer_for_turen(
            get_tool_definitions(), user_message="hvad venter på mig?",
            session_id="tv-inbox"))
        mangler = {"inbox", "inbox_done", "inbox_drop"} - n
        assert not mangler, (
            f"{sorted(mangler)} sendes ikke — prompten beder om dem i hver tur, "
            "saa han maa hente dem midt i turen og bryde prefix-cachen")
    finally:
        clear("tv-inbox")


def test_uden_session_er_adfaerden_UAENDRET():
    """Cache-warmeren kalder uden session. Den maa ikke aendre sig."""
    v = vaerktoejer_for_turen(get_tool_definitions(), user_message="", session_id=None)
    assert len(v) == ctp.VISIBLE_MAX_TOOLS


# ── Læse-adgangen til det låste sæt (cache-warmeren) ──────────────────────


def test_for_session_giver_NONE_naar_intet_er_laast():
    clear("tv-laes-tom")
    try:
        assert vaerktoejer_for_session(get_tool_definitions(), session_id="tv-laes-tom") is None
    finally:
        clear("tv-laes-tom")


def test_for_session_MAALER_ikke_laasen():
    """Varmeren kalder den her med en session den ikke ejer.

    Blev låsen sat her, ville en tom besked fra en baggrundsproces bestemme
    hvilke værktøjer en samtale har resten af sit liv — og `resolve` ville
    aldrig få lov at sætte den ud fra en rigtig besked. Derfor er kravet
    hårdt: efter kaldet står låsen præcis som før (tom).
    """
    clear("tv-laes-ro")
    try:
        vaerktoejer_for_session(get_tool_definitions(), session_id="tv-laes-ro")
        assert get_pinned("tv-laes-ro") == [], (
            "læse-adgangen satte en lås — en varmer må ikke vælge samtalens værktøjer")
    finally:
        clear("tv-laes-ro")


def test_for_session_giver_SAMME_saet_som_turen():
    """Kontrakten varmeren hviler på: samme session → samme array, byte for byte.

    Rækkefølgen tæller som indhold her — den ER cache-nøglen.
    """
    clear("tv-laes-ens")
    try:
        vaerktoejer_for_turen(get_tool_definitions(),
                              user_message="hej", session_id="tv-laes-ens")
        fra_turen = vaerktoejer_for_turen(get_tool_definitions(),
                                          user_message="hvad er der i min kalender",
                                          session_id="tv-laes-ens")
        fra_laasen = vaerktoejer_for_session(get_tool_definitions(), session_id="tv-laes-ens")
        assert fra_laasen is not None, "låsen findes, men læse-adgangen gav intet"
        assert fra_laasen == fra_turen, (
            "læse-adgangen og turen giver forskellige arrays — så varmer de "
            "forskellige cache-segmenter")
    finally:
        clear("tv-laes-ens")


def test_killswitchen_virker_UDEN_genstart(monkeypatch):
    """`load_settings()` laeser filen ved hvert kald. Uden det var en fejlslagen
    forening kun rettelig med en genstart — og det er praecis naar man har
    mindst brug for det."""
    monkeypatch.setattr("core.runtime.settings.load_settings",
                        lambda: types.SimpleNamespace(visible_tools_unified=False))
    clear("tv-ks")
    try:
        v = vaerktoejer_for_turen(
            get_tool_definitions(), user_message="hej", session_id="tv-ks")
        assert len(v) == ctp.VISIBLE_MAX_TOOLS, "killswitchen slukkede ikke foreningen"
    finally:
        clear("tv-ks")


def test_en_fejl_koster_ikke_turen_dens_vaerktoejer(monkeypatch):
    """Self-sikkerhed: enhver fejl -> prunerens valg. En forening der kaster
    ville braekke hver eneste tur."""
    monkeypatch.setattr("core.services.tool_router.select_tools",
                        lambda **kw: (_ for _ in ()).throw(RuntimeError("nede")))
    clear("tv-fejl")
    try:
        v = vaerktoejer_for_turen(
            get_tool_definitions(), user_message="hej", session_id="tv-fejl")
        assert len(v) == ctp.VISIBLE_MAX_TOOLS
    finally:
        clear("tv-fejl")


def test_router_faar_lane_og_run_id_fra_kalderen(monkeypatch):
    """Agentløkken og første pas må dele builder uden at miste telemetrien."""
    set_calls: list[dict] = []

    class Valg:
        fallback_used = False
        selected_names = ["bash"]

    def _router(**kwargs):
        set_calls.append(kwargs)
        return Valg()

    monkeypatch.setattr("core.services.tool_router.select_tools", _router)
    clear("tv-lane")
    try:
        vaerktoejer_for_turen(
            get_tool_definitions(scope="code"),
            user_message="arbejd videre",
            session_id="tv-lane",
            lane="autonomous",
            run_id="visible-regression",
        )
        assert set_calls == [{
            "user_message": "arbejd videre",
            "session_id": "tv-lane",
            "lane": "autonomous",
            "run_id": "visible-regression",
        }]
    finally:
        clear("tv-lane")


def test_garanterede_uden_for_scopets_katalog_tabes_ikke_lydloest(monkeypatch, caplog):
    """Maalt 16/11-2026: `_med_garanterede` lover bl.a. `load_more_tools`, men
    code-kataloget har den ikke, saa den faldt lydloest ud af arrayet (31 tabte
    i code, 23 i chat). De hentes bevidst ikke fra det fulde katalog — scope er
    politik, og arrayet er cache-noeglen. Invarianten er derfor: hvert garanteret
    navn er ENTEN i arrayet ELLER navngivet i en advarsel. Aldrig ingen af delene.
    """
    import logging

    import core.services.turens_vaerktoejer as tv
    from core.services.session_tool_pin import _med_garanterede

    monkeypatch.setattr(tv, "_MELDT", set())
    garanterede = set(_med_garanterede([]))
    for scope in ("chat", "code"):
        sid = f"tv-garanti-{scope}"
        clear(sid)
        caplog.clear()
        try:
            with caplog.at_level(logging.WARNING, logger=tv.__name__):
                ud = _navne(vaerktoejer_for_turen(
                    get_tool_definitions(role="owner", scope=scope),
                    user_message="hej", session_id=sid))
            meldt: set[str] = set()
            for r in caplog.records:
                if r.name == tv.__name__ and "uden for scopets katalog" in r.getMessage():
                    meldt |= set(r.getMessage().split(": ", 1)[1].split(", "))
            tavse = sorted(garanterede - ud - meldt)
            assert not tavse, f"scope={scope}: tabt lydloest: {tavse[:8]}"
            if scope == "code":
                assert "load_more_tools" in ud | meldt
        finally:
            clear(sid)


def test_flag_gatede_pilot_vaerktoejer_flettes_ind_i_laasen(monkeypatch):
    """Flaget aabner katalog-porten — men routeren vaelger aldrig et vaerktoej
    med nul kald, og en allerede laast session ser det aldrig.

    Maalt 19/12-2026: `list_my_routines` stod i code-kataloget efter
    `routine_card_pilot=true`, men 0 af 691 pins indeholdt det, og routerens
    embedding-udvalg pegede paa andre. Kortet kunne ikke naa frem i nogen
    eksisterende session.

    Invarianten: navnet skal staa i LAASEN efter turen — ikke kun i arrayet
    for denne tur, for saa forsvinder det igen ved naeste tur.
    """
    import core.tools.copilot_tool_pruning as _ctp

    katalog = [
        {"type": "function", "function": {"name": "recall", "parameters": {}}},
        {"type": "function", "function": {"name": "pilotkort", "parameters": {}}},
    ]
    monkeypatch.setattr(_ctp, "flag_gated_pilot_names",
                        lambda: frozenset({"pilotkort"}))
    clear("tv-pilot")
    try:
        ud = vaerktoejer_for_turen(katalog, user_message="vis mine rutiner",
                                   session_id="tv-pilot")
        assert "pilotkort" in _navne(ud), "pilot-vaerktoejet kom ikke med i arrayet"
        assert "pilotkort" in get_pinned("tv-pilot"), (
            "pilot-vaerktoejet blev ikke laast — saa forsvinder det ved naeste tur")
    finally:
        clear("tv-pilot")


def test_pilot_vaerktoejer_uden_for_scopets_katalog_kommer_ikke_i_laasen(monkeypatch):
    """Scope er politik. Et flag-aaabent navn der ikke findes i scopets eget
    katalog maa ikke snige sig ind i laasen — ellers ville code-scope baere et
    chat-only vaerktoej som intet array kan materialisere."""
    import core.tools.copilot_tool_pruning as _ctp

    katalog = [
        {"type": "function", "function": {"name": "recall", "parameters": {}}},
    ]
    monkeypatch.setattr(_ctp, "flag_gated_pilot_names",
                        lambda: frozenset({"prepare_routine_pause"}))
    clear("tv-pilot-scope")
    try:
        vaerktoejer_for_turen(katalog, user_message="hej",
                              session_id="tv-pilot-scope")
        assert "prepare_routine_pause" not in get_pinned("tv-pilot-scope")
    finally:
        clear("tv-pilot-scope")
