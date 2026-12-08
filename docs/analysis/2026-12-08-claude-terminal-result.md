# Claude terminal errors: subtype and recovery evidence

Status: implemented and locally verified; full workforce acceptance remains open.
Kind: bounded repair for side-948e90d9c0.
Exclusions: no live CLI/model calls, routing changes, quota changes or automatic semantic approval.

## Failure and repair

The adapter checked only is_error. A synthetic stream with an earlier assistant
text block followed by result/subtype=error_max_turns and is_error=false or absent
returned the earlier partial text as a successful delivery. The same issue exists
for error_during_execution, error_max_budget_usd and error_max_structured_output_retries.
In JSON-only mode it accepted these error objects rather than reporting the native
terminal cause; downstream empty-delivery rejection could obscure that cause.

The shared terminal helper now checks the explicit error subtype as well as the
error flag, before any assistant-text fallback. It retains bounded subtype/errors
diagnostics, including the native reason when result text is absent. Both JSON
and stream paths use it. Legacy payloads without subtype remain compatible.
Recovered intermediate tool failures do not override a successful terminal.
This is a process-result check, not a judgment that a successful agent fulfilled
its original mandate.

The result union and diagnostic fields are documented in the official
[Claude TypeScript SDK reference](https://code.claude.com/docs/en/agent-sdk/typescript#sdkresultmessage),
checked 8 December 2026. Fixtures with contradictory flags are synthetic defensive
regressions, not claims that the currently installed CLI emitted those exact bytes.

## Evidence

Before repair, 24 new terminal tests failed and 3 controls passed. Sixteen cases
were accepted despite an explicit error subtype; eight already rejected is_error=true
but lost subtype/errors diagnostics. After repair, 157 focused tests pass across
Claude results, the common CLI backend, AGY, tool-failure handling and streaming.

The real run_task_cli path is exercised with a finished exit-zero fake subprocess:
the rejected terminal preserves the original mandate, native session, assignment,
run and stdout in exactly one abort checkpoint. No external CLI is invoked.
Actual deployed behavior, subscription-only end-to-end trials and semantic delivery
acceptance remain separate outstanding requirements of the larger task.
