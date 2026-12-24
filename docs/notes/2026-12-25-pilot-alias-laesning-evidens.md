# Pilot: alias-læsning (`inbox_alias_laesning`) — evidens for BEGGE kørsler (løbende; slutrapport følger ved T+24 t)

Deploy: `713a9ca9c` i `jarvis-api` (8080) og `jarvis-runtime` (8011) 23/12 08:45:36 (begge enheder målt). Flag: kun `inbox_alias_laesning`; `inbox_kanonisk_skrivning` og `inbox_stempl_afsendt` aldrig tændt.
Rådata på CT105: `~/.jarvis-v2/pilot/` (kørsel 1 i `koersel1/`, kørsel 2 i roden: `t0.json`, `T_on.txt`, `vagt_log.jsonl`, `heartbeat.json`).

## Kørsel 1 — 08:46:38 → 09:17:25 (30 min 47 s), AFBRUDT AF MIN EGEN FEJL
| | T0 (08:46) | T+15…T+31 |
|---|---|---|
| Åbne (K+L) | 234 (103+131) | 236 |
| Unikke tvetydige grupper | 1 (0 åbne) | 1 (0 åbne) |
| Negative kontroller | bestået (før og efter tænding) | bestået |
| Visning/gate p95 (A/B) | 58,1/1,6 ms (flag til) vs 63,6/1,1 (fra) | 59,4/1,6 vs 62,0/1,0 |
| `database is locked` pr. 15 min | 0 | 0–1 |
| Telemetri api / runtime | p95 1,2 ms · `ukendt_ejer` 12–13/25 · 0 `resolver_fejl` / p95 0,74 ms · `ukendt_ejer` 0/235 · 0 `resolver_fejl` | uændret |
| Persistente mutationer / `alias_brugt` | 0 / 0 | 0 / 0 |
| Snapshot-diff mod T0 | – | 2 nye rækker, 0 forsvundne, 0 ejer flyttet |
**Afbrydelsen:** `inbox_alias_laesning` blev sat til `null` 09:17:25. Ingen af de otte kriterier var brudt. Årsag (rettet fra min første, forkerte rapport om «ekstern aktør»): min egen testkørsel af den deployede
pilotvagt rev. 1 uden `VAGT_UNDER_TEST`; rev. 1 respekterede kun `VAGT_RUNTIME_JSON`, skrev til den ægte fil, og testen fremkalder med vilje et kriterium-1-brud. Dokumenteret og gentaget på en kopi i
`2026-12-25-sikkerhedsspor-runtime-config-skriveren.md`. Kørsel 1 er bevaret uændret og tæller ikke som del af 24-timersperioden.

## Kørsel 2 — genoptaget 09:32:59 (nyt T0, udløb 24/12 10:02:59)
Baseline før tænding: åbne 236 (K103/L131 + nye), 1 gruppe, rækker K142/L4138, 0 legacy-admission-spor, snapshot 4.333 rækker (`t0.json`), negative kontroller bestået før og efter.
Pilotvagt rev. 2 (cron, hvert 5. min; 36 kontrakttests) · heartbeat · `ok` ved seq 6–8 (09:35–09:45), 0 brud, 0 ukendt, 0 persistente mutationer.
Genoptagelsen afslørede en separat fejl: husets skriver gav `runtime.json` mode 0664 → eget sikkerhedsspor (commit `1c44b4a64`; deployet 23/12 12:22, se nedenfor).

### Deploy midt i kørsel 2 — 23/12 12:22 (Bjørns udtrykkelige godkendelse)
Begge enheder genstartet fra `713a9ca9c` til `e071957ba` (kodeidentitet verificeret i BEGGE). Indhold ud over pilotens kode: vektorindeks-rettelsen `5e32cf568` (`_grow`), runtime-config-skriveren rev. 2 (`1c44b4a64`, `77966d660`; **ikke** en del af den observerede kode før dette punkt), Jarvis' witness_daemon-fix (`e071957ba`, genanvendt fra lokal `4c1655137`) og evidensdokumenter. Ingen inbox-kode ændret. Flag uændrede (kun `inbox_alias_laesning`). Vagten tikkede `ok` kl. 12:20 (seq 39) og 12:25 (seq 40), 0 brud. Observationer før/efter 12:22 skal i slutrapporten læses som to delvinduer; skriveren har ikke været med i T0..T+2h50m.

