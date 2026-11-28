"""Turblok-akkumulatoren — nu direkte testbar.

Udskilt fra `visible_runs.py` 2026-09-09. Før var den fem løse variabler og
fire lukninger inde i `_stream_visible_run`, og
`tests/test_turn_accumulator_wiring.py` måtte teste kontrakten indirekte:
«kan ikke importeres direkte uden at mocke hele streamet».

Det kan den nu. Testene her rammer selve objektet; wiring-testen bliver stående
som dækning af den rene blok-bygger den fodrer.
"""
from __future__ import annotations

from core.services.visible_turn_accumulator import TurnAccumulator, coerce_tool_input


class _FakeResultat:
    def __init__(self, tool_call_id: str, content: str) -> None:
        self.tool_call_id = tool_call_id
        self.content = content


# ── tekst-segmenter: hele grunden til at objektet findes ─────────────────

def test_tekst_i_traek_samles_i_ET_segment():
    a = TurnAccumulator()
    a.add_text("Jeg ")
    a.add_text("kigger.")
    assert a.text_segments == ["Jeg kigger."]


def test_et_vaerktoejskald_LUKKER_segmentet():
    """Uden lukningen smelter fortællingen før og efter et kald sammen til én,
    og turen kan ikke længere genfortælles som den blev til."""
    a = TurnAccumulator()
    a.add_text("Først kigger jeg.")
    a.close_segment()
    a.add_text("Så retter jeg.")
    assert a.text_segments == ["Først kigger jeg.", "Så retter jeg."]


def test_tom_tekst_aabner_ikke_et_segment():
    a = TurnAccumulator()
    a.add_text("")
    assert a.text_segments == []


# ── rækkefølge ───────────────────────────────────────────────────────────

def test_raekkefoelgen_registreres_som_den_kom():
    a = TurnAccumulator()
    a.note_text(); a.note_tool(); a.note_text()
    assert a.interleave == ["text", "tool", "text"]


# ── værktøjskald: to former, samme resultat ──────────────────────────────

def test_openai_formen_faar_sine_argumenter_PARSET():
    """`function.arguments` kommer som en JSON-STRENG. Uden parsing gemmer
    content_json en rå streng som klienten renderer garbled — og som er en
    dobbelt-sandhed mod resten, der er dicts."""
    a = TurnAccumulator()
    a.add_tools([{"id": "c1", "function": {"name": "bash", "arguments": '{"command": "ls"}'}}], [])
    assert a.tool_calls == [{"id": "c1", "round_id": "c1", "name": "bash", "input": {"command": "ls"}}]


def test_den_flade_form_virker_ogsaa():
    a = TurnAccumulator()
    a.add_tools([{"id": "c2", "name": "read_file", "input": {"path": "x.py"}}], [])
    assert a.tool_calls[0]["name"] == "read_file"
    assert a.tool_calls[0]["input"] == {"path": "x.py"}


def test_manglende_navn_bliver_til_tool():
    a = TurnAccumulator()
    a.add_tools([{"id": "c3"}], [])
    assert a.tool_calls[0]["name"] == "tool"


def test_resultater_laeses_af_attributter():
    a = TurnAccumulator()
    a.add_tools([], [_FakeResultat("c1", "output")])
    assert a.tool_results == [
        {"tool_use_id": "c1", "status": "done", "content": "output", "is_error": False},
    ]


def test_en_fejl_i_opsamlingen_forplanter_sig_ALDRIG_til_streamet():
    """En kosmetisk detalje må ikke kunne afbryde et svar der ellers virkede."""
    class Sprængfarlig:
        @property
        def tool_call_id(self):  # pragma: no cover — kaldes via getattr
            raise RuntimeError("bum")
    a = TurnAccumulator()
    a.add_tools([], [Sprængfarlig()])          # må ikke kaste
    assert a.tool_results == []


# ── argument-normalisering ───────────────────────────────────────────────

def test_coerce_haandterer_dict_streng_og_vroevl():
    assert coerce_tool_input({"a": 1}) == {"a": 1}
    assert coerce_tool_input('{"a": 1}') == {"a": 1}
    assert coerce_tool_input("ikke json") == {}
    assert coerce_tool_input('"en streng"') == {}   # gyldig JSON, men ikke et objekt
    assert coerce_tool_input(None) == {}


