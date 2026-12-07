# Måling: 5-kaldsloftet — hvad der faktisk bestilles, hvad der eksekveres

**Dato:** 2026-12-07
**Målt på:** `main` @ `5f52a31ad`, levende `~/.jarvis-v2/state/jarvis.db`
**Foranledning:** MN-EIU-spec'en, række J02. Bjørn: *«Vi skal ikke bare hæve loftet fra 5 til 10. Vi skal adskille bestilling, scheduling, concurrency, execution-budget og terminal settlement efter DSH-principper.»*

---

## 0. Kort konklusion

1. **Min første måling var biaseret.** `calls = tool_calls[:_MAX_CAPABILITIES_PER_TURN]` sker **før** eksekvering i begge veje (`simple_tool_executor.py:488` og `:618`). Alt jeg kan tælle via `tool.completed` er derfor *post-truncation*. Jeg har aldrig målt hvad modellen bestilte — kun hvad der slap igennem.
2. **Men fordelingen viser ingen binding.** Hvis loftet klemte, ville der være en ophobning præcis ved 5. Der er 195 runder ved 4, **56 ved 5** og 1 ved 6. Kurven falder monotont. Et bindende loft ville skabe en pukkel ved snittet; der er ingen.
3. **`max_tool_calls_per_turn` er ren prompt-tekst.** Nul læsere i eksekveringskoden. Den sættes af `affect_modulation.py` og læses kun af `modulator_witness.py` til telemetri. Centralens budget har ingen runtime-semantik.
4. **Bjørns præmis står:** 1,46 værktøj pr. runde er en *baseline under nuværende harness*, ikke en arkitektonisk målsætning. Målingen kan ikke bruges til at afvise en arkitekturændring — kun til at fastslå at den nuværende adfærd ikke rammer loftet.

---

## 1. Hvor sker snittet — og i hvilken rækkefølge

**Server-vejen** (`_execute_simple_tool_calls`, `core/services/simple_tool_executor.py`):

```python
results: list[dict[str, object]] = []
controller = get_visible_run_controller(run_id) if run_id else None
calls = tool_calls[:_MAX_CAPABILITIES_PER_TURN]   # ← snit FØRST
round_seen: set[str] = set()
_tag_checkpoint_hvis_redigering(calls, session_id)
```

**Lokal-vejen** (`_execute_local_tool_calls`, samme fil, ~linje 618):

```python
from core.services.visible_runs import get_visible_run_controller, _MAX_CAPABILITIES_PER_TURN
...
calls = tool_calls[:_MAX_CAPABILITIES_PER_TURN]   # ← samme snit
```

Konstanten: `visible_runs.py:6893` — `_MAX_CAPABILITIES_PER_TURN = 5`.

**Konsekvens for måling:** alt der eksekveres og derfor udsender `tool.completed` er allerede skåret. Der findes **intet præ-truncation-tal i telemetrien** for den agentiske vej. `native_tool_call_count` (`visible_runs.py:5808`) findes, men skrives kun i `non_agentic_capability`-stadiet — ikke på den agentiske sti der bruger `_collected_native_tool_calls` direkte til `_turn.add_tools`.

Det er i sig selv et fund: **vi kan ikke i dag besvare «hvad bestilte modellen?»** — kun «hvad kørte?».

---

## 2. Fordelingen — og pile-up-testen

Målt ved at parre `runtime.agentic_round_start` med efterfølgende `tool.completed` på samme `run_id`, afgrænset til næste round-start. Vindue: siden 30/11-2026.

| Kald i runden | Runder | Andel |
|---:|---:|---:|
| 0 | 1.832 | 9,9 % |
| 1 | 9.735 | 52,6 % |
| 2 | 5.917 | 31,9 % |
| 3 | 786 | 4,2 % |
| 4 | 195 | 1,1 % |
| **5** | **56** | **0,3 %** |
| 6 | 1 | 0,0 % |

**I alt 18.522 runder.**

### Hvorfor dette er det stærkeste bevis

