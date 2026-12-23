# Backup-retention og tombstones ved restore (25/12-2026)

> **SÆRSKILT SIKKERHEDSSPOR — ÅBENT.** Restore-begrænsningen (en backup ældre end en tombstone genopretter slettede data uden fence) er IKKE løst og er ikke en del af alias-læsepiloten.
> Den må ikke glemmes: ejer = Bjørn; udløser = enhver restore, og enhver ny erasure-forespørgsel hvor backupkopier findes. Et backup-redesign er bevidst uden for scope.

**Ingen påstand om fuldstændig fysisk sletning.** Erasure (`erase_user`, hård) fjerner en brugers data fra den LEVENDE database og fencer mod
genskrivning. Så længe backupkopier eksisterer, findes de slettede data fysisk stadig i dem. Det følgende er målt/læst 25/12-2026 (read-only).

## Hvad der findes af kopier
| Kopi | Hvor | Retention (kilde) | Indeholder slettede data indtil |
|---|---|---|---|
| Daglig konsistent DB-backup | `~/.jarvis-v2/state/backups/jarvis-daglig-*.db` på CT105 | de **3** nyeste verificerede (`scripts/db_backup_daglig.py`, `--behold 3`, cron 03:17) | ca. 3 døgn |
| Proxmox `vzdump` af alle gæster | `backup-ext` (Toshiba 4 TB) | job `weekly-toshiba`, søndag 02:00, `prune-backups keep-weekly=4,keep-monthly=3` (`/etc/pve/jobs.cfg`) | op til ca. 3 måneder (ældste månedlige) |
| Arbejdsstations-spejl (CheifOne) | `/mnt/backup-ext/workstations/CheifOne/…` | `rsync -aHAX --delete` (`backup-cheifone.sh`) — spejl, ingen historik | til næste kørsel |
| Engangskopier fra migreringer | `~/jarvis-v2-backups/` (4,2 GB: `pre-convert-…`, `pre-encryption-…`, KEK) og `state/*.bak`/`backup_*.json` | **ingen rotation** (fra juni 2026 og frem) | **på ubestemt tid** — kræver manuel stillingtagen |

Erasure-svaret skal derfor sige «slettet fra den levende database; kopier roterer ud inden for ca. 3 måneder (daglige: 3 døgn)», aldrig «fysisk slettet».

## Tombstones ved restore
* **Genoprettelse EFTER en tombstone** (backup taget efter sletningen): triggerne (`erasure_inbox_items_{insert,update}_guard_v2`) og
  tabellerne (`user_erasure_jobs`, `user_erasure_aliases`) ligger i databasefilen og følger med; fencen er intakt (testet:
  `test_genoprettelse_fra_en_backup_efter_tombstone_bevarer_fencen`). Skemaoprettelse sikrer fencen igen og bagfylder det kanoniske id for
  tombstonede brugere der ingen frossen mængde har (`verified=0`).
* **Genoprettelse FØR en tombstone** (backup ældre end sletningen): den slettede brugers data, trigger og frosne mængde findes IKKE i kopien →
  dataene er tilbage og ingen fence. **Dette er en kendt og uløst begrænsning.** Procedure (manuel, ikke automatiseret): (1) FØR restore,
  eksportér `user_erasure_aliases`, `user_erasure_jobs` og id'erne på tombstonede `users` fra den levende database; (2) restore; (3) gentag
  tombstone + frossen mængde + `erase_user(hård)` for hver eksporteret bruger FØR nogen producent/læser genstartes; (4) bekræft at
  `inbox_items` ikke har rækker under de frosne id'er. Uden trin 1 kan en sletning ikke bevises efter restore.
* Frigivne aliaser (`frigiv_alias`) skal eksporteres sammen med ledgeren, ellers fences de igen efter restore (fail-closed, ikke farligt).

## Hvad der ikke er gjort
Ingen automatisk ledger-eksport/-import, ingen backup-rewrite, ingen oprydning af `~/jarvis-v2-backups`. Beslutningerne hører til ejeren.
