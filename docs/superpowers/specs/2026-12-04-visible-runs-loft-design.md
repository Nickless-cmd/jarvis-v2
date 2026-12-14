# Rundeloftet i `visible_runs` — design (punkt 4) og risiko (punkt 5)

Status: forslag, intet implementeret. Linjenumre gælder denne worktree (HEAD `9c2e73fb8`).
Forkortelser: `VR` = `core/services/visible_runs.py`, `IFR` = `core/services/in_flight_runs.py`.

## 0. Grundlag

Fra tidligere kørsel: effektivt loft 45; 18 ved genoptagelse; 12/20 ved affekt/kropspres; 107 af 1.480 synlige runs siden 20/11 (7,2 %) ramte 45.

Kort efterprøvet:

- 45 er sat i `core/services/affect_modulation.py:65`; 18 i `:249-250`; 12/20 i `:255-282`. `pending-tool-intent` beholder 45 ved genoptagelse (`:206`, `:241-242`).
- Loftet læses i `VR:2388-2398`. **Fejler opslaget, bliver loftet 100, ikke 45** (`VR:2396-2398`).
- DB-stikprøve 5/12: 118 ikke-autonome runs siden 20/11 har ≥45 `costs`-rækker i lane `agentic_round`; 79 står `completed`, 39 ikke. Samme størrelsesorden som 107, men ikke samme måling (rækker kan tælle andet end runder, og nævneren er en anden: 2.170 mod 1.480). 107/1.480 er ikke reproduceret.

### Hvad der sker i dag

| Trin | Adfærd | Kilde |
|---|---|---|
| De sidste runder | Modellen (ikke brugeren) får «N arbejdsrunder tilbage» fra 5 før | `core/services/round_budget_notice.py:31-64`, `VR:3040-3052` |
| Sidste runde | Gate RED ved `round >= max-1`; værktøjer fjernes eller `tool_choice="none"`; «skriv dit endelige svar» | `core/services/gate_loop.py:39`, `VR:3062-3079` |
| Prosa kommer | Udfaldet er normalt `completed`. Kun ufærdigheds-fraser, tomt svar, `length` eller ventende tool-intent gør det til `recovering` | `core/services/visible_terminal_policy.py:155-177`, `core/services/visible_run_terminal_recovery.py:79-87` |
| Løkken løber helt ud | `budget-opbrugt` (kommentaren siger stadig «30 runder») | `VR:5209-5220` |
| `recovering` | Journal-post skrives, SSE `run_recovery` sendes, dispatcher genoptager, højst 3 gange plus en slutrunde | `VR:5230-5248`, `core/services/visible_run_segment_exit.py:43`, `core/services/visible_run_recovery_coordinator.py:79-104` |

**Hovedfund:** et run der rammer loftet og skriver et pænt svar uden de bestemte fraser, bogføres som færdigt. `forced_finalize` alene er ikke nok (`visible_terminal_policy.py:158`, `:164`). Brugeren får intet at vide. `budget-opbrugt` nås kun hvis sidste runde ikke ender med `break`, fx når `loop_control` ikke håndhæves (`VR:2965-2971`). DB'en siden 20/11 har ingen ikke-`completed` rækker med den grund (derimod 41 `forced-finalize-unverified`, 18 `pending-tool-intent`).

## 4. Designforslag

Princip: **loftet er en segmentgrænse, ikke en dom over opgaven.** Tallet 45 ændres ikke i dette forslag.

### 4.1 Hvad brugeren ser

**Valg:** når loftet tvang afslutningen, får svaret et struktureret slutmærke, og fortsættelse er **brugerens valg**:

- Modellen skriver sit svar i tre dele: gjort / ikke gjort / næste skridt.
- Runtime (ikke modellen) sætter en blok under svaret: «Stoppet ved rundegrænsen (45/45)» med knappen **Fortsæt**.
- Blokken gemmes i `content_json`, så den overlever genindlæsning.
- Autonome runs får ingen knap; de bogfører kun grunden.

