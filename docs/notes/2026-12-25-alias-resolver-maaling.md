# Alias-resolverens pris — måling på produktion (25/12-2026, read-only)

Metode: `scripts/maal_inbox_alias_resolver.py` kørt mod CT105's rigtige database (6 brugere, 4.312 inbox-rækker, 40 bundne poster for ejeren), 300
gentagelser pr. resolverkald (50 for læsestierne, 20 for beslutningsløkken). Flaget sættes KUN i måleprocessen (`db_inbox_alias.aktiv` omdefineret);
ingen skrivning, ingen runtime.json-ændring, ingen deploy (en midlertidig kopi af koden i /tmp blev slettet bagefter). Vægur = `perf_counter`,
CPU = `thread_time`, SQL = antal sætninger set af sqlite-trace på tråd-forbindelsen. **Ingen cache** er indsat for at gøre tallene pænere: den friske
autorisationskontrol måles som den kører.

## Resolveren (ms pr. kald)
| kald | p50 | p95 | p99 | CPU | SQL |
|---|---|---|---|---|---|
| `kanonisk_ejer(alias)` frisk | 0,085 | 0,127 | 0,147 | 0,194 | 4,0 |
| `kanonisk_ejer(kanonisk)` frisk | 0,020 | 0,022 | 0,025 | 0,021 | 2 |
| `verificerede_aliaser(kanonisk)` | 0,141 | 0,149 | 0,163 | 0,144 | 8 |
| `kandidater(alias)` (det der bruges) | 0,229 | 0,238 | 0,270 | 0,232 | 12 |
| `kandidater(kanonisk)` | 0,166 | 0,171 | 0,175 | 0,167 | 10 |
| `kandidater(ukendt)` | 0,087 | 0,091 | 0,100 | 0,088 | 4 |

Resolveren er billig på DEN data (6 brugere; kun ejeren har en krypteret ekstern id). Prisen vokser lineært med antallet af brugere der har
`discord_id_enc` (hver dekrypteres ved et alias-opslag) — målingen skal gentages hvis brugerbasen vokser mærkbart.

## Effekt på læsestierne (flag fra → til)
| sti | p50 | p95 | p99 | SQL |
|---|---|---|---|---|
| `liste_aktiv(kanonisk)` | 3,80 → 9,55 | 4,81 → 10,55 | 7,05 → 13,17 | 2 → 12 |
| `hent` (miss) | 0,044 → 0,488 | 0,053 → 0,69 | 0,158 → 17,5 (outlier) | 2 → 14 |
| `decision_for_item` over 40 bundne poster (visning/gate-kernen) | 44,5 → 44,6 | 70,2 → 47,3 | 78,9 → 48,1 | 156 → 156 |

* `decision_for_item` er uændret: poster der allerede matcher præcist koster aldrig en resolver (alias slås kun op ved et IKKE-præcist match).
* `liste_aktiv` +5,7 ms p50: resolveren selv er 0,17 ms, så resten er sandsynligvis de ekstra RÆKKER (kanonisk-kaldet returnerer nu også legacy-rækker,
  op til `maks=200`) — det er en hypotese, ikke adskilt i måleren.
* `hent`-miss +0,44 ms p50; p99-outlieren (17 ms) er enkeltstående i 50 prøver og ikke gentaget.

## Under belastning (8 samtidige tråde i ÉN proces, CT105, read-only; syntetisk worst case — kun disse kald, GIL-bundet)
| sti | flag fra p50/p95/p99 (ms) | flag til p50/p95/p99 (ms) | kald/s fra → til |
|---|---|---|---|
| `kandidater(alias)` | — | 6,9 / 8,3 / **76,5** | 981 |
| `hent` (miss) | 0,11 / 0,27 / 0,51 | **4,9** / 6,3 / 7,6 | 9.254 → 1.470 |
| `liste_aktiv(kanonisk)` | 104 / 116 / 165 | 154 / 178 / 256 | 75,5 → 50,9 |

Under samtidig belastning er resolverens pris langt fra de 0,2 ms enkelttrådet: `hent`-miss ~45× langsommere p50 (4,9 ms), kandidat-p99 76 ms (én outlier i 400 kald),
`liste_aktiv` +48 % p50. Tallene er et øvre skøn (8 tråde der kun kalder disse stier), ikke en forudsigelse af produktionsbelastning — men de er
grundlaget for rollback-kriterierne i aktiveringsplanen, og in situ-målingen (telemetrien) er den der afgør.

## IKKE målt (ærligt)
* Prompt-samling og idle-waker-tick ende-til-ende: kræver en levende tur/et run og kunne ikke køres uden at starte dem. Proxy: `liste_aktiv` og
  `decision_for_item` ovenfor. **In situ-målingen kommer fra telemetrien efter aktivering** (`resolver_p50/p95/p99_ms`, `resolver_n` i tidsserien
  `inbox/alias_identitet`), én sample pr. minut pr. proces.
* Samtidig belastning (flere tråde): målingen er enkelttrådet.

## Hvad der ikke er gjort for at spare tid
Ingen positiv cache af identitet i autorisations-stierne. `kanonisk_ejer_cachet` findes stadig kun til ikke-autoritativt brug og bruges ikke af alias-modulet.
