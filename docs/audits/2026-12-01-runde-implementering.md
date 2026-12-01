# Autoritativ rundeidentitet: implementering og verifikation (1/12-2026)

**Status: implementeret i fire lag, ikke aktiveret i drift.** Den virkelige server-trace er ikke optaget (§5). H 80 %, ordanimationen og Chat Mode er uændrede.

## 1. Hvad der er bygget

| commit | lag | indhold |
|---|---|---|
| `310aa7820` | identitet og persistens | runtime mintes `<run>:round:<n>` ved fødslen (to `begin_round`-kald i `visible_runs.py`, logik i `visible_round_identity.py`), idempotent `round_start`, translatoren stempler tænkning/tekst/kald/resultater og `round_complete`, accumulator og projektion stempler gemte blokke, klienten bærer `roundKey` uden at flytte ejerskab ved replay |
| `5d30c3fe9` | livscyklus | `rundeModel.ts` over den komplette blokliste (autoritativ vs `udledt:`), tilstand: mekanisk færdig / tænker under vejs / afbrudt / efterfølger findes; reduceren registrerer `round_start` og `round_complete` idempotent med tid |
| `2fc98679e` | visuel præsentation | strukturen bygges af `roundKey`; tilstanden læses af den komplette model (`runtimeBlokke`); visningens front (`codeVisibleBlocks`) styrer kun fremkomsten |
| dette | integration | harness med `rk`, invarianter, negative kontroller, live/persisteret-sammenligning |

## 2. Præsentationens regler (som godkendt)

- **Identitet, ejerskab, aktivitet og placering er adskilt.** Identitet: `roundKey` fra fødslen, aldrig ændret. Ejerskab: en blok hører til den runde den blev født i. Aktivitet: `rundeTilstande` over den komplette liste (thinking tæller fra ankomsten, `round_complete` er kun værktøjernes afslutning, rundens livscyklus slutter når dens efterfølger *findes*). Placering: linjen står hvor rundens første tænke- eller kaldblok stod og flyttes aldrig; tekst er sit eget afsnit på sin kronologiske plads.
- **Visningen styrer kun fremkomsten.** `MessageRow` sender de viste blokke (præfiks af den komplette liste, så strukturen er stabil) og den komplette liste til tilstanden. En runde der afsluttes bag fronten fødes som afsluttet, uden foregiven aktivitet og uden et latch på pacerens skjul-signal.
- **Tekst før første kald er arbejde**, medmindre serveren klassificerer den som leverance (`delivery: terminal`, `code_answer_start`, `phase: final_answer`).
- **Udledte runder** (gemte beskeder uden nøgle, ældre servere) bruger den gamle vej uændret og har `udledt:`-nøgler. `tankeUndervejs`-vagten (Jarvis, `0f7a6b9f1`) står urørt for dem; for autoritative runder er den erstattet af `runtime.taenkerUnderVejs`, som også ser tænkning bag fronten. Vagten kan fjernes, når udledte runder er udfaset.

## 3. Verifikation

| hvad | resultat |
|---|---|
| sekvensen thinking → tekst → thinking → kald → resultat i én runde (DOM-test, præfiks for præfiks) | én node, samme nøgle, teksten flyttes ikke, mekanisk færdig og stadig aktiv indtil efterfølger |
| tænke-linje der fortsætter som kaldslinje | samme node |
| to selvstændige runder uden syntese / flere kald i samme runde | to linjer / én linje |
| runde afsluttet bag fronten | fremkommer `settled`, ikke aktiv, `data-mechanical-complete` sand |
| åben tænkning bag fronten med pacerens skjul-signal sandt | runden forbliver aktiv |
| tekst før første kald | arbejde, samme node når kaldet kommer |
| live (reducer) mod persisteret (`foldToolResults`) | samme runde pr. blok, samme præsentationsstruktur; uden nøgler tydeligt `udledt:` |
| Chromium, 7 scripts × (ingen pacing, main Code, H 80 %) med `rk` | I1–I4 overholdt i alle 21 kørsler (`invarianter.txt`); `to-runder`: 4 kald → 4 linjer (før 2) |
| tests: fuld Desk-suite, berørte python-suiter | se §6 |