# ── udtag ────────────────────────────────────────────────────────────────

def test_blokke_bygges_i_den_registrerede_raekkefoelge():
    a = TurnAccumulator()
    a.add_text("Jeg kigger i filen.")
    a.note_text()
    a.close_segment()
    a.add_tools([{"id": "c1", "name": "read_file", "input": {"path": "x.py"}}],
                [_FakeResultat("c1", "indhold")])
    a.note_tool()
    blokke = a.build_blocks("Færdig.")
    typer = [b.get("type") for b in blokke]
    assert "tool_use" in typer and "text" in typer
    assert typer.index("text") < typer.index("tool_use")


def test_en_tom_tur_giver_falsy_blokke():
    """Kaldstedet bruger `... or None`; en tom liste skal derfor være falsy og
    ikke en tom struktur der persisteres."""
    assert not TurnAccumulator().build_blocks("")


def test_skill_surface_staar_foerst_i_blokkene():
    from core.services.visible_turn_accumulator import TurnAccumulator
    acc = TurnAccumulator()
    acc.skill_surface = {"type": "skill_surface", "matches": [{"name": "xlsx", "score": 0.8, "primary": True}], "primary": True}
    acc.add_text("svar")
    acc.note_text()
    blokke = acc.build_blocks("svar")
    assert blokke[0]["type"] == "skill_surface"
    # Tekstblokken baerer ogsaa sin fase (`_mark_text_phases`, indfoert 20/10).
    # Testen tjekker tekst og fase hver for sig, saa den ikke laaser et felt
    # den ikke handler om — den fejlede 26/10-2026 paa netop det.
    assert blokke[1]["type"] == "text"
    assert blokke[1]["text"] == "svar"
    assert blokke[1]["phase"] == "final_answer"


def test_uden_skill_surface_ingen_ekstra_blok():
    from core.services.visible_turn_accumulator import TurnAccumulator
    acc = TurnAccumulator()
    acc.add_text("svar")
    acc.note_text()
    assert [b["type"] for b in acc.build_blocks("svar")] == ["text"]


def test_tanketid_varer_til_naeste_blok_begynder():
    """17/9-2026: serveren talte kun mens tanke-teksten strømmede (0,4-1,7 s),
    desk live til næste blok (7 s). Tallet forsvandt når den gemte besked
    overtog. Nu samme mål: fra tanken begynder til modellen går videre."""
    tid = [100.0]
    a = TurnAccumulator(ur=lambda: tid[0])
    a.add_thinking("lad mig se")
    tid[0] = 100.8
    a.add_thinking(" …og så")
    tid[0] = 107.0          # modellen skriver kaldet færdigt
    a.note_tool()
    tid[0] = 150.0          # værktøjet kører — tæller IKKE med
    a.add_thinking("næste")
    tid[0] = 102.0 + 150.0 - 100.0
    a.note_text()
    assert a.thinking_seconds() == [7.0, 2.0]


def test_aaben_tanke_uden_efterfoelger_beholder_sin_strømtid():
    tid = [10.0]
    a = TurnAccumulator(ur=lambda: tid[0])
    a.add_thinking("a")
    tid[0] = 11.5
    a.add_thinking("b")
    assert a.thinking_seconds() == [1.5]


# ── Udfaldet skal overleve lagringen (18/9-2026) ─────────────────────────
#
# Her stod «done»/False hardkodet. Maalt paa CT105: 4.885 af 4.885 gemte
# resultater var succeser. Live stod en fejl alene i traaden (stroemmen bar
# status); efter genindlaesning var den foldet ind i gruppen som en succes.

def test_en_fejl_gemmes_som_en_fejl():
    from core.services.visible_followup_events import ToolResult
    a = TurnAccumulator()
    a.add_tools([], [ToolResult("c1", "bash", "exit 1", status="error")])
    assert a.tool_results == [
        {"tool_use_id": "c1", "status": "error", "content": "exit 1", "is_error": True},
    ]