**Pris:** ny bloktype i server, Desk, mobil og webchat; ét klik pr. ramt loft.
**Alternativ A:** automatisk fortsættelse (den eksisterende recovery-vej). Ingen klik, men op til 3 genoptagelser plus slutrunde, altså potentielt ca. 5 × 45 runder uden at nogen har sagt ja. Kan vælges senere, når 4.3 virker.
**Alternativ B:** kun tekst fra modellen. Billigst, men upålideligt og kan ikke måles.

Eksisterende varsler rækker ikke: `run_recovery` er et SSE-event (`apps/jarvis-desk/src/lib/streamReducer.ts:963-975`; `StreamContext.tsx:246` siger det kun findes som SSE-event). Der findes et HTTP-snapshot (`apps/api/jarvis_api/routes/chat.py:1310-1320`) og et mobilbanner (`apps/mobile/src/components/GenoptagelsesBanner.tsx`). En søgning i `apps/ui/src` fandt ingen håndtering.

**Valg:** ny exit-grund `round-cap`, sat når `_agentic_round == _AGENTIC_MAX_ROUNDS - 1` udløste finalize. Den skal ikke udledes af `_forced_finalize_seen`, som også dækker tom-tekst-, tool-only- og no-progress-stop (`gate_loop.py:39`, `VR:2987-2988`).
**Pris:** `round-` er allerede et genoptageligt præfiks (`visible_terminal_policy.py:90`) og klassificeres som WATCHDOG (`visible_run_segment_settlement.py:53`). Navnet vil derfor udløse automatisk genoptagelse, medmindre politikken får en udtrykkelig gren før præfiks-reglen. Vælg enten et andet navn (fx `cap-reached`) eller en eksplicit `waiting_for_user`-gren. Anbefalet: `cap-reached` + `waiting_for_user`.
**Alternativ:** genbrug `budget-opbrugt`. Ingen ny grund, men den auto-genoptager (`:84`).

Bemærk: `settle_waiting` og `WAITING_FOR_USER` findes (`visible_run_recovery_coordinator.py:134-143`), men jeg har ikke efterprøvet hvordan en ventende post vækkes igen. Det skal afklares før implementering.

### 4.2 Blød afrunding

**Valg:** behold og udbyg den eksisterende; byg ikke en ny.

- Fra 5 runder før: uændret note til modellen.
- Fra 2 runder før: noten beder desuden om at afslutte påbegyndte ændringer (ingen halvt redigerede filer) og ikke starte nye.
- Brugeren ser en diskret tæller («runde 41/45») fra samme tidspunkt, som flygtigt event, ikke som tekst i svaret.
- Sidste runde: uændret tvungen finalize, mærket som i 4.1.

**Pris:** modellen runder måske tidligere af, så reelt arbejdsbudget falder lidt. Noten er append-only og rører ikke cache-præfikset (`round_budget_notice.py:21-23`); tool-fjernelsen på sidste runde gør (`VR:3025-3030`).
**Alternativ:** ingen tidlig markering til brugeren (billigst), eller fjerne værktøjer gradvist (bryder cachen i flere runder).

Markeringen må ikke skrives ind i `_a_parts`: den liste bruges til persistens og exit-afgørelse (`VR:2427-2431`, `:5234`).

### 4.3 Genoptagelse uden at gentage handlinger

**Det virker ikke i dag, så vidt koden viser:**

