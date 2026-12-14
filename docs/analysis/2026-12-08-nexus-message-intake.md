# Nexus message acceptance: provenance before execution

Implementation checkpoint for side-7871678ba6, based on main 1d2a7ec25.

The delegated-authority audits identified a second intake path: response-gate
acceptance created an inspect-mode task without structured intake, so the
existing legacy dispatch branch allowed it without a stored authorization.
The preceding owner-session check still applied. This was an admission and
provenance gap, not evidence of an external authentication bypass.

The default message creator now uses the same side-task intake mechanism as
proposal registration. The record carries the sender from the stored message,
its message/thread identifiers and content hash, and the selected owner session.
It is explicitly external data. An unavailable source, mismatched sender or
missing hash refuses task creation. Replay finding an unclassified legacy task
requires explicit migration; the old record is preserved without relabeling it.

Accepting responsibility does not authorize or start execution. The new task
has autonomy mode none, requires authorization and remains pending. Existing
owner acceptance or an existing covering session mandate may authorize it;
activation remains a separate existing control. Mission Control reads the
current dispatch decision for pending accepted tasks and displays awaiting
mandate when denied. A successful authorization does not claim a run started.

## Validation and limits

Five regression cases failed on the old implementation. The combined suite
passed 155 tests: response gate, Nexus collaboration, side-task mandate
integrity, session mandates and task continuation. Nine new cases cover real
message/task persistence, source refusal, legacy replay, owner authorization,
payload changes and real queue admission with revoked/expired/valid mandates.
The queue experiment uses a disposable counter after a successful claim, not
a model or a live tool effect. Forged owner text and urgent priority do not
create authority. The trusted owner-authorization helper continues to rely on
its caller supplying an authenticated role; this change does not redesign it.

No existing runtime task or grant is migrated. Newly accepted messages now need
an explicit existing authorization and activation path; a recorded response
obligation remains open while execution is blocked. Role templates, grant-chain
issuance/verification, scope intersection, concurrent revoke-versus-effect
fencing and credential-separated E2E are still unimplemented by this change.
No production effect or full delegated-authority acceptance is claimed.

Deployment must use deploy_efter_commit.sh and its idle guard. Rollback restores
the prior creator code but must not strip provenance or authorization gates
from already-created task records. Runtime evidence is recorded separately in
the live side task after deployment.
