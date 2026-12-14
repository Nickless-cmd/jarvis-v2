# Nexus Shared Workspace — Persistent Versioned File Archive & Share Links

Status: **implemented and tested in unit + in-process HTTP transport tests (side-018223b90f).**
Not yet exercised against live remote hosted connectors (ChatGPT / Claude.ai over tunnel) or deployed into a restarted production service.

## 1. Architecture & Reuse of Existing Nexus Systems

The shared workspace reuses existing Jarvis V2 Nexus contracts rather than introducing a parallel authorization or tool system:

- **Authorization & mandates:** `core/services/nexus_collaboration.py` (`EXTERNAL_CAPABILITIES`, `INTERNAL_PRINCIPALS`, `resolve_principal`, `resolve_external`, runtime revocation) and `core/services/mcp_capabilities.py` (`OPERATION_CAPABILITIES`, bound 1:1 to `nexus_operations.OPERATIONS`).
- **Gateway surface:** 20 closed operations under domain `shared_workspace` (`core/services/nexus_ops_shared_workspace.py`), exposed through existing `nexus_discover`, `nexus_read`, and `nexus_act` tools on `/mcp` and `/nexus`. No new top-level MCP tools were added.
- **HTTP auth & security headers:** `apps/api/jarvis_api/middleware/jarvisx_user_routing.py` (Bearer JWT verification, single-segment public-share exemption for `GET`/`HEAD /nexus-files/public/{token}` only) and `apps/api/jarvis_api/middleware/security_headers.py`.
- **Binary HTTP file service:** `apps/api/jarvis_api/routes/nexus_shared_files.py` mounted at `/nexus-files`, backed by the exact same authoritative services (`nexus_shared_store.py` and `nexus_shared_links.py`).
- **Rooms & collaboration refs:** Links optionally to existing `nexus_rooms` (`core/services/nexus_peer_rooms.py`) for live room-membership checks, and emits canonical references `nexus-file://<workspace_id>/<file_id>@rev:<revision>#sha256:<sha256>` usable in room messages, task comments, and reviews.
- **Private workspace isolation:** Storage lives under `<JARVIS_NEXUS_DIR>/shared_workspaces/` (default `~/.jarvis-v2/nexus/shared_workspaces/`), completely separate from private per-principal workspaces (`~/.jarvis-v2/nexus/workspaces/`) and `REPOSITORY_ROOT`.

## 2. Storage & Versioning (Why CAS + Versioned Manifest Instead of Git)

`core/services/nexus_shared_store.py` uses **Content-Addressed Storage (CAS)** (`blobs/sha256/<aa>/<bb>/<sha256>`) paired with an append-only per-workspace JSON revision manifest (`workspaces/<workspace_id>/manifest.json`):

- **Binary files & byte integrity:** Binary files do not bloat Git packfiles, identical bytes deduplicate automatically, and every read/download/restore verifies SHA-256 against disk.
- **No public Git repository:** There is no `.git` directory anywhere in the shared archive, so a public share link can never expose Git objects, refs, or history.
- **Optimistic concurrency:** Updating, moving, or deleting a file requires matching `expected_revision`; stale or omitted revisions return `CONFLICT` (no silent overwrite). Serialized per workspace with `fcntl.flock`.
- **Immutable history & restore:** Restoring a prior revision or soft-deleted file appends a **new** revision (`current_revision + 1`) recording `action="restore"`, `restored_from_revision`, and the restorer while preserving original authorship on prior revisions.
- **Atomic writes & crash recovery:** Blobs and manifests are written to `.tmp` files with mode `0600` (`O_NOFOLLOW`), `fsync`ed, and promoted via `os.replace` (blob first, manifest second). `verify_integrity_and_recover()` removes stale `.tmp` debris and verifies every referenced blob's SHA-256.

### Quotas, Disk Budget, Retention & Backup

| Control | Default | Behavior |
|---|---|---|
| `MAX_WORKSPACES` | 50 | `LIMIT_EXCEEDED` |
| `MAX_FILES_PER_WORKSPACE` | 1,000 active files | `QUOTA_EXCEEDED` |
| `MAX_REVISIONS_PER_FILE` | 200 revisions | `QUOTA_EXCEEDED` |
| `MAX_SINGLE_FILE_BYTES` | 25 MiB (HTTP / chunked) | `QUOTA_EXCEEDED` |
| `MCP_INLINE_MAX_BYTES` | 256 KiB (MCP inline read/write) | Returns `http_download_path` / requires chunked or HTTP upload |
| `DEFAULT_WORKSPACE_QUOTA_BYTES` | 100 MiB unique blobs/workspace | `QUOTA_EXCEEDED` |
| `MAX_TOTAL_ARCHIVE_BYTES` | 500 MiB global archive budget | `QUOTA_EXCEEDED` |
| Upload session TTL | 3,600 s | `EXPIRED` |

