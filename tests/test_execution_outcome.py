"""De fem udfald — og hvorfor «fejlet» ikke er ét af dem (7/12-2026).

Bjørn: «En fejl rapporteret af klienten betyder ikke nødvendigvis, at
operationen ikke har haft sideeffekter. En mutation kan fejle efter delvis
gennemførelse.»

Testene her låser den skelnen. Den er ikke kosmetisk: den afgør om et
automatisk genforsøg kan fordoble en virkning.

## Retttet 8/12-2026 — PARTIAL kræver evidens

Den første version af dette modul gav `PARTIAL` til enhver fejl efter dispatch
på et værktøj der KAN mutere. Det var en formodning forklædt som en dom:
«værktøjet kan mutere» er ikke «noget blev halvt skrevet». Bjørn og GPT pegede
på det samme:

    PARTIAL kræver evidens for delvis gennemførelse. En mulig delvis mutation
    er UNKNOWN, indtil udfaldet er afklaret.

Derfor: fejl efter dispatch uden observeret spor er nu `UNKNOWN`. `PARTIAL`
kræver `Evidens(partial_effect_confirmed=True)`, og `FAILED_DOCUMENTED` kan nu
også nås for et muterende værktøj når `absence_confirmed=True`.

## Effektklassen er ikke længere tom

Målt 7/12-2026: 546 af 554 definitioner var `unknown`, NUL var `read_only`.
`read_file` var `unknown`, så `FAILED_DOCUMENTED`-grenen var død i drift.
8/12 er den deklarerede læse-kontrakt koblet ind: 34 er nu `read_only`.
"""
from __future__ import annotations

import pytest

from core.services import execution_outcome as eo


# ── afvist før execution ─────────────────────────────────────────────────
@pytest.mark.parametrize("status", ["gate_blocked", "duplicate_suppressed",
                                    "invalid_tool_call"])
def test_afvist_foer_execution_er_altid_sikkert_at_gentage(status):
    u = eo.klassificér(tool_name="write_file", status=status, dispatched=False)
    assert u.tilstand == eo.REJECTED
    assert u.sikkert_at_gentage is True, (
        "et kald der aldrig nåede en executor har intet at fortryde"
    )


def test_ikke_dispatch_uden_ok_er_afvist():
    u = eo.klassificér(tool_name="write_file", status="", dispatched=False)
    assert u.tilstand == eo.REJECTED
    assert u.sikkert_at_gentage is True


# ── gennemført ───────────────────────────────────────────────────────────
def test_ok_er_gennemfoert():
    u = eo.klassificér(tool_name="write_file", status="ok", dispatched=True)
    assert u.tilstand == eo.SUCCEEDED


def test_succes_faar_ikke_en_retry_advarsel():
    """Målt i drift 7/12-2026: sporet skrev «et menneske skal se på det» om
    en vellykket læsning. En succes er afgjort — der er intet genforsøg at
    tillade, og støjen gør de rigtige advarsler usynlige."""
    u = eo.klassificér(tool_name="bash", status="ok", dispatched=True)
    dom = eo.maa_gentages_automatisk(u, tool_name="bash")
    assert dom.tilstand == eo.SUCCEEDED
    assert "menneske" not in dom.grund


# ── ukendt ───────────────────────────────────────────────────────────────
def test_dispatch_uden_svar_er_ukendt_og_ikke_sikkert():
    u = eo.klassificér(tool_name="write_file", status="unknown_outcome",
                       dispatched=True)
    assert u.tilstand == eo.UNKNOWN
    assert u.sikkert_at_gentage is False


def test_ukendt_udfald_paa_read_only_maa_gentages():
    """K7's oprindelige dom: et læseværktøj kan ikke fordoble noget.

    `read_file` ER nu erklæret read_only i kontrakten — testen behøver ikke
    længere monkeypatche klassifikationen for at måle reglen.
    """
    u = eo.klassificér(tool_name="read_file", status="unknown_outcome",
                       dispatched=True)
    assert u.tilstand == eo.UNKNOWN
    assert u.sikkert_at_gentage is True


# ── fejl: dokumenteret vs. delvis vs. ukendt — kernen ────────────────────
def test_fejl_paa_muterende_uden_evidens_er_ukendt_ikke_delvis():
    """Den vigtigste test i filen, rettet 8/12-2026.

    Klienten svarede «error» på en skrivning. Vi VED ikke om noget blev
    efterladt. Den første version kaldte det `PARTIAL` — men det var en
    formodning: værktøjet KAN mutere, altså må det være halvt sket. Bjørns
    korrektion: uden et observeret spor er svaret `UNKNOWN`.
    """
    u = eo.klassificér(tool_name="write_file", status="error", dispatched=True,
                       client_reported_error=True)
    assert u.tilstand == eo.UNKNOWN, (
        "en fejl efter dispatch uden observeret spor må ikke kaldes "
        "«delvist gennemført» — vi ved det ikke"
    )
    assert u.sikkert_at_gentage is False


