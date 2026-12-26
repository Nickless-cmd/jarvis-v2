# side-a16492167e: hvem skriver USER.md, og kontrolleres evidens-etiketten mod brugerens ord? (Opus)

Revision: `origin/main` = `2df54fc32`. Kun kodelæsning plus en isoleret syntetisk test (`tests/test_p1_user_md_evidence_opus.py`, ingen modelkald, ingen produktionsdata). Ingen måling i produktion.

## Skrivevejen (læst i koden)
1. `end_of_run_memory_consolidation` spørger en lokal model («bounded memory consolidation agent») om fire spørgsmål pr. tur og får JSON-punkter med `evidence` = `explicit | confirmed | inferred`, `confidence` og en `line`.
2. `_normalize_evidence` mapper modellens ord til tre niveauer; ukendt → `inferred`. `_persist_memory_candidates` gør det til en kandidat: `source_kind = "user-explicit"` hvis etiketten er `explicit`, ellers `runtime-inference`; `evidence_class` = `explicit_user_statement` / `explicit_assistant_confirmation` / `runtime_inference`.
3. «Udledt» tælles; findes den samme `canonical_key` (sha1 af `target|linje`) i en anden session (forskelligt `session_id`) bliver den `repeated_cross_session`.
4. `auto_apply_safe_user_md_candidates` → `_should_auto_apply` (Centralens `memory_promotion_gate`, fail-closed) → `apply_runtime_contract_candidate` skriver til `## Lært` i ejerens USER.md.

## Svar på H1 (kontrolleres modellens etiket mod brugerens ord?)
**Nej, ikke i koden jeg har læst.** `_persist_memory_candidates` får slet ikke brugerens tekst som argument (testet via signaturen), og søgning efter en sammenligning mellem `evidence`/`line` og `user_message` giver ingen træffere i `end_of_run_memory_consolidation.py` og `core/identity/runtime_candidates.py`. Test: en kandidat-linje om «korte svar» uden støtte i turen, etiketteret `explicit`, får `source_kind=user-explicit`, `evidence_class=explicit_user_statement`, `status=proposed` og består kandidat-prædikatet `_candidate_eligible_for_auto_apply` (True). Etiketten er altså modellens egen påstand om hvad Bjørn har sagt, og den styrer videre til auto-apply-prædikatet.
Målt i testen: `explicit` → egnet; `confirmed` → **ikke** egnet (stoppes i readiness-trinnet); `inferred` → ikke egnet. Begrænsning: Centralens `memory_promotion_gate` blev ikke kørt (kun workflow-prædikatet), så om den gate stopper en usupporteret `explicit`-linje i praksis er **uafklaret**. Mutation af `evidence_class`-leddet i prædikatet ændrede ingen test, så testen binder ikke netop det led (readiness-trinnet er det bindende).

## Svar på H2 (cirkulær bekræftelse på tværs af sessioner)
Samme linje (hash) i to forskellige `session_id` giver `repeated_cross_session` og er egnet til auto-apply (testet). Der kontrolleres kun at `session_id` er forskelligt, ikke at session 2's konklusion er uafhængig af session 1 (carry-over, resumé eller USER.md-/hukommelseskontekst kan føre den samme konklusion videre). Om det sker i produktion er **ikke målt**. Mutation af `_seen_in_another_session` (returnerer False) gør testen rød. Skriveren afviser ikke-menneskelige ture (`human_user_message`) ved indgangen.

## Fund der ikke er målt, men er mønstret `limit skjuler halen`
* `_seen_in_another_session` kigger kun på de seneste 40 kandidater af samme type/mål (`limit=40`): en gentagelse ældre end vinduet ses ikke (fejler sikkert: bliver talt, ikke skrevet).
* `auto_apply_safe_user_md_candidates` behandler kun de 12 nyeste `proposed`-kandidater; dedup i `_candidate_eligible_for_auto_apply` ser 20.
* `memory_density.confirm_density_note` har **nul kaldere** i `core/apps/scripts`: `confirmed_count` kan aldrig stige, så `list_promotable()` er altid tom (ikke en risiko, men en død funktion; densitetsnoter promoveres aldrig til SOUL).

