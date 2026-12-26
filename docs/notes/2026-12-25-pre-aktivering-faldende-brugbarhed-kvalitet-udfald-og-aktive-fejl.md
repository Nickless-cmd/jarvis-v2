# Før produktionsaktivering: faldende brugbarhed, afstemning af alle forsøg, kvalitet, 204-skel og aktive fejl (25/12-2026)

Status: **målt i isoleret miljø, intet deployet, ingen flag ændret.** `flade_render_feedback_v1` er stadig DEFAULT FRA. Ticketens levetid er **uændret 120 s** (`_TERMINAL_SECONDS`; testet i `test_flade_render_feedback.py::…udloebet`). Ingen ventetid, ingen obligatoriske modelrunder, ingen genåbning af terminale runs. De 45 fejl i `test_routine_attachment_authority.py` er et separat spor.

## 1. Den faldende brugbarhed — hvad der er målt og hvad der IKKE er bevist
**Observation.** I de tre *blandede* A/B-miljøer (arm A og B skiftevis i samme isolerede DB) faldt andelen af kørsler med en flade i tur 1: 3/4, 4/4, 2/4, 0/4, 0/4, 0/4 pr. blok af fire kørsler.
**Kontrolforsøg (kun tur 1, 10 sessioner i ét friskt miljø, rigtig model, samme neutrale prompt):**
| miljø | simuleret `render_failed` | tur 2 | sessioner med flade |
|---|---|---|---|
| `decay1` | ja, hver session | nej | **10/10** |
| `decay0` (kontrol) | nej | nej | **10/10** |
| `decayOPF` | ja | ja (arm A, flag FRA) | **10/10** |
Ingen af tre enkelt-arm-miljøer viste fald. Altså: **ophobede fejl alene** og **tur-2-opfølgninger alene** udløser det ikke.
**Hvad overføres mellem sessioner (målt, første modelrequest pr. session, fulde dumps):** systemprompten vokser fra 62.375 til 67.533 tegn over 10 sessioner (også i kontrolmiljøet uden fejl). Forskellene mellem session 0 og 9 viser: `USER.md` (en indlært præference: «Foretrækker hurtigt aflæselige sammenligninger… sagt eksplicit»), «Tidligere samtaler» (modelgenererede sessionsresuméer, bl.a. «denne tabelform blev besluttet som standard fremover»), «Recent visible carry-over», «Seneste samtale», kontinuitetskapsel og indre-stemme-linjer. Tilstandsdiff (tabeller, `runtime_state_kv`, filer) før/efter: `workspaces/bjorn/USER.md`, `memory/daily/…`, `memory/curated/…`, `shared/jarvis_brain/(indsigt|reference)/…`, `session_capsule*.json`, `experience_chroma`, `outcome_learning.json`, `prompt_section_freq`, `central_word_weights`, `chat_flow_preferences`, `flade_adoption_log.jsonl`.
**Isolation og feedback:** strengen «kunne ikke tegnes» / `FLADE-RENDERFEJL` forekommer i **0 af 60** nye sessioners første request (30 i de tre kontrolmiljøer, hvor dumps er skannet, + 30 i den endelige A/B) — feedbacken lækker ikke mellem sessioner. Session-/workspace-/principal-isolationen er testet (`test_flade_render_feedback.py`, parametreret: anden session, andet workspace, anden bruger, udløbet, ingen fejl, ikke-terminal → ingen note). **Cache:** noten læses frisk fra DB (flag og ticket); ingen proces-cache; prompt-sektionens eget opslag har `timeout=0.2` og fejler tavst til «ingen note».
**Hvad jeg IKKE kan konkludere:** ingen påvist «læring» eller «undgåelsesadfærd» fra fejl. Overførslen af *tidligere svar-indhold* (resuméer, brugerpræference, «tabel som standard») er påvist; at netop den får modellen til at skrive prosa i de blandede miljøer er en **hypotese**, ikke testet kausalt (ingen kørsel isolerer resuméets effekt på fladevalget). Hypotesen er forenelig med at faldet kun optrådte når B-sessioner (der svarer i prosa efter noten) delte miljø med A-sessioner, og at det forsvandt da armene fik hvert sit miljø (§2).

