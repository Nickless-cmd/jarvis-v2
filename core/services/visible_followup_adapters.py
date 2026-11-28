"""Per-provider follow-up adapters (split from ``visible_followup.py``).

Each adapter builds a provider-native request carrying the prior conversation,
the assistant's tool_calls, and the executed tool results, then streams the
response as :data:`FollowupEvent` values. Adapters never emit user-visible SSE
directly — the caller translates ``FollowupEvent`` into SSE + persistence.

Everything here is re-exported from ``core.services.visible_followup`` for
backward compatibility.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Iterator
from urllib import error as urllib_error
from urllib import request as urllib_request

from core.services import spild as _spild
from core.services.stream_failure_kind import (
    FailureKind,
    MalformedStreamPayload,
    classify_failure,
    compute_backoff_with_jitter,
    safe_decode_line,
    try_parse_json_line,
)
from core.services.visible_followup_events import (
    FollowupDelta,
    FollowupDone,
    FollowupEvent,
    FollowupFailed,
    FollowupReasoningDelta,
    FollowupToolCalls,
    ToolExchange,
    ToolResult,
    _observe_malformed_stream_payload,
)

_log = logging.getLogger(__name__)


_OLLAMA_MAX_FOLLOWUP_EXCHANGES = 10
_OLLAMA_MAX_TOOL_RESULT_CHARS = 8000


# ── Ollama adapter (preserves existing /api/chat NDJSON behavior) ────────────


def _billed_besked(tr) -> dict | None:
    """Pixels som en user-besked — eller None naar resultatet ikke bar et billede.

    Et `tool`-resultat kan ikke selv baere et billede i OpenAI-protokollen,
    saa billedet foelger som en user-besked (2026-09-06). Kun `read_attachment`
    paa en model der SELV kan se saetter feltet.
    """
    url = str(getattr(tr, "image_data_url", "") or "")
    if not url:
        return None
    return {
        "role": "user",
        "content": [
            {"type": "text", "text": "[vedhæftet billede — se selv]"},
            {"type": "image_url", "image_url": {"url": url}},
        ],
    }


def _billeder_efter_tool_svarene(messages: list[dict], billeder: list[dict]) -> None:
    """Laeg billederne EFTER alle tool-svarene i runden, ikke mellem dem.

    ## Hvad der var galt (29/9-2026)

    Billedet blev appendet lige efter DET tool-resultat der bar det. Havde
    runden flere vaerktoejskald, havnede user-beskeden midt imellem
    tool-svarene:

        assistant (2 tool_calls)
        tool  c1      <- read_attachment
        user          <- billedet
        tool  c2      <- bash

    OpenAI-protokollen kraever at ALLE tool-svar foelger umiddelbart efter
    assistent-beskeden. DeepSeek afviser med HTTP 400: «An assistant message
    with 'tool_calls' must be followed by tool messages responding to each
    'tool_call_id'.»

    Maalt paa CT105: 28 afbrudte ture over to doegn, foerste gang 28/9 kl.
    12:50 — da billederne begyndte at naa modellen. Betingelserne skal vaere
    opfyldt samtidig: han laeser et billede OG kalder mindst ét vaerktoej mere
    i samme runde. Derfor ramte den kun nogle gange, og derfor lignede den et
    udbyder-udfald.

    Modellen ser stadig pixels — de staar bare efter svarene i stedet for
    inde i dem. Baerer ingen resultater billeder, er listen uroert.
    """
    messages.extend(billeder)



def _dt_ind(session_id: str, tekst: str) -> None:
    """Notér én delta i delta-sporets punkt «ind» — fra UDBYDEREN.

    ## Hvorfor den er her og ikke kun i `visible_model_adapters`

    Første udgave af sporet sad kun på første pas. Målt 3/10-2026 gav to
    rigtige ture NUL «ind»-linjer mod to «ud» — fordi det meste af teksten i
    en synlig tur kommer fra de AGENTISKE RUNDER, og de yielder `FollowupDelta`
    herfra, ikke `VisibleModelDelta` derovre. Instrumenteringen sad på den vej
    der producerer mindst.

    Nøglen er sessionen, ikke run-id'et: run-id'et lever i en ContextVar der
    ikke følger med ind i arbejdstråden (målt samme dag, egen commit).

    IKKE DÆKKET: ollama-adapterens `stream_followup` (samme fil, det andet
    `FollowupDelta`-sted). Den har intet `session_id` i sin signatur, og et
    kontekst-opslag ville være netop den fejl der gjorde den første måling
    ubrugelig. Den betjener de autonome ture på ollama — ikke Bjørns synlige
    bane, som kører `deepseek/deepseek-v4-flash`. Skal den dækkes, skal
    session-id'et trådes eksplicit igennem.
    """
    try:
        from core.services import delta_trace as _dt
        if not _dt.taendt():
            return
        _dt.noter("ind", str(session_id or ""), len(tekst))
    except Exception:  # et spor maa aldrig vaelte en runde; alternativet er
        # at miste svaret, og det er altid vaerre end en manglende maaling.
        pass


from core.services.visible_followup_ollama import OllamaFollowupAdapter  # noqa: F401


# ── OpenAI-compatible adapter (GitHub Copilot, and room for openai proper) ──


class OpenAICompatFollowupAdapter:
    """Follow-up via OpenAI-compatible ``/chat/completions`` SSE streams.

    Emits proper structured tool messages:
    ``{"role": "tool", "tool_call_id": "...", "content": "..."}`` and a prior
    assistant turn with ``tool_calls`` so the model can link results back
    to calls. This is the contract documented in the OpenAI Chat Completions
    spec and honored by Copilot and OpenRouter.
    """

    def __init__(self, *, provider_id: str) -> None:
        self.provider_id = provider_id

    def _normalize_assistant_tool_calls(self, tool_calls: list[dict]) -> list[dict]:
        """Normalize assistant tool_calls to match the OpenAI chat-completions
        wire spec.

        Per spec, ``function.arguments`` must be a JSON-encoded string —
        not an object. Several providers (GitHub Copilot, OpenCode/MiniMax)
        reject requests where arguments is a dict with HTTP 400. We parse
        incoming tool_call args to dict in visible_runs; here we re-encode
        them on the way back out so every openai-compat provider is happy.
        """
        normalized: list[dict] = []
        for raw in tool_calls:
            tc = dict(raw or {})
            # CUTOFF-ROD (2026-06-30, verificeret): DeepSeek (og openai-spec)
            # KRÆVER type:"function" på HVERT tool_call. Manglede det i den
            # agentiske exchange → HTTP 400 "messages[N]: missing field `type`"
            # → HVER deepseek-followup-runde fejlede → tomt svar → cutoff-fallback
            # (Bjørns "dør hver gang han kalder et tool"). Sæt det altid.
            tc["type"] = "function"
            fn = dict(tc.get("function") or {})
            # Nogle modeller lægger name/arguments FLADT i stedet for i 'function'.
            if not fn and (tc.get("name") or tc.get("arguments") is not None):
                fn = {"name": tc.get("name") or "", "arguments": tc.get("arguments")}
                tc.pop("name", None)
                tc.pop("arguments", None)
            if fn:
                args = fn.get("arguments")
                if isinstance(args, dict):
                    fn["arguments"] = json.dumps(args, ensure_ascii=False)
                elif args is None:
                    fn["arguments"] = "{}"
                tc["function"] = fn
            normalized.append(tc)
        return normalized

    def _build_request(
        self, *, model: str, messages: list[dict], tool_definitions: list[dict] | None,
        temperature: float | None = None, top_p: float | None = None,
        tool_choice: str | None = None, extra_body: dict | None = None,
        spor: dict | None = None,
    ) -> urllib_request.Request:
        # `spor` er en MÅLING, ikke en indstilling: kalderen sender et tomt
        # dict ind og læser bagefter hvad der faktisk blev sendt. Et dict pr.
        # kald frem for tilstand på adapteren, som deles mellem samtidige runs.
        if self.provider_id == "github-copilot":
            # Lazy imports: these modules pull in auth state we don't want to
            # touch at module load.
            from core.auth.copilot_session import get_copilot_session_token, resolve_copilot_profile
            from core.runtime.settings import load_settings
            from core.services.non_visible_lane_execution import (
                _COPILOT_API_ROOT,
                _github_copilot_request_headers,
                _load_github_copilot_token,
            )
            from core.services.visible_model import _normalize_github_models_model_id

            profile = resolve_copilot_profile(load_settings().visible_auth_profile or "default")
            _load_github_copilot_token(profile=profile)
            session_token = get_copilot_session_token(profile=profile)
            normalized_model = _normalize_github_models_model_id(model)
            payload: dict[str, object] = {
                "model": normalized_model,
                "messages": messages,
                "stream": True,
            }
            if tool_definitions:
                # Copilot chat/completions currently enforces max 128 tools.
                # Without this cap the followup stream fails with HTTP 400 and
                # visible runs are interrupted mid tool-calling loop.
                payload["tools"] = list(tool_definitions)[:128]
            return urllib_request.Request(
                f"{_COPILOT_API_ROOT}/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers=_github_copilot_request_headers(
                    session_token, accept="text/event-stream"
                ),
                method="POST",
            )

        # Generic openai-compat provider (opencode, groq, openrouter, mistral,
        # nvidia-nim, sambanova). Look up base_url + credentials via the cheap
        # provider runtime so we don't duplicate config here.
        from core.services.cheap_provider_runtime import (
            _OPENAI_COMPATIBLE_PROVIDERS,
            _require_credentials,
            provider_runtime_defaults,
        )

        if self.provider_id not in _OPENAI_COMPATIBLE_PROVIDERS:
            raise RuntimeError(
                f"OpenAICompatFollowupAdapter: no request builder for provider '{self.provider_id}'"
            )

        defaults = provider_runtime_defaults(self.provider_id)
        base_url = str(defaults.get("base_url") or "").rstrip("/")
        # Auth profile lookup — provider name og auth profile er ikke altid
        # det samme (deepseek bruger fx "default" profil, ikke "deepseek").
        # Fald tilbage til provider name hvis registry-entry mangler.
        try:
            from core.runtime.provider_router import load_provider_router_registry
            _registry = load_provider_router_registry()
            _auth_profile = ""
            for _p in _registry.get("providers") or []:
                if str(_p.get("provider") or "") == self.provider_id:
                    _auth_profile = str(_p.get("auth_profile") or "").strip()
                    break
            _auth_profile = _auth_profile or self.provider_id
        except Exception:
            _auth_profile = self.provider_id
        credentials = _require_credentials(
            profile=_auth_profile, provider=self.provider_id
        )
        api_key = str(credentials.get("api_key") or "").strip()
        from core.services.followup_output_budget import followup_max_tokens

        payload: dict[str, object] = {
            "model": model,
            "messages": messages,
            "stream": True,
            # Without explicit max_tokens, MiniMax/OpenCode caps at ~512 and
            # cuts the assistant off mid-sentence; 4096 is plenty for them.
            # DeepSeek thinking-mode counts REASONING against max_tokens, so
            # 4096 there meant "think for ~32 s, then finish_reason=length with
            # zero text" (Bjørn's cutoff ghost, measured 2026-09-04) — DeepSeek
            # gets a budget that fits reasoning + answer. See
            # followup_output_budget.
            "max_tokens": followup_max_tokens(self.provider_id, model),
        }
        if extra_body:
            payload.update(dict(extra_body))
        self._last_payload = payload
        # include_usage → DeepSeek sender en afsluttende chunk med usage (inkl.
        # prompt_cache_hit/miss_tokens) så cache_telemetri kan måle hver RUNDE.
        # Kun deepseek (native cache); andre providere rører vi ikke.
        if self.provider_id == "deepseek":
            payload["stream_options"] = {"include_usage": True}
        # Lav agentisk temperatur (anti-hallucination). DeepSeek thinking-modeller
        # ignorerer den server-side; non-thinking (deepseek-chat) + andre compat-
        # providere honorerer den. None = udeladt (provider-default).
        if temperature is not None:
            payload["temperature"] = float(temperature)
        if top_p is not None:
            payload["top_p"] = float(top_p)
        if tool_definitions:
            from core.services.cheap_provider_runtime import _normalize_tools_for_openai_chat
            payload["tools"] = _normalize_tools_for_openai_chat(list(tool_definitions))
            if spor is not None:
                spor["tools_advertised"] = len(payload["tools"])
            # tool_choice="none" tvinger prosa-svar uden at fjerne tools-arrayet →
            # cache-prefixet [system,tools] forbliver stabilt. Kun meningsfuldt når
            # der ER tools at vælge fra.
            if tool_choice is not None:
                payload["tool_choice"] = tool_choice
                # 2026-09-05: DeepSeek afviser kombinationen med HTTP 400
                # «Thinking mode does not support this tool_choice». Fejlen kom
                # foerst frem i dag, fordi thinking-mode indtil da aldrig naaede
                # frem til DeepSeek — rettelsen af DET blottede denne. Symptomet
                # var et tool-kald der blinkede og forsvandt, og saa et cut:
                # foelgerunden doede paa 400 og runnet blev interrupted.
                #
                # Vi dropper ikke tool_choice, for den er selve mekanismen der
                # tvinger et prosa-svar UDEN at fjerne tools-arrayet (og dermed
                # braekke cache-praefikset). I stedet slaas thinking fra netop
                # paa den runde. Det er afslutnings-runden — et resumé af
                # arbejde der allerede er gjort — saa raesonnement er overfloedigt
                # dér, og begge mekanismer overlever.
                if isinstance(payload.get("thinking"), dict) and \
                        str(payload["thinking"].get("type") or "") == "enabled":
                    payload["thinking"] = {"type": "disabled"}
                    payload.pop("reasoning_effort", None)
                    # Måles fra 7/9: begrundelsen ovenfor handler om
                    # AFSLUTNINGS-runden, hvor et resumé ikke kræver
                    # ræsonnement. Men `tool_choice="required"` bruges nu også
                    # på den TVUNGNE runde, hvor modellen netop skal ræsonnere
                    # sig frem til hvilket værktøj. Om det er dét der koster de
                    # 22 %, ved vi ikke — derfor noteres det.
                    if spor is not None:
                        spor["thinking_disabled"] = True
        # Gated fuld-payload-dump (touch /tmp/jarvis-prompt-dump). Her er
        # `payload` 100 % færdigbygget — inkl. tools, tool_choice og de
        # thinking-justeringer der ellers kun ses i koden. Se prompt_dump.py.
        try:
            from core.services import prompt_dump as _pd
            _pd.dump_payload(
                provider=self.provider_id, model=model,
                messages=payload.get("messages"),
                tools=payload.get("tools"), lane="visible-followup",
                params={k: v for k, v in payload.items()
                        if k not in ("messages", "tools", "model")},
            )
        except Exception:  # self-safe: en dump maa ikke kaste ind i stream-stien
            pass
        return urllib_request.Request(
            f"{base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
                # OpenCode is fronted by Cloudflare and blocks the default
                # Python urllib user-agent (HTTP 403 error code 1010). Set
                # the same UA we use on first-pass calls via _http_json.
                "User-Agent": "jarvis-v2/cheap-lane",
            },
            method="POST",
        )

    def _serialize_exchanges(self, exchanges: list[ToolExchange]) -> list[dict]:
        """Turn accumulated exchanges into OpenAI-compat tool messages.

        For each exchange:
          ``{"role": "assistant", "content": <text>, "tool_calls": [...]}``
          ``{"role": "tool", "tool_call_id": "...", "name": "...", "content": "..."}``
          (one tool message per result)

        ``tool_call_id`` is required by spec. If a result lacks an id we
        still include the message with ``name`` only — some providers
        tolerate this; others reject it, in which case the follow-up fails
        cleanly via :class:`FollowupFailed`.
        """
        messages: list[dict] = []
        for exch in exchanges:
            # En bruger-styring der landede mellem runder: ÉN gang, i sin
            # naturlige position — ikke i halen (se ToolExchange.user_message).
            if exch.user_message:
                messages.append({"role": "user", "content": exch.user_message})
                # En ren styrings-baerer (ingen tekst, ingen kald, ingen svar)
                # maa ikke efterlade et TOMT assistant-turn lige efter
                # brugerens besked. Se ToolExchange.user_message.
                if not exch.text and not exch.tool_calls and not exch.results:
                    continue
            assistant_msg: dict[str, object] = {
                "role": "assistant",
                "content": exch.text,
            }
            # 4. sep 2026: aldrig `"tool_calls": []` — se OllamaFollowupAdapter.
            # Roden: hollow-promise-nudgen appender en ToolExchange(tool_calls=[])
            # og fortsætter; næste runde replayer den → DeepSeek HTTP 400 →
            # "followup-round-N-provider-error" → turen interrupted.
            _tcs = self._normalize_assistant_tool_calls(list(exch.tool_calls))
            if _tcs:
                assistant_msg["tool_calls"] = _tcs
            # Thinking-mode replay: Deepseek v4-pro/reasoner requires the
            # reasoning_content from the prior assistant turn to be sent
            # back verbatim, otherwise the API rejects with
            # "reasoning_content must be passed back to the API".
            if exch.reasoning_content:
                assistant_msg["reasoning_content"] = exch.reasoning_content
            messages.append(assistant_msg)
            _billeder: list[dict] = []
            for tr in exch.results:
                tool_msg: dict[str, object] = {
                    "role": "tool",
                    "content": tr.content,
                }
                if tr.tool_call_id:
                    tool_msg["tool_call_id"] = tr.tool_call_id
                if tr.tool_name:
                    tool_msg["name"] = tr.tool_name
                messages.append(tool_msg)
                _billede = _billed_besked(tr)
                if _billede is not None:
                    _billeder.append(_billede)
            # EFTER alle tool-svarene — se `_billeder_efter_tool_svarene`.
            _billeder_efter_tool_svarene(messages, _billeder)
        return messages

    def stream_followup(
        self,
        *,
        model: str,
        base_messages: list[dict],
        exchanges: list[ToolExchange],
        tool_definitions: list[dict] | None = None,
        round_index: int = 0,
        thinking_mode: str = "think",
        temperature: float | None = None,
        top_p: float | None = None,
        tool_choice: str | None = None,
        run_id: str = "",
        session_id: str = "",
        autonomous: bool = False,
        trailing_messages: list[dict] | None = None,
        _length_retry: bool = False,
    ) -> Iterator[FollowupEvent]:
        from core.services.visible_model import (
            _chat_completion_stream_is_terminal,
            _extract_chat_completion_delta,
            _extract_chat_completion_reasoning,
            _finalize_openai_tool_calls,
            _iter_sse_events,
            _merge_openai_tool_call_deltas,
        )

        # DeepSeek thinking-mode er REQUEST-PARAMS siden alias-pensioneringen
        # 24/7 (deepseek-chat/-reasoner dør): fast → thinking disabled, think →
        # reasoning_effort=high, deep → max. Første pas sendte dem; følge-
        # runderne swappede kun modelnavnet (som ikke længere swapper) → fast/
        # deep gjaldt kun runde 0, og #1453-rescue + syntese kørte MED thinking.
        # Nu samme params som første pas, hele turen. Andre providere: uændret.
        _mode_body: dict | None = None
        if self.provider_id == "deepseek":
            from core.services.cheap_provider_runtime_adapters import (
                deepseek_request_for_thinking_mode,
            )
            model, _mode_body = deepseek_request_for_thinking_mode(model, thinking_mode)
            # A/B 5/10-2026: en andel af runs koerer MELLEM-runderne uden
            # raesonnering. 32,9 % af alt output er raesonnering, og latensen er
            # naesten linjaer i output (2,69 s ved 0-400 ud, 14,10 s ved 1600+).
            # Men det er HER han vaelger vaerktoej, saa kvalitetsprisen er umaalt
            # — kommentaren ved tool_choice-grenen nedenfor noterer selv tvivlen.
            # Armen er en ren funktion af run_id, saa analysen kan regne den ud
            # bagefter uden en ny kolonne. Andelen staar i runtime.json
            # (`raesonnering_daempet_procent`); 0 slaar forsoeget helt fra.
            from core.services.raesonnering_eksperiment import daemp_krop
            _mode_body, _raeson_daempet = daemp_krop(
                _mode_body, run_id, thinking_mode=thinking_mode,
            )
            if _raeson_daempet:
                _log.info(
                    "raesonnering-ab: run=%s runde=%d arm=daempet", run_id, round_index
                )

        # Legacy assistant-turns uden reasoning_content: Deepseek thinking-mode
        # afviser hele requesten hvis feltet mangler. Tidligere strippede vi
        # turn'en — det fjernede kontekst og fik Jarvis til at "glemme" prior
        # samtale. Tilføjer placeholder reasoning i stedet så indholdet
        # bevares. Strip kun fra base_messages — current-run exchanges har
        # reasoning_content via _serialize_exchanges.
        from core.services.deepseek_modelnavne import er_thinking_model
        _is_thinking_model = er_thinking_model(model, provider=self.provider_id)
        if _is_thinking_model:
            _LEGACY_REASONING_PLACEHOLDER = (
                "[legacy turn — reasoning trace not preserved before "
                "reasoning_content persistence shipped]"
            )
            base_messages = [
                (
                    m if not (
                        m.get("role") == "assistant"
                        and not str(m.get("reasoning_content") or "").strip()
                    )
                    else {**m, "reasoning_content": _LEGACY_REASONING_PLACEHOLDER}
                )
                for m in base_messages
            ]

        # Halen haeftes paa EFTER historikken. Laa den i base_messages, sad den
        # foran alle exchanges — og en besked der kommer og gaar dér forskyder
        # hele resten og braekker praefiks-cachen. Se noten i visible_runs.
        messages = (list(base_messages) + self._serialize_exchanges(exchanges)
                    + list(trailing_messages or []))

        # Belt-and-suspenders: even after _is_thinking_model patch above
        # covered base_messages, current-run exchanges can still arrive
        # without reasoning_content (e.g., model returned empty reasoning,
        # or a tool-call round captured no thinking trace). Deepseek
        # thinking-mode rejects the entire request with HTTP 400 if ANY
        # assistant message lacks reasoning_content. Patch the merged
        # message list once, right before send.
        from core.services.deepseek_modelnavne import er_thinking_model
        if er_thinking_model(model, provider=self.provider_id):
            _PLACEHOLDER = (
                "[reasoning trace not captured for this turn — preserving "
                "field so deepseek thinking-mode accepts the request]"
            )
            messages = [
                (
                    m if not (
                        m.get("role") == "assistant"
                        and not str(m.get("reasoning_content") or "").strip()
                    )
                    else {**m, "reasoning_content": _PLACEHOLDER}
                )
                for m in messages
            ]

        if self.provider_id == "deepseek":
            _has_rc = sum(
                1 for m in messages
                if m.get("role") == "assistant" and str(m.get("reasoning_content") or "").strip()
            )
            _no_rc = sum(
                1 for m in messages
                if m.get("role") == "assistant" and not str(m.get("reasoning_content") or "").strip()
            )
            if _no_rc and er_thinking_model(model, provider=self.provider_id):
                _log.warning(
                    "deepseek followup round=%d model=%s missing reasoning_content on %d assistants — patching",
                    round_index, model, _no_rc,
                )

        # Sonde for tvungne runder — fyldes af _build_request, læses ved DONE.
        # SKAL stå før byggeren; første udgave satte den bagefter, hvilket
        # ville have kastet UnboundLocalError på hver eneste følgerunde.
        _spor: dict = {}
        try:
            from core.services.followup_output_budget import nonthinking_retry_body
            req = self._build_request(
                model=model, messages=messages, tool_definitions=tool_definitions,
                temperature=temperature, top_p=top_p, tool_choice=tool_choice,
                extra_body={**(_mode_body or {}),
                            **(nonthinking_retry_body() if _length_retry else {})} or None,
                spor=_spor,
            )
        except Exception as e:
            _log.error(
                "%s followup round %d request-build failed: %s",
                self.provider_id,
                round_index,
                e,
                exc_info=True,
            )
            yield FollowupFailed(
                round_index=round_index,
                error=str(e) or "build-failed",
                summary=f"followup-round-{round_index + 1}-build-error: {e}",
                # A request-build failure is a local/config fault — never retry.
                failure_kind=FailureKind.INVALID_REQUEST,
                http_status=None,
            )
            return

        parts: list[str] = []
        reasoning_parts: list[str] = []
        tool_call_accumulator: dict[int, dict] = {}
        # DSML-leak filter for followup-rounds (Deepseek v4-pro/flash kan
        # spille sin interne tool-call DSL ud i delta.content sammen med
        # struktureret tool_calls — første-pass har allerede filteret,
        # men followup-runder gik gennem en separat SSE-parser uden det.)
        from core.services.cheap_provider_runtime import (
            _strip_dsml_leak, contains_dsml_tool_intent,
        )
        _dsml_in_block = False
        _dsml_buffer = ""
        _dsml_probe = ""
        _dsml_intent_seen = False
        import time as _time
        _t0 = _time.monotonic()
        _ttfb_ms: int | None = None
        _prompt_chars = sum(len(str(m.get("content", ""))) for m in messages)
        _usage: dict | None = None
        _terminal_seen = False
        _finish_reason = ""

        try:
            with urllib_request.urlopen(req, timeout=180) as response:
                # Maale-noeglen er sessionen — se `delta_trace.noter`. Uden den
                # maaler laese-sporet ingenting.
                for event in _iter_sse_events(
                        response, maale_noegle=str(session_id or "")):
                    if _ttfb_ms is None:
                        _ttfb_ms = int((_time.monotonic() - _t0) * 1000)
                    # include_usage: DeepSeek sender en afsluttende chunk med usage.
                    _u = event.get("usage") if isinstance(event, dict) else None
                    if _u:
                        _usage = _u
                    delta = _extract_chat_completion_delta(event)
                    if delta:
                        _dsml_probe = (_dsml_probe + delta)[-1024:]
                        if contains_dsml_tool_intent(_dsml_probe):
                            _dsml_intent_seen = True
                        _dsml_buffer += delta
                        safe, _dsml_buffer, _dsml_in_block = _strip_dsml_leak(
                            _dsml_buffer, _dsml_in_block
                        )
                        if safe:
                            parts.append(safe)
                            _dt_ind(session_id, safe)
                            yield FollowupDelta(delta=safe)
                    reasoning_delta = _extract_chat_completion_reasoning(event)
                    if reasoning_delta:
                        reasoning_parts.append(reasoning_delta)
                        yield FollowupReasoningDelta(delta=reasoning_delta)
                    _merge_openai_tool_call_deltas(tool_call_accumulator, event)
                    if _chat_completion_stream_is_terminal(event):
                        # Capture WHY the provider ended the stream before we
                        # throw it away (2026-08-04 rod-årsag: finish_reason was
                        # accepted as terminal unconditionally, so "length"
                        # truncation looked like a clean success). Thread it into
                        # FollowupDone so the agentic pump can treat truncation
                        # as an interrupted round, not a success.
                        try:
                            _choices = event.get("choices") or []
                            _fr0 = (_choices[0] or {}).get("finish_reason") if _choices else ""
                            _finish_reason = str(_fr0 or "").strip()
                        except Exception:
                            _finish_reason = ""
                        # 2026-09-05: FØR brød vi her. Naar runden ender med
                        # TOOL_CALLS sender DeepSeek sin usage-chunk EFTER
                        # terminal-chunken — saa `_usage` forblev tom, og baade
                        # cache-telemetrien og hovedbogen fik nul for praecis de
                        # runder der fylder mest. Vi draener resten af streamen
                        # ([DONE] afslutter den alligevel) og bryder foerst naar
                        # vi ogsaa HAR usage, saa raekkefoelgen ikke er noget vi
                        # gaetter paa.
                        if _usage is not None:
                            break
                        _terminal_seen = True
                        continue
                    if _terminal_seen and _usage is not None:
                        break
        except urllib_error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                body = ""
            summary = f"followup-round-{round_index + 1}-provider-error: HTTP {exc.code}"
            if body:
                summary = f"{summary}: {body[:180]}"
            _log.error(
                "%s followup round %d HTTP %s: %s",
                self.provider_id,
                round_index,
                exc.code,
                body,
            )
            _status = int(getattr(exc, "code", 0) or 0) or None
            _kind, _ = classify_failure(http_status=_status, error_text=f"{summary} {body}")
            yield FollowupFailed(
                round_index=round_index, error=summary, summary=summary,
                failure_kind=_kind, http_status=_status,
            )
            return
        except Exception as exc:
            summary = f"followup-round-{round_index + 1}-provider-error: {exc or 'unknown'}"
            if "timed out" in str(exc).lower():
                summary = f"followup-round-{round_index + 1}-timeout"
            _log.error(
                "%s followup round %d failed: %s",
                self.provider_id,
                round_index,
                exc,
                exc_info=True,
            )
            _kind, _ = classify_failure(http_status=None, error_text=str(exc))
            yield FollowupFailed(
                round_index=round_index,
                error=str(exc) or "unknown",
                summary=summary,
                failure_kind=_kind,
                http_status=None,
            )
            return

        tool_calls = [
            tool_call_accumulator[idx] for idx in sorted(tool_call_accumulator.keys())
        ]
        tool_calls = _finalize_openai_tool_calls(tool_calls)
        _total_ms = int((_time.monotonic() - _t0) * 1000)
        text_chars = sum(len(p) for p in parts)
        tool_call_count = len(tool_calls)
        if text_chars == 0 and tool_call_count > 0:
            # DeepSeek thinking-mode sender content i reasoning_content
            # i stedet for content — så text_chars=0 er normalt når
            # modellen producerer tool_calls. Nedgrader WARNING til INFO
            # for at undgå log-støj.
            _log.info(
                "visible-latency provider=%s round=followup-%d prompt_chars=%d ttfb_ms=%s total_ms=%d text_chars=%d tool_calls=%d",
                self.provider_id,
                round_index,
                _prompt_chars,
                _ttfb_ms if _ttfb_ms is not None else -1,
                _total_ms,
                text_chars,
                tool_call_count,
            )
        else:
            _log.warning(
                "visible-latency provider=%s round=followup-%d prompt_chars=%d ttfb_ms=%s total_ms=%d text_chars=%d tool_calls=%d",
                self.provider_id,
                round_index,
                _prompt_chars,
                _ttfb_ms if _ttfb_ms is not None else -1,
                _total_ms,
                text_chars,
                tool_call_count,
            )
        # ── Per-runde cache-telemetri (2026-06-30) ───────────────────────────
        # Skriv ÉN linje pr. agentisk runde med prefix-hash + faktiske cache-tal,
        # så vi kan verificere RUNDE FOR RUNDE at [system,tools]-prefixet er
        # stabilt (tool_choice-fixet) og at cachen holder. Self-safe.
        try:
            if self.provider_id == "deepseek":
                from core.services.cache_telemetry import (
                    component_signatures, prefix_signature, record_visible_cache,
                )
                _sys = ""
                for _m in messages:
                    if _m.get("role") == "system":
                        _sys = str(_m.get("content") or "")
                        break
                # `payload` lever i _build_request — her hed den ALDRIG noget
                # (NameError slugt af except → per-runde cache-telemetri var død).
                _tools = (getattr(self, "_last_payload", None) or {}).get("tools")
                _sha, _plen = prefix_signature(_sys, _tools)
                _parts = component_signatures(messages, _tools)
                _ch = int((_usage or {}).get("prompt_cache_hit_tokens") or 0)
                _cm = int((_usage or {}).get("prompt_cache_miss_tokens") or 0)
                from core.identity.workspace_context import current_session_id
                record_visible_cache(
                    run_id=run_id, round_index=round_index, autonomous=autonomous,
                    lane="visible", provider=self.provider_id, model=model,
                    prefix_sha=_sha, prefix_len=_plen, cache_hit=_ch, cache_miss=_cm,
                    # `session_id` traades eksplicit igennem som `run_id` (30/9-2026).
                    # `stream_followup` er en GENERATOR: dens krop koerer i
                    # forbrugerens kontekst, og ctxvar'en som `visible_runs:1400`
                    # saetter naar den ikke herind. Maalt: session_id var tom paa
                    # 3.115 af 3.115 telemetri-raekker, saa intet kunne grupperes
                    # pr. session — praecis det spoergsmaal maalingen stod og
                    # manglede. Ctxvar'en beholdes som fallback, saa ingen sti
                    # bliver daarligere end i dag.
                    session_id=session_id or current_session_id(), **_parts,
                )
        except Exception:
            pass
        # ── HOVEDBOGEN SÅ KUN HVER FEMTE KALD (2026-09-05) ───────────────────
        # `record_cost` blev kaldt for FØRSTE pas, aldrig for de agentiske
        # følge-runder. Målt 4. september: 96 første-pas mod 380 følge-runder
        # til DeepSeek — hovedbogen kendte 20 % af kaldene. Hver runde sender
        # HELE samtalen igen (op til 160k tokens), så de manglende 80 % er ikke
        # småpenge: bogført $2,28 for 1.-5. sep, mens saldoen faldt ~$12.
        # Uden dette er ethvert forbrugstal i Centralen 5× for lavt.
        try:
            from core.costing.ledger import record_cost
            from core.services.llm_pricing import compute_cost_usd
            _u = _usage or {}
            _in = int(_u.get("prompt_tokens") or 0)
            _out = int(_u.get("completion_tokens") or 0)
            _hit = int(_u.get("prompt_cache_hit_tokens") or 0)
            _miss = int(_u.get("prompt_cache_miss_tokens") or 0)
            # Tænke-tokens er en DELMÆNGDE af completion_tokens (DeepSeek:
            # `completion_tokens_details.reasoning_tokens`) — de er allerede
            # betalt som output, så prisen røres ikke. Kolonnen gør det bare
            # målbart hvor meget af output der er tænkning. `_usage` er HELE
            # usage-chunken (samme blok som hit/miss læses fra), så detaljerne
            # er i scope her uden at gå gennem streaming-adapteren.
            _reas = int(
                (_u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
            )
            if _in or _out:
                record_cost(
                    lane="agentic_round",
                    provider=self.provider_id,
                    model=model,
                    input_tokens=_in,
                    output_tokens=_out,
                    cache_hit_tokens=_hit,
                    cache_miss_tokens=_miss,
                    reasoning_tokens=_reas,
                    cost_usd=compute_cost_usd(
                        self.provider_id, model,
                        cache_hit_tokens=_hit, cache_miss_tokens=_miss,
                        output_tokens=_out, input_tokens=_in,
                    ),
                    run_id=str(run_id or ""),
                )
        except Exception as _cost_exc:
            _log.debug("followup round-omkostning ikke bogfoert: %s", _cost_exc)
        # ── DSML-TAIL-FLUSH (Bjørn 4. jul — cutoff-spøgelset) ──────────────────
        # _strip_dsml_leak holder en HALE tilbage der KUNNE være starten på DSML-
        # openeren "<｜｜DSML…" — inkl. et BART "<" (den starter med "<"). Ved
        # stream-slut blev _dsml_buffer ALDRIG flushet ind i teksten → ethvert svar
        # hvis sidste chunk ender på "<" (fx "hvis x < y", en tag/kode-stump, en
        # sammenligning) mistede halen fra BÅDE de streamede deltas OG den persisterede
        # tekst → 'completed'-men-afkortet-midt-i-sætning, INGEN fejl, sporadisk. De
        # streamede-vs-persisterede redningsnet fanger den IKKE (begge taber SAMME
        # bytes). Fix: flush residualen når vi IKKE er i en ægte (uafsluttet) DSML-blok
        # — en tilbageholdt prefix der aldrig blev en rigtig opener er legitim brugertekst.
        if _dsml_buffer and not _dsml_in_block:
            parts.append(_dsml_buffer)
            _dt_ind(session_id, _dsml_buffer)
            yield FollowupDelta(delta=_dsml_buffer)
            _dsml_buffer = ""
        elif _dsml_buffer and _dsml_in_block:
            # Uafsluttet ægte DSML-blok → behold undertrykkelsen, men gør tabet SYNLIGT.
            try:
                from core.services.central_core import central as _central_dsml
                _central_dsml().observe({
                    "cluster": "stream", "nerve": "dsml_tail_dropped",
                    "run_id": str(run_id or ""), "provider": str(self.provider_id or ""),
                    "model": str(model or ""), "residual_len": len(_dsml_buffer),
                    "in_block": True,
                })
            except Exception:
                pass
        # ── BACKSTOP (2026-09-04): reasoning ate the whole budget ─────────────
        # finish_reason=length with NO text and NO tool call = the model thought
        # until max_tokens and never answered. The agentic loop cannot continue
        # an empty round (its "fortsæt" needs partial text) and would exit
        # completed-truncated → Bjørn sees the previous round's "henter det
        # sidste stykke:" and then nothing. Re-run this round ONCE with thinking
        # disabled: same messages, same tools, an answer instead of silence.
        try:
            from core.services.followup_output_budget import (
                reasoning_exhausted, supports_nonthinking_retry,
            )
            _do_retry = (
                not _length_retry
                and reasoning_exhausted(
                    finish_reason=_finish_reason, text="".join(parts), tool_calls=tool_calls)
                and supports_nonthinking_retry(self.provider_id, model)
            )
        except Exception:
            _do_retry = False
        if _do_retry:
            _log.warning(
                "%s followup round=%d reasoning exhausted max_tokens (reasoning_chars=%d, "
                "finish_reason=length, no text/tool) → retry once with thinking disabled",
                self.provider_id, round_index, sum(len(r) for r in reasoning_parts),
            )
            try:
                from core.services.central_core import central as _central_rx
                _central_rx().observe({
                    "cluster": "followup", "nerve": "reasoning_budget_exhausted",
                    "run_id": str(run_id or ""), "provider": str(self.provider_id or ""),
                    "model": str(model or ""), "round": int(round_index),
                    "reasoning_chars": sum(len(r) for r in reasoning_parts),
                    "retry": "nonthinking",
                })
            except Exception:
                pass
            yield from self.stream_followup(
                model=model, base_messages=base_messages, exchanges=exchanges,
                tool_definitions=tool_definitions, round_index=round_index,
                thinking_mode="fast", temperature=temperature, top_p=top_p,
                tool_choice=tool_choice, run_id=run_id, session_id=session_id,
                autonomous=autonomous,
                _length_retry=True,
            )
            return
        # ── MÅLING af den tvungne runde (Bjørn 7/9-2026) ────────────────────
        # Kun `required` — det er den runde hvor modellen SKAL kalde noget, og
        # den eneste hvor et nul er interessant. Måler, ændrer intet.
        if str(tool_choice or "") == "required":
            try:
                from core.services.forced_tool_choice_probe import note_forced_round
                note_forced_round(
                    run_id=str(run_id or ""), provider=str(self.provider_id or ""),
                    model=str(model or ""), round_index=int(round_index),
                    finish_reason=str(_finish_reason or ""),
                    tool_calls=len(tool_calls or []),
                    text_chars=len("".join(parts)),
                    reasoning_chars=len("".join(reasoning_parts)),
                    tools_advertised=int(_spor.get("tools_advertised") or 0),
                    thinking_disabled=bool(_spor.get("thinking_disabled")),
                )
            except Exception:
                pass
        if tool_calls:
            yield FollowupToolCalls(tool_calls=tool_calls)
        yield FollowupDone(
            text="".join(parts),
            reasoning_content="".join(reasoning_parts),
            finish_reason=_finish_reason,
            pending_tool_intent=_dsml_intent_seen,
        )


# Preserve the public adapter import path.
from core.services.visible_followup_codex import CodexFollowupAdapter  # noqa: F401
