# Autoritativ rundeidentitet: verifikation og designvalg (1/12-2026)

**Status: verifikation, intet implementeret.** H 80 %, ordanimation og Chat Mode er uændrede. `origin/main` er flyttet (13 commits, bl.a. `tankeUndervejs`-vagten i `RaekkeTranskript` og fodnote-rettelsen) og er merget ind i målegrenen før arbejdet.

## 1. Kan runtime etablere identiteten ved rundens fødsel? Ja

Runtime har allerede et autoritativt rundetal ved fødslen, men bruger det ikke på ledningen:

- **Første pas** er «runde 0» (`visible_runs.py`: «Runde 0 (første pass) = ALTID full prompt»; fødslen er `working_step thinking`, step 0).
- **Hver agentisk iteration** publicerer `runtime.agentic_round_start{run_id, round}` (`_publish_agentic_round_start`, `visible_runs.py:2703`) i samme øjeblik modelkaldet begynder.
- Mod virkelige data (824 runs i den lokale jarvis.db, 2487 events): `round` er **1..N uden huller og uden gentagelser i alle 824 runs**, op til 38 runder (`real_data.txt`). Tallet er altså pålideligt og stabilt, og det er først `round_complete` (efter udførelsen) der har ledningens eneste id, nemlig det første kalds id.
- Alt det der skal knyttes til en runde, findes i runtime i fødselsøjeblikket: thinking, narration og kald fra samme modelkald, deres resultater, og `round_complete` for den udførte batch.

**Valg:** identiteten mintes ved kilden som `round_id = <run_id>:round:<n>` (n = 0 for første pas, 1.. for agentiske iterationer, samme tal som `agentic_round_start`) ét sted, i et lille nyt modul, og kaldes ved de to fødselssteder (ét kald pr. sted; `visible_runs.py` er over 2000 linjer, så ændringen holdes under grænsen i Boy Scout-reglen, ellers udskilles en enhed først). Følgende bærer den:

| lag | ændring |
|---|---|
| legacy-strømmen | ny `round_start{run_id, round_id, round_index}` via `visible_run_wire` ved fødslen; `round_complete.round_id` bliver det mintede id (det første kalds id beholdes som `first_tool_id` for ældre klienter) |
| SSE v2-translatoren | holder `current_round_id` og stempler `round_id` på hver `content_block_start` (thinking, text, tool_use, tool_result) og på `working_step`/`tool_result`-system_events |
| reduceren | gemmer `rundeId` på hver blok ved fødslen og kasserer det aldrig; en ny `round_start` lukker den forrige runde (tilstand «afbrudt» hvis kald står uafsluttede); turens slutning lukker den åbne |
| persistens | accumulatoren og `WorkContentProjection` stempler samme `round_id` på de gemte blokke |

Ejerskab ændres aldrig: en blok får sin runde ved fødslen, og ingen senere hændelse (næste kald, `round_complete`, tekst) rører den.

## 2. Hvorfor ikke reducerens optælling

`replay.proto.mts` (negativ kontrol; kandidatreglen «1 + antal round_complete før blokken» fra forrige måling, serverens egne frames gennem klientens reducer):

| situation | optælling | rigtigt |
|---|---|---|
| normal | 2 | 2 |
| replay (genforbindelse sender frames igen) | **4** | 2 |
| `round_complete` mangler for runde 1 | **1** | 2 (c1 havner i runde 1) |
| afbrudt midt i runde 2 | 1 | runde 2 er åben, men ingen frame siger at den er afbrudt |

Reglen virker kun på en ren, komplet strøm. Replay er idempotent, hvis id'et ligger i framen (dedup på `round_id`), men reduceren kasserer i dag `round_id`. En identitet i framen er derfor strengt bedre end en udledt: den overlever replay, afbrydelse og manglende afslutning, og en runde uden værktøjskald (en ren tænke-/svarrunde) har sin identitet fra `round_start`, ikke fra et kald der måske aldrig kommer.

## 3. Gemt form: bagudkompatibel udledning er lossy

I 916 virkelige gemte beskeder med værktøjskald: **0** blokke har `round_id`. Efter et `tool_result` følger i **57 %** en tænkeblok, i **1 %** tekst og i **42 %** direkte endnu et `tool_use` (`real_data.txt`). De sidste 42 % kan ikke afgøres af gemt data: parallelle kald i én runde eller to runder uden tænkning imellem ser ens ud (`t r t r`). Den tidligere antagelse (resultater grupperet efter kald) holdt kun i en syntetisk projektion.
Konsekvens: udledning for eksisterende beskeder må være «grænse ved tænkning eller tekst efter et resultat; direkte på hinanden følgende kald er én runde» og mærkes `udledt` (tvetydig); nye beskeder bærer `round_id` fra fødslen og er den primære mekanisme. Live og gemt bruger samme streng.

## 4. Det der ikke er verificeret

**En rigtig live-SSE-trace er ikke optaget**: det ville kræve et ægte modelkald mod Jarvis, hvilket ikke er godkendt. Verifikationen bygger på (a) virkelige serverdata (runde-tal for 824 runs, form af 916 gemte beskeder), (b) serverens egen `translate_to_v2` på syntetiske legacy-strømme (rækkefølge og felter), og (c) reducerens egen adfærd. Før `round_start` slås til i drift bør én rigtig tur optages og sammenholdes (`wire.py`-mønstret mod `/chat`-strømmen). Afbrydelse, genforbindelse og manglende `round_complete` er verificeret som egenskaber ved modellen (negativ kontrol), ikke mod en optaget afbrydelse.

## 5. Implementeringsplan (afgrænsede commits, ikke påbegyndt)

1. **Identitet og persistens:** rundemodul + `round_start`-event + translator-stempling + accumulator/projection-stempling; test med serverens translator (inkl. replay, manglende `round_complete`, parallelle kald, rundeløs tur).
2. **Livscyklus:** reducer (`rundeId` ved fødsel, runde-tilstand: åben/mekanisk færdig/afbrudt, start/slut-tid), udledning for gamle beskeder; fjern `starterNyRunde`/`roundId`-hacket.
3. **Visuel præsentation:** komplet blokmodel til `RaekkeTranskript`, separat visuel front i stedet for `codeVisibleBlocks`-afskæring; tekst uden server-klassifikation = arbejde; thinking som aktivitet fra ankomsten (erstatter `tankeUndervejs`-lappen).
4. **Integration:** harnesses (`rundeliv.*`, `kontinuitet.*`, `proeve.*`) som regression med negative kontroller (genindfører de oprindelige fejl og skal rødmarkere), fuld suite, de to fodnotefejl håndteres separat.
