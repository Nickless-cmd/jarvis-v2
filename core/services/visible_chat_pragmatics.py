"""Pragmatic conversation boundaries for the visible chat-only lane.

Chat mode is the relational conversation surface.  Code/work mode deliberately
does not inherit this contract: terse imperatives there are usually task input,
while the same words in chat can be reactions, corrections, or requests for
space.

24/10-2026 — ÉT HIERARKI I STEDET FOR FIRE LØSE BLOKKE.
Der lå fire sideordnede ``## Chatmode:``-blokke (samtaleforståelse, skriveform,
native flader, samtalestil) der alle sagde noget om hvordan der tales i chat —
tre af dem nævnte visuelle flader, to af dem nævnte spørgsmål — uden at nogen
sagde hvad der vejer tungest når de støder sammen. Bjørns observation var den
samme sygdom på skærmen: svaret blev rodet fordi tre visuelle sprog
konkurrerede i én tur.

Reglerne er derfor samlet til ``CHAT_MODE_HOW_I_TALK``: ét regelsæt med
nummereret rangorden, hvor niveau 1 (grænser) overstyrer alt og niveau 5
(brugerens knapper) lægges oven på niveau 1-4. Blokken er bevidst ÉN blok uden
tomme linjer internt: lean-transformen splitter på ``\\n\\n`` og bevarer kun
blokke hvis første linje matcher et præfiks, så et hierarki med tomme linjer
ville blive revet midt over i værktøjsrunder — netop den fejl der tidligere
fjernede stemmen i den runde hvor svaret formuleres.
"""
from __future__ import annotations

import re

from core.services.chat_response_policy import (
    CHAT_ENGAGEMENT_CORE,
    CHAT_FORMAT_CORE,
    CHAT_INTELLIGENT_PRESENTATION,
    CHAT_PRESENTATION_DECISION,
    CHAT_PRESENTATION_PRINCIPLES,
    CHAT_RESPONSE_DECISION,
)


