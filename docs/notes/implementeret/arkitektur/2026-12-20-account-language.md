# Account language for legacy workspaces

Status: implementeret

## Problem

Legacy owners without a users row received success from PATCH /account/language,
but their selection was not persisted. The next profile read returned Danish.

## Beslutning

Reuse runtime_state_kv, the existing workspace preference store, for
account_language:<workspace> (JSON string da, en or auto) only when no users row
exists. An existing users row remains authoritative and receives writes. Missing
or unknown values read as da. No account row or role is created or migrated.
Account GET and the shared Chat/Code prompt builder use the same resolver.

## Overvejede alternativer

Creating a user row would change legacy identity semantics. A second language
store for registered users would create competing sources of truth. Both were
rejected. The state_store registry does not discover runtime_state_kv entries;
this note records the additive key without changing the persistence guard.

## Konsekvenser

The fallback is scoped to the authenticated workspace, as output_style already
is. Language changes are available on the next turn. No transcript, stream,
fold or model configuration changes. Persistence and fresh prompt construction
are prerequisites, not language detection or guaranteed model compliance.