def test_samme_regel_som_stroemmen():
    # Stroemmen afgoer fejl med er_fejlstatus. Var reglen skrevet to steder,
    # kunne de to sider vaere uenige om samme kald.
    from core.services.visible_followup_events import FEJL_STATUSSER, ToolResult
    for s in FEJL_STATUSSER:
        a = TurnAccumulator()
        a.add_tools([], [ToolResult("c1", "x", "y", status=s.upper())])
        assert a.tool_results[0]["is_error"] is True, s
    a = TurnAccumulator()
    a.add_tools([], [ToolResult("c1", "x", "y", status="ok")])
    assert a.tool_results[0]["is_error"] is False


def test_hele_kaeden_fra_runde_til_gemt_blok():
    """Fra vaerktoejslagets runde-resultat til den blok der gemmes i content_json."""
    from core.services.visible_followup_results import to_followup_results
    kald = [{"id": "c1", "name": "bash", "input": {"command": "false"}},
            {"id": "c2", "name": "read_file", "input": {"path": "x"}}]
    runde = [{"tool_name": "bash", "status": "error", "result_text": "exit 1"},
             {"tool_name": "read_file", "status": "ok", "result_text": "indhold"}]
    a = TurnAccumulator()
    a.add_tools(kald, to_followup_results(kald, runde, {}))
    udfald = {r["tool_use_id"]: r["status"] for r in a.tool_results}
    assert udfald == {"c1": "error", "c2": "done"}


# ── Runde-etiketter gemmes (19/9-2026) ────────────────────────────────────
#
# Før blev etiketten kun streamet; efter en genindlæsning var den væk. Nu
# gemmes den som Claude Desktops egen blok: {type, summary,
# preceding_tool_use_ids}.

def _synlige(blokke):
    """Blokke klienterne faktisk tegner. `progress` giver `null` i begge."""
    return [b for b in blokke if b.get("type") != "progress"]


def test_etiketten_gemmes_som_tool_use_summary():
    a = TurnAccumulator()
    a.add_tools([{"id": "c1", "name": "read_file", "input": {"path": "x"}}], [])
    a.add_round_label({"run_id": "r", "round": 1, "etiket": "Fandt fejlen", "tool_use_ids": ["c1"]})
    blokke = a.build_blocks("svar")
    assert {"type": "tool_use_summary", "summary": "Fandt fejlen",
            "preceding_tool_use_ids": ["c1"]} in blokke


def test_svaret_er_det_SIDSTE_man_ser():
    """Etiketten laa foer bagest, og saa stod den dér hvor svaret skulle vaere.

    Maalt 28/9-2026: 4.027 `tool_use_summary`-blokke efter svaret paa syv dage,
    ~5 pr. besked. Desks raekkemodel lægger alt efter sidste kald i
    svar-sektionen, saa Bjoern saa «et vaerktoejskald og en syntese i stedet
    for den endelige besked». Etiketten skal ligge foer svaret.
    """
    a = TurnAccumulator()
    a.add_tools([{"id": "c1", "name": "read_file", "input": {"path": "x"}}], [])
    a.add_round_label({"etiket": "Fandt fejlen", "tool_use_ids": ["c1"]})
    synlige = _synlige(a.build_blocks("det endelige svar"))
    assert synlige[-1]["type"] == "text"
    assert synlige[-1]["text"] == "det endelige svar"
    # og etiketten staar stadig EFTER sit kald, saa runden ikke deles op
    typer = [b["type"] for b in synlige]
    assert typer.index("tool_use") < typer.index("tool_use_summary") < typer.index("text")


def test_flere_etiketter_beholder_deres_raekkefoelge():
    a = TurnAccumulator()
    a.add_tools([{"id": "c1", "name": "read_file", "input": {"path": "x"}}], [])
    a.add_round_label({"etiket": "Foerst", "tool_use_ids": ["c1"]})
    a.add_round_label({"etiket": "Saa", "tool_use_ids": ["c2"]})
    synlige = _synlige(a.build_blocks("svar"))
    etik = [b["summary"] for b in synlige if b["type"] == "tool_use_summary"]
    assert etik == ["Foerst", "Saa"]
    assert synlige[-1]["type"] == "text"


