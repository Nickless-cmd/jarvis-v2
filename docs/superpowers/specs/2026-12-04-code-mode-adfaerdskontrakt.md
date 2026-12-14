# Code Mode: forslag til adfærdskontrakt

**Status:** Forslag til ejergodkendelse. Dokumentet ændrer eller aktiverer ikke prompts, runtime, renderer, tests, rundebudgetter eller concurrency.

**Verificeret base:** `98746de5f`

**Formål:** En samlet fremtidig kontrakt for arbejdsøkonomi, konvergens og én sammenhængende resultatleverance i Code Mode.

## 1. Afgrænsning

Kontrakten beskriver ønsket adfærd, ikke en ny mekanisk scheduler. Eksisterende runtime-policy, approvals, repositoryregler og sikkerheds-/økonomigates står fortsat over Code Mode-kontrakten; den nuværende prompt siger allerede det samme om Code Mode (`core/services/prompt_sections/code_mode.py:33-37`). Forslaget sænker ikke det hårde rundeloft, aktiverer ikke parallel eksekvering og ændrer ikke markørens runtimebetydning.

## 2. Målt udgangspunkt

### 2.1 Nuværende leverings- og præsentationsregler

- `CODE_ANSWER_PRESENTATION` kræver `[[jarvis:answer]]` én gang umiddelbart før det afsluttende svar. Markøren erklærer svar-start, ikke tur-slut; efterfølgende værktøjskald er udtrykkeligt tilladt, og deres synteser skal fortsætte samme svar (`core/services/prompt_sections/code_mode.py:13-23`).
- Regel 9 kræver resultatet først, kort forklaring af ændring, årsag, verifikation og resterende begrænsninger. Slutleverancen skal kunne stå alene og derfor gentage nødvendige fund fra mellemopdateringer og værktøjsresultater, men ikke genfortælle arbejdsloggen (`core/services/prompt_sections/code_mode.py:132-145`).
- Regel 14 gør batch til standard: kald B skal kun sekventeres efter A, når B's argumenter kræver A's resultat. Reglen kræver desuden, at alle batchresultater læses før næste skridt, og forbyder at batche en mutation med den læsning, der skal afgøre mutationen, eller to skrivninger til samme fil (`core/services/prompt_sections/code_mode.py:183-193`).
- Regel 15 placerer `suggest_next_task` eller `pause_and_ask` før afsluttende tekst; intet forslag er korrekt, når tråden faktisk er slut (`core/services/prompt_sections/code_mode.py:198-206`).
- Regel 16 siger derimod, at markør og svar først må komme, når arbejdet er lukket, og at der derefter hverken må komme værktøjskald eller ny syntese (`core/services/prompt_sections/code_mode.py:208-226`). Kommentaren dokumenterer motivationen: én målt tur akkumulerede 19 tekstblokke over 40 runder og skrev samme afsluttende svar i runde 29, 31 og 33 (`core/services/prompt_sections/code_mode.py:208-214`).

### 2.2 Markøren er præsentation, ikke policy

- Markørmodulet fastslår direkte, at markøren er præsentationshensigt og aldrig et completion- eller policysignal (`core/services/code_answer_boundary.py:1-5`).
- Streamscanneren udsender `answer_start`, første gang den finder en gyldig markør, og deduplikerer som standard senere markører (`core/services/code_answer_boundary.py:17-43`).
- Persistensprojektionen markerer den eksplicitte svargrænse, men bruger en terminal fallback for ældre eller markørfri output; det er præsentationsmetadata, ikke en beslutning om hvorvidt arbejdet må fortsætte (`core/services/code_answer_boundary.py:81-118`).

### 2.3 Nuværende rundebudget og konvergensværn

