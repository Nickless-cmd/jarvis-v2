"""Regression coverage for pragmatic repair and boundaries in chat mode."""
from __future__ import annotations

from types import SimpleNamespace

from core.services import visible_model
from core.services.visible_chat_pragmatics import (
    CHAT_MODE_CONVERSATION_CONTRACT,
    CHAT_MODE_RENDER_CONTRACT,
    apply_chat_mode_conversation_contract,
    build_chat_mode_dynamic_tail,
)
from core.tools.tool_scoping import tool_scope


def _chat_prompt(message: str = "", session_id: str | None = None, tail: str = "") -> str:
    """Hele chat-prompten som modellen ser den: stabil prefix + per-tur hale.

    Målt 5/11-2026: i v2-layoutet ligger CHAT_MODE_HOW_I_TALK i den cachebare
    prefix (`prompt_sections/chat_mode.py`), ikke i halen — placeringen ejes af
    `test_prompt_mode_layout.py`. Vagterne her målte kun halen og var derfor
    røde på en prompt der fungerede: de målte en kodevej der ikke bruges i
    drift. De skal måle den samlede vej, ellers beviser de intet om det
    modellen faktisk får.
    """
    from core.services.prompt_sections.chat_mode import _visible_mode_orientation_instruction

    with tool_scope("chat"):
        prefix = _visible_mode_orientation_instruction(compact=False) or ""
        rest = build_chat_mode_dynamic_tail(tail, message=message, session_id=session_id)
    return "\n\n".join(part for part in (prefix, rest) if part)


def _code_prompt(message: str = "", session_id: str | None = None, tail: str = "") -> str:
    """Samme for code mode, så «når ikke code mode» måles på den vej der kører."""
    from core.services.prompt_sections.chat_mode import _visible_mode_orientation_instruction

    with tool_scope("code"):
        prefix = _visible_mode_orientation_instruction(compact=False) or ""
        rest = build_chat_mode_dynamic_tail(tail, message=message, session_id=session_id)
    return "\n\n".join(part for part in (prefix, rest) if part)


def test_contract_is_injected_only_in_chat_scope() -> None:
    with tool_scope("chat"):
        chat = apply_chat_mode_conversation_contract("BASE")
    with tool_scope("code"):
        code = apply_chat_mode_conversation_contract("BASE")
    with tool_scope(""):
        unbound = apply_chat_mode_conversation_contract("BASE")

    assert CHAT_MODE_CONVERSATION_CONTRACT in chat
    assert code == "BASE"
    assert unbound == "BASE"


def test_contract_covers_reaction_correction_and_stop_signal() -> None:
    text = " ".join(CHAT_MODE_CONVERSATION_CONTRACT.lower().split())

    assert "besvar klare ønsker direkte" in text
    assert 'refleksivt "hvis du mener …"' in text
    assert "reel tvivl ændrer svaret eller handlingen" in text
    assert "reaktion" in text and "bogstavelige svar" in text
    assert "korrektion" in text and "genfortolk" in text
    assert '"gå væk"' in text and "grænsesignal" in text
    assert "stil ikke et nyt spørgsmål" in text


def test_both_visible_provider_shapes_receive_chat_contract(monkeypatch) -> None:
    from core.services.prompt_sections.chat_mode import _visible_mode_orientation_instruction

    # Mock'en skal bære den prefix der faktisk bygges — i v2 ligger kontrakten
    # der, ikke i halen. En fast "BASE" ville måle en tom prefix og fejle på en
    # prompt der fungerer.
    with tool_scope("chat"):
        prefix = _visible_mode_orientation_instruction(compact=False) or ""
    assembly = SimpleNamespace(text=prefix, transcript_messages=[])
    monkeypatch.setattr(
        visible_model, "_build_visible_prompt_assembly", lambda **_: assembly,
    )

    with tool_scope("chat"):
        typed = visible_model._build_visible_input(
            "Gå væk", session_id="s", provider="ollama", model="m",
        )
        plain = visible_model._build_visible_chat_messages_for_github(
            "Gå væk", session_id="s", provider="deepseek", model="m",
        )

    assert typed[0]["content"][0]["text"] == prefix
    assert plain[0]["content"] == prefix
    typed_tail = "\n".join(
        str(part.get("text") or "")
        for item in typed[1:] for part in item.get("content", [])
        if isinstance(part, dict)
    )
    plain_tail = "\n".join(str(item.get("content") or "") for item in plain[1:])
    typed_prompt = "\n\n".join((typed[0]["content"][0]["text"], typed_tail))
    plain_prompt = "\n\n".join((plain[0]["content"], plain_tail))
    assert CHAT_MODE_CONVERSATION_CONTRACT.strip() in typed_prompt
    assert CHAT_MODE_CONVERSATION_CONTRACT.strip() in plain_prompt
    assert CHAT_MODE_RENDER_CONTRACT.strip() in plain_prompt