Et bindende loft på 5 ville tvinge alle runder der bestilte ≥5 ned på præcis 5 — og skabe en **pukkel** ved snittet. Fordelingen ville se ud som `… 4: 195, 5: 3.000, 6+: 0`.

Den gør det modsatte: 195 ved 4, 56 ved 5, 1 ved 6. Faldet er monotont og fortsætter gennem snittet. Det betyder at de 56 runder med fem kald **ville have haft fem eller færre uanset loft** — snittet fjernede ikke noget.

Undtagelsen: den ene runde med seks kald (`visible-b78f37e8df0840d39297149bed822238`, runde 43: fire `dismiss_side_task` + to `bash`) viser at visse veje går uden om snittet. Det er værd at forstå, men det er ét tilfælde i 18.522.

**Forbehold der skal stå:** dette beviser at loftet ikke binder *under nuværende adfærd*. Det beviser ikke at adfærden ikke ville ændre sig hvis bestilling blev frikoblet fra eksekvering — tværtimod er det hele pointen med MN-EIU.

---

## 3. Sammenhold med Claudes tidligere måling

`docs/notes/2026-11-05-rundebudget-signal-effekt.md` målte 2.646 runde-overgange:

| Kald/runde | Claude (5/11) | Denne måling (7/12) |
|---|---:|---:|
| 0 | 0,9 % | 9,9 % |
| 1 | 73,4 % | 52,6 % |
| 2 | 22,9 % | 31,9 % |
| 3+ | 2,8 % | 5,3 % |

### Forklaringen på forskellen — målepunktet, ikke virkeligheden

Claude målte `kald = msg_count[n+1] − msg_count[n] − 1` på en **logfil** (`visible`-lane), altså en afledt størrelse fra besked-vækst. Den tæller beskeder, ikke værktøjskald, og den er følsom over for:
- tekst-beskeder mellem runder (de trækker «kald» ned mod 0 — hvilket forklarer hans 0,9 % mod mine 9,9 %)
- runder der ikke nåede at få et svar
- rotation: kun én generation af logfilen gemmes

Min måling parrer **events direkte** (`round_start` → `tool.completed`), hvilket er tættere på eksekveringen men til gengæld post-truncation.

**De to målinger modsiger ikke hinanden — de måler forskellige ting.** Begge viser det samme mønster: et kraftigt flertal af runder har ét eller to kald, og halen er tynd. Forskellen i niveau (73 % vs. 53 % enkeltkald) forklares bedst af at hans tælling inkluderer tekst-beskeder og derfor under-tæller værktøjskald i runder med prosa.

**Tidsvindue:** Claude målte 5/11, jeg måler 30/11–7/12. Der kan være reel adfærdsændring i mellemtiden — men uden et fælles målepunkt kan de to tal ikke bruges til at bevise det.

---

## 4. Det uhåndhævede budget

`max_tool_calls_per_turn` findes i `affect_modulation.py:34` (default **30**) og justeres dynamisk:

- CPU-pres → `max(8, 30 × 0,4)` = 12
- høj last → `max(12, 30 × 0,6)` = 18
- rolig → `min(40, current × 1,2)`

**Alle læsere i kodebasen:**

| Fil | Linje | Hvad den gør |
|---|---|---|
| `affect_modulation.py` | 34, 94, 142–197 | **skriver** værdien |
| `modulator_witness.py` | 180 | læser til **telemetri** |
| `prompt_contract.py` | 3158 | kun en **kommentar** om den |

**Nul håndhævere.** Ingen eksekveringsvej læser den. Budgettet er en instruktion i prompten, ikke en grænse i runtimes. Det betyder at Centralens affekt-modulering kan sætte tallet til 12 under pres — og intet sker.

Det er præcis den fejlform Bjørn har hamret på: *«en mekanisme der ser ud som om den virker — men aldrig kaldes, eller hvis indgangsbetingelse intet kan opfylde — ER det teater han mener.»*

---

## 5. Den arkitektoniske adskillelse der kræves