### Deploy nr. 2 midt i kørsel 2 — 23/12 14:51 (Bjørns udtrykkelige godkendelse)
Begge enheder genstartet fra `e071957ba` til `99fea07c3` (kodeidentitet verificeret i BEGGE, deferred restart ventede 5 s på idle). Indhold siden forrige deploy: nulvektor-tæller og -værn i brain-embeddings (`004e3910f`), hukommelses-/DB-planer (`c3521239a`, kun dokument) og seks commits fra Jarvis om værktøjs-parallelitet (`c1d804690` … `99fea07c3`: `tool_concurrency`, `simple_tool_executor`, `prompt_workflow_contract`). **Ingen inbox-kode ændret** (kontrolleret med diff `e071957ba..99fea07c3`: ingen `inbox*`/`alias*`/identitetsfil). Flag uændrede (kun `inbox_alias_laesning`), `runtime.json` 0600, vagten `ok` ved seq 69 (14:50) og 0 brud. Jarvis' commits lå pushet og checkout'en var ren, så intet lokalt arbejde kunne gå tabt; hans tidligere commit `4c1655137` er bevaret som branch `jarvis/witness-cadence-4c1655137`. Delvinduer: 09:33–12:22, 12:22–14:51, 14:51–. Telemetrivinduerne for begge processer nulstilles ved genstart.

### Deploy nr. 3 midt i kørsel 2 — 23/12 16:14 (IKKE foretaget fra Opus-sessionen)
Begge enheder genstartet 16:14:49 fra `99fea07c3` til `f752beb55` (vagten målte kodeidentitet `f752beb55` på begge porte fra seq 86, kl. 16:15; den forrige skiftede 14:55, seq 70). Hvem der udløste deployet, er ikke afgjort her; commits er `Actor: jarvis` (og én `claude`). Indhold (8 commits, `99fea07c3..f752beb55`): budget-awareness fase 2–6 (`e48a7697d`, `2320ec147`, `cc15fb196`, `f752beb55`), PTC fase 3 (`1ac8cd2e6`, `e64a60175`), trådinventaret fra Opus (`807e50c36`, read-only) og dokumenter. **Ingen inbox-, alias-, identitets-, binding- eller runtime_json-fil er ændret** (diff af filnavne og af tilføjede linjer med `inbox|registrer_kilde|db_inbox|ejer_matcher`: 0 træffere). Flag uændrede, `runtime.json` 0600, vagten `ok` ved seq 100 (17:25), 0 brud.

Delvinduer: 09:33–12:22 (`713a9ca9c`), 12:22–14:51 (`e071957ba`, skriveren tilføjet), 14:51–16:14 (`99fea07c3`), 16:14– (`f752beb55`). Telemetrivinduerne nulstilles ved hver genstart; tabellen med dækningen skal i slutrapporten vise vinduerne hver for sig.

### Observation: persistent mutation på post 851337 (fra seq 63, 14:20)
`background_attention` / `background-oauth-expiry-watch-refresh-token-udloeb`, bruger_id = Discord-id (det id producenterne skriver). Status `drop` → `aaben`, `afgjort_at`/`vist_at` ryddet, beskrivelse `[critical/failed]` → `[high/failed]`. Kun én række findes for kilden (ingen dublet under kanonisk id). Det stemmer med husets regel om at en droppet post genåbnes, når dens kilde registrerer den igen, og vagten tæller den ikke som brud. **Ikke bevist:** at alias-læsningen ikke har været involveret (et opslag på nøjagtigt id ville også have fundet rækken); skal efterprøves mod koden før slutrapporten.