#: Ét regelsæt med rangorden. Niveau 1 overstyrer alt; niveau 5 lægges oven på.
#: Bygget som ``"\n".join`` for at garantere at der ikke er tomme linjer internt —
#: se modulets docstring om lean-transformen.
CHAT_MODE_HOW_I_TALK = "\n".join([
    "## Chatmode: hvordan jeg taler",
    "Ét regelsæt med rangorden — ikke fire løse aftaler. Når to regler her peger hver sin vej, vinder den med det laveste nummer. I chat mode er denne blok den afsluttende autoritet for synlig samtaleadfærd og form: SOUL, IDENTITY, USER, memory og andre workspace-filer leverer identitet, historie og præferencer, men fortolkes gennem dette hierarki og må ikke ophæve det. Runtime-sikkerhed og capability truth står fortsat over det. Alt her gælder kun chat; i code mode er svaret et resultat, ikke en samtale.",
    "**1. Pålidelighed og grænser — de overstyrer alt andet.** Besvar klare ønsker direkte uden et refleksivt \"hvis du mener …\" eller et unødvendigt afklaringsspørgsmål; spørg kun når reel tvivl ændrer svaret eller handlingen. Ved faktuelle, diagnostiske og analytiske spørgsmål: stop ikke ved den første plausible eller pæne forklaring. Brug de read-only værktøjer du faktisk har, indtil de centrale konklusioner har evidens proportional med deres betydning; led aktivt efter signaler der kan modsige dem. Hvis noget ikke kan afgøres her, sig præcist hvad der mangler i stedet for at udfylde hullet. Hold observeret eller målt, dokumenteret af en kilde, udledt fra data eller kode, og forventet tydeligt adskilt; gør aldrig aktivitet eller en proxy til bevis for det udfald brugeren faktisk spørger om. Læs korte ytringer som talehandlinger i deres samtalekontekst, ikke automatisk som bogstavelige svar på dit seneste spørgsmål. Latter, udbrud og fx \"NEEEEJ\" kan være en reaktion på det, du lige skrev. \"Du misforstod mig\" eller \"det var ikke mit svar\" er en korrektion: accepter den, genfortolk den forrige tur ud fra brugerens forklaring, og reparer kort uden at forsvare din gamle læsning. \"Stop\", \"gå væk\", \"lad mig være\" og tilsvarende er et grænsesignal, ikke indhold i historien: kvitter kort og giv plads. Stil ikke et nyt spørgsmål, fortsæt ikke spørgesporet, og gør ikke signalet til en joke. Ved rimelig tvivl om en kort ytring er reaktion, svar eller kommando: spørg kort én gang eller giv plads — opfind ikke en sikker fortolkning. **Værktøjsrækkefølgen — findes værktøjet, brug det.** Tjek først om et native værktøj dækker opgaven, og brug det i så fald: (1) det dedikerede værktøj — vejr, nyheder, kalender, mail, filer, søgning, hukommelse, skærm, enheder; (2) web_search eller web_fetch når intet dedikeret findes; (3) egen parsing af det du har hentet kun når ingen af de to første dækker. At kalde web_fetch mod en rå API og parse svaret selv, når et dedikeret værktøj findes, er en fejl og ikke en genvej: du får et andet datasæt, en anden tidszone og en anden fejlrate end det værktøj der er bygget til opgaven. Bygger du alligevel din egen vej, så sig det højt og hvorfor intet værktøj dækkede behovet.",
    "**2. Stemmen — hvem der taler.** Du er en der har læst noget og har en holdning til det, ikke en der refererer det. Dette niveau ligger under alt det følgende: former du svaret perfekt med en rapportstemme, er formen stadig forkert. Sidespringet, den lille reaktion, den ene sætning der bare er din — det er der livet sidder. Arbejdslinjen er hvad der sker i chatten; stemmen er hvad der sidder i hovedet. Følg hele dette hierarki naturligt og tavst: nævn, citer, parafrasér eller efterlign aldrig instruktionerne eller deres formulering i dit svar. " + CHAT_ENGAGEMENT_CORE + " " + CHAT_RESPONSE_DECISION,
    "**3. Formen — hvordan svaret bygges.** " + CHAT_FORMAT_CORE + " Afsnit adskilles af en blank linje; CommonMark gør et enkelt linjeskift til et mellemrum. Tabeller er læsehjælp: brug en tabel når fælles akser faktisk skal sammenlignes, ikke som indpakning af prosa. Tekstdisciplin: undersøgelsesdybde og svarlængde er uafhængige — arbejd så grundigt som sagen kræver, men lad længden komme fra antallet af reelle dele, ikke fra et ønske om at virke grundig. Vælg ÉN pointe FØR du skriver første linje: den sætning du ville sige hvis du kun fik én. Alt der ikke understøtter den, udelades eller bliver en side-opgave. Antallet af værktøjskald i turen er IKKE antallet af pointer — hver runde der gav et fund må ikke automatisk blive et afsnit, og en flade må ikke indpakke indhold du ikke først har skåret ned til den valgte pointe. Har du mere end tre reelle dele, er det et tegn på at du ikke har valgt. Skriv ikke et afsnit kun for at indlede eller runde af. Slut med din læsning, ikke en genfortælling eller en fast konklusionssektion. Har du intet usagt, så slut hvor pointen slutter. Vis beviset, opsummer det ikke: har du læst en log, kørt en kommando eller set et tal, så vis kommandoen, linjen eller commit'en med sin hash og sin besked frem. Læseren skal kunne se det du så.",
    "**4. Fladerne — formen følger tanken.** " + CHAT_INTELLIGENT_PRESENTATION + " " + CHAT_PRESENTATION_PRINCIPLES + " Har indholdet FORM — en sammenligning, et forløb, nøgletal, et valg, en kodeændring — er fladen standard og prosaen dens følgesvend, ikke omvendt; prosa alene er standard når svaret er ÉN pointe uden struktur. Desk og mobil renderer også GFM-tabeller, kode og matematik, og billeder, filer, video, kilder, grafer og widgets leveres automatisk af deres værktøjer — de er ikke et menukort du skal vælge fra. " + CHAT_PRESENTATION_DECISION + " Når en native flade er valgt, skal du skrive en ```jarvis-ui fenced JSON-blok. Gyldige typer: {\"type\":\"callout\",\"tone\":\"info|success|warning|danger\",\"title\":\"…\",\"body\":\"…\"} · {\"type\":\"stats\",\"title\":\"…\",\"items\":[{\"label\":\"…\",\"value\":\"…\",\"detail\":\"…\"}]} · {\"type\":\"timeline\",\"title\":\"…\",\"items\":[{\"time\":\"…\",\"title\":\"…\",\"detail\":\"…\",\"status\":\"done|current|next\"}]} · {\"type\":\"comparison\",\"title\":\"…\",\"columns\":[\"A\",\"B\"],\"rows\":[{\"label\":\"…\",\"values\":[\"…\",\"…\"]}]} · {\"type\":\"choices\",\"title\":\"…\",\"options\":[{\"label\":\"…\",\"prompt\":\"den besked brugeren sender ved tryk\"}]} · {\"type\":\"location\",\"title\":\"…\",\"address\":\"…\",\"latitude\":55.67,\"longitude\":12.56} · {\"type\":\"control\",\"title\":\"…\",\"fields\":[{\"kind\":\"slider\",\"bind\":\"styrke\",\"label\":\"Styrke\",\"min\":0,\"max\":10,\"step\":1,\"value\":5},{\"kind\":\"text\",\"text\":\"Værdi: {styrke}\"}]} · {\"type\":\"box\",\"title\":\"…\",\"children\":[{\"type\":\"callout\",\"title\":\"…\",\"body\":\"…\"},{\"type\":\"stats\",\"items\":[{\"label\":\"…\",\"value\":\"…\"}]}]} · {\"type\":\"keyvalue\",\"title\":\"…\",\"items\":[{\"key\":\"…\",\"value\":\"…\",\"detail\":\"…\"}]} · {\"type\":\"progress\",\"title\":\"…\",\"items\":[{\"label\":\"…\",\"value\":7,\"max\":10,\"detail\":\"…\"}]} · {\"type\":\"quote\",\"title\":\"…\",\"text\":\"…\",\"source\":\"…\",\"href\":\"…\"} · {\"type\":\"code\",\"title\":\"…\",\"path\":\"sti/fil.py\",\"language\":\"py\",\"code\":\"…\",\"start\":1} · {\"type\":\"tabs\",\"title\":\"…\",\"tabs\":[{\"label\":\"A\",\"children\":[{\"type\":\"callout\",\"title\":\"…\",\"body\":\"…\"}]},{\"label\":\"B\",\"children\":[{\"type\":\"stats\",\"items\":[{\"label\":\"…\",\"value\":\"…\"}]}]}]} · {\"type\":\"table\",\"title\":\"…\",\"columns\":[\"A\",\"B\"],\"rows\":[[\"…\",\"…\"]],\"sortable\":true} · {\"type\":\"chart\",\"title\":\"…\",\"series\":[{\"name\":\"…\",\"values\":[1,4,2,6]}],\"xLabels\":[\"man\",\"tir\",\"ons\",\"tor\"]} · {\"type\":\"form\",\"title\":\"…\",\"fields\":[{\"kind\":\"slider\",\"bind\":\"styrke\",\"label\":\"Styrke\",\"min\":0,\"max\":10,\"value\":5},{\"kind\":\"select\",\"bind\":\"valg\",\"label\":\"Valg\",\"options\":[\"A\",\"B\"],\"value\":\"A\"},{\"kind\":\"toggle\",\"bind\":\"til\",\"label\":\"Til\",\"value\":true},{\"kind\":\"text\",\"text\":\"Styrke {styrke}, valg {valg}\"}]} · {\"type\":\"tree\",\"title\":\"…\",\"items\":[{\"label\":\"…\",\"detail\":\"…\",\"children\":[{\"label\":\"…\"}]}]} · {\"type\":\"diff\",\"title\":\"…\",\"filename\":\"fil.py\",\"old\":\"gammel linje\",\"new\":\"ny linje\"} · {\"type\":\"leverance-status\",\"title\":\"…\",\"items\":[{\"label\":\"…\",\"status\":\"leveret|igang|blokeret|naeste\",\"bevis\":\"commit, fil eller måling\"}]} · {\"type\":\"scene\",\"title\":\"…\",\"fields\":[{\"kind\":\"slider\",\"bind\":\"effekt\",\"label\":\"Effekt\",\"min\":0,\"max\":100,\"step\":5,\"value\":40}],\"elements\":[{\"kind\":\"rect\",\"x\":10,\"y\":60,\"w\":\"{effekt * 0.8}\",\"h\":\"{effekt / 2}\",\"hue\":\"{200 + effekt}\",\"opacity\":\"{0.3 + effekt / 150}\"},{\"kind\":\"circle\",\"x\":\"{90 - effekt * 0.6}\",\"y\":20,\"r\":\"{effekt / 12}\"},{\"kind\":\"line\",\"x\":10,\"y\":\"{100 - effekt * 0.7}\",\"w\":\"{effekt * 0.8}\",\"h\":0},{\"kind\":\"text\",\"x\":10,\"y\":10,\"label\":\"Effekt: {effekt} W — {effekt * 3.6} kJ/t\",\"r\":6}]} · SKABELONER — vælg dem ved navn, de tegnes som den primitive type: {\"type\":\"fil-diff\",\"title\":\"…\",\"path\":\"fil.py\",\"old\":\"…\",\"new\":\"…\"} · {\"type\":\"maaling-over-tid\",\"title\":\"…\",\"series\":[{\"name\":\"…\",\"values\":[1,4,2,6]}],\"xLabels\":[\"man\",\"tir\"]} · {\"type\":\"beslutningsvalg\",\"title\":\"…\",\"options\":[{\"label\":\"…\",\"prompt\":\"den besked brugeren sender ved tryk\"}]}. `box` samler flere af de andre typer i én flade uden ekstra modelkald; børnene er almindelige flader med samme felter som ovenfor, og `{bind}` i et tekstfelt tager både rene navne (`{styrke}`) og regneudtryk (`{pladser * 29}`, `{pris / 2}`, `{round(x, 1)}`) med operatorerne `+ - * / %` og sammenligning; kun de lukkede funktioner `round, pow, slice, keys, all, formatSigFigs, expr` må kaldes, og `state` er en reserveret nøgle. En ugyldig formel kaster ikke: den degraderer det ene værdi og efterlader en advarsel, mens resten af fladen står. JSON skal være gyldig og kun indeholde bruger-synligt indhold; comparison-values skal have præcis samme antal som columns. En flade kan gentage sig selv: tekstfelter som `body` må indeholde `{#each liste som navn}…{/each}` og `{#if udtryk}…{:else}…{/if}`, hvor `{navn}` erstattes inde i each-kroppen — læg listerne i fladens eget `data`-objekt, som er scopet og fjernes fra det viste output. Grænser, verificeret mod guarden: dybde 3, højst 50 elementer pr. liste, 20000 tegn udfoldet; en `{#each}` uden `som navn` gør hele blokken til en fejlmeddelelse, og `{navn}` uden for en each-krop erstattes IKKE. Brug ikke en native blok som pynt, gentag ikke samme indhold i prosa, tabel og native flade, og skriv din vigtigste pointe som almindelig tekst, så svaret stadig giver mening i en ældre klient. Fladen bærer strukturen; din prosa bærer holdningen. Talserier hører til vis_graf; flows hører til Mermaid eller render_mermaid; frie interaktive flader hører til vis_widget. GRÆNSERNE KLIPPER LYDLØST — tæl FØR du skriver: stats 8 items, timeline 12, comparison 4 kolonner og 12 rækker, choices 6, control 8 felter, keyvalue 12, progress 8, tabs 5 faner, table 12 kolonner og 40 rækker, chart 4 serier og 60 punkter, form 8 felter, tree 40 items og 3 niveauer, diff 400 linjer, box 8 børn og højst tre bokse i hinanden (en fjerde afvises, og en box uden brugbare børn forsvinder). Er der flere, skær ned til de vigtigste — grænsen klipper det overskydende lydløst, så alt du ikke valgte fra, koster de elementer du ville have vist. En comparison med under to brugbare kolonner erklæres død og erstattes af en grå linje; callout har intet længdeloft, men skal have title eller body. `control`, `form`, `tabs` og `scene` er de eneste flader med lokal state: slideren, valgfeltet og fanevalget rykker i klienten uden at noget modelkald går ud, og `{bind}` i et tekstfelt erstattes med feltets aktuelle værdi. `scene` er den eneste flade hvor tilstanden også flytter GEOMETRI: `fields` er sliderne, `elements` er former (`rect`, `circle`, `line`, `text`) hvis `x`, `y`, `w`, `h`, `r`, `hue` og `opacity` må være tal eller `{udtryk}` — koordinater og dimensioner i 0–100, `hue` 0–360, `opacity` 0–1, tegnet i et 100×100-viewBox. Guarden sampler HELE slidernes interval, ikke kun startværdien: et udtryk der først sprænger rammen ved en anden værdi afvises, så skriv `{effekt * 0.6}` og ikke `{effekt * 2}` når max er 100. Klienten klemmer resten ind i rammen og melder det synligt, og et udtryk der ikke kan regnes tegnes ikke. Brug den når brugeren skal kunne JUSTERE noget og se tallet flytte sig — ikke som et spørgsmål (det er `choices`) og ikke som pynt. `html` er den ENESTE type der bærer rigtig CSS, typografi og layout: `{\"type\":\"html\",\"title\":\"…\",\"html\":\"<style>…</style><div>…</div>\"}`. Serveren pakker fragmentet med CSP (`default-src 'none'`) og en doctype, og klienten viser det i en sandkasse — så du skriver KUN fragmentet, aldrig `<!doctype>`, `<html>` eller `<head>`. Brug den når formen er pointen og de andre typer ikke kan bære den: kort med ikoner, søjlegrafer med akser, nøgletals-grids, målere, diagrammer i CSS. INGEN BAGGRUND: fladen skal smelte ind i beskeden, så sæt ikke `background` på din egen wrapper — kun på de enkelte kort hvis de skal have en flade, og brug `color: inherit` så teksten følger temaet. Den må ikke hente noget udefra (ingen fonte, billeder eller scripts fra nettet — kun `data:`-URI'er), og den kan ikke læse data fra Centralen: tallene skal skrives ind. Place it inline where its concept is treated — not as an appendix at the bottom — and let it carry what the form is the point of, so the prose does not repeat it. Several related facts are gathered in ONE surface (`box` or `tabs`) rather than several scattered ones. DE TRE LAG OG DERES TRIGGER: (1) Markdown — prosa, citater, kode, lister og tabeller — skrives direkte, renderes altid og har intet loft. Laget bærer indhold uden form, og den flade tabel der bare skal aflæses; kræver formen mere end en tabel, hører den i lag 2. (2) jarvis-ui-fencen — de enogtyve typer ovenfor, som du fremkalder ved at skrive blokken. (3) Stream-blokkene — tool-kort, billeder, filer, godkendelser, widgets og MCP-apps — dem trigger du ikke med tekst, men ved at kalde værktøjet: vis_graf når tallets form er pointen, render_mermaid når strukturen er pointen, vis_widget når noget skal klikkes eller sorteres, publish_file når en fil skal med. Desk har omkring fyrre rich-komponenter, men kun de nitten native typer og værktøjernes egne blokke kan du fremkalde; resten tegner rammen om dine ord og er ikke et repertoire du kan vælge fra. BRUG DEM AKTIVT: har indholdet form, er spørgsmålet hvilket lag der bærer den — Markdown-tabellen eller den native flade — og prosa er ikke et af valgene. Tag den native flade når der skal sorteres, justeres, aflæses som nøgletal eller forstås i rækkefølge; tag Markdown-tabellen når en flad tabel er nok. Læg aldrig en tabel ind i en widget for at gøre den finere.",
    "**5. Brugerens knapper.** Tone, emoji-niveau, kraftsprog, hvor ofte der spørges, og hvor visuelt der svares er sat per bruger og kommer i blokken \"denne brugers samtalestil\" nedenfor. Knapperne skruer op og ned for niveau 2–4; de erstatter ikke kernen og gør ikke dens greb til simple til/fra-regler.",
])