Uanset om loftet binder eller ej, mangler vi DSH's lagdeling. I dag er alt smeltet sammen til ét snit og en fejltekst.

| Lag | Hvad det skal betyde | Status i dag |
|---|---|---|
| **Requested calls** | Hvad modellen bad om — komplet, ubeskåret | **Findes ikke** som data |
| **Admission** | Hvilke kald må køre nu (gate, approval, veto) | Delvist — `_prepare_call` |
| **Execution budget** | Hvor meget arbejde der må bruges | **Findes ikke** (30-tallet er dødt) |
| **Concurrency** | Hvor mange ad gangen | Findes — `tool_concurrency.py`, men **slået fra** |
| **Dependency scheduling** | Uafhængige kald i flere bølger uden ny inferens | **Findes ikke** |
| **Settlement** | Ét eksplicit terminalt resultat pr. annonceret id | Delvist — fejltekst, ingen kø |

### Hvad der sker med kald 6+ i dag

`visible_followup_results.py`:

```python
if idx >= len(round_results):
    content = (
        f"[{tc_name}]: Tool call was not executed in this round "
        "(bounded tool-execution limit reached)."
    )
    status = status or "error"
```

Kaldet får et **terminalt resultat med status `error`**. Modellen ser at det ikke kørte. Men:
- der er **ingen kø** og ingen genbestilling
- kaldet er væk, og modellen må selv finde på at prøve igen
- det tæller som en fejl i den gemte tur

Det er settlement uden scheduling. Kaldet dør med besked om at det døde.

---

## 6. Prisen for en ekstra runde (målt)

Fra `costs`, lane `agentic_round`, 2 dage:

| Metrik | Værdi |
|---|---:|
| Kald | 5.510 |
| Input/kald | 111.372 tokens |
| Output/kald | 852 tokens |
| Cache-hit | 94,5 % |
| Pris/kald | $0,00185 |
| Kald/run | 15,3 |
| **Pris for én ekstra runde pr. run** | **~$10/måned** |

Billigt. Men også irrelevant så længe loftet ikke binder — at hæve 5→10 ville koste nul og vinde nul **under nuværende adfærd**.

---

## 7. Hvad der IKKE er målt

- **Hvad modellen faktisk bestilte.** Kræver instrumentering før truncation. Det er den vigtigste mangel.
- Om de 56 fem-kalds-runder var læse-batches der kunne have været større.
- Om de seks-kalds-undtagelser (1 tilfælde) repræsenterer en systematisk anden vej.
- Operator-kanalens faktiske kald-mønster (målt som «typisk enkeltkald» ud fra kode, ikke data).
- Effekt på opgavekvalitet — kræver en A/B, ikke en fordeling.

---

## 8. Anbefaling

1. **Instrumentér bestillingen først.** Ét `requested_call_count` pr. runde, skrevet *før* snittet. Uden det kan ingen af os svare på om loftet koster arbejde.
2. **Giv `max_tool_calls_per_turn` reel semantik** — eller fjern den. Et budget ingen læser er værre end intet budget.
3. **Byg settlement før scheduling.** Alle annoncerede id'er skal have en disposition, og et kald der ikke må køre nu skal kunne køre i næste bølge — ikke dø med en fejltekst.
4. **Rør ikke `round_key`, turhovedet, rundelinjen eller pacing.** Adskillelsen sker under den eksisterende runde-identitet.
5. **Hæv ikke loftet.** Det er ikke loftet der er problemet. Det er at bestilling, admission og settlement er smeltet sammen.

---

## Bilag: hvad der blev læst

- `core/services/simple_tool_executor.py` — 470–500, 605–630
- `core/services/visible_runs.py` — 6893–6901, 5795–5825
- `core/services/visible_followup_results.py` — 55–110
- `core/services/affect_modulation.py` — 34, 94, 142–197
- `core/services/modulator_witness.py` — 180
- `docs/notes/2026-11-05-rundebudget-signal-effekt.md` (Claudes måling)
- `jarvis.db` — `events` (1.181.417 rækker), `costs`, `visible_prompt_rounds`
