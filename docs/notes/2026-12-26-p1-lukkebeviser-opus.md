# P1 og Intelligent UI: opgaver der kan lukkes med bevis (Opus, 26/12-2026)

Kun punkter hvor jeg selv har målt resultatet på en navngiven SHA. Jeg kan ikke skrive til Nexus-opgaveregistret; denne note er beviset, lukningen sker hos Codex/Bjørn.

| Punkt | Lukket af | Bevis (mit) |
|---|---|---|
| Growth-lækage, læsning (begge promptstier, fuld prompt, transskription) | Codex `cc5216ebe`, `70344718f` | På `462f18732`: 2 growth-invarianter røde (lækagen reproduceret). På `cc5216ebe`: 51 passed, 9 xfailed, 0 failed. På `7dddad4a5` med `f2b8297a5`: 53 passed, 8 xfailed, 0 failed, begge rækkefølger |
| Growth/promotion-sletning bruger samme ejerbevis som læseren | Jarvis `291a48905` | Mutation til den gamle `derived_data_erasure.py` gør `test_invariant_growth_deleter_removes_only_what_the_reader_would_show` og `…leaves_documented_residue_and_spares_the_other_owner` røde; på `7dddad4a5` grønne. Rester efter `delete_all`: `conf`, `mm`, `unb`, `wo`; den anden ejers række uberørt |
| `work_id='x'` som negativ kontrol | tests `f2b8297a5` | `test_invariant_growth_row_with_work_id_x_is_negative_control_neither_shown_nor_deleted` grøn; rækken vises og slettes ikke |
| Retained-lækage mellem ejere | Codex `91f66a86e` / `04037ca0a` | Grøn i verifikationsfilen, mutationsmålt (verdict 3, `e7fd4db89`) |
| Mood-lækage | `23f5f31a0`, `1281071e4` | Grøn begge retninger |
| Cache-gate før mutation, streng retained-DELETE | Jarvis `73375311a` | `test_invariant_failed_pre_bump_aborts_the_deletion_before_any_mutation` og retained-invarianterne grønne på `462f18732` og `7dddad4a5` |
| Pause, udløb, kryptering, restore-rute | tidligere rettelser | Grønne og mutationsverificerede (verdict 3) |
| Test-SHA delt med Codex | — | `f2b8297a5` på `opus/p1-tests-7dddad`; Codex bekræftede 4/4 og har overtaget kørslen |
| Intelligent UI-deploy | `e8249cab8` | `/health.commit_full` målt = `e8249cab84fd…` i både api (8080) og runtime (8011); 237 tests grønne på CT105; skema-gate 0 forskelle; flag uændret; WIP byte-identisk |

## Ikke lukket (må ikke lukkes på dette grundlag)
8 strict-xfail-mål (retained-rest i sletteresultat, undo ved nøglefejl, events uden tekst, to kø-racer, dead-letter, sen publikation, afledte rester), `get_user_key`-sideeffekt, kendt backend/ejer-godkendelse, ægte alias-tabel-restore, lokalt indsamlet provider-request (utestet), det isolerede P1-skemabevis (deployets skema-gate er et andet bevis), Jarvis' liste fra 16:10 (ingen resultat set), 24-timers-kontrollerne og de tre deploy-observationer, permanent deploy-løsning, kriterium 8.
