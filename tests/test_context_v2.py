"""Kontekstuelle negative testcases til skip-reply v2 (del A).

Hører til den merget ``core/services/reply_decision.py`` (PR #28 + v2).
Testene kører mod den MERGEDE modul-sti ``core.services.reply_decision``.

Alle kontekst-tilfælde bygges som rene ``SvarKontekst``-objekter — ingen
DB, ingen fil, ingen LLM. Det er pointen: beslutningen skal kunne testes
uden at rejse hele Jarvis. Opsamlingen af den ægte kontekst
(``samle_svar_kontekst``) testes separat som integrationstest mod en
test-DB (se docs/specs/2026-12-10-skip-reply-v2-e2e-plan.md, E2); den er
ikke dækket her.

Konvention: ``_beslutning`` svarer til v1-testenes hjælper, men sender
altid en eksplicit kontekst med. ``_klar`` er "intet venter, alle opslag
lykkedes" — den eneste kontekst hvor stilhed overhovedet er mulig.
"""

import pytest

from core.services import reply_decision as rd


def _klar(session_id: str = "chat-test") -> rd.SvarKontekst:
    return rd.SvarKontekst.ingen_ventende(session_id)


def _beslutning(text, context=None, **kw):
    if context is None:
        context = _klar()
    return rd.decide_reply(text, enabled=True, context=context, **kw)


def _med(**flag) -> rd.SvarKontekst:
    return rd.SvarKontekst(session_id="chat-test", **flag)


# --- Et spørgsmål gør kvitteringen til et svar -------------------------------

def test_fint_efter_spoergsmaal_svarer():
    # "Skal jeg fortsætte?" + "fint" = go-ahead, ikke kvittering.
    ctx = _med(spoergsmaal_afventer=True)
    assert _beslutning("fint", context=ctx).reply is True
    assert _beslutning("perfekt", context=ctx).reply is True
    assert _beslutning("godt", context=ctx).reply is True
    assert _beslutning("modtaget", context=ctx).reply is True


def test_emoji_efter_spoergsmaal_svarer():
    # En 👍 efter et spørgsmål er et svar — vetoet ligger FØR
    # whitelist/repertoire, så testen antager intet om hvorvidt 👍 står i
    # SUPPORTED_REACTIONS (ikke verificeret).
    ctx = _med(spoergsmaal_afventer=True)
    assert _beslutning("👍", context=ctx).reply is True
    assert _beslutning("✅", context=ctx).reply is True
    assert _beslutning("😀", context=ctx).reply is True


def test_pause_and_ask_svarer():
    # Jarvis har stillet et struktureret spørgsmål og venter på svaret.
    ctx = _med(pause_and_ask_afventer=True)
    assert _beslutning("fint", context=ctx).reply is True
    assert _beslutning("perfekt", context=ctx).reply is True
    assert _beslutning("👍", context=ctx).reply is True


# --- Samme ord uden ventende spørgsmål må gerne ties stille ------------------

def test_fint_efter_almindeligt_udsagn_tier_stille():
    # Sidste assistent-tur var et udsagn ("Her er rapporten."), intet venter.
    assert _beslutning("fint", context=_klar()).reply is False
    assert _beslutning("perfekt", context=_klar()).reply is False
    assert _beslutning("godt", context=_klar()).reply is False
    assert _beslutning("modtaget", context=_klar()).reply is False


def test_tak_efter_udsagn_tier_stille_med_bedende_haender():
    d = _beslutning("tak for det", context=_klar())
    assert d.reply is False and d.reaction == "🙏"


def test_emoji_efter_udsagn_tier_stille():
    # 😀 står i det kuraterede repertoire (v1-testen test_kun_emoji_spejles).
    d = _beslutning("😀", context=_klar())
    assert d.reply is False and d.reaction == "😀"


# --- Ventende tilstand: hver for sig skal den give svar ----------------------

def test_ventende_godkendelse_svarer():
    ctx = _med(godkendelse_afventer=True)
    assert _beslutning("fint", context=ctx).reply is True
    assert _beslutning("modtaget", context=ctx).reply is True
    assert _beslutning("👍", context=ctx).reply is True


def test_aktivt_run_svarer():
    # Et live run i sessionen: "fint" kan være et nød til det der kører.
    ctx = _med(aktivt_run=True)
    assert _beslutning("fint", context=ctx).reply is True
    assert _beslutning("perfekt", context=ctx).reply is True


def test_plan_mode_svarer():
    # I plan mode kan "fint" være accept af planen.
    ctx = _med(plan_mode=True)
    assert _beslutning("fint", context=ctx).reply is True
    assert _beslutning("perfekt", context=ctx).reply is True


def test_aaben_sideopgave_svarer():
    ctx = _med(aaben_sideopgave=True)
    assert _beslutning("fint", context=ctx).reply is True
    assert _beslutning("modtaget", context=ctx).reply is True


def test_fyret_vaekning_svarer():
    # En fyret, uforbrugt wakeup for sessionen: "fint" kan være svaret på den.
    ctx = _med(fyret_vaekning_afventer=True)
    assert _beslutning("fint", context=ctx).reply is True
    assert _beslutning("modtaget", context=ctx).reply is True


def test_flere_vetoer_paa_en_gang_svarer():
    ctx = _med(spoergsmaal_afventer=True, godkendelse_afventer=True, plan_mode=True)
    assert _beslutning("fint", context=ctx).reply is True


# --- Fail-closed: manglende eller ukendt kontekst er et svar ----------------