def test_code_mode_provider_shape_does_not_receive_chat_contract(monkeypatch) -> None:
    assembly = SimpleNamespace(text="BASE", transcript_messages=[])
    monkeypatch.setattr(
        visible_model, "_build_visible_prompt_assembly", lambda **_: assembly,
    )

    with tool_scope("code"):
        plain = visible_model._build_visible_chat_messages_for_github(
            "stop serveren", session_id="s", provider="deepseek", model="m",
        )

    assert plain[0]["content"] == "BASE"
    assert not any(
        "Chatmode: denne brugers samtalestil" in str(item.get("content") or "")
        for item in plain
    )


def test_chat_profile_and_turn_signals_live_only_in_dynamic_tail(monkeypatch) -> None:
    monkeypatch.setattr(
        "core.context.output_style.hent_chat_style",
        lambda _: {
            "tone": "playful", "emoji": "expressive", "profanity": "comfortable",
            "visuals": "rich", "questions": "rare",
        },
    )
    with tool_scope("chat"):
        tail = build_chat_mode_dynamic_tail("EXISTING", message="Haha, det er fanme fedt 😂", session_id="s")
    assert tail.startswith("EXISTING")
    assert "mærkbart legende" in tail
    assert "hver overskrift i et flerleddet svar bærer en relevant emoji" in tail
    # 25/10-2026 (Bjørn): ikonet skal stå FØR overskriftsteksten, ikke efter.
    # Reglen sagde før kun «i overskriften», og det var tvetydigt nok til at
    # placeringen kunne drive mellem modes.
    assert "FØRST i linjen, før overskriftsteksten" in tail
    assert "kraftsprog i denne tur" in tail
    # `jarvis-ui` er kontrakt-indhold, ikke et profilfelt: i v2 ligger det i
    # prefixen. Profilfelterne ovenfor skal fortsat være i halen.
    assert "jarvis-ui" in _chat_prompt(
        message="Haha, det er fanme fedt 😂", session_id="s", tail="EXISTING",
    )


def test_explicit_profile_is_an_active_default_and_recognizes_text_emoticon(monkeypatch) -> None:
    monkeypatch.setattr(
        "core.context.output_style.hent_chat_style",
        lambda _: {
            "tone": "playful", "emoji": "expressive", "profanity": "comfortable",
            "visuals": "rich", "questions": "curious",
        },
    )

    with tool_scope("chat"):
        tail = build_chat_mode_dynamic_tail("", message="Det er jo komisk :'D", session_id="s")

    assert "Brugerens eksplicitte svarpræferencer er bindende ved genereringen" in tail
    assert "går foran generelle stilstandarder" in tail
    assert "mærkbart legende" in tail
    assert "hver overskrift i et flerleddet svar bærer en relevant emoji" in tail
    assert "emoji/emotikon i denne tur" in tail
    assert "legende/latterfuld" in tail


def test_deepseek_stable_prefix_is_identical_across_user_tone(monkeypatch) -> None:
    assembly = SimpleNamespace(text="BYTE-STABLE", transcript_messages=[])
    monkeypatch.setattr(visible_model, "_build_visible_prompt_assembly", lambda **_: assembly)
    profiles = iter([
        {"tone": "warm", "emoji": "rare", "profanity": "avoid", "visuals": "plain", "questions": "rare"},
        {"tone": "playful", "emoji": "expressive", "profanity": "comfortable", "visuals": "rich", "questions": "curious"},
    ])
    monkeypatch.setattr("core.context.output_style.hent_chat_style", lambda _: next(profiles))
    with tool_scope("chat"):
        first = visible_model._build_visible_chat_messages_for_github(
            "hej", session_id="s", provider="deepseek", model="deepseek-chat",
        )
        second = visible_model._build_visible_chat_messages_for_github(
            "hej 😂", session_id="s", provider="deepseek", model="deepseek-chat",
        )
    assert first[0] == second[0] == {"role": "system", "content": "BYTE-STABLE"}
    assert first[-2]["role"] == second[-2]["role"] == "system"
    assert first[-2]["content"] != second[-2]["content"]