1. Checkpointet når kun prompten via `interruption_prompt_section`/`stopped_prompt_section` (`IFR:1513-1545`, `:1573-1585`; kaldt fra `core/services/prompt_contract.py:1760-1764`).
2. Den første kræver status `interrupted` (`IFR:1278`). Et run der løber tør bliver `recovering` (`IFR:814`) og derefter `running` ved claim (`IFR:1067`). Checkpointet injiceres altså ikke ad denne vej, selv om varslet lover «fortsætter fra sit checkpoint» (`visible_terminal_policy.py:218`).
3. Fortsættelsens besked er den oprindelige anmodning plus eventuelle steers (`visible_run_recovery_dispatcher.py:61-68`, `:307-330`).
4. Dublet-værnet lever i run-controlleren (`core/services/simple_tool_executor.py:194-201`) og dækker ikke et nyt run. Signaturen medtager desuden `_runtime_tool_use_id` (`:166-170`, `:192-193`), så to ens kald med hvert sit id ser ud til ikke at matche (læst, ikke testet).
5. `agentic_tool_cache` dækker kun læseværktøjer i 15 minutter (`core/services/agentic_tool_cache.py:17-26`, `:69`).

Chat-historikken kan bære en del (værktøjsresultater persisteres, `VR:2339-2347`), men jeg har ikke efterprøvet hvor meget der når fortsættelsens prompt.

**Valg:**

- **a. Eksplicit overdragelse.** Fortsættelsen slår checkpointet op på `task_id`/forrige `run_id` (ikke «nyeste i sessionen») og får det ind i prompten uanset journal-status.
- **b. Handlingsjournal.** For hvert muterende kald: skriv `intent` før udførelse og `done`/`failed` efter, nøglet på `(task_id, værktøj, argumenter uden _runtime_*)`.
- **c. Håndhævelse.** I fortsættelsen giver et match med `done` det gemte resultat og «allerede udført»; et match med kun `intent` giver «udfald ukendt, undersøg før du gentager». Læsninger gentages frit.

**Pris:** en skrivning før og efter hver mutation; klassificering af værktøjer som læsende/muterende (ukendt = muterende); falske blokeringer når en gentagelse er ønsket (fx kør tests igen), så der skal være en udtrykkelig omgåelse. `bash` kan ikke klassificeres sikkert og to skrivemåder af samme kommando matcher ikke.
**Alternativ:** kun a (billig, men bygger på at modellen adlyder; i dag er politikken netop en prosa-instruktion, `IFR:1546-1550`).
Anbefaling: a først, b+c bagefter.

### 4.4 Tilstand der skal persisteres

| Tilstand | Findes i dag | Mangler |
|---|---|---|
| Journal-post: opgave-id, forsøg, grund, oprindelig anmodning, tilladelser, model | ja (`IFR:316-345`, `:812-833`) | rundeloft og runder brugt |
| `checkpoint_ref` | feltet findes (`IFR:818`) | `afgoer_segment_udfald` sender det ikke (`visible_run_segment_exit.py:135-146`) |
| Checkpoint: udvekslinger, partiel tekst | ja, men kun 20 udvekslinger, 4.000 tegn pr. resultat/tekst, 80 runs (`core/services/agentic_checkpoints.py:15-18`) | det tidligste arbejde i et 45-runders run falder ud |
| Argumenter | dict gemmes ukortet, streng kortes til 1.000 (`:56`) | stabil argument-hash |
| Handlingsjournal (4.3 b) | nej | alt; bør være en SQLite-tabel |
| Slutmærke på beskeden | nej | `content_json`-blok med grund, runde, loft, `task_id` |
| `visible_runs`-række | status, error, `recovery_attempt`, `recovery_task_id` | kolonner for `exit_reason`, `rounds_used`, `round_cap` |

**Pris:** skema-migration og mere skrivning. **Alternativ:** udvid JSON-checkpointet. Det fylder allerede 2,9 MB (5/12), skrives helt om hver runde (`VR:5089-5101`), og modulet har ingen lås omkring læs-ændr-skriv (`agentic_checkpoints.py:93-110`).

Levetid: journalen opgiver efter 24 timer (`IFR:1210`). En «Fortsæt»-knap skal derfor enten udløbe synligt eller have længere opbevaring.

### 4.5 Rækkefølge