def test_en_tur_UDEN_svar_beholder_etiketterne_bagest():
    """Er der ingen tekst, er der intet svar at beskytte — og en tom tekstblok
    maa ikke tælle, ellers ville etiketterne lande foer ingenting."""
    a = TurnAccumulator()
    a.add_tools([{"id": "c1", "name": "read_file", "input": {"path": "x"}}], [])
    a.add_round_label({"etiket": "Fandt fejlen", "tool_use_ids": ["c1"]})
    for tom in ("", "   "):
        synlige = _synlige(a.build_blocks(tom))
        assert synlige[-1]["type"] == "tool_use_summary"


# ── placeringen som ren funktion ─────────────────────────────────────────
#
# De to egenskaber herunder kan ikke naas gennem TurnAccumulator uden at bygge
# en hel tur med interleave-log; de bor i hjaelperen, saa de proeves dér. To
# mutationer slap forbi uden dem: «tom tekst taeller som et svar» og «brug den
# FOERSTE tekstblok i stedet for den sidste».

def _laeg(blokke, etiketter):
    from core.services.visible_turn_accumulator import _med_etiketter_foer_svaret
    return _med_etiketter_foer_svaret(blokke, etiketter)


def test_etiketterne_laegges_foer_den_SIDSTE_tekst():
    """En tur kan have prosa undervejs. Ramte vi den foerste tekstblok, ville
    etiketterne lande midt i arbejdet — og svaret stod stadig ikke sidst."""
    blokke = [
        {"type": "text", "text": "Jeg kigger paa det."},
        {"type": "tool_use", "id": "c1", "name": "read_file"},
        {"type": "tool_result", "tool_use_id": "c1"},
        {"type": "text", "text": "Her er svaret."},
    ]
    ud = _laeg(blokke, [{"type": "tool_use_summary", "summary": "Fandt fejlen"}])
    assert [b["type"] for b in ud] == [
        "text", "tool_use", "tool_result", "tool_use_summary", "text"]
    assert ud[-1]["text"] == "Her er svaret."


def test_en_TOM_tekstblok_er_ikke_et_svar():
    """Et tomt segment maa ikke tælle, ellers lander etiketterne foer ingenting
    og den rigtige hale staar stadig bagest."""
    blokke = [
        {"type": "tool_use", "id": "c1", "name": "read_file"},
        {"type": "text", "text": "   "},
    ]
    ud = _laeg(blokke, [{"type": "tool_use_summary", "summary": "x"}])
    assert [b["type"] for b in ud] == ["tool_use", "text", "tool_use_summary"]


def test_uden_etiketter_roeres_listen_ikke():
    blokke = [{"type": "text", "text": "svar"}]
    assert _laeg(blokke, []) == blokke


def test_opslaget_paa_id_er_uroert():
    """Etiketten haefter sig paa sine kald via ids, ikke paa en plads — det var
    hele grunden til at den maatte kunne flyttes."""
    a = TurnAccumulator()
    a.add_tools([{"id": "c1", "name": "read_file", "input": {"path": "x"}}], [])
    a.add_round_label({"etiket": "Fandt fejlen", "tool_use_ids": ["c1", "c2"]})
    etik = [b for b in a.build_blocks("svar") if b["type"] == "tool_use_summary"][0]
    assert etik["preceding_tool_use_ids"] == ["c1", "c2"]


def test_samme_etiket_to_gange_gemmes_een_gang():
    # Den kan komme ved næste rundes start OG ved turens sidste høst.
    a = TurnAccumulator()
    e = {"etiket": "Fandt fejlen", "tool_use_ids": ["c1", "c2"]}
    a.add_round_label(e)
    a.add_round_label(dict(e))
    assert len(a.round_labels) == 1


def test_etiket_uden_kald_eller_tekst_gemmes_ikke():
    # Uden ids kan den ikke hæfte sig på sin runde.
    a = TurnAccumulator()
    a.add_round_label({"etiket": "x y", "tool_use_ids": []})
    a.add_round_label({"etiket": "  ", "tool_use_ids": ["c1"]})
    a.add_round_label(None)  # type: ignore[arg-type]
    assert a.round_labels == []


