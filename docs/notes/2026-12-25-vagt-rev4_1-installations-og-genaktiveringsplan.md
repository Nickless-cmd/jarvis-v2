# Vagt rev4.1 (støjkorrigeret kriterium 3) — installations- og genaktiveringsplan til særskilt godkendelse (25/12-2026)

Status: **bygget og testet på CT105 i pilotmappen, IKKE installeret.** `vagt.py` (rev3.3) er stadig den kørende vagt; `runtime.json` og cron er uændret (sha256/md5 tjekket før/efter testkørslerne). Kanonisk skrivning er og forbliver FRA. Kopier af filerne ligger her i repoet som `.txt` (`docs/pilot-vagt-rev4_1/`) så de er versionerede; kørselsstedet er `~/.jarvis-v2/pilot/` på CT105.

## 1. Hvad rev4.1 ændrer (kun kriterium 3; alt andet er byte-for-byte rev4)
| | rev4 (og rev3.3) | rev4.1 |
|---|---|---|
| Måling | `ab.py`: arm `fra` ×25 derefter arm `til` ×25, to runder; p95 pr. arm | `ab_v2.py`: **interleavet** — begge arme måles tæt sammen pr. iteration, rækkefølgen **skifter** (ABBA…), 40 par; resultat = **parrede forskelle** (`til − fra`) med median og MAD |
| Kadence | hver 30. minut | hver **15.** minut (flere sammenhængende målepunkter) |
| Brudregel | ét slot: `til.p95 > fra.p95 + 25 ms` (visning eller gate) | et punkt er **signifikant** når den parrede mediandifferens er > 25 ms **og** > 3 × sin egen MAD (målestøjen). Brud kræver **3 signifikante punkter i træk**, hvert højst 1,5 interval (22,5 min) fra det forrige, og det seneste ikke ældre end 22,5 min |
| Forældet/manglende | `UKENDT` (ikke brud) | uændret: `UKENDT` hvis nyeste punkt > 75 min; for få/uafbrudte punkter = intet brud |
| Støj dokumenteres | ingen | hver tick logger `3_serie`: antal punkter, om de er sammenhængende, hvilke der var signifikante, `fra`-p95 (værtsstøjniveau) og mediandifferens pr. punkt |
| **Sikkerhed (1 negative kontroller, 5 admission/paritet)** | slukker straks, også mod synlighedstab | **UÆNDRET — slukker STRAKS ved ét brud, ingen serie, ingen godkendelse** (R27/R28) |
| Klasser, alarm-i-stedet-for-slukning, `ROLLBACK_GODKENDT` | rev4 | uændret |

**Hvorfor:** 24/12 21:30 slukkede rev3.3 på ét slot med Δ = +40,9 ms mens *begge* arme lå på 320 ms (3–100× normalen). Over 59 slots svingede Δ fra −743 til +80 ms uden fortegn i urolige slots; i rolige slots var den reelle flag-omkostning median +6,4 ms. Se `2026-12-25-unified-inbox-aliaslaesning-status-og-toetrinsplan.md`.

**Målt live (read-only, 25/12 ca. 20:50, flaget FRA — `ab_v2` toggler kun in-process):** parret mediandifferens visning **+0,67 ms (MAD 4,5)**, gate +1,08 ms (MAD 1,06); men *værtens niveau* er nu `fra` p50 243 ms / gate p50 51 ms (mod ca. 60 / 1,5 ms 24/12 kl. 19:30–21:15). Altså en tilstand rev3.3 ville have læst som støj-brud med få slots mellemrum; rev4.1 ser at forskellen mellem armene er ≈ 0. Årsagen til det høje niveau er **ikke** undersøgt (flag-uafhængig). Kørselstid pr. måling ≈ 25 s (budget i vagten 280 s).

