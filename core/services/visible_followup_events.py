"""Follow-up event/carrier types + the adapter protocol (split from
``visible_followup.py``).

These are the pure data shapes exchanged between the follow-up adapters and
the caller (``visible_runs.py``). Adapters emit :data:`FollowupEvent` values;
the caller translates them into SSE + persistence at a single choke point.

``_observe_malformed_stream_payload`` lives here too because both the Ollama
and OpenAI-compat adapters (in ``visible_followup_adapters.py``) share it.

Everything here is re-exported from ``core.services.visible_followup`` for
backward compatibility — import from either module.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator, Protocol, runtime_checkable


def _observe_malformed_stream_payload(
    provider: str, model: str, round_index: int, *, ended_malformed: bool,
    detail: str = "",
) -> None:
    """A11 (spec §11.1): followup-adapterens NDJSON/SSE-decoder mødte en malformet
    chunk eller et split UTF-8-codepoint. Self-safe nerve i Centralen (stream-cluster).

    ``ended_malformed=False`` = vi sprang ÉN dårlig chunk over (lav severity, stream
    overlevede); ``True`` = streamen sluttede uden ``done`` efter et skip → den
    retryable :class:`MalformedStreamPayload` 4.1's rund-retry fanger (høj severity)."""
    try:
        from core.services.central_core import central
        central().observe({
            "cluster": "stream",
            "nerve": "malformed_stream_payload",
            "lane": "visible", "provider": str(provider or ""), "model": str(model or ""),
            "path": f"followup_round_{int(round_index) + 1}",
            "severity": "fail" if ended_malformed else "skip",
            "ended_malformed": bool(ended_malformed),
            "detail": str(detail or "")[:200],
        })
    except Exception:
        pass


# ── Event types ──────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class FollowupDelta:
    """A chunk of prose produced by the model during this follow-up round."""

    delta: str


@dataclass(frozen=True, slots=True)
class FollowupReasoningDelta:
    """A chunk of REASONING (thinking-mode trace) streamed token-for-token.
    Surfaces deepseek's reasoning_content live så frontenden kan vise et
    foldbart 'tænker…'-felt mens det sker. Akkumuleres stadig til FollowupDone
    for persistens; dette er kun til live-visning."""

    delta: str


@dataclass(frozen=True, slots=True)
class FollowupToolCalls:
    """Model requested one or more additional tool calls in this round."""

    tool_calls: list[dict]


@dataclass(frozen=True, slots=True)
class FollowupDone:
    """The model finished this round (may have emitted text, tool calls, or both).

    ``finish_reason`` tells the CALLER why the provider ended the stream
    (``""`` = unknown/legacy, ``"stop"`` = clean, ``"length"`` = truncated).
    Previously the adapters threw this away, so a provider that cut the answer
    short (finish_reason=="length") still produced a FollowupDone and the
    agentic pump treated it as a clean success — the user got a truncated
    reply while the run was marked ``completed``. The pump now checks this
    field (see MEMORY.md: cut-off i agentiske runder — rod-årsag 2026-08-04).
    """

    text: str
    # Reasoning trace from thinking-mode models (Deepseek v4-pro/reasoner).
    # Must be threaded into the assistant message that joins the next
    # ToolExchange so multi-round agentic loops survive past round 1.
    reasoning_content: str = ""
    # Optional provider thinking-block signature (DeepSeek Messages API).
    # Preserved on same-route replay; stripped on cross-provider/model failover.
    reasoning_signature: str = ""
    # Provider stream end reason: "" (unknown/legacy), "stop", "length", ...
    finish_reason: str = ""
    # Raw DSML requested a tool while structured tool calls were unavailable.
    pending_tool_intent: bool = False


@dataclass(frozen=True, slots=True)
class FollowupFailed:
    """The round failed before completing (network error, HTTP 5xx, timeout, etc.).

    ``failure_kind`` + ``http_status`` are the STRUCTURED taxonomy (spec B11/I5)
    that Fase 1's round-retry depends on — the single source of truth for
    retryability, replacing substring-matching on ``summary``. Both are OPTIONAL
    (default ""/None) so legacy construction sites and pickled/serialized callers
    keep working; populate via ``classify_failure`` at every raise/yield site.
    ``error``/``summary`` remain for backward-compat + human-readable context.
    """

    round_index: int
    error: str
    summary: str
    # Structured taxonomy (B11). "" = unclassified (legacy / not yet wired).
    failure_kind: str = ""
    # HTTP status when known (urllib/httpx); None for transport drops / local exc.
    http_status: int | None = None