1. Mål: exit-grund, runder og loft pr. run (ingen adfærdsændring).
2. Slutmærke og `Fortsæt` (4.1).
3. Overdragelse af checkpoint (4.3 a). Bør komme **før eller samtidig med** 2, ellers inviterer knappen til dobbeltarbejde.
4. Handlingsjournal (4.3 b+c).
5. Først derefter overvejes automatisk fortsættelse eller ændret tal.

## 5. Risici

### 5.1 Stream-, persistens- og renderkontrakten

Normal rækkefølge i den agentiske gren: deltaer streames (`VR:3407-3427`) → journal afregnes og `run_recovery` sendes (`VR:5230-5248`) → fladenormalisering, evt. `scan_correction` (`VR:5612-5636`) → svaret persisteres (`VR:5645-5650`) → `done`.

| Stopper hvordan | DB bagefter | Fladen bagefter |
|---|---|---|
| Loft, prosa leveret | assistentbesked; `visible_runs` oftest `completed`; checkpoint ryddet (`VR:5561-5566`) | svaret, intet mærke |
| Loft, vurderet ufærdigt | besked, journal `recovering`; rækken lukkes `interrupted` når dispatcheren har startet efterfølgeren (`visible_run_recovery_dispatcher.py:405`); checkpoint bliver | svar plus flygtigt varsel; derefter et nyt run |
| Loft uden tekst | fallback-note (`VR:5476-5491`), hvis hverken følge-, førstepas- eller reasoning-tekst findes | noten |
| Generator forladt midt i stream (`GeneratorExit`/cancel) | `interrupted`; `runtime-abandoned` i journalen (`VR:6554-6587`); **den partielle tekst gemmes ikke ad denne vej**, kun afbrydelsesnoten hvis sidste besked ikke er assistentens (`VR:6598-6605`) | tekst set live er væk ved genindlæsning |
| Procesdød | startrækken `running` (`visible_runs_outcomes.py:885-934`), senere stemplet `interrupted` (`:974-1000`); checkpoint fra sidste hele runde (`VR:5089-5101`) | ingen assistentbesked fra runnet så vidt denne vej viser |
| Brugerstop | `cancelled`, checkpoint (`VR:5830-5841`) | ingen auto-genoptagelse |

Fladegaten (`core/services/flade_stream_gate.py`):

- Den holder en uafsluttet `jarvis-ui`-blok tilbage (`:266-347`); `flush` degraderer en uafsluttet fence (`:349-364`). Loft 20.000 tegn (`:51`).
- Den flushes ved hver `FollowupDone` (`VR:3487-3510`). En flade kan ikke strække sig over to runder.
- **Risiko:** der er én gate pr. run (`VR:1599`), og jeg fandt ingen nulstilling ved rund-retry. Slutter et forsøg uden `FollowupDone`, kan holdt tekst flyde ind i næste forsøg. Udledt af koden, ikke reproduceret. Opdages ved: test der afbryder en stream inde i en fence og sammenligner SSE med gemt tekst.
- Brydes streamen helt, når `flush` ikke at køre, og den holdte blok vises aldrig.
- Persistensen normaliserer selvstændigt (`visible_runs_outcomes.py:302-308`) ud fra rå tekstdele (`VR:5296`), ikke gatens output. Paritet afhænger af at begge bruger samme guard.
- Persistensen kan afvise eller omskrive teksten: udbyderfejl gemmes ikke (`visible_runs_outcomes.py:389-418`), marker-læk erstattes (`:432-456`). Skærm og DB kan da afvige.
- DB-fejl: kun `locked`/`busy` prøves igen (`:696-705`); ellers vist live og væk ved genindlæsning (`VR:5651-5653`).

Desuden afregnes journalen **før** svaret gemmes. Dispatcheren kan i det vindue tage kravet; værnene er «samtalen har et levende run» (`visible_run_recovery_dispatcher.py:348-364`) og «runnet har svaret» (`:287`). Sidstnævnte gælder bevidst ikke tvungne grunde (`visible_terminal_policy.py:110-138`).

