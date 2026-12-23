# Erasure og `inbox_items.bruger_id` — undersøgelse og rettelse (24-25/12-2026)

**Status 25/12: IMPLEMENTERET** i `user_erasure_jobs` (tabel `user_erasure_aliases`, trigger-fence `erasure_inbox_items_{insert,update}_guard`, sletning kun på eksakte frosne id'er) og `data_erasure` (aliasmængden frosses før tombstone). Tests: `tests/test_inbox_erasure.py` (7; 7 af 7 mutationer dræbt). Udestår: backups (rotation), `scheduled_tasks.inbox_kilde_id`-pegepinde (ryddes af `user_id`-sweepet), og at «bjorn»-rækkerne (43) ikke er et alias og aldrig slettes af en brugers erasure.

## Fund
1. **`inbox_items` rammes af ingen del af erasure-kæden.** `data_erasure._user_id_tables` sweeper kun tabeller med kolonnen `user_id`;
   `inbox_items` hedder `bruger_id`. `account_data_controls.delete_all` (sessions/senses/brain/identity) og
   `user_erasure_jobs.cleanup_explicit_owner_rows` (kun `sensory_memories`, `private_brain_records` + migrationsloggen) nævner den ikke.
   Hård sletning af en bruger efterlader altså hele vedkommendes indbakke (beskrivelser, `output_sti`, bindinger, session-id'er).
2. **Selv en korrekt sletning på kanonisk id ville ikke nå alle rækker.** Produktion (read-only, 24/12): 6 brugere, 0 tombstonede, ingen
   `user_erasure_jobs`; `inbox_items` = 144 rækker under kanoniske aktive id'er, **4.168 under id'er der ikke findes i `users`**
   (4.123 + 1 + 1 Discord-id'er og 43 under workspace-navnet «bjorn»). Det gælder altså også for ejeren: kanonisk id dækker 137-144 rækker,
   legacy-id'et 4.123. Et alias-blindt delete efterlader det meste.
3. **Workspace-navne er ikke identitet.** De 43 «bjorn»-rækker kan ikke knyttes til en bruger af et verificeret alias; en sletning på navn
   (`WHERE bruger_id = 'bjorn'`) ville ramme ejerens data uanset hvem der slettes og er forbudt.
4. **Aliaslisten kan ikke beregnes efter tombstone.** `resolve_canonical_identity`/`canonical_identity_aliases` returnerer intet for en
   slettet bruger (`deleted_at`) og kræver DEK'en, som erasure fjerner. Aliaserne SKAL derfor frosses FØR tombstone.
5. **Samtidige producenter:** erasure-kæden har en trigger-fence (INSERT/UPDATE mod `user_id` i en blokeret `user_erasure_jobs`) for de to
   eksplicitte lagre. Den findes ikke for `inbox_items`; en producent kan skrive en ny række mellem sletning og commit/retry.
6. **Backups** (rsync til Proxmox, `/mnt/backup-ext`) holder kopier indtil rotation; sletning når kun den levende database.

## Anbefalet design (til review før implementering)
* **Frys aliasmængden før tombstone.** `block_for_unknown_keys` (eller et nyt trin umiddelbart før den) gemmer
  `{kanonisk id} ∪ verificerede aliaser` i en ny kolonne/tabel på `user_erasure_jobs` — fra `inbox_identity.verificerede_aliaser` (fersk, to-vejs).
  Kan aliaserne ikke afgøres (resolverfejl): jobbet bliver `blocked` med grund `alias_set_unknown`; **intet** slettes på gæt.
* **Slet kun på EKSAKT id i den frosne mængde** (`bruger_id IN (?,…)`), aldrig LIKE, aldrig workspace-navn, aldrig «alle uden ejer».
  Workspace-navnerækker (43) slettes aldrig af en brugers erasure; de afgøres separat (de er ikke et verificeret alias).
* **Samme `BEGIN IMMEDIATE`-transaktion og savepoint som de øvrige lag**, i `cleanup_explicit_owner_rows`; fejl ruller alle lag tilbage; retry er
  idempotent (0 ved genkørsel).
* **Fence mod samtidige producenter:** en `BEFORE INSERT/UPDATE`-trigger på `inbox_items` der afviser når `NEW.bruger_id` er i en blokeret jobs
  frosne mængde (samme mønster som `erasure_*_guard`); producenternes fejl er typede (`db_inbox` returnerer allerede `status:"fejl"`).
  Alternativ uden trigger: `opret_eller_hent` slår `account_blocked(canonical)` op — dyrere og ikke atomart; triggeren foretrækkes.
* **Andre ejeres data:** testen skal vise at rækker for en anden bruger, for et andet workspace-navn og for et alias der kun ligner (præfiks) overlever.
* **Referencer:** `scheduled_tasks.inbox_kilde_id`/`recurring_tasks.inbox_on_complete` peger på `kilde_id`, ikke række-id; de slettes
  med brugerens øvrige data (`user_id`-sweep) men må ikke efterlade en pegepind på en slettet post (verificeres i testen).
* **Backups:** dokumentér at rotation er den eneste sletning i kopierne (retention-vindue angives i erasure-svaret); ingen aktiv backup-rewrite.
* **Migrationsloggen** slettes allerede i samme transaktion (4bc38d75a).

## Hvorfor det var et særskilt spor
Ændringen rører erasure-kædens kerne (tombstone, DEK, trigger-fence), kræver en skemaændring på `user_erasure_jobs` og et tilbagerullelig
deploy, og skal reviewes af sikkerhedsmæssigt eget spor. Den hænger ikke sammen med trin 1b's flag; den bør gennemføres FØR
migrerings-apply, så migreringen ikke flytter rækker ind under et id som erasure endnu ikke kan finde.

## Test-skitse (negative først)
tombstonet ejer → rækker under kanonisk + frosset alias væk, andre ejere urørt; alias tilbagekaldt efter frysning → stadig slettet (frosset); ukendt aliasmængde
→ intet slettet + `blocked`; «bjorn» og præfiks-lignende id'er → urørt; samtidig producent efter tombstone → afvist af fence; retry → 0; fejl midtvejs → alt rullet tilbage.