**Negative kontroller.** (a) Fire mutationer af den nye kode (grupperingen ignorerer identitet, runtime-tilstanden ikke brugt, tekst-før-kald-reglen fjernet, nøglen ignorerer `roundKey`) rødmarkeres hver af mindst én test; (b) uden `roundKey` giver samme forløb en anden struktur; (c) invarianterne kørt på de gamle Chromium-målinger uden identitet falder (I2: `to-runder` 2 af 4, `tanke-mellem` 3 af 4, `kun-tanke` 2 af 1).

**H 80 % og ordanimationen** er uændrede: ingen fil i pacing eller `paceFade` er rørt, og pace-motoren er ikke del af nogen commit her.

## 4. Det der ses i H 80 % med identitet

Runder født bag fronten fremkommer afsluttede (fx `tanke-mellem`/h80: aktiv, aktiv, afsluttet, afsluttet). Tænkningen er stadig usynlig mens den sker, hvis den ligger bag fronten (3067 af 4517 ms uden aktiv linje i `tanke-mellem`): det følger direkte af kravet om at den aktive linje først glider ind efter syntesens visuelle afslutning, og er ikke ændret af identiteten.

## 5. Den virkelige server-trace: ikke optaget

Isolationen er verificeret, men trace'en er ikke taget:

- `HOME=<sandbox>` flytter `JARVIS_HOME`, `STATE_DIR`, `runtime.json` og `state_store` til sandboxen (målt). `bwrap --ro-bind` af den levende `~/.jarvis-v2` gør skrivning dertil umulig (målt: «Read-only file system»), mens sandboxen er skrivbar. Isolationen er altså tilstrækkelig, også mod de absolutte `/home/bs/.jarvis-v2`-stier i koden (kun læsning).
- **Fælde fundet:** den levende `runtime.json` har `database_url = sqlite:////home/bs/.jarvis-v2/state/jarvis.db` (absolut). En kopi af den config ville pege sandboxen på den levende database. Sandbox-config skal derfor skrives frisk med egen `database_url`.
- Det der mangler: en sandbox-config med visible-model, provider-router og ét provider-nøgle-felt (kopieret ind i sandboxen, aldrig udskrevet), en frisk DB med bootstrap, identitetsfiler, API-auth, et prompt der udløser ét harmløst værktøjskald, og optagelse af legacy-events → SSE → reducer → gemte blokke → Chromium. Det er ikke gjort, og der er ikke faldet tilbage til den levende runtime.
- Konsekvens: **ingen aktivering i drift** før trace'en er optaget og sammenholdt.

## 6. Tests

Målrettet (efter aftale; den fulde python-suite er IKKE kørt til ende, se nedenfor):

- Python, berørte områder (round identity, SSE v2-translator, accumulator, blokbygger, lifecycle-stream, first-pass-resultater, detached run, auto-continuation): **193 bestået, 1 xfail**.
- Desk `src/lib` og `src/components/rich`: **272 filer / 2367 tests bestået**; hele Desk-suiten (505 filer, 3878 tests) var grøn før de sidste harness-ændringer. `tsc` rent.
- **Fuld python-suite: ikke kørt til ende.** Et forsøg med `-x -n 4` fejlede (årsag tabt, log overskrevet) og et sekventielt forsøg viste `F`/`E` ved ca. 67 % samtidig med at `/tmp` løb tør for kvote (suiten skriver flere GB). Fejlene er uundersøgte og kan skyldes kvoten. Under oprydningen blev `/tmp/pytest-of-bs` slettet; der kørte ingen andre pytest-processer. Suiten skal køres, før noget aktiveres.
