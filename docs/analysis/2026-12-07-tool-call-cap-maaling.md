# Måling: 5-kaldsloftet — hvad der faktisk bestilles, hvad der eksekveres

**Dato:** 2026-12-07 (revideret samme dag efter uafhængig verifikation)
**Målt på:** `main` @ `c40a92058`, levende `~/.jarvis-v2/state/jarvis.db`
**Foranledning:** MN-EIU-spec'en, række J02. Bjørn: *«Vi skal ikke bare hæve loftet fra 5 til 10. Vi skal adskille bestilling, scheduling, concurrency, execution-budget og terminal settlement efter DSH-principper.»*

---

## 0. Kort konklusion

1. **Min første måling var biaseret — og min anden konklusion var forkert.** Snittet sker før eksekvering i begge veje, så alt jeg kunne tælle via `tool.completed` var post-truncation. Jeg konkluderede deraf at «snittet fjernede ikke noget». **Det var forkert.** Der findes allerede præ-truncation-data i databasen, og de viser at loftet afskar **13 runder og 35 kald** i målevinduet — **24,1 % af alle runder der bestilte fem eller flere kald**.
2. **Loftet binder — sjældent, men reelt.** 41 runder bestilte præcis fem, og **13 runder bestilte mere end fem** og blev skåret. En af dem bestilte 23 kald og fik 18 kastet væk.
3. **`max_tool_calls_per_turn` er ren prompt-tekst.** Nul håndhævere i eksekveringskoden. Den sættes af `affect_modulation.py`, læses af `modulator_witness.py` til telemetri, og vises som tekst i prompten via `emotion_sections.py`. Ingen eksekveringsvej læser den.
4. **Bjørns præmis står, og er nu understøttet af data:** 1,46 værktøj pr. runde er en *baseline under nuværende harness*, ikke en arkitektonisk målsætning. Målingen kan ikke bruges til at afvise en arkitekturændring.

### Hvad den uafhængige verifikation ændrede

To agenter efterprøvede målingen. De fandt fire fejl, som alle er rettet nedenfor:

| Fejl | Korrektion |
|---|---|
| «Intet præ-truncation-tal findes» | **Falsk.** `runtime.tool_round_label` bærer `tool_use_ids` (hele listen), og `chat_messages.content_json` persisterer alle bestilte blokke |
| «Snittet fjernede ikke noget» | **Falsk.** 13 runder / 35 kald afskåret siden 30/11 |
| «6-kalds-undtagelsen er en vej uden om snittet» | **Forkert i min parring.** Den ene 6'er i `round_start`→`tool.completed` var `approval_needed`-dobbelttælling. Reelle 6+-bestillinger findes dog i `tool_round_label` |
| «Kun telemetrien læser budgettet» | **Ufuldstændigt.** `emotion_sections.py:125` kalder `compute_affect_modulated_params()` og skriver overrides ind i prompten som tekst |

Dertil: en **alvorlig skjult bug på Path B**, som ingen af mine tidligere målinger kunne se (se § 5).

---

## 1. Hvor sker snittet — og hvad der findes før det

**Server-vejen** (`_execute_simple_tool_calls`) og **lokal-vejen** (`_execute_local_tool_calls`) går nu begge gennem:

```python
calls = _snit_og_rapporter(tool_calls, cap=_MAX_CAPABILITIES_PER_TURN, run_id=run_id)
```

`simple_tool_executor.py:529` (server) og `:659` (lokal). Konstanten: `visible_runs.py:6893` — `_MAX_CAPABILITIES_PER_TURN = 5`, overskrives intet sted i repoet.

### Præ-truncation-data findes — to uafhængige kilder

| Kilde | Hvad den bærer | Dækning |
|---|---|---|
| `events.kind='runtime.tool_round_label'` | `tool_use_ids` — **hele** den bestilte liste, før snittet (`visible_runs.py:4442-4449`) | fra 23/11-2026 |
| `chat_messages.content_json` | Alle bestilte `tool_use`-blokke + `tool_result` for afskårne kald | hele historikken |

De to kilder stemmer 100 % overens om tallet 13 runder / 35 kald.