def test_fejl_med_observeret_delvis_virkning_er_delvis():
    """PARTIAL nås nu kun gennem evidens — og den bærer et krav om undersøgelse."""
    u = eo.klassificér(
        tool_name="write_file", status="error", dispatched=True,
        evidens=eo.Evidens(dispatched=True, partial_effect_confirmed=True),
    )
    assert u.tilstand == eo.PARTIAL
    assert u.sikkert_at_gentage is False
    assert u.kraever_mandat is True


def test_fejl_med_verificeret_fravaer_er_dokumenteret():
    """Også et muterende værktøj kan fejle dokumenteret — når fraværet er målt."""
    u = eo.klassificér(
        tool_name="write_file", status="error", dispatched=True,
        evidens=eo.Evidens(dispatched=True, absence_confirmed=True),
    )
    assert u.tilstand == eo.FAILED_DOCUMENTED
    assert u.sikkert_at_gentage is True


def test_fejl_paa_erklaeret_read_only_er_dokumenteret():
    u = eo.klassificér(tool_name="read_file", status="error",
                       dispatched=True, client_reported_error=True)
    assert u.tilstand == eo.FAILED_DOCUMENTED
    assert u.sikkert_at_gentage is True


def test_ukendt_effektklasse_behandles_som_farligst():
    """Et værktøj uden definition er `unknown`. «Ved det ikke» må ikke betyde
    «sikkert» — hverken for retry eller for dommen."""
    u = eo.klassificér(tool_name="et_vaerktoej_uden_definition",
                       status="error", dispatched=True,
                       client_reported_error=True)
    assert u.tilstand == eo.UNKNOWN
    assert u.sikkert_at_gentage is False
    assert u.kraever_mandat is True


# ── effektklassen: kontrakt og argumenter ────────────────────────────────
def test_laesekontrakten_er_ikke_tom_i_dag():
    """Fakta-test der vendte 8/12-2026.

    Før: nul værktøjer var read_only, så FAILED_DOCUMENTED var død i drift.
    Nu: den deklarerede kontrakt gør grenen levende — og testen fanger hvis
    den forsvinder igen.
    """
    from core.tools.tool_definition_v2 import describe
    assert describe("read_file") is not None
    assert describe("read_file").effect_class == "read_only", (
        "read_file er ikke længere read_only — så er læse-kontrakten koblet "
        "fra, og FAILED_DOCUMENTED er død i drift igen"
    )


@pytest.mark.parametrize("kommando", ["ls -la", "cat /etc/hostname", "df -h"])
def test_bash_med_beviseligt_laesende_kommando_er_read_only(kommando):
    assert eo._effekt("bash", {"command": kommando}) == "read_only"


@pytest.mark.parametrize("kommando", [
    "rm -rf /tmp/x",
    "cat a > b",
    "systemctl restart jarvis-api",
    "git push origin main",
    "ls -la && rm x",
    "echo $(rm -rf x)",
])
def test_bash_med_skrivning_forbliver_unknown(kommando):
    """Konservativ: tvivl er ikke et argument for «sikkert»."""
    assert eo._effekt("bash", {"command": kommando}) == "unknown"


def test_bash_uden_kommando_er_unknown():
    assert eo._effekt("bash", {}) == "unknown"


# ── retry-dommen ─────────────────────────────────────────────────────────
def test_ukendt_maa_aldrig_gentages_automatisk_uden_bevis():
    u = eo.klassificér(tool_name="gmail_send", status="unknown_outcome",
                       dispatched=True)
    dom = eo.maa_gentages_automatisk(u, tool_name="gmail_send")
    assert dom.sikkert_at_gentage is False


def test_afvist_forbliver_tilladt_gennem_dommen():
    u = eo.klassificér(tool_name="write_file", status="gate_blocked",
                       dispatched=False)
    dom = eo.maa_gentages_automatisk(u, tool_name="write_file")
    assert dom.sikkert_at_gentage is True


def test_retry_sikkerhed_og_mandat_er_to_forskellige_spoergsmaal():
    """Bjørn 7/12-2026: en sikker gentagelse er ikke automatisk en autoriseret
    gentagelse. Et parkeret kald er effekt-sikkert (intet kørte) men kræver
    stadig ejerens svar — de to felter må ikke smelte sammen."""
    u = eo.klassificér(tool_name="write_file", status="approval_needed",
                       dispatched=False)
    assert u.tilstand == eo.REJECTED
    assert u.sikkert_at_gentage is True, "intet blev udført, så intet kan fordobles"
    assert u.kraever_mandat is True, "en genoptagelse kræver ejerens svar"