## 2. Afstemning af ALLE forsøg pr. arm og batch (inkl. ekskluderede)
Kolonner: kørsler A/B → brugbare A/B (brugbar = flade i tur 1 + `render_failed` kvitteret 204 + tur 2's første request fundet). «Ingen flade» = tur 1 gav prosa (arm-uafhængigt: noten findes først efter en fejl).
| batch | prompt | kode | miljø | kørsler A/B | brugbare A/B | ekskluderet |
|---|---|---|---|---|---|---|
| `ab1` | «versioner» | `vaelg_flade` FØR rettelse, sektion v1 | blandet | 16/16 | 3/5 | ingen flade 12/11; flade uden 204: 1/0 |
| `ab2` | «tre» | rettelse, sektion v1 | blandet | 13/12 (afbrudt ved 25) | 5/4 | ingen flade 8/8 |
| `abB3`, `abB4` | «tre» | sektion v1 | blandet, friskt pr. 8 | 4/4 + 4/4 | 3/3 + 2/3 | ingen flade 1/1 + 2/1 |
| `abT` | «tre» | sektion v1 | blandet | 3/3 | 1/2 | ingen flade 2/1 (kun tidslinje) |
| **`fin_A1–A3`, `fin_B1–B3`** | «tre» | **endelig kode** (sektion v2, aktiv-markering, nyt `finish`) | **ét arm pr. miljø**, friskt hver 5. session | **15/15** | **15/13** | ingen flade 0/2 |
| `akt_B` | «tre» | endelig | B-miljø, straks-fejl (aktiv tur) | –/6 | –/4 | ingen flade 2 |
* Den første rapports pool (A10/B10) var `ab2[:12]` + `abB3` + `abB4` på **sektion v1**. Beskæringen af `ab2` ved 12 rækker udelukkede 0 brugbare kørsler (rækkerne efter 12 havde 0 brugbare) — **ingen selektionsbias fra afskæringen**, men heller ingen grund til at tro på dét resultat: v1-sektionen udløste også på aktiv-tur-fejl uden kontekst, arme delte miljø, og armene kørte forskellige promptversioner på tværs af `ab1`/`ab2`.
* **Forskelle mellem batches:** prompt (`versioner` → `tre`), `vaelg_flade` (før/efter rettelsen), sektionsversion (v1/v2) og miljødesign (blandet/enkelt-arm). Derfor er **kun `fin_*` bærende**; tidligere tal er «foreløbige». Det foreløbige A-resultat (3/10 adaptiv uden feedback) var sandsynligvis **forurenet af B-sessioner i samme miljø**: i `fin_*` er arm A **0/15** adaptiv.
* **Selektion/bias:** (i) brugbarhed kræver en flade i tur 1 — identisk for begge arme (tur 1 er før behandlingen); brugbare 15/15 (A) mod 13/15 (B), forskel ikke signifikant (Fisher p = 0,48). (ii) Armene kørte sekventielt A1,B1,A2,B2,A3,B3 (tidsdrift i modelleverandøren er mulig). (iii) Én prompt og én opfølgning. (iv) Dommeren er samme modelfamilie som den testede.

## 3. Endelig A/B (`fin_*`, endelig kode; arme i hver sit friske miljø)
**Alle brugbare (A 15, B 13):**
| | A | B | test |
|---|---|---|---|
| feedback i første request (rolle `system`) | 0/15 | 11/13 | – |
| adaptiv (anden type/prosa) | 0/15 | 11/13 | Fisher p = 4·10⁻⁶ |
| gentager afvist type | 15/15 | 2/13 | |
| TTFT, median | 0,76 s | 0,61 s | MW p = 0,75 (ingen forskel) |
| prompt-tokens, median | 32.210 | 32.344 | p = 0,31 (n.s.; +0,4 %) |
| output-tokens, median | 396 | 285 | p = 0,0001 |
| total tid første request | 2,01 s | 1,80 s | p = 0,04 |
**Stratificeret efter hvordan fejlen nåede serveren (§4):** *sen persisteret evidens* A 13 / B 11: adaptiv **0/13 mod 11/11**, note 0/13 mod **11/11** (p < 10⁻⁶); *aktiv-tur observation uden persisteret evidens* A 2 / B 2: **0/2 mod 0/2** (ingen note, tilsigtet — se §5); første 10 pr. arm: 0/10 mod 9/10 (p = 1,2·10⁻⁴).
**Kvalitet (§ ny måling; prosa tæller IKKE automatisk):**
* *Faktadækning (deterministisk, versioner som kolonner/rækker udfoldes):* 9/9 oplysninger (pris, funktioner, levering × A/B/C) i **15/15 (A)** og **13/13 (B)** svar.
* *Blind dommer (samme modelfamilie, arm skjult, blandet rækkefølge, `temperature 0`):* `behov_opfyldt` median **5 (A) / 5 (B)**, alle ≥ 5; `laeseligt` 4–5 (A: fire 4'ere) / 4–5 (B: én 4'er); «en visuel flade ville være tydeligt bedre»: **ja 0 / 0**, måske 0 / 1. **Negative kontroller** bestod (et svar «B er nok bedst» og et svar med kun A's pris scorede `behov_opfyldt = 1`, `flade_bedre = ja`).
* **Kvalitetsjusteret adaptiv korrektion** (anden type/prosa **og** 9/9 dækning **og** behov ≥ 4 **og** flade ikke «tydeligt bedre»): **A 0/15, B 11/13.** Prosasvaret fik altså ikke dårligere informationsopfyldelse; der er ingen evidens for tab. **Forbehold:** dommeren og modellen deler familie; selv-præference kan ikke udelukkes; «flade_bedre» er dommerens vurdering, ikke en brugerpræference; kun én brugeropgave (3×3 data).

## 4. «204 uden committet `failure_context`» — modtaget ≠ accepteret ≠ persisteret
`/chat/render-ack` logger nu det endelige udfald pr. `render_failed` (`niveau=`), og `flade_ab_analyse.py` kobler loggen til kørslerne:
| niveau | betyder | persisteret evidens? |
|---|---|---|
| (HTTP 204) | **ACK modtaget** (kan skyldes hvilken som helst sti nedenfor) | **nej, i sig selv** |
| `observation_accepteret_i_aktiv_tur_*` | observation accepteret i den aktive tur (hukommelse + ticketens `observation`) | kun hvis uafklaret (§5) |
| `persisteret_sen_evidens_accepted/duplicate` | `deliver` committede notits + `failure_context` | **ja** |
| `ikke_persisteret_503` | `deliver` utilgængelig (HTTP 503, klienten kan prøve igen) | nej |
| `videresendt_til_ejerproces_udfald_ukendt_her` | videresendt til den proces der ejer runnet | ukendt her |
| `ukendt_tilbud_404`, `afventer_terminal_425` | afvist/afventer | nej |
Målt i de endelige kørsler (28 `render_failed` med 204): **24 `persisteret_sen_evidens`**, alle 24 med ticket + `failure_context` set af en 20 Hz-poller; **4 `observation_accepteret_i_aktiv_tur`**. 0 `ikke_persisteret_503`, 0 `ukendt`. **Årsagen til «204 uden failure_context» (det første fund, kørsel `abT/A0`) er altså den aktive vej, ikke tabt evidens:** fejlen kom 0,3–0,8 s FØR terminal og blev accepteret af `record_scoped`. Konsekvens: analyse og rapporter må aldrig tælle 204 som «feedback tilgængelig»; kun `persisteret_*` (eller en aktiv-tur-markering, §5) er evidens. Der er ingen falske succeser i datasættet (24/24 persisterede har kontekst; 0 persisterede uden).

## 5. Uafklarede fejl fra aktive ture
**Fundet:** `active_render_notice` kalder `consume_failure(final=True)`, der markerer runnet «recovered»; stream-wrapperens `finish(terminal=…and not was_recovered)` sender derefter `terminal=False`, og `finish` **slettede** alle tickets for runnet — også evidensen jeg først skrev. (Observeret i A/B: aktiv-tur-fejl efterlod ingen ticket.)
**Løsning (samme mekanisme, ingen ny kø):** (a) `active_render_notice` skriver `failure_context` (`via='aktiv'`, kun type/titel) via `mark_active_failure` **kun når fejlen er uafklaret** (en håndteret korrektion skriver intet); (b) `finish(terminal=False)` sletter kun rækker UDEN `failure_context`; rækker med kontekst beholdes som terminale (ticketens normale levetid) og får sentinelen `followup_id='aktiv-fejl'`, så en sen `deliver` afvises (**ingen dobbelt-notits**); (c) sektionen læser kun `failure_context`; én ticket-række pr. flade ⇒ aktiv og sen vej kan aldrig give to linjer for samme flade.
**Verificeret (enhedstests + rigtig model):** `akt_B` (straks-fejl, B-miljø, 6 sessioner, 4 med flade): **3/4** fik ticket `render_failed` + `via=aktiv` + sentinel, **note i første request**, og modellen valgte prosa **3/3**. Den fjerde (`B5`): sekvensen `afventer_terminal_425` → accepteret gav en ticket uden evidens (`observation='unknown'`), ingen note, modellen gentog fladen — **uafklaret hul (n = 1)**: jeg har ikke undersøgt om en in-tur-korrektion lykkedes. Rapporteres som åbent.

## 6. Ticketens levetid
Uændret 120 s. Noten har ingen egen levetid, kun ticketens; efter udløb er den væk (testet). En længere levetid kræver en separat sikkerhedsvurdering (ticketen bærer også ack-autoritet).

## 7. Rev4.1 klar til installationsmandat
Se `2026-12-25-vagt-rev4_1-installations-og-genaktiveringsplan.md`. Nyt: `installer_rev4_1.sh` (kopi i `docs/pilot-vagt-rev4_1/`): **tørkørsel som default** (kontrollerer sha af rev3.3/rev4.1/ab_v2, kompilering, 34/34 tests, uændret `runtime.json` og cron, flag-tilstand, **kanonisk skrivning FRA**); `--apply` skriver (backup + kopi + efterkontrol); `--rollback` gendanner. **Prøvet fuldt ud** i en isoleret kopi på CT105 (`/tmp/pilot_reh`): `--apply` → to vagt-ticks (første tick skrev `3_latens_ab.par` og `3_serie`, heartbeat ok, ingen brud) → `--rollback` (sha tilbage til `f3c5e792…`); produktionens `runtime.json`, cron og pilotmappe uændret. Forbehold: i kopien pegede `JARVIS_HOME` på et tomt hjem, så A/B-tallene dér (0,1 ms) er meningsløse — rehearsal beviser flow, filer og rollback, ikke latensen. Tørkørslen mod produktion: alle kontroller OK, intet ændret. **Alias-læsning (Trin B) kræver efterfølgende, særskilt godkendelse; kanonisk skrivning forbliver FRA.**

## 8. Hvad der kræver Bjørns mandat før noget aktiveres
1. Deploy af koden (inkl. `vaelg_flade`-rettelsen, som ikke er flag-styret).
2. Tænding af `flade_render_feedback_v1` (rollback = flaget FRA; ingen datamigrering — kun en nullable kolonne `failure_context` som oprettes ved første `initialize()`).
3. Installation af rev4.1 (Trin A) og, senere og separat, genaktivering af alias-læsning (Trin B).
