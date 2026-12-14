"""Udgivne filer skal haefte sig paa turen, ellers kan de ikke vises.

publish_file lagde filen i files/ og returnerede en URL — men turen bar den
aldrig. Maalt 12/9-2026 over 3.653 beskeder med content_json: NUL
assistent-beskeder havde en image/file-blok, mod fire bruger-beskeder.
Klienten renderer efter blokke, saa en fil Jarvis lavede kunne kun naevnes i
prosa med en adresse man selv skulle skrive af.

Samme hul som taenkningen havde, og samme loesning: laeg fra dig under turen,
tag imod ved persistering.
"""
from __future__ import annotations

import pytest

from core.services import published_files as P


@pytest.fixture(autouse=True)
def _rent():
    P._nulstil_for_tests()
    yield
    P._nulstil_for_tests()


def test_noteret_fil_kan_tages():
    P.note("run-1", filename="rapport.html", url="https://x/files/rapport.html",
           mime_type="text/html", size_bytes=120)
    poster = P.take("run-1")
    assert len(poster) == 1 and poster[0]["filename"] == "rapport.html"


def test_take_RYDDER_saa_naeste_tur_ikke_arver():
    """Uden det ville en fil fra forrige tur dukke op under et svar den intet
    havde med at goere."""
    P.note("run-1", filename="a.txt", url="u")
    assert len(P.take("run-1")) == 1
    assert P.take("run-1") == []


def test_uden_run_id_gemmes_intet():
    """En post uden tur kan ikke haeftes paa noget; at gemme den ville bare
    lade den ligge til den forkerte."""
    P.note("", filename="a.txt", url="u")
    assert P.take("") == []


def test_loft_pr_tur():
    """En tur der udgiver hundredvis af filer er en fejl i sig selv - og
    blok-arrayet skal ikke vokse ubegraenset fordi den fejl findes."""
    for i in range(P.MAKS_PR_TUR + 5):
        P.note("run-1", filename=f"f{i}.txt", url="u")
    assert len(P.take("run-1")) == P.MAKS_PR_TUR


def test_billede_bliver_image_resten_file():
    b = P.as_blocks([
        {"filename": "a.png", "url": "u1", "mime_type": "image/png"},
        {"filename": "b.html", "url": "u2", "mime_type": "text/html"},
    ])
    assert [x["type"] for x in b] == ["image", "file"]
    assert all(x["kilde"] == "published" for x in b)


def test_blokken_baerer_URL_ikke_attachment_id():
    """En udgivet fil hentes over /files/{navn}, ikke over det
    vedhaeftnings-scopede endpoint. Klienten skal kunne se forskel."""
    b = P.as_blocks([{"filename": "a.html", "url": "https://x/files/a.html"}])
    assert b[0]["url"] == "https://x/files/a.html"
    assert "attachment_id" not in b[0]


def test_poster_uden_navn_springes_over():
    """En halv reference er vaerre end ingen: klienten ville tegne et hul."""
    assert P.as_blocks([{"filename": "", "url": "u"}]) == []


def test_mcp_app_metadata_foelger_html_blokken_men_kan_ikke_overskrive_referencen():
    blok = P.as_blocks([{
        "filename": "app.html", "mime_type": "text/html;profile=mcp-app",
        "attachment_id": "a1", "metadata": {"mcp_app": {
            "server": "vejr", "tool": "forecast", "arguments": {}, "result": {},
            "type": "image", "attachment_id": "angreb",
        }},
    }])[0]
    assert blok["type"] == "file"
    assert blok["attachment_id"] == "a1"
    assert blok["mcp_app"]["server"] == "vejr"


def test_persisteringen_haefter_dem_bagest(monkeypatch):
    """Koblingen. Uden den kan alt ovenfor virke og stadig ikke vises."""
    from core.services import visible_runs_outcomes as O

    class _Run:
        run_id = "run-9"
    P.note("run-9", filename="ny.html", url="https://x/files/ny.html",
           mime_type="text/html")
    ud = O._med_udgivne_filer([{"type": "text", "text": "hej"}], _Run())
    assert [b["type"] for b in ud] == ["text", "file"]
    assert ud[-1]["filename"] == "ny.html"


def test_ingen_udgivne_filer_lader_blokkene_vaere(monkeypatch):
    """Kontrolarm. En tom blok ville faa klienten til at tegne et hul."""
    from core.services import visible_runs_outcomes as O

    class _Run:
        run_id = "run-tom"
    ind = [{"type": "text", "text": "hej"}]
    assert O._med_udgivne_filer(ind, _Run()) == ind