## 2. Verifikation (CT105, isolerede mapper; rører ALDRIG den ægte `runtime.json`/cron/pilotmappe)
* `VAGT_UNDER_TEST=vagt_rev4_1.py python vagt_rev4_1_test.py` → **34/34**: de 23 rev4-tests uændret + R21–R31 for rev4.1.
* Nye tests: ét signifikant punkt efter rolige = intet brud (R21); tre sammenhængende = brud → slukket når rollback er sikker (R22); to + et roligt imellem (R23); hul i serien > 1,5 interval (R24); ren støj (MAD ≈ differens) på travl vært (R25); tre signifikante men forældede = `UKENDT` (R26); **sikkerhedsbrud slukker straks uden serie/godkendelse** (R27, R28); `punkt_signifikant` og `ab_v2.analyser` som rene funktioner (R29, R30: en fælles støjtop på 300 ms i begge arme giver parret differens +6 ms, MAD 0); `ab_v2` er interleavet og skriver aldrig (R31).
* **Mutationer fanget:** `AB_KRAEVEDE_PUNKTER=1` (R21, R23, R24 røde); MAD-kravet fjernet (R25, R29 røde); sammenhængskravet fjernet (R24 rød).
* Opdaget under udviklingen: testhjælperens `seed(ab=…)` er et *flag*, ikke en værdi — de første «grønne» kørsler var vakuøse (de så `UKENDT`). Rettet; alle 34 måler nu den egenskab de navngiver.
* Filer (sha256, første 16): `vagt_rev4_1.py` `060da4a3…`, `ab_v2.py` `1d491d0d…`, `vagt_rev4_1_test.py` `760f97ac…`; rev4: `5b6e2c6d…`; aktuel `vagt.py` (rev3.3): `f3c5e792…`.

## 3. Trin A — installér rev4.1 (kræver Bjørns særskilte godkendelse)
Virkning alene: **ingen** (flaget er FRA; vagten overvåger og logger videre).
1. `cd ~/.jarvis-v2/pilot && cp vagt.py vagt.py.rev3_3.bak` (verificér sha `f3c5e792…`).
2. `cp vagt_rev4_1.py vagt.py` (sha `060da4a3…`); `ab_v2.py` ligger allerede i mappen. Cron-linjen er uændret.
3. Forhåndskontrol: `VAGT_UNDER_TEST=$PWD/vagt.py python vagt_rev4_1_test.py` → 34/34; `sha256sum runtime.json` uændret; `crontab -l | md5sum` uændret.
4. Efter første tick (≤ 5 min): `heartbeat.json` (status, `udloeber`), `vagt_log.jsonl`; efter første 15-minuttersgrænse: `kriterier.3_latens_ab.par` og `3_serie` til stede.
5. **Rollback:** `cp vagt.py.rev3_3.bak vagt.py`. Ingen tilstandsmigrering: de nye felter (`ab_hist`, `forrige_ab15`) ignoreres af rev3.3/rev4.

## 4. Trin B — genaktivér alias-læsning (særskilt mandat, EFTER A; kanonisk skrivning forbliver FRA)
**Forudsætninger (alle skal være opfyldt og noteret):** A installeret og ≥ 3 punkter logget uden fejl; `inbox_kanonisk_skrivning` og `inbox_stempl_afsendt` er FRA (og forbliver FRA); ingen skrivepilot i state (`skriv_t0` tom); negative kontroller bestået (to sammenhængende tick); en frisk `t0.json` for baseline; værtsstøjen dokumenteret i `3_serie` (ingen betingelse om ro: rev4.1 er støjkorrigeret, men støjniveauet skal stå i rapporten).
**Tænd:** `write_runtime_merged({"inbox_alias_laesning": "on"})` (samme vej som vagten slukker med). Intet andet nøgle ændres; verificér med før/efter-hash af `runtime.json` (kun den ene nøgle).
**Observation:** ≥ 24 timer med vagten kørende. Mål pr. tick (allerede i vagten): åbne L/K, grupper, admission-spor, 7-diff, locked, paritet, A/B-serie. Ekstra, manuelt: (i) en L-nøglet kalder ser de 196 åbne K-rækker (0/10 FRA → forventet 10/10 TIL); (ii) ingen ændring i L-rækker; (iii) `resolver_fejl` delta.
**Stop (straks, uændret):** kriterium 1 og 5 (sikkerhed). **Rev4.1-adfærd:** kriterium 4, 7, 8 (dataintegritet) → slukning når rollback er sikker (ingen skrivepilot ⇒ sikker); kriterium 3 → først efter 3 sammenhængende, støjkorrigerede punkter; 2 og 6 uændret.
**Rollback:** sæt nøglen til `null` via `write_runtime_merged`; verificér at `inbox_alias_laesning` er `null`, at ingen anden nøgle er ændret, og at en L-kalder igen ser baseline. K-rækkerne forbliver (ingen migrering sker).
**Ikke i dette trin:** kanonisk skrivning, migrering af L→K, læsning-fra, deploy af kode.