def test_taenke_resumeet_gemmes_paa_gruppens_blok():
    """Visningen «thinking»: resuméet skal overleve en genindlæsning."""
    from core.services.visible_turn_accumulator import TurnAccumulator
    t = TurnAccumulator()
    t.add_round_label({"etiket": "Rettede login", "tool_use_ids": ["t1"], "tanke_resume": "Ville tjekke ruten"})
    t.add_round_label({"etiket": "", "tool_use_ids": ["t2"], "tanke_resume": "Læste testen først"})
    t.add_round_label({"etiket": "", "tool_use_ids": ["t3"]})
    assert t.round_labels == [
        {"type": "tool_use_summary", "summary": "Rettede login", "preceding_tool_use_ids": ["t1"], "thinking_summary": "Ville tjekke ruten"},
        {"type": "tool_use_summary", "summary": "", "preceding_tool_use_ids": ["t2"], "thinking_summary": "Læste testen først"},
    ]


# ── svaret sidst: kald efter den afsluttende besked ─────────────────────────


def test_et_kald_efter_svaret_flyttes_op_foer_det():
    """Kvitteringen må ikke blive svaret.

    Målt 8/10-2026: et internt kald (fx `decision_create`) lå EFTER den
    afsluttende tekst. Klienten sætter skillerummet ved det sidste
    værktøjskald, så kvitteringen stod som svaret og beskeden blev et
    mellemsvar. Uden `_med_svaret_sidst` fejler denne test.
    """
    from core.services.visible_turn_accumulator import TurnAccumulator
    t = TurnAccumulator()
    t.add_text("Her er svaret.")
    t.note_text()
    t.close_segment()
    t.add_tools(
        [{"id": "c1", "function": {"name": "decision_create", "arguments": {"directive": "x"}}}],
        [],
    )
    t.note_tool()
    blokke = t.build_blocks("Her er svaret.")
    typer = [b["type"] for b in blokke]
    # Klientens skillerum er det sidste tool_use — svaret skal ligge EFTER det.
    assert typer.index("text") > max(i for i, x in enumerate(typer) if x == "tool_use")
    assert blokke[typer.index("text")]["text"] == "Her er svaret."


def test_et_svar_UDEN_hale_roeres_ikke():
    """Er svaret allerede sidst, er listen uændret."""
    from core.services.visible_turn_accumulator import TurnAccumulator
    t = TurnAccumulator()
    t.add_tools([{"id": "c1", "function": {"name": "read_file", "arguments": {"path": "a.py"}}}], [])
    t.note_tool()
    t.add_text("Svaret til sidst.")
    t.note_text()
    t.close_segment()
    blokke = t.build_blocks("Svaret til sidst.")
    typer = [b["type"] for b in blokke]
    assert typer.index("text") > max(i for i, x in enumerate(typer) if x == "tool_use")
    assert typer.count("tool_use") == 1


def test_et_RIGTIGT_kald_efter_svaret_roeres_IKKE():
    """Rækkefølgen fortæller turen som den blev til — den må ikke omskrives.

    Kontrakten fra 2026-09-02: et rigtigt værktøj efter teksten ER arbejde der
    skete i den rækkefølge. Kun bogførings-kald flyttes.
    """
    from core.services.visible_turn_accumulator import TurnAccumulator
    t = TurnAccumulator()
    t.add_text("Jeg kigger i filen.")
    t.note_text()
    t.close_segment()
    t.add_tools([{"id": "c1", "function": {"name": "read_file", "arguments": {"path": "x.py"}}}], [])
    t.note_tool()
    blokke = t.build_blocks("Jeg kigger i filen.")
    typer = [b["type"] for b in blokke]
    assert typer.index("text") < typer.index("tool_use"), typer


def test_en_tur_UDEN_svar_beholder_halen_bagest():
    """Uden en tekstblok er der intet svar at beskytte."""
    from core.services.visible_turn_accumulator import TurnAccumulator
    t = TurnAccumulator()
    t.add_tools([{"id": "c1", "function": {"name": "remember_this", "arguments": {}}}], [])
    t.note_tool()
    blokke = t.build_blocks("")
    assert all(b["type"] != "text" for b in blokke)
    assert blokke[0]["type"] == "tool_use"