def test_persisteringen_KALDER_den_faktisk():
    """DEN egentlige kobling.

    Testen ovenfor kalder hjaelperen direkte og bestaar derfor ogsaa hvis
    kaldestedet forsvinder - maalt: fjernes linjen i content_json-grenen,
    bliver alle proever groenne alligevel. En hjaelper uden kalder viser
    ingenting, og det er praecis den fejl hele denne fil handler om.
    """
    import inspect
    from core.services import visible_runs_outcomes as O
    kilde = inspect.getsource(O)
    assert "_med_udgivne_filer(_blokke, run)" in kilde, (
        "content_json-grenen kalder ikke laengere _med_udgivne_filer - "
        "udgivne filer vil ikke naa klienten"
    )


# ── Genererede billeder (13/9-2026) ─────────────────────────────────────────
# Samme hul, anden kilde: billed-værktøjerne registrerede billedet som
# attachment — men lagde det ALDRIG på turen. Filen fandtes, opslaget fandtes,
# og ingen besked pegede på den. Klienten renderer efter blokke → usynligt.


def test_genereret_billede_baerer_attachment_id():
    """Et genereret billede hentes over /attachments/image/{id} — ikke /files/."""
    P.note("run-g", filename="a.png", mime_type="image/png",
           size_bytes=42, attachment_id="att-1")
    b = P.as_blocks(P.take("run-g"))
    assert b[0]["attachment_id"] == "att-1"
    assert b[0]["kilde"] == "generated"
    assert "url" not in b[0]


def test_post_uden_hentbar_reference_afvises():
    """Hverken attachment_id eller url → en blok klienten ikke kan fylde."""
    P.note("run-g", filename="a.png", mime_type="image/png")
    assert P.take("run-g") == []


def test_publish_file_laeser_den_run_id_executoren_stamper():
    """REGRESSION (målt 13/9-2026): `publish_file` læste `_runtime_run_id`, men
    executoren (`simple_tool_executor._prepare_call`) stamper `_runtime_turn_id`.
    `note()` fik derfor ALTID tom run_id og returnerede straks — udgivne filer
    blev aldrig hæftet, selvom hele mekanismen var bygget til det. Fejlen var
    usynlig fordi begge sider af koblingen så korrekte ud hver for sig.

    4/10-2026: `_exec_publish_file` blev UDSKILT til `publish_file_tool.py`
    (Boy Scout, da filer blev per bruger). Vagten pegede på den fil
    funktionen tilfældigvis lå i, ikke på funktionen — og en vagt der følger
    en fil frem for sin kode bliver grøn på det forkerte sted. Nu læses
    funktionens EGEN kilde.
    """
    import inspect
    from core.tools.publish_file_tool import _exec_publish_file
    kilde = inspect.getsource(_exec_publish_file)
    assert 'args.get("_runtime_turn_id")' in kilde, (
        "publish_file læser ikke den nøgle executoren stammer "
        "(_runtime_turn_id) — udgivne filer bliver aldrig hæftet"
    )


def test_billedvaerktoejet_haefter_billedet_paa_turen(monkeypatch):
    """FUNKTIONEL kobling: kald værktøjet og se at posten ligger på turen.

    Uden dette kan registreringen virke og billedet stadig være usynligt — det
    var præcis tilstanden 13/9-2026.
    """
    from core.tools import openrouter_image_tools as OI
    monkeypatch.setattr(OI, "generate_image", lambda **kw: {
        "status": "ok", "path": "/tmp/x/tegning.png", "bytes": 10,
        "media_type": "image/png", "cost_usd": 0.03, "attachment_id": "att-9",
    })
    OI._exec_openrouter_image({"prompt": "en kat", "_runtime_turn_id": "run-z"})
    poster = P.take("run-z")
    assert len(poster) == 1
    assert poster[0]["attachment_id"] == "att-9"
    assert poster[0]["filename"] == "tegning.png"


def test_billedvaerktoejet_haefter_alle_valg_paa_turen(monkeypatch):
    from core.tools import openrouter_image_tools as OI
    monkeypatch.setattr(OI, "generate_image", lambda **kw: {
        "status": "ok", "path": "/tmp/x/a.png", "bytes": 10,
        "media_type": "image/png", "cost_usd": 0.03, "attachment_id": "att-a",
        "images": [
            {"path": "/tmp/x/a.png", "bytes": 10, "media_type": "image/png", "attachment_id": "att-a"},
            {"path": "/tmp/x/b.png", "bytes": 11, "media_type": "image/png", "attachment_id": "att-b"},
        ],
    })
    OI._exec_openrouter_image({"prompt": "to katte", "_runtime_turn_id": "run-to"})
    assert [p["attachment_id"] for p in P.take("run-to")] == ["att-a", "att-b"]


