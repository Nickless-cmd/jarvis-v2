# Connecting the first external ChatGPT client to Nexus

Status: **prepared, not exposed.** No external network exposure exists today.
The procedure below is what to execute when Bjørn gives separate approval.

## 1. Network boundary — the part that does not exist yet

Today the MCP surface listens on `127.0.0.1:8080`, mounted at `/mcp`. That is
loopback only: a client outside the container cannot reach it at all.

There are three ways to reach it, and they are NOT equivalent:

| Path | What it exposes | Approval needed |
|---|---|---|
| `ssh -L 8080:127.0.0.1:8080 bs@10.0.0.39` | one client, one session, nothing public | none (local tunnel) |
| Caddy on `10.0.0.39:443` → `127.0.0.1:8080` | the MCP surface to the LAN | LAN exposure decision |
| `api.srvlab.dk/mcp` via the existing Caddy route | the MCP surface to the internet | **separate written approval** |

The recommended first connection is the **SSH tunnel**. It adds no listener,
opens no port, and dies when the tunnel closes. The client then speaks to
`http://127.0.0.1:8080/mcp` exactly as a local tool would.

Do not put `/mcp` behind the public hostname before the tunnel has been used
for a real loop and the owner has read the event trail.

## 2. Authentication

The transport requires a bearer JWT when `JARVISX_AUTH_REQUIRED=1`. A token is
minted per identity, and the identity — not the role — is what the gate judges:

```python
from core.runtime.jarvisx_auth import issue_token

token = issue_token(user_id="external:chatgpt", role="external_peer")["token"]
```

* `user_id` **must** be the id in `EXTERNAL_PRINCIPALS`
  (`core/services/nexus_collaboration.py`). An id that is not registered gets
  nothing — there is no role fallback.
* `role="external_peer"` grants **zero** capabilities by itself. Every call is
  authorised from the mandate in the register, not from the role.
* The token is sent as `Authorization: Bearer <token>`.

The client must never be given an owner token. `nexus_hand_over` requires the
verified owner role, so an external client cannot approve or hand over even if
it calls the tool.

## 3. What the client can and cannot do

**Implemented and authorised today** (the six Nexus tools):
`nexus_proposal_submit`, `nexus_proposal_edit`, `nexus_proposals`,
`nexus_proposal_read`, `nexus_task_status` — plus `nexus_hand_over`, which is
owner-only.

**Declared in the mandate but NOT implemented** — do not tell a client these
work: `runtime.read`, `evidence.read`, `workforce.read`, `decisions.read`,
`tasks.read`, `outbox.read`, `results.read`, `message.propose`,
`review.propose`. Declared, implemented, authorised and verified are four
different words; only the first four tools above are verified.

Object scope: an external principal reads **its own proposals only**. A foreign
proposal id returns the same answer as a non-existent one — the surface is not
an existence oracle. There is no sharing contract yet.

## 4. Revocation

Two independent mechanisms, and they mean different things:

1. **Runtime revocation** — `nexus_collaboration.revoke_principal("external:chatgpt")`.
   Takes effect on the **next request** in the running process; no restart.
   Survives deletion of the register entry. It is fail-closed: if the
   revocation list becomes unreadable or malformed, **all** external access is
   refused until it is fixed (only the provable owner is exempt).
2. **Register removal** — deleting the entry from `EXTERNAL_PRINCIPALS`. This is
   a code change and needs a deploy, and it does **not** by itself revoke: the
   runtime list is what carries a revocation across a deletion.

To fully cut a client off: call `revoke_principal`, then close the tunnel. The
tunnel is the outer boundary; revocation is the inner one.

**Not yet possible:** revoking *during* a live request. Revocation is checked
at the start of each request, not revalidated mid-execution. That remains an
open A3 item and must not be described as instant.

## 5. Verified compatibility

* Transport: MCP over streamable HTTP (`fastmcp` client), measured in
  `tests/test_mcp_real_transport_a1.py` — 57 controls green, including the
  external principal reaching the real surface through the real middleware.
* No token → 401. Unknown external id → refused. Owner token on an external id
  → still judged by the external mandate.
* The client must speak MCP (initialize + tools/call). A plain HTTP POST to
  `/mcp` without the MCP handshake is not a supported path.

## 6. The first harmless loop (read-only)

Once the tunnel is up and a token exists:

1. Client: `nexus_proposal_submit(title="…", prompt="…")` — a read-only task.
2. Owner: read it (`nexus_proposals`), then `nexus_hand_over(proposal_id,
   expected_hash=<the hash the owner saw>)`. The hash binds the approval to the
   exact version.
3. The task lands in `side_tasks` with `autonomy_mode="inspect"` — mechanically
   read-only: no `bash`, no `write_file`, no `edit_file`, and delegation cannot
   re-resolve a forbidden name.
4. When the task is closed with a `bevis`, the client reads it back with
   `nexus_task_status(proposal_id)` — the delivered result, the closer, and the
   attempt count. No internal storage path is exposed.

## 7. Open items that are NOT part of this slice

Execution-time revalidation of a mandate mid-run, initiator/delegator/executor
as separate persisted lineage roles, revocation during a live session,
side-effect ceilings in the general runtime hand-over, and delegation ceilings
enforced at assignment creation.

## 8. As built 3/12-2026: connecting ChatGPT through the private tunnel to the narrow Nexus surface

The tunnel no longer has to point at the isolated sandbox. `nexus-tunnel-target house` points it at `http://127.0.0.1:8080/nexus/`, a surface that only external Nexus principals can use
(see `docs/NEXUS_PERSISTENT_COLLABORATION_STATUS.md` section 12). The house surface `/mcp` is NOT reachable through the tunnel, and the owner's token is refused on `/nexus`.

Issuing the principal token (the token is never printed; it is written to a root-owned file the tunnel unit loads as a credential):

```bash
sudo bash -c 'cd /media/projects/jarvis-v2 && PYTHONPATH=. /opt/conda/envs/ai/bin/python - <<"PY"
import os
from core.runtime.jarvisx_auth import issue_token
t = issue_token(user_id="external:chatgpt", role="external_peer", ttl_days=14)["token"]
fd = os.open("/etc/tunnel-client/nexus-principal.header", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
os.write(fd, ("Bearer " + t).encode()); os.close(fd)
PY'
```

Rotate by running the same command again and `nexus-tunnel-target house`. Revoke immediately with `nexus_collaboration.revoke_principal("external:chatgpt")` (next request) and fully with
`nexus-tunnel-target sandbox`. Token lifetime is 14 days on purpose: a standing credential should expire.
