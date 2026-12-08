# Execution Receipt and Reconciliation Design

## Intent

Execution-ledgerens `call_id` skal kunne forbindes med den eksisterende, durable
`tool.completed`-event, så reconciliation kan kontrollere provenance uden at
opfinde et parallelt receipt-system. Formålet er at forhindre, at en receipt fra
et andet kald eller en anden logisk operation åbner replay af en mulig mutation.

## Goals and constraints

- `tool.completed` bærer runtime-ejet call-, operation- og autoritetskontekst.
- `execution_budget` slår receipts op i den eksisterende `events`-tabel og
  validerer både `call_id` og `operation_key`.
- En verifier-operation må kun afklare en tidligere operation via en eksplicit
  reference og kompatibel owner/workspace/target/mandat.
- En completed-event beviser runtime-afslutning, ikke i sig selv ekstern effekt.
- `confirmed_absent`, `confirmed_applied`, `confirmed_partial`, `compensated`
  og `unknown_outcome` bevarer hver sin settlement/replay-semantik.
- Ingen ny receipt-tabel eller separat receipt-service.

## Approaches

1. **Eksisterende event-kilde + validering (valgt).** Udvid den eksisterende
   payload-builder og valider eventens binding i budgetlaget. Det holder én
   durable kilde og gør provenance efterprøvbar.
2. **Ledger-rækken som receipt.** Billigere, men opfylder ikke kravet om opslag
   i event-kilden og kan ikke bevise, at completed-eventen tilhører kaldet.
3. **Ny receipt-tabel.** Kunne give et specialiseret skema, men skaber dual
   truth og er udtrykkeligt uden for opgaven.

## Design

Visible- og PTC-produktionsvejene stempler den allerede beregnede
operationskontekst som runtime-metadata før simple-tools gatewayen. Den
eksisterende `byg_completed_payload` løfter felterne til eventroden.

Budgetlaget tilbyder et læse-API, der finder én `tool.completed` på den eksakte
binding og afviser manglende, tvetydige eller modstridende events. Receiptens
status/resultat må ikke automatisk oversættes til en ekstern effekt. Når en
separat verifier bruges, navngiver evidensen både verifierens call- og
operation-id; budgetlaget kontrollerer dens event-receipt og at verifieren er
autoriseret i samme owner/workspace/target/mandat som måloperationen.

`compensated` kræver desuden en selvstændig policy-reference. Legacy
`confirmed` bevares kun konservativt som eksisterende, replay-blokerende
tilstand; nye produktionsveje producerer de præcise labels.

## Non-goals

- At udlede ekstern virkning af en generisk `status=ok`.
- At introducere en automatisk reconciler eller en ny receipt-store.
- At ændre værktøjernes domænespecifikke verifikationslogik.