def test_halens_indbyrdes_raekkefoelge_bevares():
    """Kun placeringen flyttes — kaldene kommer i den orden de skete."""
    from core.services.visible_turn_accumulator import TurnAccumulator
    t = TurnAccumulator()
    t.add_text("Svaret.")
    t.note_text()
    t.close_segment()
    t.add_tools([{"id": "c1", "function": {"name": "remember_this", "arguments": {}}}], [])
    t.note_tool()
    t.add_tools([{"id": "c2", "function": {"name": "suggest_next_task", "arguments": {}}}], [])
    t.note_tool()
    blokke = t.build_blocks("Svaret.")
    navne = [b.get("name") for b in blokke if b["type"] == "tool_use"]
    assert navne == ["remember_this", "suggest_next_task"]
    typer = [b["type"] for b in blokke]
    assert typer.index("text") > max(i for i, x in enumerate(typer) if x == "tool_use")


def test_et_blandet_hale_flyttes_ikke():
    """Er ét af halens kald et rigtigt værktøj, røres listen ikke."""
    from core.services.visible_turn_accumulator import TurnAccumulator
    t = TurnAccumulator()
    t.add_text("Svaret.")
    t.note_text()
    t.close_segment()
    t.add_tools([{"id": "c1", "function": {"name": "read_file", "arguments": {}}}], [])
    t.note_tool()
    t.add_tools([{"id": "c2", "function": {"name": "decision_create", "arguments": {}}}], [])
    t.note_tool()
    blokke = t.build_blocks("Svaret.")
    typer = [b["type"] for b in blokke]
    assert typer.index("text") < typer.index("tool_use"), typer


# ── fremtvungne kald: hollow-promise-værnets runde ──────────────────────────


def test_et_FREMTVUNGET_kald_flyttes_op_foer_svaret():
    """Værnets tvungne kald er ikke arbejde Jarvis valgte.

    Målt 9/10-2026: hollow-promise-værnet tvang et kald i 339 af 369 fyringer
    (``tool_choice="required"``) — overvejende ``bash`` og ``edit_file``, altså
    rigtige værktøjer som listen over bogførings-kald aldrig fangede. De landede
    efter hans afsluttende besked, og klientens skillerum flyttede sig ned under
    dem. Uden ``forced_ids`` fejler denne test.
    """
    from core.services.visible_turn_accumulator import TurnAccumulator
    t = TurnAccumulator()
    t.add_text("Her er svaret.")
    t.note_text()
    t.close_segment()
    t.add_tools(
        [{"id": "c1", "function": {"name": "bash", "arguments": {"command": "ls"}}}],
        [], forced=True,
    )
    t.note_tool()
    blokke = t.build_blocks("Her er svaret.")
    typer = [b["type"] for b in blokke]
    assert typer.index("text") > max(i for i, x in enumerate(typer) if x == "tool_use")
    assert blokke[typer.index("text")]["text"] == "Her er svaret."


def test_det_SAMME_kald_uden_tvang_roeres_ikke():
    """Kontrakten holder: kun tvangen flytter kaldet, ikke værktøjets navn."""
    from core.services.visible_turn_accumulator import TurnAccumulator
    t = TurnAccumulator()
    t.add_text("Jeg kigger i filen.")
    t.note_text()
    t.close_segment()
    t.add_tools(
        [{"id": "c1", "function": {"name": "bash", "arguments": {"command": "ls"}}}],
        [], forced=False,
    )
    t.note_tool()
    blokke = t.build_blocks("Jeg kigger i filen.")
    typer = [b["type"] for b in blokke]
    assert typer.index("text") < typer.index("tool_use"), typer


# ── kaldet i MIDTEN: svar → internt kald → afrunding ───────────────────────


def test_et_kald_i_MIDTEN_flyttes_op_foer_svaret():
    """Den dominerende form — og den den første regel ikke fangede.

    Målt 9/10-2026 i denne samtale: blok 134 var et 2.413-tegns svar, blok
    135 `suggest_next_task`, og blok 156 en kort afrunding. Ankret på den
    sidste TEKSTBLOK (afrundingen) fandt ingen hale og flyttede intet, så
    det rigtige svar blev liggende i «arbejde» mens afrundingen blev
    «svaret». 9 af 13 fyrede runs havde denne form. Uden den udvidede regel
    fejler denne test.
    """
    from core.services.visible_turn_accumulator import TurnAccumulator
    t = TurnAccumulator()
    t.add_tools([{"id": "c1", "function": {"name": "bash", "arguments": {"command": "ls"}}}], [])
    t.note_tool()
    t.add_text("Her er det rigtige svar.")
    t.note_text()
    t.close_segment()
    t.add_tools(
        [{"id": "c2", "function": {"name": "suggest_next_task", "arguments": {}}}], [],
    )
    t.note_tool()
    t.add_text("Kort afrunding.")
    t.note_text()
    t.close_segment()
    blokke = t.build_blocks("")
    typer = [b["type"] for b in blokke]
    assert typer.index("text") > max(i for i, x in enumerate(typer) if x == "tool_use"), typer
    tekster = [b["text"] for b in blokke if b["type"] == "text"]
    assert tekster == ["Her er det rigtige svar.", "Kort afrunding."], tekster