- Den agentiske løkke henter sit budget fra `compute_agentic_loop_budget`; ved fejl i budgetberegningen er den lokale fallback 100, og løkken er altid afgrænset af `range(_AGENTIC_MAX_ROUNDS)` (`core/services/visible_runs.py:2388-2401, 2680-2681`).
- Det normale budget er aktuelt 45 runder. Kodekommentaren kalder 45 en margen, ikke en ambition, og peger på batching som den egentlige løsning (`core/services/affect_modulation.py:41-65`).
- Et genoptaget run får normalt 18 runder. Krop/affekt reducerer loftet til 20 ved moderat pres og 12 ved højt pres; et run, der blev afbrudt fordi det løb tør for runder midt i et ønsket værktøjskald, får dog sit fulde budget igen (`core/services/affect_modulation.py:204-242, 249-280`).
- De sidste fem arbejdsrunder før tvungen finalize får et varsel om at samle resterende kald og runde af. Selve finalize-runden får ikke dobbelt varsel (`core/services/round_budget_notice.py:28-39, 49-63`).
- Runtime kan gøre en runde til sidste runde via loop-gaten eller de lokale empty/tool-only backstops (`core/services/visible_runs.py:2939-2979`). På en ægte finalize-runde forhindres yderligere værktøjsbrug via `tool_choice="none"` eller fysisk fjernelse af værktøjsdefinitioner, og modellen får en eksplicit instruktion om at skrive slutsvaret (`core/services/visible_runs.py:3016-3031, 3062-3079`).
- No-progress-værnet sammenligner `(tool, arguments, result)` mellem runder. To på hinanden følgende runder uden nye resultater tvinger finalize; en runde, der faktisk ændrede verden, nulstiller no-progress-vurderingen (`core/services/visible_runs.py:2630-2634, 4714-4755`).
- En rådgivende hale-note er rytme eller form, ikke manglende arbejde, og må aldrig alene holde turen i live. Kun en forpligtelse kan retfærdiggøre en ekstra runde (`core/services/run_trailing.py:31-59, 89-95`). Runde-noter er derfor rådgivning som standard (`core/services/run_trailing.py:230-244`).

### 2.4 Batch er ikke det samme som parallel eksekvering

- Regel 14 handler om at sende uafhængige kald i samme modelrunde (`core/services/prompt_sections/code_mode.py:183-193`). Det siger ikke, at executor nødvendigvis kører dem samtidigt.
- Concurrency-policyen klassificerer kun kald. Parallelisering er all-or-nothing, standardindstillingen er `off`, og hele batchen bliver sekventiel, hvis blot ét kald ikke er en kendt allowlistet read-only-operation (`core/services/tool_concurrency.py:1-9, 17-20, 43-55, 63-75`).
- Hvis concurrency er slået til og hele batchen består af allowlistede read-only-kald, bruger executoren en thread pool med højst seks workers og emitterer resultater i oprindelig rækkefølge. Ellers anvendes den sekventielle sti (`core/services/tool_concurrency.py:15`; `core/services/simple_tool_executor.py:499-505, 537-581`).

## 3. Den konkrete konflikt

De to nuværende udsagn kan ikke begge læses bogstaveligt:

1. `CODE_ANSWER_PRESENTATION`: markøren starter svaret; legitimt arbejde kan fortsætte efter den (`core/services/prompt_sections/code_mode.py:13-23`).
2. Regel 16: efter markøren må der ikke komme værktøjskald eller ny syntese (`core/services/prompt_sections/code_mode.py:216-226`).

Hvis regel 16 vinder, bliver markøren i praksis completion-policy, i strid med både præsentationsteksten og markørmodulets erklærede ansvar (`core/services/code_answer_boundary.py:1-5`). Hvis præsentationsteksten vinder uden en streng dubletregel, kan den målte fejl med gentagne afsluttende svar vende tilbage (`core/services/prompt_sections/code_mode.py:208-224`).

### Foreslået løsning: ét svar med en åben og en forseglet fase

Kontrakten skelner mellem tre tilstande:

1. **Arbejde før svar:** Analyse, status og foreløbige fund ligger i arbejdsområdet/foldet. Ingen markør.
2. **Svar åbent:** Den første reelle, brugerrettede resultattekst starter med præcis én markør. Legitime værktøjskald kan følge. Hver senere tekstblok fortsætter samme svar og tilføjer kun ny information eller korrigerer en konkret tidligere påstand med nyt modbevis.
3. **Svar forseglet:** Turen afsluttes naturligt eller af runtime-finalize. Først da er svaret lukket; herefter findes ingen ny runde i samme tur.

Markøren åbner altså præsentationsregionen, men forsegler den ikke. **Slutleverancen er hele den kumulative svarregion efter den ene markør, ikke den sidste tekstblok isoleret.** Dermed kan leverancen stå alene som samlet region, selv når den spænder over et legitimt værktøjskald. En senere syntese må ikke genstarte med et nyt resumé af allerede synlig tekst.

Dubletbeskyttelsen flyttes dermed fra det for brede krav "ingen værktøjer efter markøren" til disse præcise invariants:

- Højst én markør og ét svar pr. tur.
- Ingen ny overskrift eller formulering, der præsenterer samme leverance som et nyt afsluttende svar.
- Post-tool-tekst er delta: nyt resultat, nødvendig korrektion eller afslutning af en endnu åben sætning/sektion.
- Den terminale tekst gentager nødvendige fund fra det skjulte arbejdsområde, men ikke fund der allerede står i den synlige svarregion.
- Hvis intet brugerrettet resultat er stabilt endnu, bliver markøren udsat; almindelig arbejdsstatus er ikke svar-start.

