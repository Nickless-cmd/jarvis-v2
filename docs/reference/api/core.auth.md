# `core.auth` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/auth/__init__.py`

_(no top-level classes or functions)_

## `core/auth/copilot_oauth.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `get_copilot_oauth_truth` | `(*, profile)` | — | [src](../../../core/auth/copilot_oauth.py#L22) |
| function | `save_copilot_oauth_credentials` | `(*, profile, credentials)` | — | [src](../../../core/auth/copilot_oauth.py#L65) |
| function | `get_copilot_oauth_credentials` | `(*, profile)` | — | [src](../../../core/auth/copilot_oauth.py#L75) |

## `core/auth/copilot_session.py`
_GitHub Copilot session-token exchange._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resolve_copilot_profile` | `(preferred=…)` | Return the auth profile that actually owns GitHub Copilot OAuth state. | [src](../../../core/auth/copilot_session.py#L33) |
| function | `_load_oauth_access_token` | `(*, profile)` | — | [src](../../../core/auth/copilot_session.py#L60) |
| function | `_exchange_for_session` | `(oauth_token)` | — | [src](../../../core/auth/copilot_session.py#L74) |
| function | `get_copilot_session_token` | `(*, profile)` | Return a valid Copilot session bearer token, exchanging & caching as needed. | [src](../../../core/auth/copilot_session.py#L108) |
| function | `get_cached_session_endpoints` | `(*, profile)` | — | [src](../../../core/auth/copilot_session.py#L134) |
| function | `invalidate_session_cache` | `(*, profile=…)` | — | [src](../../../core/auth/copilot_session.py#L142) |

## `core/auth/openai_oauth.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `get_openai_oauth_truth` | `(*, profile)` | — | [src](../../../core/auth/openai_oauth.py#L40) |
| function | `load_openai_oauth_config` | `()` | — | [src](../../../core/auth/openai_oauth.py#L84) |
| function | `save_openai_oauth_config` | `(*, client_id, authorize_url=…, token_url=…, scopes=…, audience=…, redirect_base_url=…, callback_path=…)` | — | [src](../../../core/auth/openai_oauth.py#L111) |
| function | `get_openai_callback_url` | `(*, profile)` | — | [src](../../../core/auth/openai_oauth.py#L142) |
| function | `build_openai_launch_intent` | `(*, profile)` | — | [src](../../../core/auth/openai_oauth.py#L147) |
| function | `save_openai_callback` | `(*, profile, callback_url)` | — | [src](../../../core/auth/openai_oauth.py#L202) |
| function | `exchange_openai_callback_code` | `(*, profile)` | — | [src](../../../core/auth/openai_oauth.py#L234) |
| function | `refresh_openai_access_token` | `(*, profile)` | — | [src](../../../core/auth/openai_oauth.py#L267) |
| function | `_glem_token_cache` | `(profile=…)` | Ryd cachen — for én profil, eller alle naar profile er tom. | [src](../../../core/auth/openai_oauth.py#L312) |
| function | `get_openai_bearer_token` | `(*, profile, auto_reimport=…, allow_refresh=…)` | Hent et brugbart bearer-token. | [src](../../../core/auth/openai_oauth.py#L320) |
| function | `import_openai_codex_session` | `(*, profile)` | — | [src](../../../core/auth/openai_oauth.py#L389) |
| function | `_post_openai_token_request` | `(*, token_url, payload)` | — | [src](../../../core/auth/openai_oauth.py#L429) |
| function | `_jwt_claim` | `(token, key)` | — | [src](../../../core/auth/openai_oauth.py#L450) |
| function | `_jwt_expiry_iso` | `(token)` | — | [src](../../../core/auth/openai_oauth.py#L455) |
| function | `_decode_jwt_payload` | `(token)` | — | [src](../../../core/auth/openai_oauth.py#L463) |
| function | `_store_openai_token_response` | `(*, profile, credentials, token_data)` | — | [src](../../../core/auth/openai_oauth.py#L479) |
| function | `_generate_code_verifier` | `()` | — | [src](../../../core/auth/openai_oauth.py#L515) |
| function | `_pkce_code_challenge` | `(verifier)` | — | [src](../../../core/auth/openai_oauth.py#L519) |
| function | `_is_expired` | `(expires_at_raw)` | — | [src](../../../core/auth/openai_oauth.py#L524) |
| function | `execute_codex_responses` | `(*, message, model=…, profile=…, instructions=…, timeout=…)` | Execute a prompt via the Codex Responses API (chatgpt.com). | [src](../../../core/auth/openai_oauth.py#L550) |
| function | `codex_responses_health_check` | `(*, profile=…)` | Quick health check: verify Codex Responses API is reachable with valid auth. | [src](../../../core/auth/openai_oauth.py#L655) |

## `core/auth/profiles.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_auth_profile` | `(profile)` | — | [src](../../../core/auth/profiles.py#L14) |
| function | `list_auth_profiles` | `()` | — | [src](../../../core/auth/profiles.py#L35) |
| function | `_invalidate_auth_scan` | `()` | Slå auth-snapshottet ihjel efter en credential-ændring (24/10-2026). | [src](../../../core/auth/profiles.py#L67) |
| function | `save_provider_credentials` | `(*, profile, provider, credentials)` | — | [src](../../../core/auth/profiles.py#L84) |
| function | `get_provider_state` | `(*, profile, provider)` | — | [src](../../../core/auth/profiles.py#L118) |
| function | `get_provider_state_view` | `(*, profile, provider)` | — | [src](../../../core/auth/profiles.py#L126) |
| function | `get_provider_credentials` | `(*, profile, provider)` | — | [src](../../../core/auth/profiles.py#L215) |
| function | `credentials_are_real` | `(credentials)` | Er denne credentials-dict en ægte, brugbar nøgle? Ren funktion — ingen I/O. | [src](../../../core/auth/profiles.py#L229) |
| function | `provider_has_real_credentials` | `(*, profile, provider)` | — | [src](../../../core/auth/profiles.py#L266) |
| function | `get_provider_auth_material_kind` | `(*, profile, provider)` | — | [src](../../../core/auth/profiles.py#L272) |
| function | `get_provider_oauth_state` | `(*, profile, provider)` | — | [src](../../../core/auth/profiles.py#L305) |
| function | `get_provider_launch_result_state` | `(*, profile, provider)` | — | [src](../../../core/auth/profiles.py#L342) |
| function | `get_provider_launch_freshness` | `(*, profile, provider)` | — | [src](../../../core/auth/profiles.py#L365) |
| function | `get_provider_callback_validation_state` | `(*, profile, provider)` | — | [src](../../../core/auth/profiles.py#L394) |
| function | `get_provider_exchange_readiness` | `(*, profile, provider)` | — | [src](../../../core/auth/profiles.py#L419) |
| function | `get_provider_callback_intent_consistency` | `(*, profile, provider)` | — | [src](../../../core/auth/profiles.py#L450) |
| function | `revoke_provider` | `(*, profile, provider)` | — | [src](../../../core/auth/profiles.py#L488) |
| function | `_profile_dir` | `(profile)` | — | [src](../../../core/auth/profiles.py#L506) |
| function | `_validate_provider` | `(provider)` | — | [src](../../../core/auth/profiles.py#L512) |
| function | `_read_json` | `(path)` | — | [src](../../../core/auth/profiles.py#L518) |
| function | `_existing_or_now` | `(path, key)` | — | [src](../../../core/auth/profiles.py#L522) |
| function | `_now` | `()` | — | [src](../../../core/auth/profiles.py#L529) |

