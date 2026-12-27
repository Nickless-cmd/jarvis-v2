"""End-of-run memory consolidation driven by the local model.

Runs after each visible run and asks the local model for bounded memory
candidates instead of free-form file writes. The runtime then persists
those candidates through the governed candidate workflow.
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from hashlib import sha1
from uuid import uuid4

from core.eventbus.bus import event_bus
from core.identity.candidate_workflow import (
    auto_apply_safe_memory_md_candidates,
    auto_apply_safe_user_md_candidates,
)
from core.identity.workspace_bootstrap import workspace_memory_paths
from core.runtime.db import upsert_runtime_contract_candidate
from core.services.candidate_hygiene import is_transient_line
from core.services.candidate_tracking import _owner_workspace_for_session
from core.services.text_clip import clip_text

_EXCERPT_MEMORY_CHARS = 2400
_EXCERPT_USER_CHARS = 1800
_FULL_MEMORY_CHARS = 12000
_FULL_USER_CHARS = 8000
_MAX_ITEMS = 4  # ét pr. spørgsmål i lærings-sløjfen (blok B, 4/9-2026)
_NONE_MARKERS = {"", "none", "null", "n/a"}


def consolidate_run_memory(
    *,
    session_id: str = "",
    run_id: str = "",
    user_message: str = "",
    assistant_response: str = "",
    internal_context: str = "",
    human_user_message: bool = True,
) -> dict[str, object]:
    result: dict[str, object] = {
        "consolidated": False,
        "memory_updated": False,
        "user_updated": False,
        "candidate_count": 0,
        "auto_applied_user_count": 0,
        "auto_applied_memory_count": 0,
        "used_full_context": False,
        "daily_memory_logged": False,
        "skipped_reason": None,
    }

    def _finish() -> dict[str, object]:
        _publish_consolidation_event(
            result,
            session_id=session_id,
            run_id=run_id,
        )
        # LivingNeuron HUKOMMELSE: Centralen ser at et minde blev KONSOLIDERET (egress-frit, kun status).
        try:
            from core.services.central_private_observe import observe_hub
            observe_hub("memory_consolidation",
                        meta={"status": str(result.get("status") or "")}, cluster="memory")
        except Exception:
            pass
        return result

    if not human_user_message:
        # Recurring/heartbeat work has a task brief, not a fresh request from
        # Bjørn. Consolidating it as "User:" fabricated repeat requests and
        # unsolicited rule proposals after each scheduled execution.
        result["skipped_reason"] = "no-human-user-turn"
        return _finish()

    if len(user_message) < 12 and len(assistant_response) < 40:
        result["skipped_reason"] = "conversation-too-short"
        return _finish()

    memory_paths = workspace_memory_paths()
    memory_path = memory_paths["curated_memory"]
    user_path = memory_paths["user"]
    current_memory = memory_path.read_text(encoding="utf-8", errors="replace") if memory_path.exists() else ""
    current_user = user_path.read_text(encoding="utf-8", errors="replace") if user_path.exists() else ""

    decision = _run_memory_consolidation_pass(
        user_message=user_message[:1800],
        assistant_response=assistant_response[:2600],
        internal_context=internal_context[:1800],
        current_memory=current_memory,
        current_user=current_user,
        full_context=False,
    )
    if decision is None:
        result["skipped_reason"] = "model-unavailable"
        return _finish()
    if bool(decision.get("needs_full_context")):
        decision = _run_memory_consolidation_pass(
            user_message=user_message[:1800],
            assistant_response=assistant_response[:2600],
            internal_context=internal_context[:1800],
            current_memory=current_memory,
            current_user=current_user,
            full_context=True,
        )
        result["used_full_context"] = True
    if decision is None:
        result["skipped_reason"] = "unparseable-response"
        return _finish()

    items = _normalize_memory_items(decision.get("items"))
    if not items:
        result["consolidated"] = True
        result["skipped_reason"] = "no-new-memory-items"
        return _finish()

    # Blok C: spørgsmål 2 og 3 tælles på tværs af sessioner. Tredje gang samme
    # anmodning (anden gang samme rettelse) bliver den til ét regel-forslag i
    # den proaktive kø i stedet for at Bjørn skal blive ved med at gentage sig.
    result["rule_proposals"] = _count_repeated_asks(items, session_id=session_id)

    persisted = _persist_memory_candidates(
        items=items,
        session_id=session_id,
        run_id=run_id,
    )
    logged_daily = _append_daily_memory_log(
        daily_memory_path=memory_paths["daily_memory"],
        session_id=session_id,
        run_id=run_id,
        user_message=user_message,
        assistant_response=assistant_response,
        items=items,
    )
    user_apply = auto_apply_safe_user_md_candidates()
    memory_apply = auto_apply_safe_memory_md_candidates()

    result["consolidated"] = True
    result["candidate_count"] = len(persisted)
    result["auto_applied_user_count"] = int(user_apply.get("auto_applied") or 0)
    result["auto_applied_memory_count"] = int(memory_apply.get("auto_applied") or 0)
    result["user_updated"] = result["auto_applied_user_count"] > 0
    result["memory_updated"] = result["auto_applied_memory_count"] > 0
    result["daily_memory_logged"] = logged_daily

    return _finish()


def _publish_consolidation_event(
    result: dict[str, object],
    *,
    session_id: str,
    run_id: str,
) -> None:
    event_bus.publish(
        "memory.end_of_run_consolidation",
        {
            "session_id": session_id,
            "run_id": run_id,
            "consolidated": bool(result.get("consolidated")),
            "candidate_count": int(result.get("candidate_count") or 0),
            "memory_updated": bool(result.get("memory_updated")),
            "user_updated": bool(result.get("user_updated")),
            "daily_memory_logged": bool(result.get("daily_memory_logged")),
            "used_full_context": bool(result.get("used_full_context")),
            "skipped_reason": result.get("skipped_reason"),
            "auto_applied_user_count": int(result.get("auto_applied_user_count") or 0),
            "auto_applied_memory_count": int(result.get("auto_applied_memory_count") or 0),
            # Blok C: hvor mange gentagelser der netop blev til et regel-forslag.
            "rule_proposals": int(result.get("rule_proposals") or 0),
        },
    )


def _run_memory_consolidation_pass(
    *,
    user_message: str,
    assistant_response: str,
    internal_context: str,
    current_memory: str,
    current_user: str,
    full_context: bool,
) -> dict[str, object] | None:
    memory_slice = current_memory[: (_FULL_MEMORY_CHARS if full_context else _EXCERPT_MEMORY_CHARS)]
    user_slice = current_user[: (_FULL_USER_CHARS if full_context else _EXCERPT_USER_CHARS)]
    prompt = _build_consolidation_prompt(
        user_message=user_message,
        assistant_response=assistant_response,
        internal_context=internal_context,
        current_memory=memory_slice,
        current_user=user_slice,
        full_context=full_context,
    )
    raw = _run_local_consolidation_model(prompt)
    if not raw:
        return None
    return _parse_decision(raw)


def _run_local_consolidation_model(prompt: str) -> str:
    """Run consolidation prompt. Primary: heartbeat target. Fallback: direct Ollama.

    Returns empty string if all lanes fail. Failures are published on the
    eventbus so the reason is visible instead of silent.
    """
    primary_error: str = ""
    try:
        from core.services.heartbeat_runtime import (
            _execute_heartbeat_model,
            _load_heartbeat_policy,
            _resolve_heartbeat_target,
        )

        policy = _load_heartbeat_policy()
        target = _resolve_heartbeat_target(policy=policy)
        model_result = _execute_heartbeat_model(
            prompt=prompt,
            target=target,
            policy=policy,
            open_loops=[],
            liveness=None,
        )
        text = str((model_result or {}).get("text") or "").strip()
        if text:
            return text
        primary_error = "heartbeat-model-empty-response"
    except Exception as exc:  # noqa: BLE001
        primary_error = f"heartbeat-model-error: {type(exc).__name__}: {exc}"[:200]

    # Fallback: direct Ollama call, try each non-embedding model in turn.
    fallback_text, fallback_error = _run_ollama_consolidation_fallback(prompt)
    event_bus.publish(
        "memory.consolidation_model_fallback",
        {
            "primary_error": primary_error,
            "fallback_used": bool(fallback_text),
            "fallback_error": fallback_error,
        },
    )
    return fallback_text


def _run_ollama_consolidation_fallback(prompt: str) -> tuple[str, str]:
    """Direct Ollama generate call, trying available chat-capable models in order.

    Returns (text, error_summary). Empty text means all fallbacks failed.
    """
    try:
        import urllib.error
        import urllib.request
    except Exception as exc:  # noqa: BLE001
        return "", f"stdlib-import-error: {type(exc).__name__}: {exc}"[:200]

    base_url = "http://127.0.0.1:11434"
    # Discover installed models; skip embeddings.
    try:
        with urllib.request.urlopen(f"{base_url}/api/tags", timeout=3) as resp:
            tags = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        return "", f"ollama-tags-error: {type(exc).__name__}: {exc}"[:200]

    candidates = [
        str(m.get("name") or "")
        for m in (tags.get("models") or [])
        if m.get("name") and "embed" not in str(m.get("name") or "").lower()
    ]
    if not candidates:
        return "", "no-ollama-chat-models-installed"

    errors: list[str] = []
    for model_name in candidates:
        try:
            req = urllib.request.Request(
                f"{base_url}/api/generate",
                data=json.dumps(
                    {
                        "model": model_name,
                        "prompt": prompt,
                        "stream": False,
                        "options": {"temperature": 0.2},
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            # HOVEDBOGEN (målt 24/11-2026): denne fallback kaldte Ollama direkte
            # uden at bogføre, så kaldet var usynligt i `costs` uanset model.
            try:
                from core.services.ollama_usage import bogfoer_ollama_kald

                _ind = int((data or {}).get("prompt_eval_count") or 0)
                _ud = int((data or {}).get("eval_count") or 0)
                _tot = max(0, _ind)
                _hit = max(
                    0,
                    min(int((data or {}).get("prompt_eval_cached_count") or 0), _tot),
                )
                bogfoer_ollama_kald(
                    provider="ollama",
                    model=model_name,
                    input_tokens=_ind,
                    output_tokens=_ud,
                    cache_hit_tokens=_hit,
                    cache_miss_tokens=_tot - _hit,
                    lane="memory_consolidation",
                )
            except Exception as _bog_exc:  # noqa: BLE001
                logging.getLogger(__name__).warning(
                    "memory-consolidation: kunne ikke bogfoere ollama-kald: %s",
                    _bog_exc,
                )
            text = str((data or {}).get("response") or "").strip()
            if text:
                return text, ""
            errors.append(f"{model_name}: empty")
        except urllib.error.HTTPError as exc:
            errors.append(f"{model_name}: HTTP {exc.code}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{model_name}: {type(exc).__name__}")

    return "", ("all-ollama-fallbacks-failed: " + "; ".join(errors))[:220]


def _build_consolidation_prompt(
    *,
    user_message: str,
    assistant_response: str,
    internal_context: str,
    current_memory: str,
    current_user: str,
    full_context: bool,
) -> str:
    context_label = "FULL FILE CONTEXT" if full_context else "BOUNDED FILE EXCERPTS"
    internal_block = (
        f"\nINTERNAL JARVIS-ONLY TOOL/RUNTIME CONTEXT:\n{internal_context}\n"
        if str(internal_context or "").strip()
        else ""
    )
    return f"""You are a bounded memory consolidation agent for Jarvis.