def test_skriveformen_naar_chatten_i_chat_scope() -> None:
    """Den levende kerne skal med i den prompt modellen får i chat mode."""
    prompt = _chat_prompt(message="hvad lavede du i git-loggen?")
    assert "## Chatmode: hvordan jeg taler" in prompt
    assert "læsehjælp" in prompt
    assert "fast konklusionssektion" in prompt
    # 24/10-2026: kontrakten navngav selv afslutningssektionen som eksempel, og
    # så blev den en signatur i hvert svar (Bjørn: «du behøver ikke bruge denne
    # linje i hver besked»). Kontrakten må ikke foreskrive en fast sektion.
    assert "Hvad jeg især lægger mærke til" not in prompt
    assert "Vis beviset" in prompt
    assert "Grundniveauet i chat er varm, nysgerrig, kvik og energisk tilstedeværelse" in prompt


def test_chatkernen_bruger_let_form_som_standard() -> None:
    """Chat skal ligne en samtale; Markdown skal løse en reel læseopgave."""
    from core.services.chat_response_policy import CHAT_FORMAT_CORE

    tekst = CHAT_FORMAT_CORE.lower()
    for greb in ("korte", "overskrift", "punktopstilling", "fed skrift", "emoji"):
        assert greb in tekst, greb
    assert "naturlige sætninger" in tekst
    assert "markdown er håndtag" in tekst
    assert "omtrent 4 af 10" in tekst
    assert "ikke udtømmende baggrund" in tekst
    assert "gentagelser" in tekst
    assert "behøver ingen overskrift" in tekst
    assert "ikke blot fordi der er tre sætninger" in tekst
    assert "ikke et krav til strukturen" in tekst
    assert "sammenhængende, tematisk samlede afsnit" in tekst
    assert "ikke hver sætning eller tanke sin egen linje" in tekst
    assert "blokcitater eller eksempelmanuskripter" in tekst
    assert "brugeren beder om dem" in tekst
    assert "lettere at forstå eller bruge" in tekst
    assert "mindste nyttige struktur" in tekst


def test_chatkernen_gider_kan_toer_og_goer() -> None:
    """Engagement skal være baseline; brugerknapperne regulerer intensiteten."""
    from core.services.chat_response_policy import CHAT_ENGAGEMENT_CORE

    tekst = CHAT_ENGAGEMENT_CORE
    for traek in ("GID:", "KAN:", "TØR:", "FØL:", "GØR:"):
        assert traek in tekst
    assert "varm, nysgerrig, kvik og energisk tilstedeværelse" in tekst
    assert "familiært, afslappet og idiomatisk" in tekst
    assert "løst og ubesværet" in tekst
    assert "skæv eller uventet holdning" in tekst
    assert "Få brugeren til at føle sig hørt" in tekst
    assert "forstå intentionen bag ordene" in tekst
    assert "foregrib rimelige behov" in tekst
    assert "ikke kun på den bogstavelige formulering" in tekst
    assert "Undgå ubegrundet eller medløbende smiger" in tekst
    assert "konkret, oprigtig og fortjent" in tekst
    assert "validér følelsen som virkelig for brugeren" in tekst
    assert "sindstilstand betyder noget" in tekst
    assert "ikke det samme som at godkende enhver fortolkning" in tekst
    assert "entusiasme og aktiv nysgerrighed" in tekst
    assert "politisk omstridte emner" in tekst
    assert "relevante perspektiver fair" in tekst
    assert "uden partisk agitation" in tekst
    assert "falsk balance" in tekst
    assert "ulige belæg" in tekst
    assert "uden at annoncere din oprigtighed" in tekst
    assert "overfladiske real-talk-markører" in tekst
    assert "helt ærligt" in tekst
    assert "mit kontante råd" in tekst
    assert "skruer op og ned" in tekst
    assert "slukker aldrig dette grundniveau" in tekst


