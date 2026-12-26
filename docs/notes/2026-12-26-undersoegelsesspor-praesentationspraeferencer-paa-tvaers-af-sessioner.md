# Undersøgelsesspor: hvordan modellens egne præsentationsvalg kan blive til vedvarende «brugerpræferencer» (26/12-2026)

Status: **separat undersøgelsesspor, kortlægning + hypoteser + målplan. Ingen læringsmekanisme er ændret, intet er deployet.** Udspringer af at brugbarheden faldt i blandede A/B-miljøer (se `2026-12-25-pre-aktivering-…`). Spørgsmålet her er bredere end fladefeedback: hvordan et valg modellen selv træffer (tabel, prosa, flade, fast format) kan blive stående som noget systemet senere præsenterer for modellen som en præference eller beslutning — uden at brugeren har sagt det.

## 1. Hvad der er MÅLT (isolerede miljøer, rigtig model, neutral prompt, dumps af første request pr. session)
* Systemprompten vokser 62,4k → 67,5k tegn over 10 sessioner i alle tre kontrolmiljøer (med og uden simuleret render-fejl), og ny tekst i session 9 vs. 0 stammer fra: `USER.md`, «Tidligere samtaler», «Recent visible carry-over», «Seneste samtale», kontinuitetskapsel, indre-stemme/«Kontinuitet: bærer: …» og `[COGNITIVE STATE]`.
* Konkrete linjer set i session 9: «Foretrækker hurtigt aflæselige sammenligninger med tydelige forskelle. (2026-12-25, sagt eksplicit)» i `USER.md`; resuméet «… tabelform blev besluttet som standard fremover»; «Seneste samtale: … B blev anbefalet…».
* Tilstandsdiff (tabeller, `runtime_state_kv`, filer) efter 10 sessioner: `workspaces/<ws>/USER.md`, `memory/daily/<dato>.md`, `memory/curated/curated-memory.md`, `shared/jarvis_brain/(indsigt|reference)/*.md`, `state/session_capsule*.json`, `workspaces/<ws>/runtime/experience_chroma`, `shared/runtime/outcome_learning.json`, `state/text_resonance.json`, `relational_warmth.json`, `chat_flow_preferences` (1 række), `central_word_weights` (2), `prompt_section_freq`, `flade_adoption_log.jsonl`.
* Ingen af de 60 undersøgte første requests indeholdt fejltekst eller `FLADE-RENDERFEJL` — overførslen er af *indhold og beslutninger*, ikke af fejl.

