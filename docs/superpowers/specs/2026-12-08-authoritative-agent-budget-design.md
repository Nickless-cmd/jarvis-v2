# Autoritativt agentbudget med atomisk reservation

## Intent

En agentdispatch må kun bruge et budget, som runtime kan bevise findes. Et modelleveret `budget_tokens` er en anmodning; det er hverken en tildeling eller dokumentation for ubegrænsede ressourcer. Målet er især at gøre nul resterende tokens forskelligt fra ukendt og eksplicit autoriseret ubegrænset.

## Constraints

- Byg oven på `agent_registry`, `agent_assignment_mandates` og execution-budget-ledgeren; opret ikke en konkurrerende sandhed.
- En reservation skal ske under én SQLite `BEGIN IMMEDIATE`, og samme forbindelse skal bruges gennem hele transaktionen.
- Budgetbeslutningen skal være synlig før dispatch og følge assignmentets eksisterende `budget_json`-lineage.
- Rollens målte default er et udgangspunkt. Kun `role_ceiling` er rollens loft.
- Reservation frigives ved afvist dispatch og afregnes med faktisk tokenforbrug ved terminalt assignment.

## Approaches

1. **Udvid execution-budget-domænet (valgt).** En fokuseret `agent_budget`-service læser forælderens `agent_registry`-tildeling og -forbrug, gemmer eksplicit run-autorisation på `execution_budget_runs` og holder identitetsbaserede agentreservationer i en execution-budget-tabel. Det genbruger de eksisterende sandheder og giver en lille, testbar transaktionsgrænse.
2. Beregn restbudget fra assignments og mandater alene. Det kan måle aktive tildelinger, men kan ikke atomisk reservere før et assignment findes; to samtidige dispatches kan derfor overbooke.
3. Behold `parent_remaining: int`. Det kan ikke repræsentere ukendt, opbrugt og ubegrænset uden dobbeltbetydning og kan stadig leveres af en ikke-autoritativ kalder.

## Design

`BudgetState` skelner `allocated`, `exhausted`, `unknown` og `unlimited`. `BudgetSnapshot` bærer separat autoritativ tildeling, eget og afregnet forbrug, aktive reservationer, resterende tokens og om ubegrænset er eksplicit autoriseret. En positiv `agent_registry.budget_tokens` er en begrænset tildeling; nul uden en run-autorisation er ukendt. Root-adapteren må kun autorisere et ukendt run via den autentificerede owner-principal og gemmer denne provenance; den kan aldrig overskrive en endelig eller opbrugt tildeling. Child-agenter kan kun delegere deres målte restbudget.

Facaden udleder først rolleønsket og `role_ceiling`. Ved `execute`, teammedlemmer og council-syntese reserveres den effektive tildeling atomisk med idempotency key som reservationsidentitet. Ukendt og opbrugt giver et typed afslag før `dispatch_agent`; autoriseret ubegrænset tillader rollebegrænset reservation. Beslutningen logges før dispatch og persisteres via den eksisterende `budget_decision`-kæde. Et afvist dispatch frigiver kun den aktuelle kalders nye, ubundne reservation; idempotente replays frigiver aldrig originalens aktive plads. Accepterede reservationer bindes i assignmentets egen admission-transaktion, og admission fejler hvis reservationen ikke længere er aktiv. Kun ubundne crash-rester kan udløbe. Terminaltransaktionen finder reservationen i assignmentets `budget_json` eller binding og afregner barnets assignment-relative `tokens_burned` på samme DB-forbindelse. Ved cancel af et allerede startet run forbliver hele reservationen bundet, indtil workerens sene tokenmåling er rekoncilieret.

## Non-goals

- Ændring af LLM-udbydernes tokenmåling.
- Nye rolledefaults eller nye model-routingregler.
- Automatisk ubegrænset fallback, når en budgetkilde mangler.
