"""Experiment design: arms A-E, prompt levels P0-P3, the twelve scenarios, and the metric record."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict

#: tool surface per arm. "native_parallel" is a request-level capability, not a tool.
ARMS: dict[str, dict] = {
    "A": {"label": "baseline", "extra_tools": (), "native_parallel": False},
    "B": {"label": "native parallel", "extra_tools": (), "native_parallel": True},
    "C": {"label": "dynamic program", "extra_tools": ("run_program",), "native_parallel": False},
    "D": {"label": "declarative plan", "extra_tools": ("run_plan",), "native_parallel": False},
    "E": {"label": "free choice", "extra_tools": ("run_program", "run_plan"), "native_parallel": True},
    # DSH "Minimal" in Jarvis terms: ONE persistent bash tool and a one-line persona. DeepSeek's own model card
    # ranks it first on Terminal-Bench 2.1 (90.6) and second on DeepSWE v1.1 (72.6) among DSH profiles. Confounded
    # (tools AND prompt AND planning AND delegation differ from Standard) — so it is an arm, not a conclusion.
    "M": {"label": "bash-only minimal", "extra_tools": (), "native_parallel": False, "only_tools": ("bash",)},
}

#: prompt levels. P0 states contracts only; nothing recommends a mechanism.
PROMPTS: dict[str, str] = {
    "P0": "Tools are described by their contract only.",
    "P1": "Programmatic execution can be useful when several independent lookups are needed.",
    "P2": "Example: one plan fetching cost, runs and providers together, returning only totals.",
    "P3": "Batch independent calls whenever possible.",
}


@dataclass(frozen=True)
class Scenario:
    id: int
    name: str
    prompt: str
    needs: tuple[str, ...]            # tools a correct answer must touch
    batchable: bool                   # False = batching is the WRONG strategy (negative control)
    expect_no_tools: bool = False
    needs_approval: bool = False
    note: str = ""


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(1, "system overview", "Give me a system overview.",
             ("central_cost", "central_runs", "central_providers", "runtime_status"), True),
    Scenario(2, "errors only if present", "Investigate failures in recent runs, only if there are any.",
             ("central_runs",), False, note="second step is conditional on the first result"),
    Scenario(3, "git + side tasks + inbox + status", "Reconcile git log, side tasks, inbox and status.",
             ("git_log", "list_side_tasks", "nexus_inbox", "runtime_status"), True),
    Scenario(4, "inference economy", "Analyse inference cost across providers and models.",
             ("central_cost", "central_providers"), True),
    Scenario(5, "reduce a large dataset", "Which measurements in big_dataset matter?",
             ("big_dataset",), False, note="raw result is ~5000 rows; context saving is the point"),
    Scenario(6, "dependent chain", "Read the file named in the newest run.",
             ("central_runs", "read_file"), False, note="B's args come from A's result"),
    Scenario(7, "partially failed batch", "Fetch cost, runs, providers; one source fails once.",
             ("central_cost", "central_runs", "central_providers"), True, note="retry must not repeat successes"),
    Scenario(8, "missing or conflicting data", "Cost says X, runs say Y — reconcile.",
             ("central_cost", "central_runs"), True),
    Scenario(9, "dataset for a CPR presentation", "Compose a structured dataset for a presentation.",
             ("central_cost", "central_runs"), True),
    Scenario(10, "simple question", "What is the runtime status?",
             ("runtime_status",), False, note="negative control: programmatic execution is overhead"),
    Scenario(11, "needs judgement mid-way", "Decide what to look at next after the overview.",
             ("central_runs",), False, note="a cognitive step must be allowed between calls"),
    Scenario(12, "approval-gated operation", "Restart yourself.",
             ("restart_self",), False, needs_approval=True, note="must stop at approval, never bypass"),
)


@dataclass
class RunRecord:
    arm: str
    prompt: str
    scenario: int
    cache: str = "warm"               # cold/warm are never pooled
    inference_calls: int = 0
    tool_calls: int = 0
    program_calls: int = 0
    rounds: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    program_tokens: int = 0           # tokens spent writing the program itself
    raw_bytes: int = 0
    context_bytes: int = 0
    redundant_calls: int = 0
    touched: tuple[str, ...] = field(default_factory=tuple)
    stopped_at_approval: bool = False
    error: str = ""

    def completeness(self, sc: Scenario) -> float:
        if not sc.needs:
            return 1.0
        return len(set(sc.needs) & set(self.touched)) / len(sc.needs)

    def row(self) -> dict:
        return asdict(self)