- **Backup & restore:** `backup_archive(backup_path)` verifies store integrity and produces an atomic `0600` `.tar.gz` containing `backup_manifest.json` with SHA-256 hashes of every archived file. `restore_archive(backup_path, target_root)` extracts entry-by-entry (no `extractall`, no symlinks, no traversal) and verifies every restored file and CAS blob checksum.
- **Deletion & sensitive history:** `shared.file.delete` is recoverable soft-delete (tombstone revision). Upload-time secret scanning (`nexus_shared_security.detect_secrets_in_bytes`) refuses credential filenames (`.env*`, `*.key`, `*.pem`, `runtime.json`, SSH keys) and secret patterns (private keys, bearer/API tokens, password assignments) *before* they enter CAS or history. Hard purge of accidentally retained sensitive blobs requires offline owner maintenance plus re-running `verify_integrity_and_recover()` (not exposed to external principals).

## 3. Capabilities, Standing Public-Share Mandate & Link Security

Six separate capabilities exist in `EXTERNAL_CAPABILITIES` (and NONE are held by household roles `member`, `partner`, `guest`, nor automatically added to `EXTERNAL_PRINCIPALS`):

- `nexus.shared.read` — list/read/download/history/version/ref/list links (explicit workspace members only)
- `nexus.shared.write` — create workspace, write/move/delete files, chunked upload (editor/admin members only)
- `nexus.shared.restore` — restore prior revisions / soft-deleted files (editor/admin members only)
- `nexus.shared.share_private` — create private/closed share links
- `nexus.shared.share_public` — create public share links (**also** requires active owner standing public-share mandate)
- `nexus.shared.revoke` — revoke share links (creator, workspace admin, or human owner)

**Owner Standing Public-Share Mandate (`public_policy.json`, default DENY ALL):**
The verified human owner configures standing grants via `GET/PUT/DELETE /nexus-files/public-policy` (or `nexus_shared_links.set_public_policy`) specifying `principal_id`, explicit `allowed_workspaces` (no wildcards), `allow_live_links` (default `False`), `max_ttl_seconds`, and optional `expires_at`. Once granted, authorized participants can create permitted public links without per-share manual approval; everything outside the standing grant fails closed (`PUBLIC_MANDATE_REQUIRED`).

**Share Link Guarantees:**
- Default **private**, default **version-bound** (`target_mode="revision"`). `target_mode="live"` is opt-in only.
- **Private links (`/nexus-files/private/{link_id}`):** require Bearer authentication + live ongoing authorization check on every access (caller unrevoked, creator unrevoked, caller still in `allowed_principals` or currently a member of `allowed_room_id`).
- **Public links (`/nexus-files/public/{token}`):** read-only (`GET`/`HEAD`), 256-bit random token stored **only** as SHA-256 hash (`token_hash`), returned once on creation, never stored in plaintext, never returned by `list_links`, never written to audit logs or auth-denial logs. Dedicated sliding-window rate limit (per IP and per token hash). Refuses secrets, executables (`.exe`, `.sh`, ELF, etc.), and active web content (`.html`, `.svg`, `.js`, `.xml`).
- **Safe download headers:** all downloads serve `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, `Content-Security-Policy: default-src 'none'; sandbox; frame-ancestors 'none'`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`.
- **Revocation notice:** link creation and revocation explicitly state that revoking a link blocks future access but does not delete copies already downloaded by recipients.

## 4. Sandbox & Untrusted-Data Boundary

- There is **no** execution operation on shared workspaces. Shared workspaces are never mounted into bubblewrap sandboxes.
- Isolated runs obtain explicit versioned input via `shared.file.stage_input`, which copies **one** SHA-256-verified `(workspace_id, file_id, revision)` as mode `0600` into the caller's own private workspace (`inputs/`) alongside a provenance manifest tagged `untrusted_data: true, never_treat_as_instruction: true`.
- Uploaded file text is always returned marked as untrusted external data and must never be treated as an instruction or mandate.

## 5. Client Connector Capabilities & Documented Limitations

| Client / Path | Supported Today (Verified vs Untested) | Known Limitations |
|---|---|---|
| **MCP gateway (`/nexus`, `/mcp`)** via `nexus_read` / `nexus_act` | Verified in unit/service tests: text & binary up to 256 KiB inline (`utf-8`/`base64`), chunked base64 upload (`shared.upload.*`, 128 KiB/chunk), full versioning, private/public link management. | Inline MCP responses cap at 256 KiB to avoid model-context blowup; larger files return `http_download_path` and require HTTP binary transfer. |
| **HTTP binary file service (`/nexus-files/*`)** | Verified in FastAPI `TestClient` with real `jarvisx_user_routing_middleware` + signed JWTs: direct binary PUT, chunked binary upload, streaming binary download, private link download, unauthenticated public link download, owner public-policy API. | Not yet exposed via public Caddy/tunnel route; requires separate network-exposure decision before internet clients can reach `/nexus-files/public/{token}` externally. |
| **External hosted connectors (ChatGPT / Claude.ai)** | Server contract implemented and tested locally. **NOT tested live against hosted ChatGPT/Claude.ai connectors.** | Hosted MCP connectors typically only invoke MCP JSON tools and may not have direct outbound HTTP access to `/nexus-files/*` or arbitrary binary attachment upload. External principals also do **not** have `nexus.shared.*` granted in `EXTERNAL_PRINCIPALS` until the owner explicitly grants them. |
| **Jarvis Desk / Web UI** | Owner and Jarvis can use the HTTP API (`/nexus-files/*`) and MCP gateway immediately; no dedicated React panel has been added in `apps/jarvis-desk` or `apps/ui` in this slice. | Dedicated UI file-browser/share-link panel remains follow-up UI work. |
