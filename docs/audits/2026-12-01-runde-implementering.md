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

## 5. Den virkelige server-trace (optaget 1/12-2026)

Dokumenteret i `docs/audits/data/2026-12-01-server-trace/` (scripts, optagelser, `preflight.txt`, sammenligning).

**Isolation (verificeret før modelkaldet).** `trace_prepare.py` skriver en FRISK sandbox-`runtime.json` med egen `database_url` (den levende har en absolut sti til den levende DB) og kopierer kun én provider-nøgle (aldrig udskrevet). `trace_run.sh` kører i `bwrap` med hele filsystemet skrivebeskyttet undtagen sandboxen og uddata (tom `/tmp`), og `trace_preflight.py` fejler hvis noget peger på den levende runtime. Målt: `JARVIS_HOME`, `STATE_DIR`, `runtime.json` og `database_url` i sandboxen; skrivning til den levende runtime og DB afvist («Read-only file system»); levende DB uændret (`stat` før/efter). Nøgle-kopierne i sandboxen er slettet efter kørslen. Intet blev rørt i den levende runtime.

**Ét afgrænset ægte modelkald** (DeepSeek `deepseek-reasoner`, prompt: kør `echo hej`), to optagelser:

- `run3` (`start_visible_run` → legacy → `translate_to_v2`, ægte timing): tænkning → tekst → `bash` → `round_complete` → `round_start` → tekst. Alle blokke bærer `round_key`; `round_complete` og `round_start` bærer den. Turen endte `failed` fordi sandbox-DB'en manglede de tabeller `app`-bootstrap opretter (ikke en følge af identiteten).
- `run5` (den rigtige rute `POST /chat/stream/v2` med lifespan, session og persistens): runde 0 = `tool_use`+resultat, runde 1 = tænkning + slutsvar. Gemt besked: samme `round_key` på tænkning, tekst, kald og resultat.

**Sammenligning live (reducer) mod gemt (`foldToolResults`)** på `run5`: runde pr. blok **identisk**; præsentationsstruktur identisk når det gemte `progress`-spor (findes kun gemt) ses bort fra. På `run3`: `runde[thinking,tool_use] | syntese | syntese`, én rundenode for tænkning + tekst + kald i runde 0.
**Chromium** (afspilning af optagelsen gennem produktionsvejen, `trace.afspil.mjs`): `run3` giver én node `runde:<run>:round:0`, aktiv 2,65 s fra tænkningen begynder til runde 1's tekst, label «Tænker» → «Skriv hej til terminalen», ingen remount, identisk uden pacing og med H 80 %. `run5` har ingen brugbar timing (TestClient bufferer strømmen).
Begrænsning: kun to korte ture og ét modelkald (intet `thinking → tekst → thinking → kald` i samme runde fra en rigtig model; den sekvens er dækket af DOM-tests og scriptede kørsler). 8 sekunder før første token er ren modellatens.

## 6. Tests

| suite | resultat |
|---|---|
| Desk (hele, endelig commit) | **505 filer / 3881 tests bestået**, 13 filer skippet, `tsc` rent |
| Python (hele, 37 min, `TMPDIR`/`--basetemp` på `/media/projects/.claude-pytest-tmp`, kun egne filer ryddet) | **27200 bestået, 68 fejlet, 1 fejl** — **ikke grøn** |

Fordelingen af de 69 (`docs/audits/data/2026-12-01-fuld-suite/`): **61 fejler identisk på nuværende `origin/main` (`ec680b032`)** uden mine ændringer (bl.a. `test_visible_delivery_runtime`, `test_genoptag_afbrudte_koersler`, `test_document_create_tools`, `test_agent_worker_main`, `test_aktiv_session_vagten`); **8 fejler kun i en fuld kørsel og består i isolation** på min branch (115 bestået). **Klassificeret med evidens:** en FULD Python-kørsel på `origin/main` (`e5ede9d4f`, 38 min, samme isolerede tmp) giver **præcis samme 69 fejl** (68 failed + 1 error; sæt-differens tom i begge retninger: `docs/audits/data/2026-12-01-fuld-suite/fejl-paa-main-fuld-e5ede9d4f.txt`). De 8 er altså tilstandsafhængige i den fulde kørsel og reproducerbare på main uden denne branch; de er ikke afskrevet som uafhængige af branchen alene på isolations-resultatet. De 6 uafhængige fejl fra den afbrudte første kørsel er de samme som på main. De berørte suiter (round identity, SSE v2, accumulator, blokbygger, lifecycle-stream, first-pass-resultater, detached run, auto-continuation) er grønne (193 bestået).
**Fuld grøn CI er derfor ikke opnået**, men ingen af de 69 skyldes denne branch.

