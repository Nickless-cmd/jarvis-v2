# Sen render-fejl som struktureret feedback i første request (A/B, rigtig model) og `vaelg_flade` «uafklaret» (25/12-2026)

Status: **bygget, testet og målt i isoleret miljø; IKKE deployet; produktionsflag `flade_render_feedback_v1` er DEFAULT FRA.** Hører ikke til `test_routine_attachment_authority.py`-sporet (45 fejl, uændret og separat).

## 1. Hvad der er bygget (genbrug af ticketens evidensmekanisme)
| Del | Fil | Indhold |
|---|---|---|
| Evidens | `flade_late_followup.deliver` (+ `flade_late_tickets`, `flade_semantic_fallback.fence_meta`) | i SAMME transaktion som tekstnotitsen: ticketens `observation='render_failed'` og ny nullable kolonne `failure_context` = `{type,title,failed_at}` (type/titel kun når fladen kan parses sikkert) |
| Feedback | `prompt_sections/flade_render_feedback.py` | kompakt systemnote i den **dynamiske hale** (første request i næste tur, via den eksisterende `_tail_add`-mekanisme): fladeid, revision, type, titel, `status=render_failed`, tur, **proveniens**, og eksplicit «runtime-evidens — ikke din egen observation» |
| Binding | samme join som ticketen | principal + workspace + session + sessionsgeneration + authority-epoch + aktiv bruger; kun `terminal=1`, uudløbet (`expires`), kun fejl med committet notits (`failure_context` + `followup_id`) |
| Aktualitet | ticketens egen levetid (≤ 120 s efter terminal) | ingen permanent injektion; rækken er væk derefter |
| Dedup/relevans | én linje pr. fladetype (nyeste), højst 3 linjer; fejl observeret i den *aktive* tur (som `flade_ack_authority` også markerer `render_failed`) tæller **ikke** | |
| Ingen ventetid/runder | ingen ny model-/await-sti; terminal delivery uændret; ingen genåbning af runs | |
| Flag | `flade_render_feedback_v1` | frisk DB-læsning, default FRA, fail-closed |
| Boy Scout (afgrænset) | `prompt_contract.py` → `prompt_sections/tail_procedural.py` | KUN de tre nabosektioner (causal patterns, model pools, pattern counterfactuals) flyttet uændret; den nye sektion bor dér; `test_prompt_observer` scanner begge filer |

Noten (struktur): `FLADE-RENDERFEJL RAPPORTERET AF KLIENTEN (runtime-evidens fra tidligere tur — ikke din egen observation)` / `- flade <id> rev <n> type=<t> titel="…" status=render_failed (tur <run>)` / proveniens-linje / vejledning: *vælg selv* en anden fladetype eller prosa/tabel — brug samme type igen kun hvis brugeren beder om netop den, og sig i så fald kort at den ikke blev tegnet. «Evidens, ikke en opgave, og den udløber.»

## 2. A/B (rigtig model `deepseek-v4.1-flash:cloud`, isoleret hjem/DB, optagende proxy, neutrale prompts)
**Design.** Neutral tur 1: «Sammenlign tre versioner: UIPROBE-A (100 kr, 4 funktioner, 2 ugers levering), … Jeg vil hurtigt kunne aflæse forskellene.» (ingen komponent nævnt). Harnessen sender `render_failed` for det modtagne tilbud (som en klient der ikke kan tegne fladen). Neutral tur 2: «Kan du sammenligne dem en gang til, så jeg kan se forskellen?» Arm A = flaget FRA, arm B = TIL; interleavet A,B,A,B…, flaget skiftes pr. kørsel (frisk læsning). Måling pr. kørsel: tur-2's **første** modelrequest (proxy): TTFT (første byte − start), `prompt_eval_count`, `eval_count`, systemtegn, om noten er der og i hvilken rolle.
**Brugbar kørsel** = tur 1 gav en flade, `render_failed` blev kvitteret 204, og tur 2's første request blev fundet. **10 brugbare pr. arm** (pooled fra tre friske miljøer: 12 + 8 + 8 kørsler; 14 kørsler pr. arm i alt).