def test_kanonisk_disposition_genfortolkes_ikke():
    """Bærer resultatet allerede en dom fra eksekveringsvejen, må dette lag
    ikke bygge en ny. To sandheder om samme kald er netop den drift der fik
    hukommelsen til at lære af den forkerte."""
    u = eo.klassificér(
        tool_name="write_file", status="error", dispatched=True,
        evidens=eo.Evidens(dispatched=True, authoritative_state=eo.PARTIAL),
    )
    assert u.tilstand == eo.PARTIAL
    assert "kanonisk" in u.grund


# ── beskrivelsen til modellen ────────────────────────────────────────────
def test_beskrivelse_advarer_ved_delvis_og_ukendt():
    delvis = eo.klassificér(
        tool_name="write_file", status="error", dispatched=True,
        evidens=eo.Evidens(dispatched=True, partial_effect_confirmed=True),
    )
    tekst = eo.beskriv(delvis)
    assert "delvist" in tekst.lower()
    assert "undersøg" in tekst.lower()

    ukendt = eo.klassificér(tool_name="write_file", status="unknown_outcome",
                            dispatched=True)
    tekst_u = eo.beskriv(ukendt)
    assert "ukendt" in tekst_u.lower()
    assert "gentag ikke" in tekst_u.lower()


def test_alle_fem_tilstande_er_forskellige():
    assert len(set(eo.ALLE)) == 5
    assert set(eo.ALLE) == {
        eo.REJECTED, eo.SUCCEEDED, eo.FAILED_DOCUMENTED, eo.PARTIAL, eo.UNKNOWN
    }


# ── HUL 2: nexus_post er IKKE beviseligt read_only ───────────────────────
def test_nexus_post_er_ikke_read_only_og_fejler_konservativt():
    """`nexus_post` kan sende svar (`handling='svar'`) og markere som læst
    (`handling='laes'`). Den må derfor aldrig ligge i `_LÆSENDE_KONTRAKT`."""
    from core.services import execution_budget as eb
    from core.tools import tool_definition_v2 as tdv2

    tdv2._cache.pop("nexus_post", None)

    assert "nexus_post" not in eo._LÆSENDE_KONTRAKT
    for args in (
        {"handling": "svar", "message_id": "nxm_1", "summary": "s", "body": "b"},
        {"handling": "laes", "message_id": "nxm_1"},
        {"handling": "nye"},
        None,
    ):
        eff = eb.effektklasse("nexus_post", args)
        assert eb.er_laesende(eff) is False, f"nexus_post({args}) må ikke være read_only"
        assert eff == "unknown"

    desc = tdv2.describe("nexus_post")
    assert desc is not None
    assert desc.effect_class != "read_only"

    # Fejl efter dispatch uden evidens må ikke behandles som ufarlig læsefejl.
    u = eo.klassificér(
        tool_name="nexus_post",
        status="error",
        dispatched=True,
        client_reported_error=True,
        arguments={"handling": "svar", "message_id": "nxm_1", "summary": "s", "body": "b"},
    )
    assert u.tilstand == eo.UNKNOWN
    assert u.sikkert_at_gentage is False
    assert u.kraever_mandat is True


def test_nexus_post_blokeres_af_ptc_mutationsbarrieren(monkeypatch):
    """Uden `allow_mutations=True` skal PTC-mutationsbarrieren afvise `nexus_post`
    og skjule den fra den læsende toolbox."""
    from core.services import ptc_dispatch as pd
    from core.services.ptc_bridge import Call

    assert "nexus_post" not in pd.only_read_only(["nexus_post", "read_file"])
    assert "nexus_post" not in pd.toolbox_visible(["nexus_post", "read_file"])

    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    kaldt: list[str] = []
    ctx = pd.for_run(
        run_id="run-nexus-barrier",
        round_key="round-1",
        session_id="s-nexus",
        tool_scope="",
        role="owner",
        mandate="m-nexus",
        target="server:chat",
        owner="bjorn",
        workspace="bjorn",
        parent_call_id="call-nexus-parent",
        allow_mutations=False,
    )
    dispatch = pd.build_dispatch(
        ctx, execute=lambda n, a: kaldt.append(n) or {"status": "ok"},
    )
    result = dispatch(Call(
        1, "nexus_post",
        {"handling": "svar", "message_id": "nxm_1", "summary": "s", "body": "b"},
    ))

    assert result.ok is False
    assert "read_only" in result.error
    assert kaldt == []