def test_redigering_haefter_ogsaa(monkeypatch):
    """Redigerings-vejen er en selvstændig exec — den skal hæfte for sig."""
    from core.tools import openrouter_image_tools as OI
    monkeypatch.setattr(OI, "edit_image", lambda **kw: {
        "status": "ok", "path": "/tmp/x/ret.png", "bytes": 11,
        "media_type": "image/png", "cost_usd": 0.03, "attachment_id": "att-10",
    })
    OI._exec_openrouter_image_edit(
        {"prompt": "gør den blå", "reference": "/tmp/x/a.png",
         "_runtime_turn_id": "run-e"})
    poster = P.take("run-e")
    assert len(poster) == 1 and poster[0]["attachment_id"] == "att-10"


def test_billedvaerktoejet_uden_tur_haefter_intet(monkeypatch):
    """Kontrolarm: kaldes værktøjet uden for en tur (fx direkte via bash), er
    der ingen run_id — og posten må ikke lægges på en tilfældig tur."""
    from core.tools import openrouter_image_tools as OI
    monkeypatch.setattr(OI, "generate_image", lambda **kw: {
        "status": "ok", "path": "/tmp/x/a.png", "bytes": 10,
        "media_type": "image/png", "cost_usd": 0.03, "attachment_id": "att-1",
    })
    OI._exec_openrouter_image({"prompt": "en kat"})
    assert P.take("") == []


# ── Video er ikke en fil man henter, men noget man ser (28/9-2026) ───────────
#
# `as_blocks` delte verden i to: `image` eller `file`. En genereret video endte
# derfor som et download-kort. Billeder fik deres egen type 12/9 af praecis
# samme grund — en fil ingen kan SE er ikke leveret.


def test_video_faar_sin_egen_bloktype():
    blok = P.as_blocks([{"filename": "klip.mp4", "mime_type": "video/mp4",
                         "attachment_id": "aid-1"}])[0]
    assert blok["type"] == "video"


def test_video_baerer_SAMME_reference_felter_som_et_billede():
    """Klienten skal kunne hente den uden en ny vej op."""
    p = {"filename": "k.mp4", "mime_type": "video/mp4", "attachment_id": "aid-1"}
    video = P.as_blocks([p])[0]
    billede = P.as_blocks([{**p, "filename": "b.png", "mime_type": "image/png"}])[0]
    assert video.keys() == billede.keys()
    assert video["attachment_id"] == "aid-1" and video["kilde"] == "generated"


def test_en_UDGIVET_video_baerer_url_ikke_attachment():
    blok = P.as_blocks([{"filename": "k.mp4", "mime_type": "video/mp4",
                         "url": "/files/k.mp4"}])[0]
    assert blok["type"] == "video" and blok["kilde"] == "published"
    assert blok["url"] == "/files/k.mp4"


def test_alle_video_mimes_taeller_ikke_kun_mp4():
    """quicktime og webm er lige saa meget video. Et praefiks, ikke en liste."""
    for mime in ("video/mp4", "video/quicktime", "video/webm", "video/x-matroska"):
        assert P.as_blocks([{"filename": "k", "mime_type": mime}])[0]["type"] == "video", mime


def test_billeder_og_filer_er_UROERTE():
    """Rettelsen maa ikke flytte noget der virkede."""
    assert P.as_blocks([{"filename": "b", "mime_type": "image/png"}])[0]["type"] == "image"
    for mime in ("application/zip", "text/plain", "application/pdf", ""):
        assert P.as_blocks([{"filename": "f", "mime_type": mime}])[0]["type"] == "file", mime


def test_et_mime_der_blot_INDEHOLDER_video_er_ikke_en_video():
    """`application/video-manifest` er ikke noget man afspiller. Praefiks, ikke
    delstreng — ellers ville en klient tegne en afspiller om ingenting."""
    assert P.as_blocks([{"filename": "m", "mime_type": "application/video-manifest"}])[0]["type"] == "file"


def test_samme_medie_fra_samme_vaerktoejskald_noteres_kun_een_gang() -> None:
    """Stabil medieidentitet: retry/polling må ikke give dublet-blokke."""
    from core.services import published_files as pf

    pf._nulstil_for_tests()
    for _ in range(3):
        pf.note("run-d", filename="a.png", attachment_id="att-1", tool_use_id="tu-1")
    pf.note("run-d", filename="a.png", attachment_id="att-1", tool_use_id="tu-2")  # andet kald: egen placering
    pf.note("run-d", filename="b.png", attachment_id="att-2", tool_use_id="tu-1")
    assert [(p["attachment_id"], p["tool_use_id"]) for p in pf.peek("run-d")] == [
        ("att-1", "tu-1"), ("att-1", "tu-2"), ("att-2", "tu-1"),
    ]
    pf._nulstil_for_tests()
