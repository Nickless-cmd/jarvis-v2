# DSH arm D: registry activation and offline execution

Status: partial; side-98d4b08b68 remains open for the model-driven benchmark.
Kind: isolated research evidence.
Exclusions: no model calls, new dependencies, Jarvis runtime changes or benchmark scores invented.

## Finding

The existing source build at `/home/bs/refs/deepseek-harness`, revision
`da0d9842`, contains built PTC registry and Node-runtime packages, version
`0.2.3-alpha.4`. Node is `v22.23.5`. The base bundle mounts `ptc-runtime` and
`tool-registry-native`; `tool-registry-ptc` has `disabled: true`.
The headless bundle does not replace that selection. Mounting the runtime alone
therefore does not expose a program tool. The earlier `tools.ptc=true` patch
addressed the wrong configuration surface.

The PTC registry's `apply` mounts a root whose only entry is `run_code`.
Its required injections are `tools`, `systemPrompt`, and `ptcRuntime`.
The model-facing bindings become a generated TypeScript SDK rather than direct
model tools. This is supported by the installed source; a different bundle is
not required for this registry path.

## Verified experiments

A copy of the benchmark profile under a fresh `/tmp/codex-dsh-arm-d-*` directory
was composed with the real CLI's `--dump-config`, first unchanged, then with
[dsh-arm-d.patch.yml](dsh-arm-d.patch.yml). Original profile files were untouched.
The composed configuration changes native to disabled and PTC to enabled;
Node runtime stays enabled. Configuration dumping exits before mounting.
YAML `!!js` expressions were parsed as inert strings for inspection, not evaluated.

[dsh-arm-d-offline-probe.mjs](dsh-arm-d-offline-probe.mjs) imports the actual built
packages. With Node runtime present but native registry selected, only `double`
is exposed. After changing registry, only `run_code` is exposed; `double` is
hidden from direct calls. Executing a deterministic TypeScript program through
the program tool invokes its nested binding once and returns `42`. Runtime
reports read-only/full sandbox enforcement. No LLM/provider service is mounted.

The first probe attempt used a JSON Schema object where DSH expects a parameter
property map; it failed before execution. Correcting that probe to
`parameters: { n: { type: 'number' } }` produced the recorded success.
This was a probe authoring error, not a DSH runtime failure.

## Reproduction

Use the existing built source checkout; do not install DSH in Jarvis.
Run from `packages/core/tool-registry-ptc` so Node resolves the existing packages:

```bash
node --input-type=module < /path/to/dsh-arm-d-offline-probe.mjs
```

The probe's runtime package path identifies the measured installation. Adapt that
path for another isolated checkout. The profile overlay can be passed to the
existing CLI with `--profile benchmark --patch /path/to/dsh-arm-d.patch.yml
--dump-config` under a separate `DSH_HOME` containing the copied benchmark profile.
Do not treat a successful configuration dump as model-loop execution.

## Benchmark artifact and remaining acceptance

The original artifact existed on commit `7b29d074d1d4`, not current main.
It is restored as [the benchmark JSON](firedelt-dsh-vs-jarvis-2026-12-08.json).
All A–C aggregates, raw records and input normalization are preserved exactly as
JSON values. Only arm D's explanation/status and research evidence are changed.
Its `resultat` remains null. Offline nested execution is not one of the ten
model-driven benchmark trials and cannot supply latency, token or accuracy scores.

Next: run the same five tasks twice through the corrected isolated headless
profile when the inference measurement is undertaken; capture actual run_code
calls, nested calls, full turn usage and output correctness. Preserve DSH input
normalization (`inputTokens + cacheReadTokens`), model identity and A–C comparability.
Until then, arm D is technically established but unmeasured, not impossible and
not a blocker for G5–G8.