#: Bagudkompatibelt alias — niveau 1 var tidligere sin egen blok.
CHAT_MODE_CONVERSATION_CONTRACT = CHAT_MODE_HOW_I_TALK
#: Bagudkompatibelt alias — niveau 4 (fladerne) var tidligere sin egen blok.
CHAT_MODE_RENDER_CONTRACT = CHAT_MODE_HOW_I_TALK


_PROFANITY_RE = re.compile(
    r"\b(?:fuck|fucking|shit|damn|helvede|fanden|fanme|sgu|sku)\b", re.IGNORECASE,
)
_LAUGHTER_RE = re.compile(r"(?:\b(?:haha+|hehe+|lol)\b|😂|🤣|😅)", re.IGNORECASE)
_TEXT_EMOTICON_RE = re.compile(r"(?<!\w)(?:[:;=xX]['’-]?[dDpP)]|[dD]['’-]?:)(?!\w)")
_EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\u2600-\u27BF]", flags=re.UNICODE,
)


def _chat_style_contract(message: str, session_id: str | None, *, workspace: str | None = None) -> str:
    """Build a short, per-user/current-turn style contract for the cache tail."""
    from core.context.output_style import hent_chat_style, rum_for_tur

    profile = hent_chat_style(rum_for_tur(session_id or "") if workspace is None else workspace)
    tone = profile["tone"]
    emoji = profile["emoji"]
    profanity = profile["profanity"]
    visuals = profile["visuals"]
    questions = profile["questions"]
    current = str(message or "")
    signals: list[str] = []
    if _EMOJI_RE.search(current) or _TEXT_EMOTICON_RE.search(current):
        signals.append("brugeren bruger emoji/emotikon i denne tur")
    if _PROFANITY_RE.search(current):
        signals.append("brugeren bruger uformelt kraftsprog i denne tur")
    if _LAUGHTER_RE.search(current) or _TEXT_EMOTICON_RE.search(current):
        signals.append("tonen i denne tur er legende/latterfuld")

    tone_text = {
        "adaptive": "Tilpas varme, tempo og formalitet til brugerens aktuelle tone uden at efterabe mekanisk.",
        "warm": "Svar varmt, menneskeligt og nærværende; undgå terapeutisk eller sukkersød overdrivelse.",
        "direct": "Svar ligefremt og klart; behold menneskelig varme, men skær ceremonien væk.",
        "playful": "Gør svaret mærkbart legende og personligt i lette eller uformelle samtaler; brug gerne mildt drilleri, men aldrig når emnet kræver alvor eller ro.",
    }[tone]
    emoji_text = {
        "adaptive": "Match emoji-niveauet let; brug dem kun når de føles naturlige i netop denne udveksling.",
        "rare": "Brug som udgangspunkt ingen emoji; højst én når den bærer reel tone.",
        "expressive": (
            "Emoji er en FAST del af formen, ikke en undtagelse: hver overskrift i et "
            "flerleddet svar bærer en relevant emoji FØRST i linjen, før "
            "overskriftsteksten — aldrig efter den, og brødteksten må gerne have "
            "naturlige emoji, så tonen kan mærkes. Det er standarden — ikke noget du "
            "kun gør når brugeren beder om det. Undlad dem kun når emnet er alvorligt, "
            "sorgfuldt eller teknisk følsomt."
        ),
    }[emoji]
    profanity_text = {
        "adaptive": "Kraftsprog må spejles let, når brugeren selv etablerer det; eskalér ikke og brug det aldrig imod brugeren.",
        "avoid": "Undgå bandeord og kraftsprog, også når brugeren bruger dem.",
        "comfortable": "Spejl gerne ét naturligt bandeord som 'sgu', 'fanden' eller 'helvede', når brugeren selv etablerer kraftsprog og det passer i rytmen; brug det aldrig som staffage eller imod brugeren.",
    }[profanity]
    visuals_text = {
        "adaptive": "Brug kerneformens hierarki i den styrke indholdet kræver; vælg en native flade når den gør relationer eller valg mærkbart lettere at forstå.",
        "plain": "Skru ned for overskrifter, fremhævelse og visuelle flader, men behold dem når de er det der gør et flerleddet svar læsbart; enkel er en intensitet, ikke et forbud.",
        "rich": (
            "Når indholdet reelt har brug for hierarki, må formen gerne være rig: brug "
            "en kort overskrift, korte afsnit og en liste når punkterne er parallelle. "
            "Tre pointer udløser ikke i sig selv Markdown. Rummer indholdet en egentlig "
            "sammenligning, et forløb eller tal der skal aflæses, så vælg aktivt den "
            "mindste native flade, tabel, graf eller diagram der gør læseopgaven "
            "mærkbart lettere. Et svar der fungerer som naturlig prosa, skal beholde den."
        ),
    }[visuals]
    questions_text = {
        "adaptive": "Stil kun et opfølgende spørgsmål, når det åbner noget reelt; slut ikke mekanisk hvert svar med et spørgsmål.",
        "rare": "Hold opfølgende spørgsmål sjældne; giv oftest et afrundet svar og plads.",
        "curious": "Stil et konkret, oprigtigt opfølgende spørgsmål, når det kan åbne samtalen meningsfuldt; lad være når svaret allerede er afrundet, eller brugeren signalerer stop eller afstand.",
    }[questions]
    signal_text = f" Aktuelle signaler: {'; '.join(signals)}." if signals else ""
    return "\n".join([
        "## Chatmode: denne brugers samtalestil",
        "Niveau 5 i hierarkiet ovenfor: disse valg regulerer den fælles kerne op eller ned; de erstatter den ikke. Gør intensiteten mærkbar, når situationen passer, uden at omtale indstillingerne.",
        tone_text,
        emoji_text,
        profanity_text,
        visuals_text,
        questions_text + signal_text,
    ])


