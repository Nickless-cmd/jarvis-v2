# `apps.nexus_sandbox` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `apps/nexus_sandbox/__init__.py`
_The isolated MCP test surface — see `server.py` for why it exists and what it cannot reach._

_(no top-level classes or functions)_

## `apps/nexus_sandbox/server.py`
_Nexus sandbox — the minimal, isolated MCP surface for the first real client test._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_root` | `()` | The one directory this surface may touch. | [src](../../../apps/nexus_sandbox/server.py#L60) |
| function | `_now` | `()` | — | [src](../../../apps/nexus_sandbox/server.py#L68) |
| function | `_nonce` | `(root)` | Seed the nonce on first use; never regenerate it behind the caller's back. | [src](../../../apps/nexus_sandbox/server.py#L72) |
| function | `_record` | `(root, *, tool, korrelation, detalje)` | Append the call to the audit trail the server owns. | [src](../../../apps/nexus_sandbox/server.py#L86) |
| function | `sandbox_get_nonce` | `()` | Read the sandbox nonce and the correlation id of this call. | [src](../../../apps/nexus_sandbox/server.py#L100) |
| function | `sandbox_append_note` | `(text, korrelation=…)` | Append one line to the sandbox note file. Writes nothing else, anywhere. | [src](../../../apps/nexus_sandbox/server.py#L122) |

