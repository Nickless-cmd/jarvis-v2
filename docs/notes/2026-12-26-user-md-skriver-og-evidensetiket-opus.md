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
