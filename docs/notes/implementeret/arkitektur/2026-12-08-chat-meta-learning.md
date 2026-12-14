# Handlingsbare adfærdshypoteser i Chat

Status: implementeret

## Problem

Meta-learning viste et statement uden at skelne mellem Jarvis' handlinger og
en models forudsigelsesfejl. Der var ingen type, der kunne bære denne skelnen.

## Beslutning

Date: 2026-12-08. Owner: meta_learning_retrospective / prompt_meta_learning.
Classification: **same-version**. To valgfrie felter i eksisterende
`learning_memos.hypothesis_candidates_json`: `subject` (jarvis_behavior,
model_prediction eller unknown) og `correction` (tekst, højst 300 tegn).
Ingen SQL-migration eller ny state-fil. Den eksisterende ugentlige producent
bedes levere felterne i samme kald; ingen ekstra inference startes.

Slim Chat viser kun klassificeret adfærd med både observation og konkret
mulig rettelse. Registreret statement/observation skal matche kilde-memoet;
en senere ændring må ikke stiltiende omklassificere en anden hypotese.
Op til de seneste 100 aktive poster undersøges, højst tre vises. Hypoteserne
mærkes som ubekræftede og giver ingen mandat eller autoritet.

`prompt_chat/meta_learning=true` eller master OFF genindsætter legacy-visningen.
Code, heartbeat og agent-visninger bruger fortsat samme legacy-producent.
Deres prompt-buildere ændres ikke. Den interne ugentlige memo-instruks får
de to metadatafelter; det er en ændring af producenten, ikke et nyt job.

## Overvejede alternativer

Nøgleordsfiltre på "model" eller "jeg" kan ikke bevise emnet. Et ekstra
klassifikationskald ved hver Chat-tur ville skabe nye udgifter og ventetid.
Historiske poster omklassificeres derfor ikke automatisk.

## Konsekvenser

Gamle memoer uden felterne læses fortsat og kan registreres/testes som før;
de vises i legacy, men ikke i slim Chat. Ingen historik slettes eller omskrives.
Gamle læsere ignorerer de nye JSON-felter. Klassifikationen er modelproduceret
og kan være forkert; tests beviser datakontrakten, ikke semantisk korrekthed
for fremtidige memoer. Live indholdsaccept mangler stadig.

En regressionstest fandt desuden at en tom Observation kunne opsluge næste
markdown-felt. Parseren er nu linjeafgrænset; tomme felter forbliver tomme.
Tests går gennem rigtig parser, SQLite, registrering og Chat-projektion,
inklusive afvisning af ukendte typer, manglende handling og ændret kilde.