### Deploy nr. 4 midt i kørsel 2 — 24/12 06:01 (Opus, Bjørns instruktion «tag de 3 rettelser»)
Begge enheder genstartet 06:01 fra blandet tilstand til `56e171c4d`, kodeidentitet verificeret på begge porte (deferred restart, 0 kørende runs). Indhold: runtime-guard venter på idle mellem 4,0 og 4,6 GiB anon (`61c3822aa`), premature-stop-skub i agentløkken (`38db046c2`; 11 linjer i `visible_runs.py`) og varig deploy-historik (`56e171c4d`, `~/.jarvis-v2/logs/deploy-historik.log`). **Ingen inbox-, alias-, identitets-, binding- eller runtime_json-kode ændret.** Flag uændrede (kun `inbox_alias_laesning`), vagten `ok`/`ok_med_huller` uden brud (seq 250–251).

Vinduer: …16:14– (`f752beb55`), derefter flere genstarter 23/12 aften (se nedenfor), 24/12 06:01– (`56e171c4d`).

**Observation: blandet kodeidentitet mellem 05:35 og 06:01.** Vagtens seq 250 (05:55) målte `8080 = b6bdf4988` og `8011 = d1335bbd8`. Runtime-guardens forebyggende genstart (05:35:46, anon 4,27 GiB) starter runtime på den kode, der ligger i CT105-arbejdstræet NU, så en guard-genstart kan i tavshed flytte runtime til en anden commit end api'et kører. Det gælder alle guard-genstarter 23/12 22:09 – 24/12 05:35. Ingen af commits i spændet rørte inbox-koden (kontrolleres i slutrapporten med diff pr. vindue).

**Observation: genstarter 23/12 aften (20:02–23:27) var ikke piloten og ikke Opus.** `sudo systemctl restart` fra pts/4 kl. 21:50, 21:59, 22:42 og 23:13 (api, derefter runtime) lå alle mellem to afsluttede kørsler (21:50:18, 21:59:19) eller uden kørsler; alle kørsler i vinduet endte `completed`. De uden terminal (22:09, 23:27, 02:17, 03:48, 05:35) er runtime-guardens. Før 06:01 findes ingen varig deploy-log, så afsenderen kan ikke bevises; den er fra nu af i `deploy-historik.log`.

**Observation: guarden genstartede runtime én gang til 06:01:57**, 1 sekund efter at deployet var færdigmålt (porten var usund under de ca. 20 s opstart). Samme genstart-ved-usund-adfærd findes i guardens tidligere log; den er ikke ændret her.

### Forlængelse og alias-prøve — 24/12 (Bjørns «Ja»)
**Forlængelse.** `FORLAENG.json` skrevet 24/12 ca. 06:30 (0600, atomisk; den gamle gemt som `FORLAENG.json.foer-24-12-0630`): `til = 27/12 10:02:59`, `godkendt_af = Bjørn (chat 24/12: «Ja»)`. Vagten læser den først ved udløbet (24/12 10:02:59); betingelsen i `vagt.py` (`til` ≤ udløb + 72 t, `godkendt_af` sat) er kontrolleret. Fail-safe, de otte kriterier og kun-ét-flag er uændret; yderligere forlængelse kræver ny godkendelse.

**Pilotens tal ved 24/12 06:10 (kørsel 2, 248 ticks).** 191 `ok`, 10 `ok_med_huller`, **47 `BLIND`** (kriterium 3, A/B-latens mangler/forældet; 18:40–23:25 og 04:40, sammenfaldende med de mange genstarter; ingen af de andre kriterier mistede målingen), 0 brud. Åbne 236–265; 0 uforklarede forsvundne; 0 ejer flyttet; persistente mutationer højst 3 pr. tick; låst højst 5 pr. 15 min. api p95 ≤ 83 ms / p99 ≤ 152 ms; runtime p95 ≤ 158 ms / p99 ≤ 494 ms; 0 fejl. **Alias-træf: 0** på ca. 6.610 api- og 59.351 runtime-opslag; tvetydig 0. api: 2.930 af 6.610 opslag `ukendt` (44 %), runtime 12 af 59.351.