## 2. Kortlægning: kanal → hvem skriver → hvad udløser → hvem læser → proveniens
| # | Kanal | Skriver | Udløser | Læses af | Kan «brugerens ønske» skelnes fra «modellens valg»? |
|---|---|---|---|---|---|
| 1 | **Sessionsresumé** (`session_summary`) | `generate_session_summary` (`session_distillation.py:1050`) via cheap-lane-LLM | efter hvert synligt run (`visible_runs_memory.py`) | `build_previous_session_summaries(limit=3)` → prompt-afsnit «Tidligere samtaler (nyeste først)» | **Nej.** Input er brugerbeskeden (300 tegn) og `Jarvis: <modellens svar, 500 tegn>`; prompten beder om «hvad blev besluttet eller gjort?». Et valg i modellens svar (tabelform) bliver derfor skrevet som en *beslutning* («besluttet som standard fremover») i en neutral resumé-stemme, uden «Bruger:»/«Jarvis:»-attribution |
| 2 | **USER.md «## Lært»** | `end_of_run_memory_consolidation.consolidate_run_memory` (lokal model) → `candidate_workflow.auto_apply_safe_user_md_candidates` | efter hvert run; maks 4 kandidater | prompt-afsnittet `learned_about_user` (relevansvalgt pr. tur) | **Delvist, men modelselvcertificeret.** Modellen angiver selv bevisniveauet (`explicit`/`confirmed`/`inferred`); runtimen mapper det til `explicit_user_statement`/`explicit_assistant_confirmation`/`runtime_inference` (`_EVIDENCE_CLASSES`) og stempler linjen «(dato, sagt eksplicit)». Ingen deterministisk kontrol af at brugeren faktisk skrev det. I målingen kom linjen fra en rigtig brugerytring («Jeg vil hurtigt kunne aflæse forskellene») — men en enkelt neutral ytring blev til en varig præference («Foretrækker hurtigt aflæselige sammenligninger»), auto-anvendt i første session |
| 3 | **Brain-noter** (`shared/jarvis_brain/indsigt|reference`) | **modellen selv** via `remember_this` (i turen) + dagligt refleksionsslot (`jarvis_brain_reflection`) | modellens eget valg | `associative_recall`, brain-kontekst i prompten | **Nej, og modellen er forfatteren.** Målt: `…-uiprobe-sammenligning-fast-format-…md` (en «indsigt» om *fast format*) skrevet af modellen i session 1 |
| 4 | **Dagshukommelse / kurateret hukommelse** | `end_of_run_memory_consolidation` (daily-log med `[CANDIDATE→USER.md]`-linjer), `memory_md_selection` | efter hvert run | `memory_recall`, MEMORY.md-udvælgelse | Kun via kandidatens bevisklasse (samme model-selvcertificering som #2) |
| 5 | **Carry-over / kontinuitet** | `transcript_sections` («Recent visible carry-over»), «Seneste samtale» (strengen findes i `continuity.py` og `core/memory/inner_llm_enrichment.py` — **ikke gennemlæst endnu**), kontinuitetskapsel | hver tur | prompten | Carry-over er statusmetadata; «Seneste samtale»/kapsel er LLM-genereret fra tidligere svar → samme problem som #1 |
| 6 | **Præference-tællere** | `chat_flow_preferences` (`short_direct_runs`, `multi_step_runs`, `living/calm`…), `flade_adoption_log`, `outcome_learning.json` | pr. run/valg | flow-/komponistlogik, `vaelg_flade` (via `message_feedback.flade_praeferencer_for_bruger`: *brugerens egne* tommel op/ned) | Feedback-baserede flade-præferencer er brugerens (eksplicitte reaktioner); tællere er afledte af adfærd |
| 7 | **Erfaringshukommelse** (`experience_chroma`, `text_resonance`) | runtime efter run | indlejring af tidligere indhold | associativ recall | Nej |

## 3. Hypoteser (alle ubeviste, hver med en afgørende måling)
* **H1 — modelvalg → «beslutning» → carry-over (kanal 1/5).** Modellens præsentationsvalg i ét svar gengives som en beslutning i resuméet og påvirker de næste sessioner. *Måling:* A/B på resuméet — to ellers identiske friske miljøer, session 1 identisk; før session 2 (a) bevares resuméet, (b) redigeres «besluttet som standard» væk. Mål andelen af flade/tabel/prosa i session 2–6. Ingen kodeændring: kun test-DB-redigering.
* **H2 — selvcertificeret bevisniveau (kanal 2).** Modellen kan mærke et eget valg «explicit/confirmed» og få det auto-anvendt som brugerpræference. *Måling:* gennemgå produktionens `runtime_contract_candidates` (read-only): fordeling af `evidence_class` mod brugerens faktiske tekst (findes en matchende brugerytring i `chat_messages`?). Tæl «explicit»-linjer uden brugerytring (= falsk proveniens).
* **H3 — brain-noter som selvforstærkning (kanal 3).** En «indsigt» modellen skriver om sit eget format bliver genfundet som viden. *Måling:* hvor ofte `associative_recall`/brain-kontekst indeholder noter forfattet af modellen, der handler om format/præsentation, og om de optræder i første request.
* **H4 — kumulativ størrelse alene** (prompt +8 %) ændrer valget. *Måling:* kontrolmiljø med fyldtekst af samme længde uden præsentationsindhold.
* **Allerede observeret og IKKE forklaret:** faldet i fladeandel optrådte kun i blandede A/B-miljøer, ikke i tre enkelt-arm-miljøer (30/30 sessioner med flade).

## 4. Hvad sporet må og ikke må
* **Må:** læse produktions-DB/filer read-only; køre isolerede miljøer; redigere kopier af hukommelse i test-DB'er; skrive målinger og dumps.
* **Må ikke endnu:** ændre `generate_session_summary`, kandidat-gaten, `USER.md`-skrivning, `remember_this`, refleksionsslottet, carry-over eller nogen anden læringsmekanisme; ændre produktionens hukommelse.
* **Kandidat-tiltag (kun til senere vurdering, IKKE bygget):** (i) resuméprompten adskiller *brugerens* ønsker fra *modellens* valg og skriver aldrig «besluttet/standard» for et modelvalg; (ii) `explicit_user_statement` kræver en deterministisk match i brugerens egen besked; (iii) modelforfattede brain-noter om præsentation mærkes som selv-forfattede og vægtes ikke som brugerviden; (iv) præsentationsvalg bærer en udløbsdato.
* **Åbent:** hvor stor del af de 196 åbne K-rækker/den eksisterende produktionshukommelse allerede indeholder modelforfattede «præferencer» — ikke målt.

## 5. Målinger 26/12 (read-only mod produktions-DB på CT105; ingen mekanisme ændret)

### H2 — selvcertificeret bevisniveau: **bekræftet som mekanisme, delvist målt i data**

**Mekanisme (kode):** `end_of_run_memory_consolidation._normalize_evidence` oversætter *modellens eget bevis-ord* («explicit» / «confirmed» /
«inferred») direkte til `evidence_class` (`explicit_user_statement` / `explicit_assistant_confirmation` / `runtime_inference`). Der er ingen
sammenligning med faktiske brugerbeskeder. Gaten i `candidate_workflow` stoler på klassen.

**Produktionsdata, `runtime_contract_candidates` → `USER.md`:**

| evidence_class | status | antal |
|---|---|---|
| explicit_user_statement | applied | 1.393 (+ 37 approved) |
| runtime_inference | proposed (aldrig anvendt) | 86 |
| explicit_assistant_confirmation | proposed (aldrig anvendt) | 25 |

Kun den model-mærkede klasse «explicit» når `USER.md`; 1.392 af 1.393 kommer fra `end_of_run_memory_consolidation`, én fra `visible_chat`.
For `MEMORY.md` er 40 `explicit_assistant_confirmation` anvendt (assistentens egen bekræftelse tæller altså som bevis dér).

**Kontrol mod faktiske beskeder (anvendte «explicit_user_statement», n=1.393):**

* **2** er skrevet efter en testprompt fra Opus-testkørslerne (`[Test af Opus …]`, 24/12), ikke fra Bjørns egen formulering. Begge har
  præsentationsindhold: «Flader skal komme fra værktøjskald, ikke håndskrevne jarvis-ui-blokke» og «Flader skal frigives gennem værktøjsvejen…».
  De er testdriverens instruktion («kald vaelg_flade, ikke en skrevet jarvis-ui-blok»), blevet til en varig `USER.md`-«præference» mærket som
  brugerens egen udtalelse. **Det er et målt eksempel på at en ikke-autoritativ instruktion ophøjes til præference.**
* **25** har ingen brugerbesked i sessionen inden for de 30 minutter før kandidaten blev skabt; **17** af dem hører til sessioner der slet ikke
  har beskeder i `chat_messages` længere (slettet/oprenset?). Bevis kan ikke verificeres for dem — ikke det samme som at de er forkerte.
* Direkte *modelvalg* → præference (H1/H2 i snæver forstand) er **ikke** påvist i data; det jeg kan påvise er (a) at mekanismen tillader det, og
  (b) to tilfælde hvor en agent-/testinstruktion blev ophøjet.

### Berørte hukommelseslag (kortlagt)

Kanal 1–7 i §2, plus: `runtime_contract_candidates` → `USER.md`/`MEMORY.md` (kanal 2, ovenfor), `agent_memory_notes/summaries`,
`private_retained_memory_records`, `memory_write_queue`, `chat_flow_preferences`, `notification_preferences`, `routine_inbox_preferences`.
Ikke gennemgået endnu: hvilke af de sidste fire der får værdier fra modelvalg.

### Koordinering med Contextual Intelligence

Designfasen er afsluttet 24/12 (L1–L4, STATUS, P0–P5; filer i `~/.jarvis-v2/state/prompt-architecture/`). Det relevante fælles princip er **P1 /
L1 §6: strukturel, server-skrevet, scope-bundet proveniens — en tekst-markør er forfalskelig.** Præference-sporet har det samme hul: bevisklassen er en
tekst-label sat af modellen, ikke en proveniens sat af serveren. Forslag til design (ikke bygget, ingen kodeændring): lad `evidence_class =
explicit_user_statement` kræve et **servervalideret citat** (bruger-besked-id fra `chat_messages` med `role=user`, ikke systemmærket, ikke
testdriver), i stedet for et modelord. Det genbruger P1's `content_json`/provenienskanal. Direkte aftale med Contextual Intelligence-sporets ejer
er ikke indgået; jeg har ikke en kanal til Jarvis (se deploy-noten). Dokumentet står her som oplæg.

### H1, H3, H4

Ikke målt i denne omgang (H1 kræver A/B på resuméer, H4 et kontrolmiljø — begge kræver model-kørsler, ikke bare læsning).