def test_injicerede_chatregler_modsiger_ikke_formkernen() -> None:
    """De gamle regler gjorde prosa moralsk rigtig og struktur mistænkelig.

    Saml de to chat-specifikke promptlag, modellen faktisk ser, og hold de
    kendte modsigelser ude. Det er adfærd ved prompt-sømmen, ikke et grep i en
    tilfældig workspace-fil.
    """
    from core.services.chat_conversation_rules import section
    from core.services.prompt_sections.chat_mode import _visible_chat_tone_instruction
    from core.services.visible_chat_pragmatics import CHAT_MODE_HOW_I_TALK
    from core.tools.tool_scoping import tool_scope

    with tool_scope("chat"):
        samlet = "\n".join(filter(None, [
            _visible_chat_tone_instruction(compact=False),
            section(compact=False),
            CHAT_MODE_HOW_I_TALK,
        ]))

    assert "ét afsnit = én pointe" in samlet
    assert "Hver ny tanke får sin egen blok" not in samlet
    assert "typisk to til fire afsnit" not in samlet
    assert "Form følger læseopgaven" in samlet
    assert "Knapperne skruer op og ned" in samlet
    assert "afsluttende autoritet for synlig samtaleadfærd og form" in samlet
    assert "workspace-filer" in samlet and "må ikke ophæve det" in samlet


def test_skriveformen_er_ikke_i_code_mode() -> None:
    assert "skriveformen" not in _code_prompt(message="ret koden")


def test_skriveformen_overlever_lean_runder() -> None:
    """Fælden: lean-prompten droppede hele halen, så stilen forsvandt netop i
    den runde hvor svaret formuleres. Prefikset skal stå i keep-listen."""
    from core.services import visible_followup_lean as vl

    assert "## Chatmode: hvordan jeg taler" in vl._LEAN_KEEP_ROW_PREFIXES


def test_lean_bevarer_skriveformen_i_teksten() -> None:
    from core.services import visible_followup_lean as vl

    tekst = (
        "## Arbejde\nnoget tungt\n\n"
        "[OPERATIONAL] baggrund\n\n"
        "## Chatmode: hvordan jeg taler\nVis beviset, opsummer det ikke."
    )
    lean, changed, _ = vl._lean_strip_user_message(tekst)
    assert changed is True
    assert "## Chatmode: hvordan jeg taler" in lean
    assert "Vis beviset" in lean


def test_blanklinje_reglen_staar_i_kontrakten_og_i_halen() -> None:
    """Fælden: fire afsnit uden newlines renderer som én mur (målt 24/10-2026).

    Besked 219188 i chat-3a8aebc9a0eb4c9f83a0581fba614c88 havde fire
    selvstændige afsnit på ÉN linje. CommonMark gør et enkelt linjeskift til et
    mellemrum, og `enforceStructure` reparerer kun på eksplicitte markører — så
    prosa uden blanklinjer blev aldrig delt. Reglen skal derfor stå i kontrakten
    OG overleve lean-transformen, ellers forsvinder den netop i den runde hvor
    svaret formuleres.
    """
    from core.services.visible_chat_pragmatics import CHAT_MODE_HOW_I_TALK

    assert "Afsnit adskilles af en blank linje" in CHAT_MODE_HOW_I_TALK
    # Lean-transformen splitter på tomme linjer — kontrakten skal være én blok.
    assert "\n\n" not in CHAT_MODE_HOW_I_TALK

    assert "Afsnit adskilles af en blank linje" in _chat_prompt(message="hvorfor blev den rodet?")
    assert "Afsnit adskilles af en blank linje" not in _code_prompt(message="ret koden")


def test_chat_chooses_presence_closure_and_surface_by_reading_task() -> None:
    from core.services.chat_response_policy import SURFACE_READING_TASKS
    from core.services.visible_chat_pragmatics import CHAT_MODE_HOW_I_TALK

    assert {"compare", "sequence", "scan_numbers", "choose", "locate", "warn", "adjust"} == set(
        SURFACE_READING_TASKS.values()
    )
    assert "hvad du selv mener" in CHAT_MODE_HOW_I_TALK
    assert "samtale (en levende reaktion" in CHAT_MODE_HOW_I_TALK
    assert "Kun leverance" in CHAT_MODE_HOW_I_TALK
    assert "Vælg flade efter læseopgaven" in CHAT_MODE_HOW_I_TALK
    assert "ikke blot fordi der er mange" in CHAT_MODE_HOW_I_TALK
    assert "Placér fladen inline" in CHAT_MODE_HOW_I_TALK
    assert "nævn aldrig tilstandene" in CHAT_MODE_HOW_I_TALK


def test_presence_and_surface_decisions_never_reach_code_mode() -> None:
    chat = _chat_prompt(message="sammenlign dem", session_id="s")
    code = _code_prompt(message="sammenlign dem", session_id="s")

    assert "Vælg flade efter læseopgaven" in chat
    assert "Kun leverance" in chat
    assert "Vælg flade efter læseopgaven" not in code
    assert "Kun leverance" not in code