**Prøve mod produktions-DB (read-only, `mode=ro`, produktionens egen resolver og `db_inbox_alias.gemt_ejer`).**
* 7 distinkte `bruger_id`; 6 opløses. Discord-id'et (4.166 rækker, 150 åbne) → kanonisk bruger med 2 verificerede aliaser; det kanoniske id (165 rækker) er sit eget; de to andre brugere og deres Discord-id'er opløses; `bjorn` (43 rækker, 3 åbne) er **ukendt** (workspace-navn, ikke et alias, røres ikke).
* 12 åbne poster der kun findes under legacy-id'et: kanonisk kalder finder dem under legacy-id'et (12/12), legacy kalder får sit eget id, `bjorn` og en anden brugers id får ingen udvidelse (12/12 rene). Kollisionsgruppen: begge kaldere får deres eget id (ingen blanding).
* Alias-stien virker altså på rigtige data, men produktionstrafikken har ikke ramt den: kaldere bruger stadig det id, rækken ligger under. Hvem de 44 % `ukendt` i api'et er, er ikke afgjort; `bjorn` er den eneste opslåede identitet der ikke opløses (sandsynlig kilde, ikke bevist).

### BRUD — 24/12 09:00:01: vagten slukkede `inbox_alias_laesning` (kriterium 2, api-latens)
**Handling (vagten, jf. mandatet):** `inbox_alias_laesning` → `null` 09:00:01, forsøg 1, ingen andre nøgler ændret (`BRUD.json`). Tilstanden ved bruddet: åbne 296, 1 kollisionsgruppe (0 med åbne), 0 legacy-admission-spor, 0 uforklarede forsvundne, 0 ejer flyttet, 3 persistente mutationer, 0 låst, negative kontroller bestået, paritet uden brud, runtime p95 5,6 ms.
**Udløsende regel (`vagt.py`:299):** alle tre seneste api-vinduer med p95 > 10 ms (eller p99 > 50 ms). Målt 08:50/08:55/09:00: p95 15,1 / 11,9 / 108,0 ms, p99 44,8 / 25,5 / 209,7 ms, 0 fejl, 35–39 kald pr. vindue. Tidligere enkeltvinduer op til p95 83 ms havde ikke været tre i træk.
**Korrelater (ikke bevist som årsag):** runtime genstartet 08:48:01 (kold resolver); I/O-ventetid 8–11 % (sar 08:40 og 09:00); api genstartet 08:02. Kodeidentitet ved bruddet var blandet (api `77a255754`, runtime `1cbc2c3ba`). Vagten var `BLIND` på kriterium 3 (A/B-latens) hele morgenen.
**Efter bruddet:** flaget er `null` fra 09:00. FORLAENG.json blev læst 10:05 (`til` 27/12 10:02:59), men flaget er ikke tændt igen; det kræver ny godkendelse. Kriterium 2 for runtime viser `intet telemetrivindue` fra 09:30 fordi telemetrien kun skrives mens flaget er tændt.
**Konsekvens observeret mens flaget var slukket:** 10:38:42 CET oprettede et kanonisk kald en dublet af `genstart-chat-63e67f8c…` (legacy-rækken id 2540851 stammer fra genstarten 16:14 i går; den nye id 2716273 ligger under det kanoniske id, og begge er åbne). Det udløste kriterium 4 fra seq 307 (10:40: 2 grupper, 1 med åbne). Med flaget tændt ville dedup-opslaget have fundet legacy-rækken. Det er den dublet-klasse alias-læsningen er bygget til at forhindre; den er målt én gang, ikke gentaget.
**Tid til opdagelse:** bruddet blev først set 10:50 (1 t 50 min); jeg har ikke set, at nogen blev varslet.