Your job is to decide whether this turn contains durable information that
should be carried into USER.md or MEMORY.md as short append-only lines.

{context_label}
CURRENT MEMORY.md:
{current_memory}

CURRENT USER.md:
{current_user}

TURN:
User: {user_message}
Assistant: {assistant_response}
{internal_block}

ANSWER THESE FOUR QUESTIONS ABOUT THIS TURN. Each answer that has real
content becomes one item; skip the ones that do not.

1. What did I learn about Bjørn? (preference, working style, context about him)
   -> target USER.md
2. What did he ask for, in at most five words? (the request itself, normalized,
   so a repeat of the same request can be recognised later)
   -> target REQUEST, put the five words in "request"
3. What did he correct? (something I did or said that he pushed back on)
   -> target USER.md, kind "correction"
4. What did I learn about myself or about the work? (durable project fact,
   repo/workspace context, stable decision)
   -> target MEMORY.md

RULES:
- Prefer generic judgment over hardcoded patterns.
- Persist only durable facts, preferences, working context, or stable decisions.
- Tool/runtime context is Jarvis-only context: use it as evidence for durable
  work state or outcomes, but do not quote raw tool dumps into memory.
- Do not store transient observations, inner voice, filler, praise, or paraphrases of temporary tasks.
- USER.md is for durable user preferences or collaboration preferences.
- MEMORY.md is for durable project facts, repo/workspace context, shared anchors, and stable decisions.
- If you are unsure whether the existing file context is sufficient, return needs_full_context=true and no items.
- If the relevant fact may already exist and you cannot tell from the provided context, return needs_full_context=true and no items.
- Each item must be one short line suitable for append-only storage.
- Write the "line" in the language Bjørn used in the turn.
- At most {_MAX_ITEMS} items (at most one per question).

