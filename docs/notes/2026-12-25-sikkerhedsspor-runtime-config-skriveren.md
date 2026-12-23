# Sikkerhedsspor: runtime-config-skriveren (`runtime.json`) — fund, rodårsag, rettelse (25/12-2026)

Status: **kode rettet og testet i repoet; IKKE deployet** (piloten kører på `713a9ca9c`; ingen ændring af deployment, ingen rotation af nøgler, ingen oprydning
i backups uden særskilt godkendelse). Ingen nøgler eller værdier er gengivet her.

## Fundet
Da piloten blev genoptaget, skrev husets egen `write_runtime_merged` en `runtime.json` og en `autobackup` med **0664** — filen var 0600. `runtime.json` indeholder
61 nøgler med hemmelige værdier (kun antal målt, ingen værdier læst ud).

## Rodårsag (kode)
| # | Skriver | Problem |
|---|---|---|
| 1 | `runtime_json_io.write_runtime_merged` | tmp-fil og backup oprettet med `write_text`/`write_bytes` → **umask bestemmer rettighederne**; `os.replace` giver den nye fil tmp-filens mode, så HVER skrivning løsnede en 0600-fil. Fast tmp-navn `runtime.json.tmp`. Ingen lås (læs-flet-skriv). Ulæselig fil → stiltiende `{}` → kunne slette alle nøgler |
| 2 | `keyring_store._get_or_create_kek` | læs-hele-filen → skriv-hele-filen; **samme faste tmp-navn**; `write_text` (umask) og først derefter `chmod 0600` (vindue); to processer der genererer samtidig → sidste KEK vinder → data krypteret med en tabt nøgle |
| 3 | `jarvisx_auth._save_settings` | samme faste tmp-navn, umask-mode, ingen chmod, skriver et STALE hele-dokument (kan slette samtidige ændringer); samme generérings-race for auth-secret |
| 4 | `bootstrap.ensure_settings_file` | `write_text` (umask) |
| 5 | `scripts/setup_google_calendar.py` | læs-hele-filen → `write_text` (umask), ikke atomisk, stale overskrivning |
| 6 | `secrets.ensure_runtime_file_perms` | strammer kun HOVEDfilen, kun én gang pr. proces, aldrig backups (afhjælper, men ikke årsagen) |
| – | `scripts/flade_degradering.py` | skriver kun i en ISOLERET test-home (ikke produktion) — uændret |
Umask: interaktiv shell 0002 → 0664; systemd-enhederne `UMask=0022` → 0644. De tre skrivere (1–3) delte tmp-navnet, så en skriver kunne omdøbe en andens halvskrevne fil.

## Rettelse (minimal, central — `core/runtime/runtime_json_io.py`)
* Alt (fil, tmp, backup, låsefil) oprettes **0600 fra første øjeblik** (`mkstemp`/`O_CREAT|O_EXCL, 0o600`), ikke chmod bagefter; en eksisterende løs fil strammes ved næste skrivning.
* **Unikt tmp-navn**; fejl midt i skrivningen efterlader hverken tmp eller ændret fil; backup overskriver aldrig en eksisterende (suffiks).
* **`flock`** om læs-flet-skriv (cross-process); `set_if_absent` til engangsgenerering (KEK, auth-secret) — samtidige processer ender med SAMME værdi.
* Ulæselig/ikke-objekt-fil **nægtes overskrevet** (`RuntimeJsonUlaeselig`) i stedet for at blive til `{}`.
* **Auditspor** pr. skrivning: nøglenavne (aldrig værdier), pid, proces, kalder.
* `keyring_store`, `jarvisx_auth`, `bootstrap` og `setup_google_calendar` bruger nu den centrale skriver.
Begrænsning: låsen binder kun skrivere der bruger modulet; en skriver der omgår det (manuel redigering, eget script) er stadig uden for beskyttelsen.

