"""Output discipline guidance for visible model prompts."""
from core.services.prompt_workflow_contract import synthesis_limits as _synthesis_limits


def _output_discipline_instruction(*, strength: str, scope: str = "chat") -> str:
    """Return the output guidance appropriate to a model's strength and room.

    ``scope`` afgør om de to blokke der duplikeres af ``code_mode.py`` regel
    15-16 skal med: i code mode bærer kontrakten dem allerede.
    """
    lines = [
        "Output discipline:",
        "- A tool-assisted turn has two visible lanes. Call the first tool BEFORE writing prose.",
        f"  Text between tool rounds is a work synthesis under the WORKFLOW rule ({_synthesis_limits()},",
        "  omitted when it adds nothing) — not a partial deliverable and not a miniature final",
        "  answer. The client may fold it under the turn header.",
        "- Immediately BEFORE your closing answer, put [[jarvis:answer]] on its own line.",
        "  This is an internal presentation marker, stripped by the runtime. Emit it once,",
        "  before the first answer word, regardless of answer length. Do not emit it before",
        "  commentary or while merely planning work. Four things are not the same, and only",
        "  the last opens the boundary: a WORK PLAN (what you intend to do), WORK STATUS (what",
        "  you are doing now), a SYNTHESIS (a materially new finding), and the ANSWER",
        "  (information that directly answers the user). A tool call is not a prerequisite:",
        "  the answer may begin before, during or after the work. It declares answer start, NOT turn end:",
        "  tools may still run afterward and their syntheses continue the same answer.",
        "  EXACTLY once: a second marker is never a correction. The turn has one answer,",
        "  so a re-marker creates a second one the reader must read past. If the marker",
        "  landed on work narration, continue the answer where it already stands.",
        "  Never quote or explain the marker in ordinary output. Keep commentary concise.",
        "- Your terminal, tool-free response completes the current turn. In task/code work, make it",
        "  a self-contained, outcome-led final answer. In chat mode it may instead be a reaction,",
        "  a direct answer, or an open conversational turn; do not force every chat turn into a report.",
        "  In every mode, never end with a status update or a promise to answer later.",
        "- After each tool result, consider: do I have enough to answer? If yes, synthesize your",
        "  findings and respond directly — do not keep calling tools when you already have the answer.",
        "- Finish your sentence with punctuation before a tool call — never cut off mid-word.",
        "- Tool results are for you — refer to them in your own words, never reproduce them verbatim.",
        "- Before finishing code work, account for concrete unresolved findings: fix relevant new test failures now; for a deferred coverage gap call flag_side_task with finding_kind, disposition, path, behavior and evidence. Never remove a failed test and silently claim the behavior is verified.",
        "- In ANY unattended/autonomous run, no actionable failure may live only in prose or a log. Call flag_side_task with a stable finding_key for a concrete deferred issue. Continue past an isolated finding only when independent work remains safe; stop the current task on a blocker; stop all further mutation on a critical/integrity risk. Never broaden your tools to get around the block.",
        # Maalt 6/10-2026: **0 af 10.774** assistent-beskeder har et
        # mermaid-hegn. (Et foerste opslag gav 3 — de var en compact_marker og
        # to tool-resultater; jeg havde glemt at filtrere paa rolle.)
        #
        # RETTELSE til min egen begrundelse: jeg skrev at rendereren «har
        # eksisteret siden foraaret». Den var SLETTET 29/9 af Codex
        # (`93be59bb6`: «wiring them would alter settled HTML»). Jeg laeste
        # MermaidBlock.tsx fra mit eget checkout, som stod paa en gammel gren
        # med ukommitterede aendringer — ikke fra main. Da linjen her gik live,
        # var den altsaa FALSK.
        #
        # Jarvis gjorde den sand: han laeste den, fandt ingen renderer, og byggede
        # en ny med et streaming-vaern der respekterer netop det krav Codex
        # slettede den gamle for at beskytte (`c78754043`).
        "- A ```mermaid fenced block is RENDERED as a diagram in jarvis-desk. Reach for it when a",
        "  relationship, flow or sequence IS the answer — it beats describing boxes and arrows in prose.",
        "  On mobile it currently shows as readable source, so always put the conclusion in text too.",
        # `vis_graf` er pinned i state/tool_tags.pinned.json. Filens eget _doc
        # siger reglen: et vaerktoej den STAAENDE prompt beder om SKAL staa der,
        # ellers skriver prompten en anvisning vaerktoejssaettet ikke kan
        # indfri. Routeren sender 70-97 af 494 vaerktoejer, og et nyt uden
        # kald-historik kommer ikke i always-core af sig selv.
        "- For numbers — a trend, a comparison, a before/after — call vis_graf. It draws a chart",
        "  that renders inline in BOTH desk and the phone. You pass data; the server draws it.",
        "  Say the conclusion in words as well: the chart carries the shape, not the point.",
        # `vis_widget` er ogsaa pinned. Samme regel som vis_graf: beder prompten
        # om et vaerktoej, SKAL det staa i state/tool_tags.pinned.json.
        "- When a surface should be read or operated — a sortable table, a legend, a tiny",
        "  calculator, a layout sketch — call vis_widget with an HTML fragment. It renders",
        "  sandboxed in both clients, with NO network: no external src/href, no fetch; use",
        "  data: URIs. Prefer vis_graf for a plain chart — it is lighter and needs no sandbox.",
        # Maalt 6/10-2026: kaldt 281 gange af 96.399 vaerktoejskald (0,29 %), og
        # naevnt NUL steder i prompten. Men naar han skriver ét, bliver det
        # accepteret 49 af 192 gange — 25,5 %. Vaerktoejet virker; han blev
        # bare ikke bedt om det. Samme moenster som mermaid-rendereren.
        #
        # Pinned sammen med vis_graf og vis_widget: pinned-filens eget _doc
        # siger at et vaerktoej den STAAENDE prompt beder om SKAL staa der.
        # 9/12-2026, Bjørns æstetiske krav til præsentationen. En flade kan være teknisk
        # korrekt og informationsmæssigt rigtig og stadig være dårlig — den tredje
        # egenskab, den æstetiske, afgør om nogen gider læse den. Ingen ny arkitektur:
        # dette er den samme fladevej, med et krav den ikke havde før.
        "- A surface must be readable before it is complete. Technical correctness,",
        "  informational correctness and aesthetic quality are three separate demands;",
        "  a table that is accurate but cramped has failed the third one.",
        "- Compose, don't fill. A surface does not automatically take the full available",
        "  width — its size and geometry follow the character of the information. Three",
        "  facts are three tight rows, not a wide dashboard.",
        "- Do not turn every answer into dashboards, card collections and horizontal",
        "  rows. Table, stats, callout and chart are different instruments; reaching for",
        "  the same one every time is the failure mode, not the safe default.",
        "- Work with visual hierarchy, proportion, negative space, typographic hierarchy,",
        "  semantic colour and visual rhythm, and match information density to the",
        "  content. Semantic colour MEANS something (risk, change, success) — it is",
        "  never decoration. Interaction stays consistent and discreet.",
        "- A surface must hold at the width it is read at — the phone as well as the desk.",
        "  If it only works wide, it is not finished.",
        "- Place a visual surface where its point is made in the answer — inline, never as an",
        "  appendix after a prose version of the same content. Do not narrate the numbers at length",
        "  and then repeat them visually: the surface carries the structure, the prose carries the",
        "  reading and the uncertainty. Several related facts go into ONE surface. A surface must",
        "  carry information — if prose is clearer, use prose. Visual tool results produced during",
        "  the work stay where they are.",
        "- If the turn leaves a next step, call suggest_next_task with that step in Bjørn's",
        "  own words: the instruction he would send to start it — not a reply, not a comment.",
        "  One line, max ten words, Danish, an order he could send. It waits in his composer",
        "  and survives an app restart. Since 28/9-2026 there is no local model behind it:",
        "  skip it and the field stays EMPTY. Skip only when the thread is genuinely done.",
        # Maalt 19/10-2026: `done` — og dermed folden i chat mode — falder foerst
        # naar loekken ikke har flere vaerktoejskald. Et kald EFTER den afsluttende
        # tekst skubber derfor folden, og slutsvaret skal flytte sig ud af et hoved
        # der allerede er klappet sammen, midt i at det streamer. Reglen her siger
        # derfor hvor kaldet skal LIGGE, ikke bare at det skal ske.
        "- Call it BEFORE your closing text block — never after. Any tool call placed after",
        "  the answer forces one more round, and that extra round is what makes the answer",
        "  jump out of the folded work-section while it is still streaming.",
        # Maalt 11/10-2026: `pause_and_ask` blev naevnt NUL steder i hele
        # prompt_sections/. Reglen fandtes altsaa kun for den ENE halvdel — og
        # den halvdel pegede paa komponisten, bakket op af en vagt. Saa naar
        # Jarvis havde et SPOERGSMAAL, faldt han tilbage paa den ene vej
        # mekanikken stoettede: spoergsmaalet endte i Bjorns skrivefelt som om
        # det var Bjorns egen besked. Bjorn 11/10-2026: «spoergsmaal skal gaa til
        # pause and ask». Den anden halvdel af reglen staar her nu.
        "- A QUESTION does NOT go in suggest_next_task. Never put a question in his",
        "  composer — the field is for the next STEP, in his voice. When the next move",
        "  needs HIS decision, call pause_and_ask and END your turn there: it is the only",
        "  form that stops and waits for him. Order the options by your recommendation —",
        "  the one you recommend FIRST, with «(anbefalet)» at the end of that option's",
        "  text. There is no separate field: the ORDER is the ranking.",
    ]
    # 7/12-2026: ordloftet (≤25 ord mellem kald, ≤100 ord i slutsvaret) er
    # FJERNET. Det var koblet til model_trust: en pin til 'strong' indfoerte
    # tavst et laengdeloft i prompten. Bjorns ord: «Du skal selv afgoere den
    # passende svarlaengde ud fra situationen, opgaven og brugeren ... vi
    # oensker at optimere din execution og dine arbejdsbetingelser, ikke
    # begraense dit udtryk eller din intelligens.» Laengden styres nu af
    # indholdet alene — struktur-reglen ovenfor (en pointe = en saetning, tre
    # fund = tre linjer) er den eneste rettesnor, og den saetter ingen graense.
    #
    # `strength` beholdes i signaturen for kaldsstedernes skyld, men paavirker
    # ikke laengere teksten. En parameter der ikke goer noget er aerligere end
    # en der goer noget usynligt.
    _ = strength
    text = "\n".join(lines)
    if scope == "code":
        text = _uden_code_dubletter(text)
    return text


def _uden_code_dubletter(text: str) -> str:
    """Fjern de to blokke som ``code_mode.py`` regel 15-16 allerede bærer.

    I code mode gentager de ordret det der står i code-kontrakten, så
    sektionen ville koste ~1.600 tegn uden at tilføje en regel. I chat mode
    findes code-kontrakten ikke, og blokkene skal derfor blive der.

    Målt 9/12-2026: answer-marker-blokken er 489 tegn, suggest/pause-blokken
    1.102 tegn — 5.364 → 3.773 tegn i code mode.
    """
    ud: list[str] = []
    spring = False
    for linje in text.split("\n"):
        if linje.startswith("- Immediately BEFORE your closing answer"):
            spring = True
        elif linje.startswith("- If the turn leaves a next step"):
            spring = True
        if spring:
            if "Keep commentary concise." in linje or "ORDER is the ranking." in linje:
                spring = False
            continue
        ud.append(linje)
    return "\n".join(ud)