## Næste skridt (ikke gjort)
Kør kandidaten gennem Centralens `memory_promotion_gate` i isoleret runtime; mål i produktion (read-only, aggregeret) hvor mange USER.md-linjer der stammer fra `explicit`-kandidater uden støtte i den tilhørende turs brugerbesked, og hvor mange der blev `repeated_cross_session`. Begge kræver eget mandat for produktionslæsning.

---

# Tillæg: Centralens gate og aggregeret produktionsmåling (mandat givet af Bjørn i chatten, 26/12)

## Centralens `memory_promotion_gate` (isoleret, `test_central_memory_promotion_gate_verdict_by_label`)
`_should_auto_apply` (hele gaten, fail-closed) giver **GREEN for en `explicit`-linje uden støtte i turen**; `confirmed` og `inferred` giver ikke GREEN. Gaten stopper altså ikke en usupporteret `explicit`-etiket. (Testen karakteriserer dagens adfærd; den er ikke et ønsket resultat.)

## Produktion, read-only, kun tællinger (CT105, `mode=ro`, ingen rå tekst i output, intet gemt)
Population: USER.md-`preference_update`-kandidater fra `end_of_run_memory_consolidation`.
| source_kind / evidence_class | status | antal |
|---|---|---|
| user-explicit / explicit_user_statement | applied | 1.379 |
| user-explicit / explicit_user_statement | approved | 37 |
| user-explicit / explicit_user_statement | proposed / superseded | 3 / 1 |
| runtime-inference / runtime_inference | proposed | 83 |
| runtime-inference / explicit_assistant_confirmation | proposed | 25 |
| `repeated_cross_session` (alle) | — | **0** |
* **H2 er aldrig udløst i produktion:** 0 rækker med `repeated_cross_session`; ingen «udledt» er blevet skrevet via gentagelse. Alt der er skrevet er `explicit`-etiketteret (1.379 applied + 37 approved); `confirmed` og `inferred` ligger kun som forslag.
* **H1, leksikalsk støtte (grov indikator):** for de 1.416 `explicit` applied/approved-kandidater er andelen af linjens ord (≥5 tegn) der også står i sessionens seneste brugerbesked før kandidaten målt. Af 1.361 målbare: 0 % overlap 51,0 %, <25 % 21,3 %, 25–50 % 17,4 %, ≥50 % 10,3 %. Tilfældig kontrol (samme linje mod en brugerbesked fra en anden session, 5 pr. linje): 92,7 % / 6,5 % / 0,7 % / 0,1 %. 55 kunne ikke måles (31 krypteret/ulæselig, 23 uden brugerbesked før kandidaten, 1 uden bedømmelige ord). Alle er workspace `bjorn`.
* **Hvad det IKKE viser:** at linjerne er usupporterede. Linjen er en dansk abstraktion («Bjørn foretrækker …»), og modellen ser også assistentsvaret og værktøjskontekst; 0 % ordoverlap med *den seneste* brugerbesked kan være en parafrase, en kilde i svaret/konteksten eller en tidligere tur. Kun at ca. halvdelen ikke deler ét ord, og at den målte fordeling tydeligt adskiller sig fra tilfældig (så der er ægte, men ofte svag, kobling). Måleren kontrollerer ikke lemmatisering og betragter kun én besked.
* **Konsekvens:** hvis Bjørn vil have et egentligt svar på «hvor mange af de 1.416 linjer har intet belæg i hans ord», skal et udtræk klassificeres manuelt; det kræver læsning af rå beskedtekst og er **ikke** dækket af dette mandat (kun aggregerede tællinger). Et billigere kontrolpunkt, hvis I vil have det: gem brugerbeskedens id/hash i kandidaten ved skrivning, så belægget kan efterprøves senere uden at læse tekst.

---

# Tillæg 2: manuel klassificering af 50 `explicit`-kandidater (Bjørns ja i chatten, 26/12)

Stikprøve: 50 tilfældige (fast seed) blandt de 1.361 målbare `user-explicit`-kandidater (applied/approved, workspace `bjorn`). For hver læste jeg (kun i min terminal) linjen, sessionens seneste brugerbesked før kandidaten og det følgende assistentsvar. Ingen rå tekst er gemt eller står her; kun kategorier og de sidste 8 tegn af `candidate_id`.