def test_et_RIGTIGT_kald_i_midten_roeres_IKKE():
    """Kontrakten holder også for det udvidede anker.

    Et rigtigt værktøj efter svaret er arbejde der skete — ankret er det
    SIDSTE kald Jarvis selv valgte, så en senere rigtig kald blokerer
    flytningen, selv om der ligger et bogførings-kald efter det.
    """
    from core.services.visible_turn_accumulator import TurnAccumulator
    t = TurnAccumulator()
    t.add_tools([{"id": "c1", "function": {"name": "bash", "arguments": {}}}], [])
    t.note_tool()
    t.add_text("Jeg kigger i filen.")
    t.note_text()
    t.close_segment()
    t.add_tools([{"id": "c2", "function": {"name": "read_file", "arguments": {}}}], [])
    t.note_tool()
    t.add_tools([{"id": "c3", "function": {"name": "decision_create", "arguments": {}}}], [])
    t.note_tool()
    blokke = t.build_blocks("")
    typer = [b["type"] for b in blokke]
    # Teksten bliver hvor den var — efter bash, før read_file.
    assert typer.index("text") == 1, typer
    assert typer[2] == "tool_use"


def test_svaret_er_final_answer_ogsaa_naar_et_tvunget_kald_flyttes_op():
    """Fasen skal beskrive den rækkefølge klienten FAAR — ikke den streamede.

    Målt 26/10-2026: ``_build_turn_blocks`` satte fasen mens blokkene endnu stod
    i stream-rækkefølgen. Flyttede ``_med_interne_kald_foer_svaret`` bagefter et
    fremtvunget kald op foran svaret, stod svaret pludselig EFTER det sidste
    kald — men fasen sagde ``commentary``, fordi den var sat før flytningen.
    Desk lægger alt med ``phase === 'commentary'`` i arbejdsblokken
    (``chatFlowModel.ts``), så turens eneste svar forsvandt ind i folden og
    kvitteringen blev det synlige svar.

    Uden ``_mark_text_phases`` efter omorganiseringen fejler denne test.
    """
    from core.services.visible_turn_accumulator import TurnAccumulator
    t = TurnAccumulator()
    t.add_text("Det er mit endelige svar.")
    t.note_text()
    t.close_segment()
    t.add_tools(
        [{"id": "c1", "function": {"name": "bash", "arguments": {"command": "ls"}}}],
        [], forced=True,
    )
    t.note_tool()
    blokke = t.build_blocks("Det er mit endelige svar.")
    tekster = [b for b in blokke if b.get("type") == "text"]
    assert tekster, "turen mistede sin tekstblok"
    assert tekster[-1]["phase"] == "final_answer", (
        f"svaret blev {tekster[-1]['phase']!r} — desk folder det ind i arbejdet"
    )


def test_mellemsyntesen_forbliver_commentary():
    """Vagten må ikke gøre AL tekst til svar: syntesen før et kald er arbejde."""
    from core.services.visible_turn_blocks import _build_turn_blocks
    blokke = _build_turn_blocks(
        text="Det endelige svar.",
        tool_calls=[{"id": "t1", "name": "bash", "input": {}}],
        tool_results=[{"tool_use_id": "t1", "content": "ok", "status": "done"}],
        interleave=["text", "tool", "text"],
        text_segments=["Jeg tjekker lige.", "Det endelige svar."],
    )
    tekster = [b for b in blokke if b.get("type") == "text"]
    assert [b["phase"] for b in tekster] == ["commentary", "final_answer"]
