"""Svar-beslutningen: tie stille kun ved rene kvitteringer, svar ellers.

Fail-closed er hele pointen: hvert testtilfælde under "svar" er en
besked der ligner en kvittering, men bærer en opgave, et spørgsmål
eller en mulig instruks — og skal derfor stadig udløse et svar.

V2: beslutningen kræver en medsendt kontekst. Hjælperen her sender
altid en klar kontekst (`SvarKontekst.ingen_ventende()`), så testene
dækker v1-adfærden med klar kontekst; kontekstuelle negative cases
ligger i `tests/test_context_v2.py`.
"""

from core.services import reply_decision as rd


def _beslutning(text, **kw):
    return rd.decide_reply(text, enabled=True,
                           context=rd.SvarKontekst.ingen_ventende(), **kw)


# --- Tie stille: rene kvitteringer ----------------------------------------

def test_modtaget_tier_stille():
    d = _beslutning("Modtaget")
    assert d.reply is False and d.reaction == "🙂"


def test_modtaget_med_punktum_og_store_bogstaver():
    d = _beslutning("MODTAGET.")
    assert d.reply is False


def test_tak_faar_bedende_haender():
    d = _beslutning("Tak for det!")
    assert d.reply is False and d.reaction == "🙏"


def test_tak_for_hjaelpen():
    assert _beslutning("tak for hjælpen").reply is False


def test_evaluering_af_leveret_svar():
    assert _beslutning("Perfekt").reply is False
    assert _beslutning("fedt!").reply is False  # normaliseres til "fedt"
    assert _beslutning("godt at vide").reply is False
    # "fed" (uden t) står ikke i sættet — og gættes ikke til.
    assert _beslutning("fed").reply is True


def test_kun_emoji_spejles():
    d = _beslutning("😀")
    assert d.reply is False and d.reaction == "😀"
    d = _beslutning("❤️")
    assert d.reply is False and d.reaction == "❤️"


def test_noted_er_kvittering():
    assert _beslutning("noteret").reply is False


# --- Svar: spørgsmål, opgaver, beslutninger, ny information --------------

def test_spoergsmaal_svarer_altid():
    assert _beslutning("modtaget, hvad så?").reply is True
    assert _beslutning("tak — hvad med i morgen?").reply is True


def test_bare_ja_er_mulig_instruks():
    # "Skal jeg sende det?" + "ja" = en opgave. V1 kigger ikke i
    # historikken, så bare ja/nej/ok svarer altid.
    assert _beslutning("ja").reply is True
    assert _beslutning("nej").reply is True
    assert _beslutning("ok").reply is True
    assert _beslutning("forstået").reply is True
    assert _beslutning("klart").reply is True
    assert _beslutning("enig").reply is True


def test_tak_med_indhold_er_ikke_ren_kvittering():
    assert _beslutning("tak fordi du sendte rapporten").reply is True
    assert _beslutning("modtaget, send den til mor").reply is True


def test_lang_besked_er_aldrig_kvittering():
    assert _beslutning("modtaget og det ser rigtig godt ud, tak").reply is True


def test_vedhaeftning_svarer_altid():
    assert _beslutning("modtaget", has_attachments=True).reply is True


def test_ukendt_emoji_svarer():
    # Emoji uden for det kuraterede repertoire: svar, gæt ikke.
    assert _beslutning("🦄").reply is True


def test_flere_emoji_uden_mellemrum_svarer():
    assert _beslutning("👍👍").reply is True


# --- Fail-closed: flag og fejl --------------------------------------------

def test_flag_slaaet_fra_svarer_altid():
    assert rd.decide_reply("modtaget", enabled=False).reply is True


def test_tom_besked_svarer():
    assert _beslutning("").reply is True
    assert _beslutning("   ").reply is True


def test_beslutning_fejler_aldrig_med_exception():
    # decide_reply må aldrig kaste — en fejl i beslutningen er et svar.
    assert rd.decide_reply(None, enabled=True).reply is True  # type: ignore[arg-type]


def test_settings_failure_keeps_reply_enabled(monkeypatch):
    def broken_settings():
        raise RuntimeError("settings unavailable")
    monkeypatch.setattr("core.runtime.settings.load_settings", broken_settings)
    assert rd.reply_skip_enabled() is False
    assert rd.decide_reply("modtaget").reply is True