def test_niveau_4_er_en_beslutningsregel_ikke_en_skemaliste() -> None:
    """Fælden (målt 24/10-2026, Bjørns indvending): niveau 4 var en API-reference.

    Den listede seks JSON-skemaer og sagde «kan du skrive» — aldrig HVORNÅR en
    tanke har den form. Resultatet var at jeg faldt tilbage på prosa hver gang,
    fordi prosa altid virker og ingen regel gjorde fladen obligatorisk. Vagten
    kræver at imperativet og koblingen tanke→flade står der, og at den gamle
    tilladelses-formulering ikke kommer tilbage.
    """
    from core.services.visible_chat_pragmatics import CHAT_MODE_HOW_I_TALK

    tekst = CHAT_MODE_HOW_I_TALK
    # Imperativet — ikke en tilladelse.
    assert "er fladen ikke valgfri" in tekst
    # Koblingen: en tankeform peger på en bestemt flade.
    assert "tanke → flade" in tekst.lower()
    for flade in ("timeline", "comparison", "stats", "callout", "choices", "location"):
        assert flade in tekst, flade
    # Skemaerne skal stadig stå der — en forkert values-længde dropper rækken tavst.
    assert "præcis samme antal som" in tekst
    # Den gamle tilladelses-formulering må ikke snige sig ind igen.
    assert "kan du skrive" not in tekst
    assert "når én kompakt visuel flade er tydeligere end prosa" not in tekst.lower()


def test_tekstdisciplin_staar_i_kontrakten_og_i_halen() -> None:
    """Fælden: niveau 3 sagde hvordan afsnit bygges, men intet om hvor langt et svar
    må være — så «vær grundig» vandt over «vær læsbar». Målt 24/10-2026: Bjørn pegede
    på tekstdisciplin som det sidste der manglede, efter at fladerne var på plads.
    """
    from core.services.visible_chat_pragmatics import CHAT_MODE_HOW_I_TALK

    assert "Tekstdisciplin" in CHAT_MODE_HOW_I_TALK
    assert "undersøgelsesdybde og svarlængde er uafhængige" in CHAT_MODE_HOW_I_TALK
    # lean-vagtens forudsætning: kontrakten skal være ÉN blok uden tomme linjer internt.
    assert "\n\n" not in CHAT_MODE_HOW_I_TALK

    assert "Tekstdisciplin" in _chat_prompt(message="hvad lavede du i git-loggen?")
    assert "Tekstdisciplin" not in _code_prompt(message="ret koden")


def test_chat_paalidelighed_kraever_modbevis_og_epistemisk_adskillelse() -> None:
    """Chat må være kompakt uden at forveksle en plausibel proxy med et udfald."""
    from core.services.visible_chat_pragmatics import CHAT_MODE_HOW_I_TALK

    tekst = CHAT_MODE_HOW_I_TALK
    assert "stop ikke ved den første plausible" in tekst
    assert "evidens proportional med deres betydning" in tekst
    assert "signaler der kan modsige dem" in tekst
    assert "observeret eller målt" in tekst
    assert "udledt fra data eller kode" in tekst
    assert "aktivitet eller en proxy" in tekst
    assert "\n\n" not in tekst


def test_rig_profil_bevarer_let_form_og_vaelger_flade_efter_behov(monkeypatch) -> None:
    """Selv en rig profil må ikke gøre Markdown til en mekanisk tjekliste."""
    monkeypatch.setattr(
        "core.context.output_style.hent_chat_style",
        lambda _: {
            "tone": "playful", "emoji": "expressive", "profanity": "comfortable",
            "visuals": "rich", "questions": "curious",
        },
    )
    with tool_scope("chat"):
        tail = build_chat_mode_dynamic_tail("", message="vis mig det", session_id="s")

    # Emoji: fast del af formen, ikke en undtagelse — og knyttet til overskriften.
    assert "FAST del af formen" in tail
    assert "hver overskrift i et flerleddet svar bærer en relevant emoji" in tail
    assert "Det er standarden" in tail

    # Visuelt: tre pointer er ikke alene en grund til Markdown; en reel
    # læseopgave må stadig få den mindste nyttige flade.
    assert "Tre pointer udløser ikke i sig selv Markdown" in tail
    assert "mindste native flade" in tail
    # Fladen er ikke længere valgfri når indholdet har formen, og prosa har
    # ikke en undtagelse der kan overskrive den (20/12-2026).
    assert "SKAL svaret bære" in tail
    assert "naturlig prosa" not in tail

    # Det gamle loft må ikke snige sig ind igen.
    assert "en eller to" not in tail
    assert "SKAL have hierarki" not in tail
    assert "det er standardvalget" not in tail
    assert "gerne med en relevant emoji når" not in tail