Det bevarer den dokumenterede beskyttelse mod tre gentagne svar uden at gøre en præsentationsmarkør til en policygate.

## 4. Foreslået samlet kontrakt

Nedenstående er den tekstlige adfærdskontrakt, som ejeren kan godkende uafhængigt af en senere implementeringsform.

### 4.1 Arbejd mod resultat, ikke mod rundetal

Code Mode skal udføre den bestilte opgave til et verificeret resultat eller en præcis blokering. Der er ingen minimumsrunder. Små, klare opgaver må slutte efter få runder eller uden agentisk follow-up.

Som arbejdsnorm bør de fleste reelle opgaver konvergere inden for cirka **5-12 agentiske arbejdsrunder**, ofte færre. Tolv er den forventede øvre normalramme, ikke et nyt mekanisk loft og ikke et signal om at fortsætte, når arbejdet allerede er færdigt. Større legitime opgaver kan bruge **12-15 eller flere** runder, når et konkret evidenshul, en faktisk risiko, obligatoriske checks eller en nødvendig afhængighed retfærdiggør hver ekstra runde.

Det eksisterende hard stop og alle sikkerheds-, approval-, affekt-, retry-, tids- og økonomigates bevares. Det normale hard cap sænkes ikke som del af denne kontrakt; det er aktuelt 45 (`core/services/affect_modulation.py:41-65`). Normalrammen er et konvergensmål for arbejdsadfærd, ikke runtimekapacitet.

Før hver ny runde skal der være et konkret ubesvaret spørgsmål eller et nødvendigt uafsluttet trin. En ny runde er ikke berettiget af ønsket om at formulere samme konklusion bedre, genlæse allerede afklarede fakta, gentage en undersøgelse uden ændrede input eller selvkorrigere uden nyt modbevis. Det følger den eksisterende regel om ikke at genudlede etablerede fakta eller genåbne beslutninger uden nye beviser eller ændret scope (`core/services/prompt_sections/code_mode.py:80-89`).

### 4.2 Batch som standard; kausal sekventering som undtagelse

Inden en runde grupperes alle kald, hvis argumenter allerede kan skrives. Kald B sekventeres kun efter A, når B faktisk skal bruge A's resultat. "Jeg vil se A først" er ikke i sig selv en afhængighed.

Mutationer bevarer deres strengere rækkefølge: den læsning, der afgør om en mutation er nødvendig, kommer først, og konkurrerende skrivninger til samme fil batches ikke. Alle resultater i en batch læses, også fejl, før næste beslutning. Dette er i tråd med den nuværende regel 14 (`core/services/prompt_sections/code_mode.py:183-193`).

Batch betyder fælles modelrunde. Faktisk parallel eksekvering er en separat runtimeoptimering og må kun ske under den eksisterende allowlist-, read-only- og max-6-policy, når den er aktiveret (`core/services/tool_concurrency.py:1-20, 63-75`). Kontrakten lover derfor ikke parallelitet; den kræver blot, at modellen ikke skaber unødvendige rundrejser.

### 4.3 Konvergensdisciplin

Efter hver runde klassificeres udfaldet mentalt som ét af fire:

- **Færdig:** Kravet er opfyldt og relevant verifikation er læst; gå til samlet leverance.
- **Ny evidens:** Opdatér konklusionen og udfør kun de trin, evidensen nødvendiggør.
- **Konkret hul:** Navngiv det manglende bevis eller trin og vælg den mindste handling, der kan lukke det.
- **Ingen fremdrift:** Stop gentagelsen, aflever ærligt eller lad runtime-finalize-værnet virke.

En runde må ikke eksistere alene for at bære rådgivning; runtime har allerede samme princip for hale-noter (`core/services/run_trailing.py:42-59`). Ved gentaget identisk tool/argument/resultat findes der desuden allerede et resultataware no-progress-værn (`core/services/visible_runs.py:4714-4755`). Kontrakten skærper modeladfærden før disse backstops, men erstatter dem ikke.

### 4.4 Én samlet, selvstændig leverance

Leverancen leder med udfaldet og indeholder kun det, brugeren behøver for at forstå resultat, ændring, verifikation og resterende begrænsninger. Den genfortæller ikke den kronologiske arbejdslog; dette er allerede kernen i regel 9 (`core/services/prompt_sections/code_mode.py:132-145`).

Nødvendige fund, som kun stod i arbejdsområdet eller et værktøjsresultat, gentages i leverancen. Fund, som allerede står i den synlige svarregion efter markøren, gentages ikke. Derfor kan den **samlede svarregion** stå alene, mens hver enkelt senere tekstblok forbliver kort og additiv.

