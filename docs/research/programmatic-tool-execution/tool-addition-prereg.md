# tool_addition / cache probe — pre-registration (committed before the run)

Question: does adding a tool mid-conversation preserve the cached prefix on the Messages route (deferred declaration + `tool_addition`), and what does
the same change cost on the chat-completions route Jarvis uses? Prefix = Jarvis chat orientation (≈ 29 k chars) + the 107 real chat tool definitions
(≈ 24 k tokens), made unique per session by a nonce so sessions never share cache.

Per session three requests R1 (cold) → R2 (same prefix + one turn, warm baseline) → R3 (the change). Thinking disabled; fixture tool `probe_tool` returns a code word.

| id | route | R3 change |
|---|---|---|
| A | Messages | `probe_tool` declared `defer_loading` from R1; R3 appends a `system` message with a `tool_addition` block (DSH wire form, beta header) |
| B | Messages | R3 adds `probe_tool` to the `tools` array (naive addition) |
| C | Messages | control: no change |
| D | chat completions | R3 adds `probe_tool` to `tools` (what Jarvis' `load_more_tools` does) |
| E | chat completions | control: no change |

n = 3 sessions per condition (45 requests). Metric: cache-hit share of input tokens for R2 and R3 (Messages: `cache_read / (cache_read + cache_creation + input_tokens)`;
chat: `prompt_cache_hit_tokens / prompt_tokens`). Functional check: in A, B and D the model must be able to call `probe_tool` in R3 (user asks for the code word); in A, `probe_tool`
must NOT be called in R1/R2. **Claims:** a prefix is "preserved" if R3 hit-share ≥ 0.9 × the same condition's R2 hit-share; "broken" if R3 < 0.5 × R2. Stop at $0.50 estimated.
Known limits: DeepSeek cache is best-effort and may lag a few seconds; n = 3; one prompt shape; Messages route accepts a non-standard `system` role in `messages` (DeepSeek-specific, from DSH's serialiser).

## Amendment 1 — v1 was inconclusive by design (written after seeing v1, before any v2 run)

v1 (`results/tool_addition_v1.jsonl`, 15 sessions, ≈ $0.22) showed cache-hit 0.99 for **all five** conditions, including the naive array addition on both routes.
That does not show that appending a tool preserves the cache: the conversation after the tool definitions was only ≈ 35 tokens, so an invalidated history was
invisible (miss rose 186 → 241 tokens, ≈ the new tool definition itself). v1 is reported as **inconclusive, not as "no effect"**.

v2 changes ONE thing: the first user turn carries a unique ≈ 25–30 k-token filler, so ≈ 85 k characters of conversation follow the tools. Everything else, the
conditions A–E, n = 3, the claim thresholds and the metric are unchanged. Stop at **$0.60** estimated (the upper bound ignores cache; spend so far on this probe ≈ $0.22).
If tools precede the conversation in DeepSeek's prefix, B and D should show R3 hit-share collapsing toward the system+tools share (≈ 0.4); A and the controls should not.