### 5.2 Risici ved at ændre loftet

| Risiko | Hvad går galt | Opdages ved |
|---|---|---|
| Hævet loft | højere pris og kontekst pr. tur, længere løb før en spiral stoppes | runder, tokens og `cost_usd` pr. run før/efter; `no_progress`-rate |
| Sænket loft | flere klippede opgaver, flere genoptagelser | andel `cap-reached` og `recovery_attempt > 0` |
| Kun ét sted ændres | affekt/krop/resume overskriver stadig (12/18/20); fallback er 100 (`VR:2398`) | log effektivt loft **og årsag** pr. run |
| Fejlagtig resume-reduktion | en gammel `interrupted`-post giver senere ture 18 runder; værn findes (`IFR:1255-1264`) | runs med loft 18 uden forudgående afbrydelse |
| `loop_control` slået fra | ingen tvungen finalize; løkken løber ud uden slutsvar-instruks | `note_suppressed_block` sammen med `budget-opbrugt` |
| Tallene er ikke sammenlignelige | affekt og krop varierer loftet fra tur til tur | segmentér målinger på effektivt loft |

### 5.3 Risici ved blød afrunding og det nye design

| Risiko | Hvad går galt | Opdages ved |
|---|---|---|
| For tidlig afrunding | opgaver stopper med ubrugt budget | fordeling af slutrunde mod baseline |
| Noten ignoreres | tomt løfte på sidste runde; kendt tilfælde med værn (`VR:4171-4206`) | `hollow_promise_on_forced_finalize` |
| Noten efterlignes eller lækker | runtime-tekst ender i svaret/historikken (jf. `core/services/interruption_notice.py`) | søg gemte assistentbeskeder for notens ordlyd |
| Heuristik fejldømmer | `has_incompletion_evidence` er frasebaseret: færdigt svar genoptages (dobbeltsvar) eller ufærdigt lukkes | to assistentbeskeder pr. brugerbesked; manuel stikprøve af `completed` ved loft |
| Auto-genoptagelse gentager mutationer | dobbelt commit, besked, ekstern handling | ens muterende kald på tværs af `recovery_task_id` |
| Ventende post blokerer eller udløber | knappen virker ikke efter 24 t; ny brugerbesked dropper opgaven (`visible_run_recovery_dispatcher.py:237-260`) | klik uden efterfølgende run; `genoptagelses-vinduet udloeb` |
| Dobbeltklik eller to enheder | to fortsættelser | krav skal tages atomisk som `claim_due_recovery` (`IFR:945`) |
| Ny bloktype ukendt for en klient | mærket vises ikke eller som rå data | test af genindlæsning i Desk, mobil, webchat |
| Checkpoint-race | samtidige runs overskriver hinandens poster | checkpoint mangler for run med >1 runde |
| Nedlukning under finalize | `api-nedlukning` (36 rækker siden 20/11) | runs stemplet `interrupted` trods gemt svar |

### 5.4 Acceptkriterier før udrulning

1. Ethvert run der rammer loftet har `exit_reason`, `rounds_used` og `round_cap` på rækken.
2. Live-visning og genindlæsning viser samme tekst og mærke.
3. En fortsættelse udfører ingen muterende handling to gange i en test med afbrydelse mellem udførelse og checkpoint.
4. Ingen automatisk fortsættelse starter for `cap-reached`.

## Ikke verificeret

- 107/1.480 (7,2 %) er citeret, ikke reproduceret.
- Hvor meget værktøjshistorik der når en fortsættelses prompt.
- Om andre veje end de to nævnte prompt-sektioner giver fortsættelsen checkpoint-data (søgning fandt ingen).
- Hvordan en `waiting_for_user`-post genstartes.
- Klientrendering er kun set via søgning og uddrag i Desk; mobil og webchat er ikke læst.
- Gate-læk ved retry og dublet-signaturen er kodelæsning uden test.