**`native_tool_call_count` er upålideligt som bestillings-tal:** det skrives to steder, og det ene er post-truncation.

- `visible_runs.py:5808` — `len(_collected_native_tool_calls)` → **præ**-truncation, men kun i `non_agentic_capability`-stadiet
- `visible_runs.py:2146` — `len(simple_results)` → **post**-truncation, på first-pass-stien

---

## 2. Fordelingen — den ægte bestillingskurve

### 2a. Bestilt (præ-truncation), `runtime.tool_round_label`, siden 30/11

| Bestilte kald | Runder | Andel |
|---:|---:|---:|
| 1 | 7.105 | 51,6 % |
| 2 | 5.717 | 41,5 % |
| 3 | 728 | 5,3 % |
| 4 | 176 | 1,3 % |
| **5** | **41** | **0,30 %** |
| **6** | **9** | **0,07 %** |
| **7** | **2** | **0,01 %** |
| **9** | **1** | **0,007 %** |
| **23** | **1** | **0,007 %** |

**I alt 13.780 runder.** (Runder uden kald indgår ikke i dette event.)

**13 runder bestilte mere end fem → 35 kald blev kastet væk** (9×1 + 2×2 + 1×4 + 1×18).

### 2b. Eksekveret (post-truncation), parring `round_start` → `tool.completed`

| Kald i runden | Runder | Andel |
|---:|---:|---:|
| 0 | 1.832 | 9,9 % |
| 1 | 9.735 | 52,6 % |
| 2 | 5.917 | 31,9 % |
| 3 | 786 | 4,2 % |
| 4 | 195 | 1,1 % |
| 5 | 56 | 0,3 % |
| 6 | 1 | 0,0 % |

**I alt 18.522 runder.**

### Hvorfor min pile-up-test var et fejlslutning

Jeg argumenterede: «et bindende loft ville skabe en pukkel ved 5; kurven falder monotont; altså binder loftet ikke.» **Præmissen var cirkulær.** Jeg kiggede på den *eksekverede* fordeling, som per definition er klippet ved 5 — den kan ikke vise puklen, fordi puklen ville ligge på 5 og alt derover er fjernet. At kurven falder monotont gennem 5 i de eksekverede data er ikke et bevis for fravær af binding; det er den forventede form *uanset* om loftet binder.

Det korrekte bevis er § 2a: 13 runder bestilte mere end fem. De blev skåret. Loftet binder.

### Den største enkeltskade

Én runde (`visible-16cc453645dd4276bf7b`, runde 36) bestilte **23 kald**. Femten slap igennem, atten døde — heraf mange `inbox_done`-kald i samme batch. Det er en batch der blev revet midt over, ikke et arbejde der blev afsluttet.

---

## 3. Sammenhold med Claudes tidligere måling

`docs/notes/2026-11-05-rundebudget-signal-effekt.md` målte 2.646 runde-overgange den 5/11:

| Kald/runde | Claude (5/11) | Denne måling (7/12, eksekveret) |
|---|---:|---:|
| 0 | 0,9 % | 9,9 % |
| 1 | 73,4 % | 52,6 % |
| 2 | 22,9 % | 31,9 % |
| 3+ | 2,8 % | 5,3 % |

**Målepunkterne er forskellige:**

- Claude: `kald = msg_count[n+1] − msg_count[n] − 1` på en **logfil**. En afledt størrelse fra besked-vækst — den tæller beskeder, ikke værktøjskald, og tekst-beskeder trækker tallet ned mod 0.
- Denne måling: parring af **events** (`round_start` → `tool.completed`), post-truncation.
- § 2a: `tool_use_ids` fra `tool_round_label`, **præ**-truncation. Det er den eneste af de tre der måler bestilling.

**Tidsvinduer:** Claude 5/11 (2.646 overgange), jeg 30/11–7/12 (18.522 runder). Forskellen i datamængde er 7×, så selv små adfærdsændringer kan flytte niveauet.

De tre målinger modsiger ikke hinanden — de måler tre forskellige ting. Alle viser samme form: et kraftigt flertal af runder har ét eller to kald, og halen er tynd. **Men ingen af dem kan bruges til at sige at loftet er harmløst** — kun § 2a kan udtale sig om binding, og den siger at det binder.