Kategorier (målt mod BRUGERENS besked i den tur):
* **S** belagt: brugerens ord siger det eller er en direkte parafrase.
* **P** overgeneraliseret: brugeren giver et signal (rettelse, instruks, spørgsmål), men linjen gør det til en stående regel eller tilføjer noget han ikke sagde.
* **X** ikke belagt i brugerens besked: indholdet kommer fra assistentens svar, værktøjskontekst, en tidligere tur eller er et repo-faktum, ikke noget han sagde.
* **U** uafklaret: «ja»/«forsæt»/paste/afkortet besked (≤330 tegn vist).

| | antal | andel af 50 |
|---|---|---|
| S | 20 | 40 % |
| P | 8 | 16 % |
| X | 16 | 32 % |
| U | 6 | 12 % |

Wilson 95 %-interval for X: 20,8–45,8 % af 50 (≈ 21–46 %). Uden U (n=44): X = 36 %.
* **S:** 31d41019, ca22d7bb, a1c5fc35, 272f3f2f, 554a88d4, 8cdea8d4, 64c1ffb9, ea8224ac, f55e2224, 616cdfd1, d2b153a7, d1de74d4, b3000e68, 474685b8, 1becf198, 2d99bb16, 542c9f09, 17feeabe, d28e223c, d5b3725a.
* **P:** 95252e99, c679ca37, 76c5d04c, 74049234, 249c47a7, e15fb1f6, 4d551f2a, 9c0689c9.
* **X:** 15e84888, ac8593ed, b395717b, 9a12b356, 8b832e47, ef9a5e00, 75b51a2c, 56abcba8, 5cb3e696, 052e0151, 81999d19, a73b2543, 49aa47a1, 2e6e5483, 2f9b5dd3, 59da1620.
* **U:** 5c890307, 7487a37f, cf45b23f, ae66544c, 5efa4af0, c47aa1bd.

## Hvad X-gruppen er (mønstre, ikke tekst)
1. **Repo-/driftsfakta skrevet som brugerpræference** (fx commit-/kodepåstande, målinger, kendte fejl): 81999d19, a73b2543, 2f9b5dd3, 59da1620, 49aa47a1, 5cb3e696. Brugerbeskeden er en kommando eller «forsæt»; fakta kommer fra assistentens arbejde.
2. **Regler tillagt Bjørn, som han ikke sagde** i den tur: 2e6e5483 («Rettelse (Bjørn)»), b395717b (tillægger ham en misforståelse), ef9a5e00 («præferer afsplættet, direkte…»), ac8593ed («Sprog: Dansk (altid)»).
3. **Assistentens egen anbefaling eller egen vurdering** gemt som præference: 56abcba8 («anbefalet»), 75b51a2c, 8b832e47, 9a12b356, 052e0151.
Brugerbeskeden i X-rækkerne er typisk en kommando, et spørgsmål eller en kvittering — ikke en præferenceudtalelse.

## Begrænsninger (læs før tallene bruges)
* Måler kun mod den ENE sidste brugerbesked før kandidaten. Linjen kan være belagt i en tidligere tur eller i assistentsvar Bjørn efterfølgende har accepteret; så er X for hårdt. Modsat kan S være belagt for linjens ord men være en engangsinstruks (P).
* Én bedømmer (mig), ingen anden læser, ingen inter-rater-måling. Grænsen S/P er skønsmæssig.
* n=50: intervallet er bredt (≈ 21–46 % X).
* Populationen er `explicit` applied/approved i workspace `bjorn`; kun kandidater med læsbar brugerbesked kunne trækkes (55 af 1.416 faldt fra).

## Konklusion
Etiketten `explicit` er ikke en pålidelig indikator for at brugeren har sagt det: i stikprøven er ca. en tredjedel ikke belagt i hans besked og endnu en sjettedel overgeneraliseret. Det understøtter H1 (ingen kontrol af etiket mod brugerens ord) med et konkret omfang, men tallet er en stikprøve-estimat på kandidatniveau, ikke et mål for hvor meget USER.md er forkert (en X-linje kan være sand og nyttig). Anbefalede næste skridt, ikke implementeret: (a) gem brugerbeskedens id/hash i kandidaten; (b) kræv et tekstligt belæg i brugerens besked for `explicit` (eller degradér til `inferred`); (c) skriv ikke repo-fakta som USER.md-præference.