## 7. Koordinering med Jarvis, og en rettelse af overdragelsen

Jarvis' rettelse `23d4ad07a` ligger i `skjulAktivRunde`-vejen (ikke brugt af autoritative runder) og er merget. Hans første gennemgang (`ec680b032`) hævdede at `runtimeBlokke={paced}` mistede runtime-information; han har selv falsificeret den (`543863f58`: `usePacedBlocks` bevarer alle ikke-tekstblokke, `codeVisibleBlocks` afskærer kun den synlige projektion). `runtimeBlokke={blocks}` er bevaret (ækvivalent, og testen viser at tilstanden ikke afhænger af viste tegn).

**Jarvis' harness mod HEAD** (`docs/audits/data/2026-12-01-overdragelse-sammenligning/`): hans seks scenarier reproduceres inden for 1–2 frames (tabellen i README). Men hans scenarier kan ikke skelne *modtagelse* fra *synlighed*: modtagelse→første pacede tegn er ca. 40–55 ms, og fadens easing er ca. 50 ms, så START faldt sammen med det synlige tegn. Det nye scenarie `egen-tekst-efterslaeb` (rundens egen lange tekst ligger bag fronten, mens kaldet afsluttes og efterfølgeren ankommer) viste at `efterfoelgerFindes` lod linjen forlade **4,4 s før** efterfølgerens første synlige tegn i H 80 % (2213 mod 6663) — præcis den fejl du advarede mod.
**Rettet** (`fa9a3ffb5`): en runde der HAR været aktiv på skærmen overdrager først når efterfølgeren SES (`efterfoelgerSynlig`: første blok efter runden i det viste præfiks, for tekst først når mindst ét tegn er frigivet) eller visningen er færdig (`visuelFaerdig`: strømmen slut og `svarRuller` falsk; netværksstrømmen kan slutte længe før visningen); en runde der FØDES afsluttet fremkommer afsluttet. Efter rettelsen: handover i samme frame som efterfølgerens første pacede tegn i alle varianter (h80 6661 mod 6661, code 2336 mod 2336, ingen pacing 2210 mod 2210). Samtidig fandt jeg at `Arbejdsrunde`-memoen ikke sammenlignede `runtime`: linjen opdaterede først når noget andet ændrede sig (65 ms for sent); rettet og dækket af en test (mutationen røde-markeres).
**Afvigelser fra Jarvis' arkiv:** `afvikling START` (opacity < 0,9) ligger 33 ms (2 frames) efter første synlige tegn (hans arkiv: −15/0), fordi tilstandsskiftet nu sker præcis ved det pacede tegn og faden først når 0,9 efter easing; hans tal kom af at tilstandsskiftet skete ved modtagelsen. Den sidste runde i `tanke-mellem` forlader nu 7608 mod 7448: slutsvarets første synlige tegn kommer senere end modtagelsen (terminal levering), og linjen står aktiv til det; ingen dødt mellemrum (linjen er synlig hele vejen).

## 8. Working steps (Jarvis ejer opgaven)

Jarvis har implementeret den (`e5ede9d4f`, merget); tre af hans tests fejler på `origin/main` selv (se §6). Overgangen til datid skal følge den VISUELLE overdragelse (`data-round-state` → `settling`), ikke `aktivitet === 'faerdig'` alene: `aktivitet` er runtime, og en runde kan være `faerdig` mens linjen endnu er aktiv på skærmen (se §7). Modellen adskiller nu **identitet** (`noegle`), **aktivitet** (`RundeTilstand.aktivitet`: tænker / værktøj / venter / færdig / afbrudt) og **beskrivelse** (udledes af præsentationen af kald, `working_step` og etiket, ikke af modellen). Den ønskede nutid → datid kræver kun at beskrivelsen skifter ved `aktivitet === 'faerdig'`; ingen af de tre rører nøglen eller noden.

## 9. Resterende begrænsninger og afvigelser

Fuld Python-suite er ikke grøn (69 uden relation til branchen, se §6). Tænkning bag fronten er usynlig mens den sker (følger af kravet om at linjen glider ind efter syntesen). Handover er knyttet til efterfølgerens *eksistens*, ikke dens første synlige tegn (§7). Kun ét ægte modelkald er optaget. Ingen aktivering i drift.