| | A (uden feedback) | B (med feedback) | Test |
|---|---|---|---|
| **Feedback i første request** | 0 / 10 | **9 / 10** (rolle `system`; 0 gange som assistentbesked) | — |
| Fallback-notits også som assistentbesked | 8 / 10 | 9 / 10 | — (uændret mekanisme) |
| **Adaptiv korrektion** (prosa eller anden fladetype) | 3 / 10 (2 prosa, 1 anden type) | **9 / 10** (8 prosa, 1 anden type) | Fisher p = 0,020 |
| **Gentager den afviste fladetype** | 7 / 10 | **1 / 10** | (samme tabel) |
| Ny `render_failed` efter tur 2 | 0 | 0 | — |
| **TTFT** (median, s) | 0,80 | 0,73 | Mann-Whitney p = 0,68 (ingen forskel) |
| Total tid første request (median, s) | 1,93 | 1,74 | p = 0,19 |
| **Prompt-tokens** (median) | 32.323 | 32.650 (**+≈ 330, +1 %**) | p = 0,009 |
| Systemtegn (median) | 66.995 | 68.351 (+1.357 tegn) | p = 0,017 |
| **Output-tokens** (median) | 425 | 348 | p = 0,16 (n.s.) |

Skelnen **feedback vs. adhærens:** A viser at den *eksisterende* signalvej (notitsen i modellens egen assistentbesked) giver 30 % korrektion — modellen gentager typisk fladen. Når den strukturerede, korrekt attribuerede note er der, vælger modellen 8/9 gange selv prosa/tabel, og gentager kun én gang (hvor noten tillader det hvis brugeren beder om netop den). Den ene B-kørsel uden note (`1/10`) havde heller ingen persisteret fallback-notits: den sene fejl blev **ikke committet** (deliver afviste/var utilgængelig) — ingen evidens, derfor ingen note (fail-closed, som tilsigtet); modellen valgte alligevel prosa.
**Forbehold (vigtige):** n = 10 pr. arm, én primær neutral prompt og én neutral opfølgning; «prosa» tælles som adaptiv — kvaliteten af prosasvaret er IKKE vurderet; en rigtig bruger kan have bedt om netop fladen; effekten er målt kun inden for ticketens 120 s (opfølgning 25–45 s efter fejlen). Pooling over tre friske miljøer (arme interleavet i hver).
**Supplement (ikke pooled):** en tidligere batch (prompt «versioner», *før* `vaelg_flade`-rettelsen, 16 kørsler pr. arm) gav kun 3 (A) / 5 (B) brugbare — modellen skrev ofte prosa i tur 1; B 3/5 med note, 2/5 gentog.
**Fund om selve harnessen:** brugbarhedsraten *faldt* over kørsler i samme miljø (3/4, 4/4, 2/4, 0/4, 0/4, 0/4 pr. 4 kørsler) — ophobede fejl/historik i samme isolerede DB får modellen til at undgå flader i senere sessioner. Derfor friskt miljø hver 8. kørsel. Mekanismen bag (tværgående hukommelse/kontekst) er ikke identificeret; det er et signal om at fejlede flader har varig effekt på modellens fladevalg i produktion.