## Tests (`tests/test_runtime_json_io.py (+ tests/test_bootstrap.py)`, 18) og mutationer
0600 uanset umask (0000/0002/0022/0077) for fil, lås og backups · 0600 med ALLE chmod-veje slået fra (bevis for «fra første øjeblik») · unik tmp, ingen rester · ingen ændring ved fejl ·
ulæselig fil nægtes · to backups samme sekund · 6 processer × 15 samtidige skrivninger → 0 tabte opdateringer · 8 processer genererer samme nøgle → én værdi · audit uden værdier ·
KEK/auth-secret/bootstrap/stale `_save_settings`. **8 af 8 mutationer dræbt** (ingen lås, fast tmp, tmp med umask, backup med umask, ulæselig→`{}`, `set_if_absent` overskriver, audit med værdier, lås-fil med umask).

## Faktisk eksponering på CT105 (målt, read-only)
* `/home/bs` er **0750 bs:bs**, `~/.jarvis-v2` og `config/` 0775 bs:bs; ingen ACL-markør (`getfacl` findes ikke; `ls -l` viser intet `+`). Gruppen `bs` har ét medlem (`bs`).
  Øvrige login-identiteter: `root`, `tunnel-client`/`nobody` (nologin). De sidste to kan ikke traversere `/home/bs` (ingen x for «other») → **ingen anden lokal identitet kan i dag læse en løs fil**.
* Eksponering består i: alle processer der kører som `bs` (begge tjenester, agent-/bash-værktøjer), `root`/sudo (kun `bs`), og kopier (vzdump af hele containeren, rsync) hvor filrettighederne følger med men værten er betroet.
* **65** `runtime.json*`-filer: 49 × 0600, **6 × 0644, 10 × 0664** (15 af de 16 indeholder hemmelige nøgler med værdi; ét er uden). De 9 `autobackup`-filer med løse rettigheder er skabt af skriver 1.
* Tilgrænsende fund (IKKE rørt): i `config/`/`auth/` har 20 filer 0664 og 8 filer 0644 (bl.a. `api_keys.backup.json`, `provider_auth_config.json`, `provider_router.json*`). Samme vurdering af eksponering; kræver særskilt beslutning.

## Auditspor omkring flagslukningen 23/12 09:17:25 — og en RETTELSE af min tidligere rapport
Der fandtes **intet** auditspor for runtime.json-skrivninger (ingen autobackup, ingen logning, ingen auditd/inotify). Jeg rapporterede først at slukningen var «ekstern/uforklaret» og at mine tests ikke var årsagen.
**Det var forkert.** Rekonstruktion: filens format (`json.dumps(indent=2, ensure_ascii=False)`, ingen afsluttende newline, 0600, ingen backup) matcher præcist pilotvagtens rev. 1 `sluk_flag`
— ikke husets skriver (der giver `sort_keys`, afsluttende newline og backup). Jeg kørte en debug-kørsel af `vagt_test.py` for test E2 uden `VAGT_UNDER_TEST`; den kørte derfor den DEPLOYEDE rev. 1,
som kun respekterede `VAGT_RUNTIME_JSON` (ikke `JARVIS_HOME`), så den skrev til den ÆGTE `runtime.json`; test E2 fremkalder med vilje et brud på kriterium 1 (langsom `VAGT_PY`) → rev. 1 slukkede flaget.
Bekræftet ved gentagelse på en KOPI: rev. 1 + langsom `VAGT_PY` → `SLUKKET_VED_BRUD`, kriterium 1, flag `null`. Slukningen var altså selvforskyldt af min testkørsel, ikke en ekstern aktør.
Rev. 2 læser/skriver gennem husets config (`JARVIS_HOME`) og logger nøgleændringer pr. tick; testkørsler isoleres nu eksplicit.

## Ikke gjort (kræver særskilt godkendelse)
Deploy af rettelsen · `chmod 600` af de 15 løse filer (+ de 28 tilgrænsende) · sletning/rotation af backups · rotation af nøgler · `UMask=0077` på tjenesterne · `config/` til 0700.