---

## 4. Det uhåndhævede budget

`max_tool_calls_per_turn` findes i `affect_modulation.py:34` (default **30**) og justeres dynamisk:

- CPU-pres → `max(8, 30 × 0,4)` = 12
- høj last → `max(12, 30 × 0,6)` = 18
- rolig → `min(40, current × 1,2)`

**Alle læsere i kodebasen:**

| Fil | Linje | Hvad den gør |
|---|---|---|
| `affect_modulation.py` | 34, 94, 142–197, 295 | **skriver** værdien |
| `modulator_witness.py` | 165–180 | læser via `compute_affect_modulated_params()` til **telemetri** |
| `emotion_sections.py` | 123–131 | læser via `compute_affect_modulated_params()` og skriver **alle overrides ind i prompten** som tekst |
| `agency_map.py` | 251 | registrerer funktionen som agentur-komponent |
| `prompt_contract.py` | 3158 | kun en **kommentar** om den |

**Nul håndhævere.** Budgettet når prompten som en sætning — *«↳ Adfærd justeret: {…max_tool_calls_per_turn: 12…}»* — men ingen eksekveringsvej læser den. Centralens affekt-modulering kan sætte tallet til 12 under pres, og der sker intet i runtimes. Det er ikke et budget; det er en selvbeskrivelse.

Det er præcis den fejlform Bjørn har hamret på: *«en mekanisme der ser ud som om den virker — men aldrig kaldes, eller hvis indgangsbetingelse intet kan opfylde — ER det teater han mener.»*

---

## 5. Path B-fejlen: kald 6+ sendes til klienten og kastes væk

`run_tool_batch` (`visible_tool_exec.py:224-358`) kører `plan_mode`, `PreToolUse`, `start_call`, `working_step`-SSE **og — på lokal-vejen — både `local_tool_broker.register()` og `tool_call`-SSE til klienten** over den **ubeskårne** `tool_calls`-liste. Snittet til fem sker først bagefter, inde i `_execute_local_tool_calls`.

**Konsekvensen:**

1. Klienten modtager kald #6+ som `tool_call`-SSE og **kører dem lokalt**
2. Serveren kalder aldrig `collect_results` for dem
3. Der efterlades forældreløse `local_tool_broker`-poster og åbne `_TRACES`
4. Modellen får beskeden *«Tool call was not executed in this round»* — men arbejdet **blev** udført på klienten

Det er den alvorligste af de fundne fejl: ikke bare spildt arbejde, men **skjult mutation**. Et kald der meldes «ikke kørt» kan have haft sideeffekter på Bjørns maskine.

**Rettelsen hører i admission-laget**, ikke i snittet: kald #6+ skal afvises *før* `local_tool_broker.register()` og før SSE-emission — eller admitteres ind i en næste bølge. Ikke annonceres og derefter glemmes.

---

## 6. Den arkitektoniske adskillelse der kræves

Uanset hvor ofte loftet binder, mangler vi DSH's lagdeling. I dag er alt smeltet sammen til ét snit og en fejltekst.

| Lag | Hvad det skal betyde | Status i dag |
|---|---|---|
| **Requested calls** | Hvad modellen bad om — komplet, ubeskåret | **Findes** i `tool_round_label`, men læses ikke af eksekveringsvejen |
| **Admission** | Hvilke kald må køre nu (gate, approval, veto) | Delvist — `_prepare_call`, men **efter** annoncering på Path B |
| **Execution budget** | Hvor meget arbejde der må bruges | **Findes ikke** (30-tallet er dødt) |
| **Concurrency** | Hvor mange ad gangen | Findes — `tool_concurrency.py` |
| **Dependency scheduling** | Uafhængige kald i flere bølger uden ny inferens | **Findes ikke** |
| **Settlement** | Ét eksplicit terminalt resultat pr. annonceret id | Delvist — fejltekst, ingen kø |

### Hvad der sker med kald 6+ i dag

```python
if idx >= len(round_results):
    content = (
        f"[{tc_name}]: Tool call was not executed in this round "
        "(bounded tool-execution limit reached)."
    )
    status = status or "error"
```