## 10. Integration: Jarvis' working steps, rundeidentitet på working_step og afsluttende måling

**Integreret som én leverance:** Jarvis' `e5ede9d4f` + `4abb75ce7` (reducer rullet tilbage, nutid i præsentationen, listen under den aktive linje fjernet) er merget med denne branch; kode auto-merget uden konflikt.
**working_step bærer rundens identitet** (`fab6d8177`): translatoren stempler `round_key` på hvert `working_step` (kaldets egen runde via `tool_id`, ellers den aktuelle); reduceren ignorerer et forsinket step fra en tidligere runde for den fælles beskrivelse (men opdaterer sit eget kalds status), og præsentationen viser kun et step på sin egen rundelinje (`stepHoererTil`). Uden `round_key` (ældre server) er adfærden uændret. Mutationskontrol: reducer- og præsentationslaget røde-markeres hver.
**Datid ved overdragelse:** en runde uden synligt kald stod i nutid («Tænker») også som afsluttet linje, og i H 80 % i op til 2,6 s når dens kald endnu ikke var frigivet; nu «Tænker» mens aktiv og «Tænkte» ved overdragelsen (test).

**Afsluttende måling** (`docs/audits/data/2026-12-01-integration-slutmaaling/`, tidligere resultater bevaret):

| krav | resultat |
|---|---|
| overdragelse, normalt flow og efterslæb | handover i samme frame som efterfølgerens første pacede tegn: egen-tekst-efterslaeb h80 6668 mod 6668, code 2333 mod 2333, ingen pacing 2209 mod 2209; Jarvis' seks scenarier inden for 1–2 frames af hans arkiv |
| første synlige mod første pacede tegn | afvikling START (opacity < 0,9) +33 ms efter første synlige tegn, tilstandsskiftet i samme frame som første pacede tegn |
| begyndelse og afslutning af afviklingen | START/SLUT 2198/2432 (code), 2185/2418 (h80), varighed 233 ms |
| working-step-crossfade gennem flere runder | Jarvis' 23/23 kontroller grønne på integrationen (to gange, før og efter datid-rettelsen) |
| nutid → datid | ok i alle 24 kørsler (nutid-label står ikke efter overdragelsen) |
| stabil DOM-identitet | I1–I4 grønne i alle 24 autoritative kørsler; negativ kontrol falder på de gamle målinger |
| layoutspring | 12–19 y-spring pr. kørsel inkl. foldet (samme størrelsesorden som de tidligere baselines, 13–19); ikke et nyt spring |
| dobbelteksponering | 0 frames i alle kørsler |
| foldets timing | folden begynder samtidig med første synlige svartegn (0 ms) |
| live mod persisteret | runde pr. blok identisk (server-trace `run5`), strukturen identisk uden det gemte `progress`-spor; `rundeLivePersisteret.test.ts` grøn |