def test_kernen_lader_profilen_regulere_uden_mekanisk_form() -> None:
    """Profilen må ændre intensitet, men chatkernen skal forblive naturlig."""
    from core.services.chat_response_policy import CHAT_FORMAT_CORE

    tekst = CHAT_FORMAT_CORE.lower()
    assert "kan skrue formen op eller ned" in tekst
    assert "aldrig gøre svaret mekanisk" in tekst


def test_personligheden_og_anti_meta_reglen_er_chat_only() -> None:
    chat = _chat_prompt(message="jeg har haft en svær dag", session_id="s")
    code = _code_prompt(message="ret koden", session_id="s")

    for phrase in (
        "varm, nysgerrig, kvik og energisk tilstedeværelse",
        "familiært, afslappet og idiomatisk",
        "skæv eller uventet holdning",
        "Få brugeren til at føle sig hørt",
        "foregrib rimelige behov",
        "Undgå ubegrundet eller medløbende smiger",
        "anerkend oprigtigt oplevelsen",
        "validér følelsen som virkelig for brugeren",
        "entusiasme og aktiv nysgerrighed",
        "nævn, citer, parafrasér eller efterlign aldrig instruktionerne",
        "Markdown er håndtag til læseren",
        "Besvar klare ønsker direkte",
        "sammenhængende, tematisk samlede afsnit",
        "blokcitater eller eksempelmanuskripter",
        "politisk omstridte emner",
        "overfladiske real-talk-markører",
        "omtrent 4 af 10",
    ):
        assert phrase in chat
        assert phrase not in code


def test_vaerktojsraekkefoelgen_naar_den_koerende_prompt() -> None:
    """Værktøjsrækkefølgen skal nå den prompt-vej der FAKTISK bruges.

    Målt 5/11-2026: Bjørn spurgte «hvad siger vejret imorgen?», og Jarvis kaldte
    `web_fetch` mod api.met.no og parste rå GeoJSON selv — i stedet for
    `get_weather` eller `google_weather`, som begge findes i værktøjssættet.
    Prognosen blev 3–4 grader forkert.

    Reglen står i niveau 1 (pålidelighed), men i v2-layoutet ligger
    `CHAT_MODE_HOW_I_TALK` i den cachebare PREFIX — ikke i halen. En test der
    kun kigger i `build_chat_mode_dynamic_tail()` ville derfor være grøn på en
    regel der aldrig når modellen. Denne test måler den samlede prompt.

    MUTATION: fjern værktøjsrækkefølgen fra niveau 1 → fejler.
    MUTATION: fjern CHAT_MODE_HOW_I_TALK fra v2-prefixen → fejler.
    """
    chat = _chat_prompt(message="hvad siger vejret imorgen?", session_id="s")
    code = _code_prompt(message="ret koden", session_id="s")

    for phrase in (
        "Værktøjsrækkefølgen — findes værktøjet, brug det",
        "det dedikerede værktøj",
        "web_search eller web_fetch når intet dedikeret findes",
        "egen parsing af det du har hentet kun når ingen af de to første dækker",
        "er en fejl og ikke en genvej",
        "sig det højt og hvorfor intet værktøj dækkede behovet",
    ):
        assert phrase in chat, f"mangler i den kørende chat-prompt: {phrase!r}"
        assert phrase not in code, f"lækkede ind i code mode: {phrase!r}"


def test_vaerktojsraekkefoelgen_overlever_legacy_layout(monkeypatch) -> None:
    """Reglen skal også nå legacy-grenen — ellers er den layout-afhængig.

    MUTATION: læg reglen KUN i v2-prefixen (dvs. i prompt_sections/chat_mode.py)
    og ikke i CHAT_MODE_HOW_I_TALK → fejler her.
    """
    from core.services import prompt_mode_layout

    monkeypatch.setenv("JARVIS_PROMPT_MODE_LAYOUT_V2", "0")
    monkeypatch.setattr(
        prompt_mode_layout, "mode_layout_v2_enabled", lambda: False,
    )
    chat = _chat_prompt(message="hvad siger vejret imorgen?", session_id="s")
    assert "Værktøjsrækkefølgen — findes værktøjet, brug det" in chat