Kaldet får et terminalt resultat med status `error`. Modellen ser at det ikke kørte. Men der er **ingen kø**, ingen genbestilling, og på Path B er det direkte usandt. Det er settlement uden scheduling.

### Fejlteksten er selv et måleproblem

Streng-søgning på fejlteksten giver **491 forekomster i 224 beskeder** over hele historikken — mod 257 i 109 beskeder når man tæller unikke afskårne `tool_use_id`er. Forskellen er at strengen også optræder i prosa og komprimerede resuméer. **Tæl id'er, ikke tekst.**

---

## 7. Prisen for en ekstra runde (målt)

Fra `costs`, lane `agentic_round`:

| Metrik | Værdi |
|---|---:|
| Input/kald | 111.372 tokens |
| Output/kald | 852 tokens |
| Cache-hit | 94,5 % |
| Pris/kald | $0,00185 |
| Kald/run | 15,3 |
| **Pris for én ekstra runde pr. run** | **$6,24–$13,09/måned** |

Spændet er reelt og afhænger af vindue og modelmiks — ikke en målefejl. To-dages tallet lå i den lave ende. Prisen er underordnet; det afgørende er at et kald der **bestilles** men kastes væk koster både tokens og tillid.

---

## 8. Hvad der stadig IKKE er målt

- **Den kontrafaktiske efterspørgsel.** Vi ved hvad modellen bestiller *under* et loft på 5. Vi ved ikke hvad den ville bestille hvis bestilling var frikoblet fra eksekvering — og det er hele MN-EIU's pointe.
- **First-pass-runder (runde 0)** har intet `round_start`/bestillings-event. De mangler i § 2a.
- Om de 41 fem-kalds-runder var læse-batches der kunne have været større.
- Effekt på opgavekvalitet — kræver A/B, ikke en fordeling.

---

## 9. Anbefaling

1. **Ret faktafejlene i denne fil** — gjort i denne revision. Tallene 13/35 og 24,1 % er verificeret mod to uafhængige DB-kilder.
2. **Luk Path B-fejlen først.** Den er en sikkerhedsfejl, ikke en optimering: kald der meldes «ikke kørt» kan have haft sideeffekter.
3. **Flyt admission op før annoncering.** `local_tool_broker.register()` og `tool_call`-SSE skal ligge *efter* snittet/admission, ikke før.
4. **Giv `max_tool_calls_per_turn` reel semantik** — eller fjern den. Et budget ingen læser er værre end intet budget, fordi det ser ud som en grænse i prompten.
5. **Byg settlement før scheduling.** Alle annoncerede id'er skal have en disposition, og et kald der ikke må køre nu skal kunne køre i næste bølge — ikke dø med en fejltekst.
6. **Rør ikke `round_key`, turhovedet, rundelinjen eller pacing.** Adskillelsen sker under den eksisterende runde-identitet.
7. **Hæv ikke loftet som første skridt.** Det er ikke tallet 5 der er problemet. Det er at bestilling, admission og settlement er smeltet sammen.

---

## Bilag: verifikation

**Kilder læst:** `simple_tool_executor.py` (435–670), `visible_runs.py` (2140–2155, 4442–4449, 5800–5815, 6892), `visible_tool_exec.py` (224–358, 499–517), `visible_followup_results.py` (45–110), `affect_modulation.py` (34, 94, 126–197, 295), `modulator_witness.py` (165–180), `emotion_sections.py` (115–140), `operator_channel.py` (290–320), `simple_tools_web.py` (348–370), `docs/notes/2026-11-05-rundebudget-signal-effekt.md`.

**Uafhængig verifikation:** to agenter (`asg-f162cf038b6f43bf` kritiker, `asg-2246bb11fc034ff2` planlægger) efterprøvede hver påstand mod kode og DB. Fire fejl fundet og rettet. Begge rapporterede `High` confidence med `file:line`-referencer.

**Egen målefejl under verifikationen:** mit første kontrol-query returnerede 0 runder fordi `content_json` er en JSON-**liste**, ikke et objekt, og `tool_round_label` bærer `tool_use_ids` — ikke et `tool_calls`-felt. Et grønt «0 fund» var et forkert konstrueret query, ikke et bevis.