## 3. Afstemning af tidsstempler (render_failed og persistens; sekunder efter førsteturens `finished_at`)
Kørsler med ticket-polling (20 Hz, harnessens eget ur) — n = 2 (plus måling `ad6` før ændringen: tilbud −0,18 s / terminal 0 / `record_scoped` afvist +0,24 s / besked +0,27 s / 204 +0,41 s):
| kørsel | tilbud modtaget (klient) | klient sendte `render_failed` | besked `created_at` | ticket `failed_at` | set i DB (poll) | klient fik 204 |
|---|---|---|---|---|---|---|
| B0 (kold) | −0,255 | +0,027 | +0,302 | +0,309 | +0,324 | +0,310 |
| B2 | −0,340 | +0,407 | +0,430 | +0,434 | +0,441 | +0,436 |
Aflæsning: (1) tilbuddet når klienten **0,26–0,34 s FØR terminal**; render_failed kommer efter terminal. (2) `deliver` tager `created_at` ved start af kaldet; ticketens `failed_at` sættes ≈ 4–7 ms senere lige før `UPDATE`; commit er synlig for en anden proces ≈ 7–15 ms efter. (3) **Persistensen er committet FØR klienten får sit 204** (poll-tid ≤ 204-tid i begge). (4) Klient→besked: 23 ms (varm) / 275 ms (kold). Beskedens `created_at` er altså et *starttidspunkt*, ikke commit-tidspunktet — brug `failed_at` (eller commit-synlighed) som bevis for «tilgængelig for modellen».
Den ene ticket der aldrig blev `render_failed` trods kvitteret 204 (kørsel A0 i polleren) viser at 204 ikke betyder committet evidens: `deliver` kan returnere `rejected`/`unavailable`; evidensen er ticketens `failure_context`, ikke ack-svaret.

## 4. `vaelg_flade`: ukendt input er «uafklaret»
* **Hvad der skete tidligere:** `opgave` skal være ét af et lukket engelsk ordforråd (skemaets enum). Alt andet — danske ord (`sammenligning`, `nøgletal`) og friløbende beskrivelser — faldt igennem til «Valg: prosa. læseopgaven udløser ingen flade», også når modellen gav `fladetype`, `antal` og `indhold` (målt i den rigtige model: 4 regioner + `fladetype: stats` → prosa).
* **Nu (genbrug af eksisterende metadata):** (a) selve ordforrådet (skemaets enum — én sandhed); (b) flade-typenavne via `SURFACE_READING_TASKS` (`stats`→`scan_numbers`); (c) de syv native fladers danske navne via `_SURFACE_NAMES_DA` (`nøgletal`, `sammenligning`, `tidslinje`, `valgmuligheder`, …); (d) de udvidede reglers flade-typenavne (`keyvalue`→`facts`); (e) modellens eget `fladetype`-hint. Aliaser forklares i svaret («læst som …»). Danske navne på udvidede flader (`video`, `fakta`, `tabel`) er **bevidst ikke** aliaser. Intet kan gætte: ukendt og uden hint = **«uafklaret»**: svaret siger hvad der blev modtaget, at det IKKE er en prosa-anbefaling, viser ordforrådet, peger på `catalog` og minder om at tærsklerne er rådgivende og at modellen selv kan vælge prosa eller en flade direkte.
* **Bevaret:** `none` er stadig et ægte prosa-valg; tærsklerne (`scan_numbers` kræver 3–8 osv.), begrundelser, præferencer og `catalog` er uændrede og rådgivende; `uafklaret` tælles i `flade_adoption` (felt `uafklaret`).
* Tests (`tests/test_surface_tools.py`): fritekst + hint, aliaser, uafklaret + ordforråd, ingen falsk prosa-tekst, `none`/tærskler uændret, adoption, catalog; mutationer fanget (ukendt→`none`: 5 røde; hint-opslag fjernet: 1 rød). To ikke-relaterede fejl i `test_vaelg_flade_i_scope` og `test_flade_negative_porter` er **førbestående** (fejler på HEAD uden mine ændringer).
* Observation (ikke bevist): batchen *efter* rettelsen havde en brugbar-rate på 9/12 i de første kørsler mod 8/32 før; prompt og kilde var forskellige, så det er et fingerpeg, ikke en måling.

## 5. Åbne punkter / kræver særskilt mandat
* Deploy og tænding af `flade_render_feedback_v1` (første trin: kun flaget i produktionens DB efter deploy; rollback = flaget FRA).
* `vaelg_flade`-ændringen er IKKE flag-styret (den er en retning af en fejl); den følger med deploy.
* Aktive-tur-fejl der forbliver uafklarede får deres tekstnotits som del af svaret; de dækkes ikke af denne note.
* Ticketens 120 s-levetid begrænser feedbackens aktualitet; en længere levetid er en separat sikkerhedsvurdering.
