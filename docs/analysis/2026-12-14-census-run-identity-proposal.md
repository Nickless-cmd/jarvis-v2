# Forslag: bind census til beskedens run-id

Sideopgave `side-ac1ff63ed7` beder om et source-edit-forslag, ikke en direkte
ændring af census eller dens `escaped`-kontrakt.

## Måling

Læsning af CT105's database den 14. december 2026 kl. 20:23 UTC, for assistant-
beskeder i workspace `bjorn` og de foregående 168 timer:

| Observation | Antal |
|---|---:|
| Assistant-beskeder | 1.044 |
| Ingen tidsmæssig kandidat i samme session | 54 |
| Præcis én kandidat | 990 |
| Flere tidsmæssige kandidater | 0 |
| Beskeder med et ikke-tomt `run_id` | 3 |
| Af disse: match på run-id og session i `visible_runs` | 0 |

Kandidaterne er målt med census' nuværende betingelse: samme session og
beskedtid mellem `visible_runs.started_at` og `finished_at`. Målingen beviser
ikke run-identitet; åbne runs uden sluttid falder også uden for betingelsen.
De tre ikke-tomme id'er tilhører rutinesessioner og findes ikke i
`visible_runs`. Kolonnen og optagelse via run-context findes allerede i kode og
live-skema; historiske beskeder er ikke dermed blevet tilbagefyldt.

## Foreslået ændring

1. Identificér først producenternes run-id-navnerum: den synlige kørsel,
   rutiner og eventuelle wrapper-runs kan have forskellige id'er. Tilføj kun
   en eksplicit forbindelse, hvor runtime allerede kan dokumentere den.
2. Lad census bruge et ikke-tomt besked-run-id med præcist match på både
   `visible_runs.run_id` og session. Bind model og run-start til samme række.
   Afvis et id, som ikke matcher sessionen; gæt ikke ud fra tidspunktet.
3. Behold gamle beskeder og opdel tællerne i præcist matchede og ukendte.
   Rapporter dækning og årsager til ukendt separat; kald ikke et historisk
   tidsmatch et præcist run-match. Bevar den eksisterende tidsbaserede måling
   under et tydeligt adskilt navn, hvis den fortsat er nyttig.
4. Bind tool-beskeder til samme dokumenterede run før de bruges som bevis.
   Et værktøjskald beviser ikke alene, at løftet blev opfyldt.
5. Bevar `escaped=None` og `sources_consistent=False`; hverken et nyt felt
   eller dette forslag ændrer ejerens eksisterende kontrakt.

Tests skal omfatte overlappende runs i samme session, samme run-id i forkert
session, et rutine-id uden synlig kørsel, manglende historisk id og et tool-kald
fra en anden kørsel. Kontrollér også de faktiske skriveveje for synlige svar,
inklusive projection og recovery, så test af en syntetisk context alene ikke
forveksles med dækning i drift. Efter deploy måles andelen med dokumenteret
run-identitet over et nyt tidsvindue uden at genfortolke historiske rækker.