### Chatvisning: selvstartede kørsler forsvinder (undersøgt 24/12, ikke rettet)
Kørsler startet af systemet (`[SELF-WAKEUP FIRED …`) i chat-sessioner: 21 af 25 afsluttede har en gemt assistent-besked; dine egne ture 330 af 330. De fire uden: tre er bevidste `[wakeup:no-update]` (`visible_runs_outcomes.py`:138), og én (24/12 10:14 CET, 320 tegn) endte med `notify_user`. `visible_runs_outcomes.py` dropper afslutningsteksten når notify_user «allerede har skrevet» beskeden, og tæller `webchat:queued:<sid>` som leveret uden at sammenligne `sid` med kørslens egen session. I det tilfælde blev notifikationen lagt i `chat-593cc…` og først leveret 09:25:40 UTC (10 min efter), mens kørslen hørte til `chat-63e67…` (den du så). Teksten blev streamet i din visning og er ikke gemt der. Desuden: 16 af 21 afbrudte brugerture havde streamet tekst men ingen gemt besked.

## Kørsel 3 — genoptaget 24/12 11:13:29 (Bjørns instruktion: «styr på det inden i aften»; omfang: læsning + kanonisk skrivning)
**Forløb siden bruddet 09:00.** Dublet `genstart-chat-63e67f8c…` (legacy id 2540851 åben; ny id 2716273 under kanonisk id, oprettet 10:38:42 CET mens læse-flaget var slukket) lukket som `done` via husets `afgoer` med grund «dublet af 2540851 … efter Bjørns godkendelse» (tilstand før gemt i `pilot/dublet_foer_24-12.json`). Gruppen findes fortsat (2 rækker); min beskrivelse af valget («kriterium 4 går til 0 åbne») var forkert, fordi den gamle række er åben.
**Godkendte ændringer af kriterier (Bjørn, 24/12):** kriterium 4 er nu en MÆNGDE af kendte grupper `{kildetype|kilde_id: [rækker, åbne]}` (baseline: `genstart|genstart-chat-63e67f8c…` [2,1] og `vaekning|vaek-run_d29e517a…` [2,0]); brud = ny gruppe eller flere rækker/åbne i en kendt gruppe. Kriterium 2 (api-latens) er **uændret** (afvist at ignorere 10 min efter genstart): en genstart kan altså slukke flaget igen.
**Vagt rev. 3** (sha1 `41f7b289c20e`; rev. 2 `54a8b54f2eac` bevaret som `koersel2/vagt_rev2.py`): kendte-grupper-baseline, skrivepilot-kriterier, `sluk_flag(navn)`, skriveflaget sanktioneret når en skrivepilot er startet, og **skrivning slukkes FØR læsning**. Kontrakttest 48/48 (rev. 2 bestod 34/48 mod samme hermetiske test; 5 af dem fejlede også før, fordi testene kørte mod produktions-DB'ens kollisionsgruppe); tre mutationer fanges (skriv-først fjernet → 4 fejler, baseline ignoreret → alle K-tests fejler, W/læse-adskillelse fjernet → 3 fejler). Vagtens kode ligger kun på CT105 (indeholder bruger-id'er og lægges ikke i repoet).
**Skrivepilotens kriterier (tilføjet, aktive kun når skriveflaget er tændt og en pilot er startet):** W1 = ny række under legacy-id efter start (breach); W2 = tvetydig ejer ved skrivning i telemetrivinduer efter start (breach). Rollback: `BRUD_skriv.json`, skrivning slukkes, læsning urørt, medmindre et læse-kriterium også er brudt (så slukkes begge, skrivning først). Arvede kriterier uændrede.
**Genoptagelsen (`genoptag3.py`):** kørsel 2 bevaret i `pilot/koersel2/`; ny T0-snapshot `t0.json`; negative kontroller før og efter bestået; kun `inbox_alias_laesning` tændt via `write_runtime_merged`, `runtime.json` 0600; kodeidentitet `dfe851988` på begge porte; åbne 327; deadline 24/12 23:00 (fail-safe uændret). Første tick (seq 1, 11:15): `ok`, 0 brud, 2 kendte grupper uden nye/voksende.