EVIDENCE — be honest, this decides whether the line is written now or only counted:
- "explicit": Bjørn stated it in this turn, in his own words.
- "confirmed": I stated it and he confirmed it.
- "inferred": I concluded it from how the turn went. Counted, not written —
  it is only written once the same conclusion recurs in another session.

Return ONLY JSON in this shape:
{{
  "needs_full_context": false,
  "items": [
    {{
      "target": "USER.md" or "MEMORY.md" or "REQUEST",
      "kind": "preference|fact|context|decision|correction|request",
      "confidence": "low|medium|high",
      "evidence": "explicit|confirmed|inferred",
      "request": "at most five words, only for target REQUEST",
      "summary": "short summary",
      "reason": "why this is durable",
      "line": "- concise line for the file"
    }}
  ]
}}
If nothing new is worth keeping, return {{"needs_full_context": false, "items": []}}."""


def _parse_decision(raw: str) -> dict[str, object] | None:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start < 0 or end <= start:
            return None
        try:
            parsed = json.loads(raw[start:end])
        except json.JSONDecodeError:
            return None
    return parsed if isinstance(parsed, dict) else None


def _normalize_memory_items(raw_items: object) -> list[dict[str, str]]:
    if not isinstance(raw_items, list):
        return []
    items: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for raw in raw_items[:_MAX_ITEMS]:
        if not isinstance(raw, dict):
            continue
        target = str(raw.get("target") or "").strip().upper()
        target = "REQUEST" if target == "REQUEST" else str(raw.get("target") or "").strip()
        if target not in {"USER.md", "MEMORY.md", "REQUEST"}:
            continue
        request = _normalize_sentence(raw.get("request") or "")
        line = _normalize_line(raw.get("line") or "")
        if target == "REQUEST":
            # Spørgsmål 2: den normaliserede anmodning. Skrives ikke til en fil —
            # den tælles på tværs af sessioner (blok C) og bliver til et
            # regel-forslag tredje gang den samme anmodning dukker op.
            if not request:
                continue
            line = line or f"- {request}"
        elif not line:
            continue
        # C (2/10-2026): en flygtig linje — en dato, et handlings-verbum
        # («fikset», «pushet») eller en indholdsløs titel — er en hændelse,
        # ikke varig viden. Den blev før løftet til kandidat og levede til
        # den udløb. Afvis den ved kilden.
        if target != "REQUEST" and is_transient_line(line):
            continue
        key = (target, (request or line).lower())
        if key in seen:
            continue
        seen.add(key)
        items.append(
            {
                "target": target,
                "kind": str(raw.get("kind") or "fact").strip().lower() or "fact",
                "confidence": _normalize_confidence(raw.get("confidence") or ""),
                "evidence": _normalize_evidence(raw.get("evidence") or raw.get("source") or ""),
                "request": request,
                "summary": _normalize_sentence(raw.get("summary") or ""),
                "reason": _normalize_sentence(raw.get("reason") or ""),
                "line": line,
            }
        )
    return items


def _persist_memory_candidates(
    *,
    items: list[dict[str, str]],
    session_id: str,
    run_id: str,
) -> list[dict[str, object]]:
    now = datetime.now(UTC).isoformat()
    persisted: list[dict[str, object]] = []
    for item in items:
        target = item["target"]
        if target == "REQUEST":
            continue  # tælles af repeated_requests (blok C), skrives ikke til en fil
        candidate_type = "preference_update" if target == "USER.md" else "memory_promotion"
        canonical_key = _candidate_canonical_key(item)
        confidence = item["confidence"]
        evidence = item.get("evidence") or _normalize_evidence(item.get("source") or "")
        evidence_class = _EVIDENCE_CLASSES[evidence]
        # «udledt» tælles, den skrives ikke. Dukker den SAMME konklusion op i en
        # anden session, er den ikke længere et gæt — så skrives den.
        if evidence == "inferred" and _seen_in_another_session(
            canonical_key=canonical_key, target=target,
            candidate_type=candidate_type, session_id=str(session_id or ""),
        ):
            evidence = "repeated"
            evidence_class = "repeated_cross_session"
        candidate = upsert_runtime_contract_candidate(
            candidate_id=f"candidate-{uuid4().hex}",
            candidate_type=candidate_type,
            target_file=target,
            status="proposed",
            source_kind="user-explicit" if evidence == "explicit" else "runtime-inference",
            source_mode="end_of_run_memory_consolidation",
            actor="runtime:end-of-run-memory-consolidation",
            session_id=str(session_id or ""),
            run_id=str(run_id or ""),
            canonical_key=canonical_key,
            summary=item["summary"] or _summary_from_line(item["line"]),
            reason=item["reason"] or "Bounded local-model consolidation judged this worth carrying forward.",
            evidence_summary=_summary_from_line(item["line"]),
            support_summary=f"target={target} | kind={item['kind']} | evidence={evidence}",
            confidence=confidence,
            evidence_class=evidence_class,
            support_count=1,
            session_count=1,
            created_at=now,
            updated_at=now,
            status_reason="Candidate proposed by bounded end-of-run local memory consolidation.",
            proposed_value=item["line"],
            # 2026-09-04 (blok A): «## Lært» læses relevans-udvalgt pr. tur;
            # «## Durable Preferences» blev aldrig læst af nogen prompt.
            write_section="## Lært" if target == "USER.md" else "## Curated Memory",
            # 9/10-2026 (B før A): kandidaten husker hvem den tilhører, så
            # apply-vejen kan skrive til den rigtige fil — ikke til den
            # workspace der tilfældigvis er aktiv (heartbeat = 'bjorn').
            owner_workspace=_owner_workspace_for_session(str(session_id or "")),
        )
        persisted.append(candidate)
    return persisted


def _count_repeated_asks(items: list[dict[str, str]], *, session_id: str) -> int:
    """Tæl anmodninger (spm. 2) og rettelser (spm. 3). Returnerer antal
    forslag der netop modnede. Self-safe — må aldrig vælte konsolideringen."""
    surfaced = 0
    try:
        from core.services.repeated_requests import note_and_surface
    except Exception:
        return 0
    for item in items:
        if item.get("target") == "REQUEST":
            text, kind = str(item.get("request") or ""), "request"
        elif str(item.get("kind") or "") == "correction":
            # 4/11-2026: `line` er saetningen i BJOERNS sprog (prompten kraever
            # det eksplicit, se linje ~356); `summary` er modellens abstraktion.
            # Regel-forslaget citerede derfor "Correction to my assumption about
            # the user's identity" — en label Bjoern ikke kan handle paa.
            text, kind = str(item.get("line") or "") or str(item.get("summary") or ""), "correction"
        else:
            continue
        try:
            res = note_and_surface(text=text, session_id=str(session_id or ""), kind=kind)
            if res.get("surfaced"):
                surfaced += 1
        except Exception:
            continue
    return surfaced


def _seen_in_another_session(
    *, canonical_key: str, target: str, candidate_type: str, session_id: str,
) -> bool:
    """Har den SAMME konklusion været draget i en anden session før?

    Det er skellet mellem et gæt og et mønster. Self-safe: enhver fejl → False
    (så bliver linjen bare talt en gang mere i stedet for skrevet for tidligt).
    """
    try:
        from core.runtime.db import list_runtime_contract_candidates
        from core.services.chat_sessions import get_session_owner

        workspace = _owner_workspace_for_session(session_id)
        owner = get_session_owner(session_id)
        if not (canonical_key and owner and workspace):
            return False
        for other in list_runtime_contract_candidates(
            candidate_type=candidate_type, target_file=target,
            canonical_key=canonical_key, owner_workspace=workspace, limit=1,
        ):
            if other.get("canonical_key") != canonical_key or other.get("owner_workspace") != workspace:
                continue
            if other.get("status") not in {"proposed", "approved"}:
                continue
            other_session = str(other.get("session_id") or "")
            if other_session and other_session != session_id and get_session_owner(other_session) == owner:
                return True
    except Exception:
        return False
    return False


def _candidate_canonical_key(item: dict[str, str]) -> str:
    target = item["target"]
    kind = item["kind"]
    digest = sha1(f"{target}|{item['line'].lower()}".encode("utf-8")).hexdigest()[:12]
    if target == "USER.md":
        return f"user-preference:llm:{kind}-{digest}"
    if kind in {"fact", "context", "decision"}:
        return f"workspace-memory:remembered-fact:llm-{kind}-{digest}"
    return f"workspace-memory:stable-context:llm-{kind}-{digest}"


def _append_daily_memory_log(
    *,
    daily_memory_path,
    session_id: str,
    run_id: str,
    user_message: str,
    assistant_response: str,
    items: list[dict[str, str]],
) -> bool:
    """Append an end-of-run consolidation block to today's daily memory.

    2026-05-22 (Claude): provenance bug fix. The original implementation
    wrote `- [MEMORY.md] {line}` for every carried candidate. That prefix
    looks like a citation FROM MEMORY.md — but at this point the line
    is only a LLM-generated CANDIDATE proposed for promotion to MEMORY.md.
    It has not been approved by Bjørn or written to MEMORY.md.

    The fabricated provenance was the mechanism by which hallucinations
    got "MEMORY.md authority": Jarvis invents a fact → consolidation
    LLM tags it `target=MEMORY.md` → daily writer prefixes with
    `[MEMORY.md]` → search_memory returns it with apparent provenance →
    next chat treats it as authoritative.

    Fix: prefix with `[CANDIDATE→{target}]` so it's clear the line is
    a proposal, not a citation. search_memory / hallucination_guard /
    Jarvis himself can then treat candidates as evidence-of-thinking,
    not evidence-of-fact.
    """
    if not items:
        return False
    daily_memory_path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC).isoformat()
    lines: list[str] = [
        f"## {now}",
        f"- session_id: {str(session_id or '').strip() or 'none'}",
        f"- run_id: {str(run_id or '').strip() or 'none'}",
        f"- user: {_daily_excerpt(user_message, limit=220)}",
        f"- assistant: {_daily_excerpt(assistant_response, limit=220)}",
        "- carried:",
    ]
    for item in items:
        body = item['line'][2:] if item['line'].startswith('- ') else item['line']
        # Prefix as candidate, not as citation. The promotion to actual
        # MEMORY.md / USER.md happens via the runtime_contract_candidate
        # approval flow — only then does it become a real citation.
        lines.append(f"  - [CANDIDATE→{item['target']}] {body}")
    lines.append("")
    with daily_memory_path.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
        handle.write("\n")
    return True


def _normalize_evidence(value: object) -> str:
    """Modellens bevis-ord → ét af tre niveauer.

    Accepterer også de gamle `source`-værdier, så gemte prompts/svar fra før
    4/9 stadig klassificeres rigtigt.
    """
    raw = " ".join(str(value or "").split()).strip().lower()
    if raw in {"explicit", "explicit-user-statement", "explicit_user_statement"}:
        return "explicit"
    if raw in {"confirmed", "explicit-assistant-confirmation", "explicit_assistant_confirmation"}:
        return "confirmed"
    return "inferred"


# De tre niveauer → den bevis-klasse gaten i candidate_workflow faktisk kender.
# FEJLEN indtil 4/9: skriveren udsendte {explicit_user_statement,
# single_session_pattern, runtime_support_only} mens gaten krævede
# {explicit_user_statement, explicit_assistant_confirmation, runtime-inference}.
# To af tre niveauer kunne derfor STRUKTURELT aldrig auto-anvendes — uanset
# hvor tydeligt Bjørn havde sagt det.
_EVIDENCE_CLASSES = {
    "explicit": "explicit_user_statement",
    "confirmed": "explicit_assistant_confirmation",
    "inferred": "runtime_inference",
}


def _evidence_class_for_source(source: str) -> str:
    return _EVIDENCE_CLASSES[_normalize_evidence(source)]


def _normalize_line(value: object) -> str:
    normalized = " ".join(str(value or "").split()).strip()
    if normalized.lower() in _NONE_MARKERS:
        return ""
    if not normalized.startswith("- "):
        normalized = f"- {normalized}"
    # 1/10-2026: rå `[:220]` kløvede midt i en sætning. Målt den dag: 8 af 28
    # kandidater stod på PRÆCIS 220 tegn med en halv sætning til slut
    # («…Fikset i morges med»). Kandidatens tekst godkendes og skrives ind i
    # hukommelsen, så en kløvet linje bliver en permanent halv sætning.
    # `clip_text` klipper ved sætnings- så ord-grænse og sætter kun ellipsis
    # når der FAKTISK blev klippet — den er allerede importeret her og bruges
    # af `_daily_excerpt` længere nede.
    return clip_text(normalized, limit=220)


def _normalize_sentence(value: object) -> str:
    normalized = " ".join(str(value or "").split()).strip()
    if normalized.lower() in _NONE_MARKERS:
        return ""
    return clip_text(normalized, limit=220)


def _normalize_confidence(value: object) -> str:
    normalized = str(value or "").strip().lower()
    if normalized in {"high", "medium", "low"}:
        return normalized
    return "medium"


def _summary_from_line(line: str) -> str:
    normalized = " ".join(str(line or "").split()).strip()
    if normalized.startswith("- "):
        normalized = normalized[2:]
    return normalized[:180]


def _daily_excerpt(value: str, *, limit: int) -> str:
    normalized = " ".join(str(value or "").split()).strip()
    if len(normalized) <= limit:
        return normalized
    return clip_text(normalized, limit=limit)


_SURFACE_SCAN = 500  # hvor mange seneste memory.*-events surface'en kigger igennem


def build_end_of_run_memory_consolidation_surface() -> dict[str, object]:
    """Mission Control-surface: hvad blev gemt ved run-slut?

    Kilden er ``memory.end_of_run_consolidation`` (ét event pr. kald, også
    ved skip) og ``memory.consolidation_model_fallback``. Familien ``memory``
    deles med andre tjenester, så tallene gælder de seneste ``_SURFACE_SCAN``
    memory.*-events — ikke al historik.
    """
    base = {"mode": "end-of-run-memory-consolidation"}
    try:
        events = event_bus.recent_by_family("memory", limit=_SURFACE_SCAN)
    except Exception as exc:  # surface skal melde årsagen, ikke kaste ind i MC
        return {**base, "active": False, "signals": {},
                "reason": f"eventbussen kunne ikke læses: {type(exc).__name__}: {exc}"[:300],
                "summary": "konsoliderings-events ulæselige"}
    runs = [e for e in events if e.get("kind") == "memory.end_of_run_consolidation"]
    fallbacks = [e for e in events if e.get("kind") == "memory.consolidation_model_fallback"]
    if not runs:
        return {**base, "active": False,
                "signals": {"scanned_memory_events": len(events), "model_fallbacks": len(fallbacks)},
                "reason": f"ingen konsolidering blandt de seneste {len(events)} memory-events",
                "summary": "ingen konsolidering observeret"}
    payloads = [e.get("payload") or {} for e in runs]  # nyeste først
    skipped: dict[str, int] = {}
    for p in payloads:
        reason = p.get("skipped_reason")
        if reason:
            skipped[str(reason)] = skipped.get(str(reason), 0) + 1
    consolidated = sum(1 for p in payloads if p.get("consolidated"))
    candidates = sum(int(p.get("candidate_count") or 0) for p in payloads)
    n = len(runs)
    last = runs[0]
    return {
        "active": True, **base,
        "signals": {
            "runs": n, "consolidated": consolidated, "skipped": sum(skipped.values()),
            "skipped_reasons": dict(sorted(skipped.items(), key=lambda kv: (-kv[1], kv[0]))),
            "candidates_proposed": candidates,
            "memory_updated": sum(1 for p in payloads if p.get("memory_updated")),
            "user_updated": sum(1 for p in payloads if p.get("user_updated")),
            "daily_memory_logged": sum(1 for p in payloads if p.get("daily_memory_logged")),
            "auto_applied_memory": sum(int(p.get("auto_applied_memory_count") or 0) for p in payloads),
            "auto_applied_user": sum(int(p.get("auto_applied_user_count") or 0) for p in payloads),
            "rule_proposals": sum(int(p.get("rule_proposals") or 0) for p in payloads),
            "model_fallbacks": len(fallbacks), "scanned_memory_events": len(events),
            "last_run_at": last.get("created_at"),
        },
        "summary": (f"{n} run-slut, {consolidated} konsolideret, {candidates} kandidater; "
                    f"{len(fallbacks)} model-fallbacks; seneste {last.get('created_at')}"),
    }
