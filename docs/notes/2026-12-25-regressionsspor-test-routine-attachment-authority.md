# Separat regressionsspor: 45 fejl i `tests/test_routine_attachment_authority.py` (25/12-2026)

Status: **registreret, ikke rettet.** Hører IKKE til Intelligent UI-sporet og rettes ikke bredt som en del af det.

## Facts
* 45 af 53 tests fejler; de 8 øvrige består. Alle 45 fejler med den samme undtagelse:
  `core.services.routine_authorization.RoutineForbidden: user routines must execute via canonical inbox admission` (kastet i `core/services/routine_runner.py:723`, `run_one`).
* Fejlene er **ældre end identitetsarbejdet 25/12**: samme 45 fejl på `78f2da423` (før trin 1) og `bdc7222bf`.
* Årsag (hypotese med spor): `run_one` kræver nu `allow_user_private=True` for `access_scope == user_private` (kun `routine_dispatch._route_user_background` sætter den, efter ejerskabs- og `Action.RUN`-tjek). Kravet kom med `4352c412e` («feat(inbox): unified inbox og session-routing rev3», 21/12). Testfilen blev sidst rørt `c0efdb051` (15/12) og kalder runneren direkte uden dispatch-vejen.
* Mulige udfald: (a) testene er forældede i forhold til den nye admission-kontrakt (opdatér dem til at gå via dispatch eller sætte `allow_user_private`), eller (b) en reel regression i en af de tre øvrige veje (3 tests fejler med «Regex pattern did not match» — en ANDEN fejlform, skal undersøges for sig).

## Afgrænsning
* Ingen ændring af `routine_runner`, `routine_authorization` eller testene i dette spor endnu.
* Første skridt: bisect på `4352c412e`, klassificér de 45 (ens fejl) og de 3 afvigende separat, afgør (a)/(b), foreslå minimal rettelse til godkendelse.