def test_manglende_kontekst_svarer_altid():
    # En kalder der ikke sender kontekst med, får aldrig stilhed — også
    # selvom teksten er en ren kvittering. Det er kontraktændringen i v2.
    assert rd.decide_reply("modtaget", enabled=True, context=None).reply is True
    assert rd.decide_reply("fint", enabled=True, context=None).reply is True
    assert rd.decide_reply("😀", enabled=True, context=None).reply is True


def test_ukendt_kontekst_svarer_altid():
    # Ét fejlet opslag forgifter hele konteksten.
    ctx = rd.SvarKontekst(session_id="chat-test", ukendt=True,
                          ukendt_aarsag="sidste assistent-tur")
    assert _beslutning("modtaget", context=ctx).reply is True
    assert _beslutning("fint", context=ctx).reply is True


def test_ukendt_kontekst_uden_flag_svarer():
    # ukendt=True uden nogen veto-flag er stadig et svar.
    ctx = rd.SvarKontekst(session_id="chat-test", ukendt=True)
    assert _beslutning("tak", context=ctx).reply is True


def test_samle_kontekst_uden_session_er_ukendt():
    # samle_svar_kontekst må aldrig kaste — og uden session er svaret
    # "ukendt", ikke "ingen ventende".
    ctx = rd.samle_svar_kontekst("")
    assert ctx.ukendt is True
    assert rd.decide_reply("modtaget", enabled=True, context=ctx).reply is True


def test_samle_kontekst_kaster_aldrig():
    # Selv med en absurd session_id falder opsamlingen tilbage til ukendt.
    ctx = rd.samle_svar_kontekst("   ")
    assert isinstance(ctx, rd.SvarKontekst)
    assert ctx.ukendt is True


# --- v1-adfærd er bevaret, når konteksten er klar ----------------------------

def test_ja_nej_ok_svarer_stadig():
    # Bekræftelsesord er ikke i whitelisten — det ændrer v2 ikke på.
    assert _beslutning("ja").reply is True
    assert _beslutning("nej").reply is True
    assert _beslutning("ok").reply is True
    assert _beslutning("forstået").reply is True


def test_spoergsmaal_i_teksten_svarer_stadig():
    assert _beslutning("modtaget, hvad så?").reply is True


def test_vedhaeftning_svarer_stadig_selv_med_klar_kontekst():
    assert _beslutning("modtaget", has_attachments=True).reply is True


def test_paste_reference_svarer():
    # En paste-reference i beskeden er indhold, ikke en ren kvittering.
    assert _beslutning("[paste:abc123 +42 linjer]").reply is True
    assert _beslutning("fint [paste:abc123 +42 linjer]").reply is True


def test_lang_besked_svarer_stadig():
    assert _beslutning("modtaget og det ser rigtig godt ud, tak").reply is True


def test_flag_slaaet_fra_svarer_altid():
    assert rd.decide_reply("modtaget", enabled=False, context=_klar()).reply is True


def test_beslutning_fejler_aldrig_med_exception():
    assert rd.decide_reply(None, enabled=True, context=_klar()).reply is True  # type: ignore[arg-type]
    assert rd.decide_reply("modtaget", enabled=True, context="forkert type").reply is True  # type: ignore[arg-type]


# --- SvarKontekst: veto-rækkefølge og tom fabrik -----------------------------

def test_veto_aarsag_prioriterer_ukendt():
    ctx = _med(ukendt=True, ukendt_aarsag="x", spoergsmaal_afventer=True)
    assert ctx.veto_aarsag() is not None
    assert "ukendt" in (ctx.veto_aarsag() or "")


def test_ingen_ventende_har_ingen_veto():
    assert _klar().veto_aarsag() is None


@pytest.mark.parametrize("tekst", ["fint", "perfekt", "godt", "modtaget", "tak", "noteret"])
def test_whitelist_ord_tier_stille_med_klar_kontekst(tekst):
    assert _beslutning(tekst, context=_klar()).reply is False


# --- Doven kontekst: opsamlingen må ikke betale for fast-pathen ---------------
# Målt 10/12-2026: samle_svar_kontekst kostede 50,8 ms median pr. tur, betalt
# ubetinget i kaldestedet fordi den blev evalueret som argument — også for
# lange tekniske beskeder der rammer fast-pathen og aldrig kunne blive en
# kvittering. Disse tests værner at konteksten KUN hentes når den kan bruges.

def test_lang_besked_henter_ikke_konteksten():
    kaldt = []

    def doven():
        kaldt.append(1)
        return _klar()

    d = rd.decide_reply(
        "Jeg har rettet de tre fejl i promptbygningen og kørt testene igennem",
        enabled=True, context=doven,
    )
    assert d.reply is True
    assert kaldt == [], "fast-pathen må ikke betale for kontekst-opsamlingen"


def test_spoergsmaal_henter_ikke_konteksten():
    kaldt = []

    def doven():
        kaldt.append(1)
        return _klar()

    d = rd.decide_reply("skal jeg fortsætte?", enabled=True, context=doven)
    assert d.reply is True
    assert kaldt == []


def test_kvittering_henter_konteksten_praecis_en_gang():
    kaldt = []

    def doven():
        kaldt.append(1)
        return _klar()

    d = rd.decide_reply("tak", enabled=True, context=doven)
    assert d.reply is False
    assert len(kaldt) == 1


def test_kastende_doven_kontekst_svarer_uden_exception():
    def braek():
        raise RuntimeError("db nede")

    d = rd.decide_reply("tak", enabled=True, context=braek)
    assert d.reply is True
    assert "fejlede" in d.reason


def test_doven_kontekst_der_giver_none_svarer():
    d = rd.decide_reply("tak", enabled=True, context=lambda: None)
    assert d.reply is True