FollowupEvent = (
    FollowupDelta | FollowupReasoningDelta | FollowupToolCalls | FollowupDone | FollowupFailed
)


# ── Tool-result carrier ──────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class ToolResult:
    """One executed tool's output, keyed back to the model's original tool_call.

    ``tool_call_id`` is the id the model gave the call (OpenAI-style). Ollama
    does not include ids today, so for Ollama results it may be empty — the
    Ollama adapter packs results into a user-message block keyed by tool_name.
    """

    tool_call_id: str
    tool_name: str
    content: str
    # Pixels til en model der SELV kan se (2026-09-06). Tom for alt andet.
    # Et tool-resultat kan ikke baere et billede i OpenAI-protokollen, saa
    # adapterne sender det som en efterfoelgende user-besked. Aldring rydder
    # feltet med vilje — gamle billeder skal falde ud af konteksten.
    image_data_url: str = ""
    # Kaldets udfald som vaerktoejslaget meldte det («ok», «error», «blocked» …).
    # Uden feltet kunne den gemte tur kun gaette, og den gaettede «done» for
    # ALT: 4.885 af 4.885 gemte resultater paa CT105 18/9-2026. Live stod en
    # fejl alene i traaden; efter genindlaesning var den en succes.
    status: str = ""
    client_card: dict | None = None
    # Internal source evidence; not model, client, log or replay data.
    source_ref: object | None = field(default=None, repr=False, compare=False)


# Hvilke udfald er en FEJL. Ét sted paa serveren, fordi to steder afgoer det:
# stroemmen (visible_runs_sse_v2) og den gemte tur (visible_turn_accumulator).
# Var reglen skrevet to gange, kunne en fejl staa alene live og forsvinde ved
# genindlaesning — det var praecis hvad der skete.
#
# Maengden er DESK' maengde (`FEJL_STATUS` i apps/jarvis-desk/src/lib/
# streamReducer.ts), fordi det er den brugeren ser live. Serveren havde kun
# {error, failed, denied}; desk regnede ogsaa blocked/timeout/… som fejl. En
# blokeret skrivning stod altsaa alene live og blev en succes efter
# genindlaesning. tests/test_fejlstatus_paritet.py laeser desk-filen og holder
# de to ens.
FEJL_STATUSSER = frozenset({
    "error", "failed", "blocked", "denied", "rejected", "timeout", "cancelled", "canceled",
})


def er_fejlstatus(status: object) -> bool:
    return str(status or "").strip().lower() in FEJL_STATUSSER


@dataclass(frozen=True, slots=True)
class ToolExchange:
    """One round of tool-calling: the assistant's tool_calls + the executed results.

    ``text`` is any prose the assistant emitted alongside the tool_calls in
    that round (often empty — many models only emit tool_calls without
    prose). ``tool_calls`` is the raw list of tool_call dicts the model
    produced (OpenAI-style ``{"id","type","function":{"name","arguments"}}``
    or Ollama's ``{"function":{"name","arguments"}}``). ``results`` are the
    executed outputs keyed back to those calls.
    """

    text: str
    tool_calls: list[dict]
    results: list[ToolResult]
    # Reasoning content from thinking-mode models — must be replayed in the
    # assistant message on followup turns (Deepseek requires this).
    reasoning_content: str = ""
    # Optional provider thinking-block signature (DeepSeek Messages API).
    reasoning_signature: str = ""
    # En ægte bruger-styring der landede MELLEM runder (Bjørn 7/10-2026).
    # Den hører i historikken, ikke i halen. Halen genopbygges hver runde, saa
    # en styring dér blev gensendt som en frisk brugerbesked i HVER runde —
    # modellen svarede den 12 gange for én besked. Historikken vokser
    # append-only: her staar styringen ÉN gang, i sin naturlige position, og
    # bliver en del af det cachelagrede praefiks fra naeste runde. DeepSeeks
    # praefiks-cache roeres derfor ikke.
    user_message: str = ""
    # MN-004 (Bjoern 9/12-2026): sat naar denne exchange blev genbrugt efter et
    # provider-failover. Uden markeringen ser det ud som om modellen husker sin
    # egen taenkning, mens den laeser en andens. Saettes med
    # ``dataclasses.replace`` — klassen er frozen.
    reasoning_translated: bool = False


# ── Adapter protocol ─────────────────────────────────────────────────────────


@runtime_checkable
class FollowupAdapter(Protocol):
    provider_id: str

    def stream_followup(
        self,
        *,
        model: str,
        base_messages: list[dict],
        exchanges: list[ToolExchange],
        tool_definitions: list[dict] | None = None,
        round_index: int = 0,
    ) -> Iterator[FollowupEvent]:
        ...