**Tests på den endelige integration:** Desk **507 filer / 3899 tests bestået, 0 fejl** (de tre tidligere fejl er rettet af Jarvis' `4abb75ce7`), `tsc` rent, `eslint` 0 fejl (4 eksisterende advarsler i `StreamContext`); relevante Python-tests 194 bestået/1 xfail. Den fulde Python-suite er uændret siden sidste kørsel (identisk med main, 69 eksisterende fejl, dokumenteret separat).
**Afvigelser/begrænsninger:** y-spring-tallet er ikke opdelt i fold/ikke-fold; en tænke-runde uden kald viser «Tænkte», ikke en opsummering; kun ét ægte modelkald er optaget. **Ingen aktivering i drift.** H 80 %, ordanimationen og Chat Mode er uændret (Chat Mode læser samme `workingStep`; kun en forsinket step med `round_key` ignoreres, hvilket ikke forekommer uden den nye server).

## 11. Release-integration: produktionsstandard (1/12-2026)

**Godkendt visuelt** (tag `godkendt-praesentationsreference` = `81d6e4732`; acceptkandidat `accept-kandidat-rundeidentitet` = `c17f02ecf`). Produktionskontrakten:
- **H 80 % er standard i Code Mode.** Pacer-motoren ligger nu i produktionskoden (`lib/paceHoldMotor.mjs`, VERBATIM `harness/.../candidates.mjs`, `holdCfg(0.8)`) og `lib/usePacedBlocksH80.ts`; `MessageRow` bruger den i Code-laget. `paceHoldMotor.test.ts` kræver at motoren giver identisk vist-tekst-serie som harnessens (alle ti lab-scenarier) og at konfigurationen er præcis den godkendte. Chat Mode bruger fortsat `useChatPacedBlocks`; `usePacedBlocks` (den gamle Code-standard) er bevaret som reference for harnessen.
- **Den organiske crossfade er standard for den aktive rundelinje i Code Mode** uden localStorage-tilvalg: `laesTitelVariant()` giver `organisk` medmindre nøglen eksplicit er `original` (kun prøvesiden/regression sætter den). `TitelCrossfade`s egen standard er uændret `original` (Chat Mode og øvrige anvendelser). De godkendte værdier (ordoverlap 0,5, 380 ms, opacity .3, 700 ms) er uændrede.
- **Prøvesiden og måleinfrastrukturen er bevaret** som regressionsgrundlag og adskilt fra produktionen: prøvesidens valg (`proeve-indstillinger.ts`) og `vite.proeve.config.ts` påvirker kun prøve-serveren; harnessens pacer-wrapper importerer nu PRODUKTIONENS H 80 %-hook i stedet for en kopi.
**Tests der er tilpasset standardskiftet** (pacingen er ikke længere Main-hookens 33 ms-interval): tre tests mocker nu `usePacedBlocksH80`, `MessageRow.test` bruger falske rAF/performance, og `CodeView.test` (dobbeltrendering, ikke pacing) omgår pacingen. Én uforklaret jsdom-forskel: i CodeView-testens flow startede rAF-løkken ikke inden for 3 s (rAF virker i jsdom og i hookens egen test, og i Chromium-harnessen); produktionsadfærden er verificeret i Chromium.
**Verifikation:** Desk 510 filer/3924 tests grønne, `tsc` rent, `eslint` 0 fejl (79 eksisterende advarsler, som på main), `npm run build` (renderer + electron) ok, relevante Python-tests 194 bestået/1 xfail; Chromium: I1–I4 grønne i 24 kørsler, nutid→datid ok, 0 dobbelteksponering, fold 0 ms, handover i samme frame som første pacede tegn (egen-tekst-efterslaeb h80 6655 = 6655), Jarvis' 23/23 working-step-kontroller; data i `docs/audits/data/2026-12-01-release/`. De 69 eksisterende Python-fejl er uændrede og holdt adskilt.

### Frigivelse og verifikation af produktionsversionen (1/12-2026, kl. 22:xx)
- **Main:** `630f68cb3` (FF-push; Jarvis' sideløbende leverancer — curriculum, prompt, inbox — er merget ind og bevaret).
- **Desk 0.6.469:** tag `jarvis-desktop-v0.6.469`, CI grøn, release **Latest** (ikke draft) med alle 11 aktiver (.deb, .AppImage, .dmg, mac.zip, .exe, blockmaps, `latest*.yml`). Det publicerede AppImage er udpakket og tjekket: `package.json` 0.6.469, H 80 %-konstanterne (`sDef:180`, `smax:350`, `tauDown:8`, `lMax:6`, `minData:.9`), crossfade-CSS (`rv-titel-skift-stor`), tilvalgsnøglen og `round_key`-håndteringen findes i den leverede kode. Den installerede `~/Applications/J.A.R.V.I.S.AppImage` er erstattet atomisk (sha512 = `latest-linux.yml`); den kørende app skifter ved næste start/opdatering (ikke genstartet af mig). 0.6.468 stod som kladde efter en fejlet CI og er overhalet.
- **Server (CT105):** `git pull --ff-only` til `630f68cb3` (rent working tree), `py_compile` ok, `jarvis-api` og `jarvis-runtime` genstartet med 0 aktive visible runs lige før (en aktiv tur blev afventet), begge `active`, `tests/test_visible_round_identity.py` 8 bestået på CT105, ingen fejl i journalen ud over den kendte graceful-shutdown-linje fra den gamle proces. Den autoritative rundeidentitet er dermed aktiv i drift (serveren sender `round_start`/`round_key`; ældre klienter ignorerer dem).
- **Ikke verificeret mod en ægte tur i drift:** en rigtig chat mod produktionen er ikke kørt (ville skrive i den levende database). Første rigtige tur bør ses i Desk 0.6.469.
