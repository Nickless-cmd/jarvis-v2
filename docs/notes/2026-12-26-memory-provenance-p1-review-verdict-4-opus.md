# P1-review, dom 4 (Opus): 462f18732 og growth-rettelsen cc5216ebe

Kun isolerede syntetiske data. Ingen produktion, ingen modelkald, ingen flag, ingen deploy. Testbranch: `opus/p1-tests-462f` (0e58144b4, bygget oven på 462f18732, kun to testfiler).

## Dom pr. SHA

| SHA | Dom | Maalt |
|---|---|---|
| 462f18732 | **Growth-laekagen er reproduceret. Ikke lukket.** | 2 growth-invarianter roede, resten groent: 49 passed, 9 xfailed, 2 failed (begge raekkefoelger) |
| cc5216ebe | **Growth-laesning lukket** (begge promptstier + fuld prompt + transskription) | 51 passed, 9 xfailed, 0 failed |

## Growth-laesning (Codex)

Producenttro data (`work_id` tom eller `visible-work:<run_id>`), begge retninger, egen positiv kontrol, og cases: egen bundet, anden ejers bundne, NYESTE ubundne, modstrid (visible_runs A + brain B), work_id alene, mismatch (`visible-work:<anden run>`).
* 462f18732: signalet viser en raekke der ikke er bevist konsistent (mismatch-raekken) og den fulde prompt viser den under den anden ejer. Egen bevist raekke vises ikke.
* cc5216ebe: kun ejerens egen nyeste bevist konsistente raekke vises i `prompt_support_signals` og `visible_model_prompt`; ingen markoer fra de uoensket cases i `a.text` eller transskription.
* Mutation af `growth_owner_reader.py` paa cc5216ebe: (M1) work_id-leddet fjernet -> signal-testen foeles; (M2) ejerbeviset fjernet -> begge tests roede. Filen gendannet, `git diff` tom.
* **Ikke testet:** den lokalt indsamlede provider-request (kun signal, fuld prompt og transskription er maalt). Mutation M1 fanges kun af signal-testen, ikke af fuld-prompt-testen.

## Growth-sletning (Jarvis) — stadig aaben

Growth/promotion-sletningen bruger stadig den aeldre regel (`run_id` ELLER `work_id` i ejede runs). Efter `delete_all(victim)` staar kun den ubundne raekke tilbage; modstrid, work-only og mismatch **slettes** selv om laeseren aldrig ville vise dem; kontrol-ejerens raekke er uroert. Karakteriseret som known-gap, og strict-xfail-target `test_target_growth_deleter_removes_only_what_the_reader_would_show` flipper naar Jarvis bruger samme bevis. Det ubundne rest-tilfaelde skal rapporteres i sletteresultatet (samme krav som retained).

## Oevrige invarianter paa 462f18732 (groenne)

Pre-bump-gate afbryder foer mutation; post-bump-fejl rapporteres som unresolved; retained-deleter fjerner kun det laeseren ville vise og efterlader dokumenteret rest (ambiguous, conflict, workalone); owner-bevist mood-fixture begge retninger.

## Stadig aabent (uaendret)

Retained-rest rapporteres ikke i sletteresultatet (strict-xfail); manglende undo-kopi ved key-backend-fejl er tavs; event-koe race / dead-letter / sen publikation; `get_user_key`-sideeffekt; kendt backend + ejer-godkendelse; CT105 schema-bevis; ægte alias-tabel-restore.

## Til Codex

Test-SHA: **0e58144b4** (`opus/p1-tests-462f`). Koer begge raekkefoelger paa 462f18732 (forventet 2 failed growth) og paa cc5216ebe (forventet 0 failed).