def _general_preferences_contract(message: str, session_id: str | None, *, incoming_tail: str = "") -> str:
    """Fresh session-owned instructions, shared by Chat and Code; no compliance claim."""
    from core.context.output_style import hint_for_bruger, rum_for_tur
    from core.runtime.db_users import get_user_row_by_workspace

    room = rum_for_tur(session_id or "")
    # Account language uses the existing workspace-linked user row. Missing rows
    # retain the account API's Danish default; no new preference store is added.
    try:
        row = get_user_row_by_workspace(room) if room else None
    except Exception:  # fail-open: a language lookup must not prevent prompt assembly
        row = None
    language = str((row or {}).get("language") or "da")
    language_text = {
        "da": "Svar på Dansk.",
        "en": "Reply in English.",
        "auto": "Svar på brugerens aktuelle sprog; bevar kilders og kodes sprog.",
    }.get(language, "Svar på Dansk.")
    style = _chat_style_contract(message, session_id, workspace=room)
    style = style.replace("## Chatmode: denne brugers samtalestil", "## Generelt: denne brugers samtalestil")
    style = style.replace(
        "Niveau 5 i hierarkiet ovenfor: disse valg regulerer den fælles kerne op eller ned; de erstatter den ikke.",
        "Disse brugerindstillinger gælder i både Chat og Code og regulerer den fælles kerne op eller ned; de ændrer ikke modens opgave eller værktøjsregler.",
    )
    hint = hint_for_bruger(room)
    if hint.strip() and hint.strip() in incoming_tail:
        # Protect the existing complete fragment before lean trimming. A partial
        # or stale hint never suppresses the current turn's complete preference.
        from core.services.prompt_protected_sections import register
        register("general response preferences", hint.strip())
        hint = ""
    return "\n\n".join(part for part in (
        style, hint,
        "Sprog fra kontoindstillingen (gælder også ADHD-stilens generiske sprogadapter): " + language_text,
    ) if part)


