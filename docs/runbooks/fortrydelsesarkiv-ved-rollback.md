# Fortrydelsesarkivet ved rollback til e8249cab8

**Driftsbeslutning for side-2b36f34d6e**
Ved rollback til `e8249cab8` skal driftsansvarlig sikre særskilt oprydning,
hvis der er rækker i `deletion_undo_archive`. De oprindelige frister gælder
fortsat. En rollback forlænger dem ikke.

## Hvad ændrer sig?

I `2aff2db75` har en kopi sin egen `expires_at` syv dage efter arkivering.
Ved arkivering og gendannelse fjerner `deletion_undo.purge_expired` udløbne
kopier. Den almindelige oprydning i `core/services/retention.py` kører højst
én gang i døgnet og kan derfor fjerne kopier senere end selve fristen.

I `e8249cab8` mangler både arkivmodulet og kaldet fra oprydningen. Den
eksisterende tabel kan stadig ligge i databasen. Selv en tvungen kørsel af
den gamle oprydning lader de udløbne kopier ligge. Ny arkivering og
gendannelse gennem arkivmodulet er også utilgængelige i denne version.

## Før og under rollback

1. Kontrollér revision og database. Åbn databasen skrivebeskyttet. Kontrollér
   først, om tabellen findes. Hvis den mangler, er der intet arkiv at rydde.
   Ellers registrér antal, frist og tidspunkt i UTC uden at læse indhold.

   ```sql
   SELECT COUNT(*) AS antal, MIN(expires_at) AS foerste_frist,
          COUNT(CASE WHEN expires_at <= strftime('%Y-%m-%dT%H:%M:%S+00:00','now')
                     THEN 1 END) AS udloebne
   FROM deletion_undo_archive;
   ```

2. Hvis der er rækker, så udpeg en driftsansvarlig og planlæg kontrol ved
   den første frist. Behandl allerede udløbne kopier med det samme.
   Foretræk en revision med arkivoprydning. Hvis den ældre revision er nødvendig,
   brug en separat, godkendt vedligeholdelseskørsel fra en arkivkompatibel
   revision. Bekræft først sti og skema. Brug kun
   `core.services.deletion_undo.purge_expired(conn)` med det aktuelle UTC-ur
   i en kort transaktion. Kontrollér antal før commit. Ved afvigelser, rul
   transaktionen tilbage og meld det til ejeren.
3. Mål igen efter commit. Kontrollér at ingen friske rækker er forsvundet,
   og at ingen udløbne er tilbage. Registrér revision, tidspunkt, antal
   fjernet og næste frist. Gentag ved næste frist så længe rollback varer.
   Hvis særskilt oprydning er blokeret, eskalér til ejeren før fristen.
4. Ved tilbagevenden til arkivkompatibel kode, kontrollér restancer straks.
   Den ældre oprydning kan have opdateret `retention_sweep_last_run`, så
   næste automatiske kontrol kan blive udsat. Bekræft efterfølgende at
   oprydningen igen rapporterer `deletion_undo_archive`.

## Lokal efterprøvning 27. december 2026

En isoleret prøve med oprydningsmodulet fra `e8249cab8` og syntetisk database
på `2aff2db75` bevarede både en kopi ved udløbsgrænsen og en frisk kontrolkopi.
`purge_expired` fra `2aff2db75` fjernede præcis den første og fjernede nul
ved gentagelse. Kontrolkopien var uændret. Prøven dækkede modulerne i
isolation. Der blev ikke foretaget rollback eller oprydning i produktion.
