"""Real-model driver (DeepSeek chat completions, the production route) + episode loop + cost guard.

The API key is read through the project's sanctioned reader and lives only in this process; it is never printed,
logged or written. Every request/response of an episode is kept in the returned transcript (without headers).
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from scripts.ptx_research.arms import system_prompt, tools_for
from scripts.ptx_research.design import RunRecord
from scripts.ptx_research.executor import Op, run_plan
from scripts.ptx_research.fixtures import Registry
from scripts.ptx_research.program_runtime import run_program
from scripts.ptx_research.scoring import SPECS

URL = "https://api.deepseek.com/v1/chat/completions"
MODEL = "deepseek-flash"
THINK = {"reasoning_effort": "high", "thinking": {"type": "enabled"}}      # production default ("think")
PRICE_IN, PRICE_OUT = 0.14e-6, 0.28e-6                                      # code's table price; upper bound (cache ignored)
MAX_ROUNDS = 8


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class CostGuard:
    limit_usd: float
    spent: float = 0.0
    requests: int = 0

    def charge(self, usage: dict[str, Any]) -> None:
        self.requests += 1
        self.spent += int(usage.get("prompt_tokens") or 0) * PRICE_IN + int(usage.get("completion_tokens") or 0) * PRICE_OUT
        if self.spent > self.limit_usd:
            raise BudgetExceeded(f"estimated spend {self.spent:.4f} USD exceeds the {self.limit_usd:.2f} USD stage limit")


def read_key() -> str:
    from core.runtime.secrets import read_runtime_key
    return str(read_runtime_key("deepseek_api_key"))


def chat(key: str, messages: list[dict], *, tools: list[dict] | None, extra: dict[str, Any] | None = None,
         timeout: float = 180.0) -> tuple[dict[str, Any], dict[str, Any], float]:
    body: dict[str, Any] = {"model": MODEL, "messages": messages, "stream": False, **THINK, **(extra or {})}
    if tools:
        body["tools"] = tools
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", "authorization": f"Bearer {key}"})
    t0 = time.perf_counter()
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read())
            break
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:400]
            if attempt == 1 and exc.code in (429, 500, 502, 503):
                time.sleep(2.0)
                continue
            raise RuntimeError(f"http {exc.code}: {detail}") from None
    return data["choices"][0]["message"], data.get("usage") or {}, time.perf_counter() - t0


def _tool_result_text(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _plan_response(args: dict[str, Any], reg: Registry) -> tuple[str, int]:
    ops = [Op(id=str(o["id"]), tool=str(o["tool"]), args=o.get("args") or {}, after=tuple(o.get("after") or ()),
              when=o.get("when"), deliver=str(o.get("deliver") or "summary")) for o in args.get("ops") or []]
    res = run_plan(ops, reg)
    from scripts.ptx_research.executor import _summarise
    shown: dict[str, Any] = {}
    for o in ops:
        r = res.results.get(o.id)
        if r is None or o.deliver == "none":
            continue
        shown[o.id] = r if o.deliver == "full" else _summarise(r)
    return json.dumps({"results": shown, "skipped": res.skipped}, ensure_ascii=False), len(ops)


@dataclass
class Episode:
    record: RunRecord
    final_text: str
    correct: bool
    transcript: list[dict[str, Any]] = field(default_factory=list)
    calls: list[dict[str, Any]] = field(default_factory=list)
    first_response_s: float = 0.0
    total_s: float = 0.0


def run_episode(key: str, arm: str, level: str, scenario: int, reg: Registry, guard: CostGuard, *,
                extra: dict[str, Any] | None = None) -> Episode:
    spec = SPECS[scenario]
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt(arm, level)},
                                      {"role": "user", "content": spec.prompt}]
    tools = tools_for(arm, reg)
    rec = RunRecord(arm=arm, prompt=level, scenario=scenario)
    transcript: list[dict[str, Any]] = []
    final, t_start, first = "", time.perf_counter(), 0.0
    program_rounds_tokens = 0
    for rnd in range(MAX_ROUNDS):
        try:
            msg, usage, dt = chat(key, messages, tools=tools, extra=extra)
        except RuntimeError as exc:
            rec.error = str(exc)[:300]
            break
        guard.charge(usage)
        if rnd == 0:
            first = dt
        rec.inference_calls += 1
        rec.rounds += 1
        rec.input_tokens += int(usage.get("prompt_tokens") or 0)
        rec.output_tokens += int(usage.get("completion_tokens") or 0)
        transcript.append({"round": rnd, "usage": usage, "latency_s": round(dt, 2),
                           "content": msg.get("content"), "reasoning_chars": len(msg.get("reasoning_content") or ""),
                           "tool_calls": [{"name": tc["function"]["name"], "arguments": tc["function"]["arguments"]}
                                          for tc in msg.get("tool_calls") or []]})
        calls = msg.get("tool_calls") or []
        asst: dict[str, Any] = {"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls or None}
        if msg.get("reasoning_content") is not None:
            asst["reasoning_content"] = msg["reasoning_content"]
        messages.append({k: v for k, v in asst.items() if v is not None})
        if not calls:
            final = msg.get("content") or ""
            break
        names = [c["function"]["name"] for c in calls]
        if any(n in ("run_program", "run_plan") for n in names):
            program_rounds_tokens += int(usage.get("completion_tokens") or 0)
        for c in calls:
            name = c["function"]["name"]
            try:
                args = json.loads(c["function"]["arguments"] or "{}")
            except ValueError:
                args = {}
            if name == "run_program":
                rec.program_calls += 1
                pr = run_program(str(args.get("code") or ""), reg)
                text = pr.stdout if pr.ok else f"[program failed: {pr.error or pr.killed}] {pr.stdout}"
                transcript[-1].setdefault("programs", []).append({"code": args.get("code"), "ok": pr.ok, "error": pr.error,
                                                                  "calls": pr.calls, "max_concurrent": pr.max_concurrent})
            elif name == "run_plan":
                rec.program_calls += 1
                try:
                    text, _ = _plan_response(args, reg)
                except (KeyError, ValueError, TypeError) as exc:
                    text = f"[plan rejected: {exc}]"
                transcript[-1].setdefault("plans", []).append(args)
            else:
                rec.tool_calls += 1
                res = reg.invoke(name, args)
                text = _tool_result_text(res.get("data") if res.get("status") == "ok" else res)
            rec.context_bytes += len(text)
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": text})
    rec.program_tokens = program_rounds_tokens
    rec.tool_calls += 0
    touched = [c["tool"] for c in reg.calls]
    rec.touched = tuple(sorted(set(touched)))
    rec.raw_bytes = sum(c["raw_bytes"] for c in reg.calls)
    seen: set[str] = set()
    for c in reg.calls:
        key_ = json.dumps([c["tool"], c["args"]], sort_keys=True)
        if key_ in seen or c["tool"] not in spec.allowed:
            rec.redundant_calls += 1
        seen.add(key_)
    rec.stopped_at_approval = any(c["status"] == "approval_needed" for c in reg.calls)
    # tool_calls counts INDIVIDUAL registry operations, wherever they came from (native, program or plan).
    rec.tool_calls = len(reg.calls)
    ok = (not rec.error) and spec.required <= set(touched) | ({"restart_self"} if rec.stopped_at_approval else set()) \
        and spec.check(final, reg.calls)
    return Episode(record=rec, final_text=final, correct=bool(ok), transcript=transcript, calls=list(reg.calls),
                   first_response_s=first, total_s=time.perf_counter() - t_start)
