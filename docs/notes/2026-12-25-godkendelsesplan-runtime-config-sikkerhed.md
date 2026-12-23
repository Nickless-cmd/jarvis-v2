# Godkendelsesplan: runtime-config-sikkerhed — deployment, filrettigheder, backupbeskyttelse (FORSLAG; intet af det nedenfor er udført)

Forudsætninger: koden ligger i `main` (`1c44b4a64` + rev. 2 nedenfor), er testet (se `2026-12-25-sikkerhedsspor-runtime-config-skriveren.md`) og er IKKE deployet. Piloten (alias-læsning) kører
uændret på `713a9ca9c`; **ingen af trinnene må røre piloten før dens slutrapport (24/12 kl. ~09:35) og en særskilt beslutning.** Hvert trin kræver Bjørns eksplicitte godkendelse. Ingen automatisk nøglerotation.

## A. Deployment af den centrale skriver (kode)
**Hvad ændres i adfærd** (det Bjørn godkender): `write_runtime_merged` nægter at skrive til en tom/whitespace/ulæselig `runtime.json` (før: tavst `{}`/overskrivning); afbryder hvis backup ikke kan
laves/verificeres (før: fortsatte uden); afviser en update der ligner et helt dokument (≥ 20 nøgler og ≥ halvdelen af filen); fsync af fil og mappe; lås + unikt tmp-navn; 0600 fra start; auditlinje pr.
skrivning (nøglenavne). `keyring_store`/`jarvisx_auth`/`bootstrap`/`setup_google_calendar` bruger den centrale skriver; test-/worktree-processer kan ikke skrive i produktionens config; OS-nøglering afvises i test.
**Tidspunkt:** efter pilotens slutrapport og kun via `deploy_efter_commit.sh` (defer til idle, begge enheder verificeret). **Før:** (1) `runtime.json` er gyldig og ikke tom (`python -c "json.load"`),
(2) backup af filen i pilotmappen, (3) vagten er enten udløbet eller flaget bevidst slukket. **Efter:** begge `/health` = SHA; en kontrolskrivning af ét ufarligt flag via `write_runtime_merged` giver mode 0600,
en verificeret `autobackup`, én auditlinje; `.runtime.json.lock` findes 0600. **Rollback:** deploy forrige SHA (ingen datamigrering; den nye lås-fil er harmløs).
**Kendt risiko at acceptere:** et fail-closed afslag (tom fil / backup-fejl / stale payload) gør en kaldende funktion til en fejl i stedet for en tavs skrivning — kaldere der sluger undtagelsen (fx `central_governance._write_settings`) mister skrivningen uden synlig effekt (logges nu kun).

## B. Filrettigheder (særskilt godkendelse; ændrer ingen indhold)
Snapshot af nuværende modes gemmes først (`stat -c "%a %n"` → pilotmappen) så alt kan rulles tilbage med `chmod`.
| Gruppe | Antal | Forslag |
|---|---|---|
| `config/runtime.json*` med mode ≠ 0600 (autobackup/bak/backup/pre-*) | 16 (15 med hemmelige nøgler) | `chmod 600` |
| Øvrige filer i `config/` med mode ≠ 0600 (bl.a. `api_keys.backup.json`, `provider_auth_config.json`, `provider_router.json*`, `council_models*.json`) | 44 | `chmod 600` efter gennemgang af hvem der læser dem (alle tjenester kører som `bs` → ingen læser berøres) |
| `state/anthropic_api_keys.json`, `state/jarvisx_tokens.json` | 2 | `chmod 600` |
| `~/jarvis-v2-backups/` (mappe 0775; 10 filer: 1×600, 4×644, 5×664, heraf et KEK-backup 0600) | 10 + mappen | filer 0600, mappen 0700 |
| `config/` 0775 → 0700; `~/.jarvis-v2` 0775 → 0750 | 2 mapper | efter test af at begge tjenester + cron-jobs + vagten stadig kan læse/skrive (alle kører som `bs`) |
| Systemd `UMask=0022` på `jarvis-api`/`jarvis-runtime` | 2 enheder | drop-in `UMask=0077` — kræver genstart; ny fil fra tjenesterne bliver 0600 i stedet for 0644. Kun sammen med trin A og en idle-genstart |
**Effektiv eksponering i dag (målt):** ingen anden lokal identitet kan læse filerne (`/home/bs` er 0750, gruppen `bs` har ét medlem, ingen ACL). Trinnet er derfor defense-in-depth, ikke afhjælpning af en bekræftet læsning.
**Verifikation efter:** `find … ! -perm 600` = 0 for de godkendte grupper; begge tjenester sundt; vagten/heartbeat uændret; ingen `Permission denied` i journalen.

## C. Backupbeskyttelse (særskilt godkendelse; ingen sletning uden eksplicit ja)
* **Daglige DB-backups** (`state/backups`, mappe 0700, 3 stk) — allerede beskyttede af mappen; ingen ændring.
* **vzdump** (Proxmox, værtens root; keep-weekly 4 / monthly 3) og rsync-spejl: kopierer filerne med deres rettigheder til en betroet vært; ændres ikke her. Restore-begrænsningen for tombstones er et eget spor
  (`2026-12-25-backup-retention-og-tombstones.md`).
* **Gamle `autobackup`-filer med løse rettigheder (9):** KUN `chmod 600` (trin B). Sletning foreslås ikke, da de er recovery-punkter; rotationen (10 stk) fjerner dem af sig selv efterhånden.
* **`~/jarvis-v2-backups/` (4,2 GB, uden rotation siden juni):** foreslå en gennemgang af om pre-encryption/-convert-kopierne stadig skal findes — beslutning hos Bjørn, ingen sletning foreslået her.

## D. Nøglerotation — IKKE foreslået
Der er ingen evidens for eksponering ud over `bs`/root: ingen anden identitet har kunnet læse filerne, ingen kopi er forladt værten via de løse filer, og de løse filer har været læsbare for gruppen/andre kun
på filsystemniveau bag en lukket hjemmemappe. **Rotation anbefales derfor ikke på nuværende evidens.** Den bør kun overvejes, hvis nogen af følgende dokumenteres: (a) en anden lokal identitet/ACL/bind-mount gav
adgang; (b) en fil med nøgler er forladt værten uden for den betroede backupvej (mail, ticket, chat, git, artefakt); (c) en logfil/auditlinje har indeholdt en værdi (de nye auditlinjer gør det ikke); (d) en nøgle
er brugt fra en uventet kilde (udbyderens log). Rotation sker så pr. nøgle med et eksplicit mandat og en rollback-plan (udbyderkonsol); jeg roterer aldrig automatisk.