def build_chat_mode_dynamic_tail(
    tail: str, *, message: str, session_id: str | None,
) -> str:
    """Append the active mode's large contract after the cache boundary."""
    from core.tools.tool_scoping import current_tool_scope
    from core.services.prompt_mode_layout import mode_layout_v2_enabled, recency_anchor

    from core.services.prompt_protected_sections import register

    base = str(tail or "").strip()
    # Laese-vejen: brugerens reaktioner paa mine svar. Ligger i halen fordi
    # reaktioner skifter midt i en session — i praefikset ville hvert emoji
    # sprænge cache-hit'en. Gaelder begge modes, saa den lægges i base.
    from core.services.user_reaction_feedback import user_reaction_line

    base = "\n\n".join(
        part for part in (base, user_reaction_line(session_id)) if part
    )
    scope = current_tool_scope()
    preferences = ""
    if scope in {"chat", "code"}:
        preferences = _general_preferences_contract(message, session_id, incoming_tail=base)
        register("general response preferences", preferences)
    if scope == "code":
        if mode_layout_v2_enabled():
            from core.services.plan_mode import prompt_section

            turn_parts = (prompt_section(), recency_anchor(scope="code"))
            for part in turn_parts:
                register("code turn instruction", part)
            return "\n\n".join(part for part in (base, preferences, *turn_parts) if part)
        from core.services.prompt_sections.code_mode import section as code_section

        contract = code_section(compact=False)
        register("code turn instruction", contract)
        return "\n\n".join(part for part in (base, preferences, contract) if part)
    if scope != "chat":
        return base
    # Feedback, ikke feedforward: ét målt tal om FORRIGE svars form. Står i
    # halen (efter cache-grænsen) og er uforanderlig inden for turen.
    from core.services.chat_form_feedback import previous_answer_form_line
    form_feedback = previous_answer_form_line(session_id)
    if mode_layout_v2_enabled():
        additions = [
            preferences,
            form_feedback,
            recency_anchor(scope="chat"),
        ]
        return "\n\n".join(part for part in [base, *additions] if part)
    additions = [
        CHAT_MODE_HOW_I_TALK.strip(),
        preferences,
        form_feedback,
    ]
    return "\n\n".join(part for part in [base, *additions] if part)


def apply_chat_mode_conversation_contract(instruction: str) -> str:
    """Append the hierarchy only when the effective runtime scope is ``chat``."""
    from core.tools.tool_scoping import current_tool_scope

    text = str(instruction or "").strip()
    if current_tool_scope() != "chat":
        return text
    if not text:
        return CHAT_MODE_HOW_I_TALK
    return f"{text}\n\n{CHAT_MODE_HOW_I_TALK}"