Hvis et værktøj efter svar-start ændrer konklusionen, korrigeres den berørte påstand eksplicit én gang: hvad der var foreløbigt, hvilket nyt bevis der ændrede den, og hvad der nu gælder. Hele svaret skrives ikke på ny.

`suggest_next_task` eller `pause_and_ask` afgøres før den terminale tekst i overensstemmelse med den nuværende regel 15 (`core/services/prompt_sections/code_mode.py:198-206`). Et forslag er ikke en grund til en ekstra runde, og et faktisk afsluttet spor får intet kunstigt næste skridt.

### 4.5 Markørkontrakten

`[[jarvis:answer]]` betyder kun: "Her begynder den brugerrettede svarregion." Den betyder ikke "arbejdet er complete", "værktøjer er nu forbudt" eller "runtime skal stoppe"; det svarer til markørmodulets nuværende ansvar (`core/services/code_answer_boundary.py:1-5`).

Markøren skrives præcis én gang. Hvis legitimt arbejde fortsætter bagefter, fortsætter syntesen samme svar. Turens completion afgøres fortsat af løkken, runtimegates og den faktiske afslutning, ikke af markøren. På en tvungen finalize-runde gælder runtimens eksisterende værktøjsstop og afslutningsinstruktion fortsat (`core/services/visible_runs.py:3016-3031, 3062-3079`).

## 5. Acceptkriterier for en senere implementering

En fremtidig implementering opfylder denne kontrakt, når målrettede tests og målte runs kan vise følgende:

1. En kort opgave kan afslutte før fem runder; der findes intet minimum.
2. En normal opgave tilskyndes til at konvergere omkring 5-12 runder uden at få et nyt hard cap på 12.
3. En større opgave kan fortsætte forbi 12 og 15, når hver ekstra runde knyttes til konkret evidens, risiko eller obligatorisk check, stadig under eksisterende hard stops.
4. Uafhængige kald ligger i samme modelrunde; kausalt afhængige kald gør ikke.
5. En batch af muterende eller ikke-allowlistede kald kan fortsat eksekveres sekventielt; prompt-batching fejltolkes ikke som runtimeparallelitet.
6. Markøren forekommer højst én gang og udløser ikke completion eller policy.
7. Et legitimt værktøjskald efter markøren kan efterfølges af en additiv syntese i samme svarregion.
8. Den kumulative svarregion indeholder ét selvstændigt resultat uden et gentaget slutsvar, også når der har været flere tekstblokke.
9. Foldede mellemopdateringer kan gentages i nødvendig, kondenseret form i slutleverancen; allerede synlig svartekst gentages ikke.
10. No-progress, tvungen finalize, affect-reduktioner, approval- og sikkerhedsgates virker uændret.

## 6. Kræver særskilt ejer-mandat at implementere

Godkendelse af dette dokument er ikke i sig selv mandat til kodeændringer. Følgende skal bestilles særskilt:

- Ændring af `CODE_ANSWER_PRESENTATION` og regel 16, så de udtrykker samme åbne/forseglede svarmodel.
- Enhver prompttekst, der gør 5-12 til en eksplicit normalramme eller indfører den foreslåede konvergensklassifikation.
- Runtime- eller rendererhåndhævelse af "svar åbent" kontra "svar forseglet", nye protokoltokens eller ændret projektion/persistens.
- Ændring af `_AGENTIC_MAX_ROUNDS`, affect-reduktioner, no-progress-tærskler, finalize-logik, retries, tidsbudgetter eller andre hard stops. Dette forslag anbefaler udtrykkeligt ikke at sænke hard cap.
- Aktivering eller udvidelse af faktisk tool-concurrency. Den står aktuelt `off` som standard og er begrænset til en read-only allowlist (`core/services/tool_concurrency.py:1-20, 43-55`).
- Ny telemetri, migrationsarbejde, rollout flags og målrettede regressionstests for kontrakten.
- Ændring af rækkefølgen eller semantikken for `suggest_next_task` og `pause_and_ask`.

## 7. Beslutning til ejeren

Ejeren kan godkende kontrakten som ét principielt valg:

> Code Mode optimerer mod et verificeret resultat på normalt cirka 5-12 arbejdsrunder uden minimum eller nyt hard cap; batches uafhængigt arbejde; og leverer ét kumulativt, selvstændigt svar. `[[jarvis:answer]]` åbner svarregionen som præsentationshensigt. Den lukker ikke turen. Arbejde efter markøren er legitimt, men senere synteser må kun fortsætte eller korrigere samme svar, aldrig skrive slutleverancen igen.

Implementering, aktivering og måling følger kun efter et særskilt mandat.
