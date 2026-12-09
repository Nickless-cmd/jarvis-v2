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


class OllamaFollowupAdapter:
    """Follow-up via Ollama's ``/api/chat`` streaming NDJSON endpoint.

    Uses the modern OpenAI-spec tool message format: assistant turns carry
    structured ``tool_calls``, and results are sent back as ``role=tool``
    messages with ``tool_call_id`` linking them to the originating call.
    Modern Ollama (0.2+) and modern instruction-tuned models (Qwen3+,
    Llama 3+, deepseek-v4 etc.) are all trained on this format and continue
    agentic loops naturally — no soft "you may call more tools" prompt
    needed.

    Historical context: until 2026-04-25 this adapter packed tool results
    into a synthetic *user* message ("[tool_name]:\\nresult ... Please
    respond. You may call additional tools."). That worked OK for old
    models (Llama 2, tiny Qwens) but starved newer ones of the structural
    cue they were trained on. Symptom: the model would write a "Lad mig X"
    plan in prose and end its turn instead of emitting another tool_call.
    Switching to the structured format gives the same agentic-loop quality
    we always had on the GitHub Copilot path.
    """

    provider_id = "ollama"

    def _normalize_tool_calls(self, tool_calls: list[dict]) -> list[dict]:
        """Replay tool_calls — men REPARÉR afkortede/malformede argument-strenge først.

        Ollama's /api/chat accepterer ``arguments`` som dict. MEN hvis et tidligere tool-kald
        blev cuttet midt i stream'en (model-output afbrudt) er ``arguments`` en AFKORTET streng
        som ``{"path": "/foo`` — ollama afviser så HELE followup-request-body'en med HTTP 400
        'Value looks like object, but can't find closing "}" symbol'. Det dræber hele runden
        (cut-off: "spinner → stop → intet"). Tool'et er ALLEREDE kørt; argumenterne er kun
        replay-kontekst → ved uparselig streng falder vi tilbage til {} fremfor at vælte runden.
        """
        out: list[dict] = []
        for raw in tool_calls:
            if not isinstance(raw, dict):
                continue
            tc = dict(raw)
            # arguments kan ligge top-level (tc["arguments"]) eller under function-dict'en.
            self._repair_arguments(tc)
            fn = tc.get("function")
            if isinstance(fn, dict):
                fn = dict(fn)            # kopiér så vi ikke muterer kilde-exchanges
                self._repair_arguments(fn)
                tc["function"] = fn
            out.append(tc)
        return out

    @staticmethod
    def _repair_arguments(container: dict) -> None:
        """Hvis container['arguments'] er en STRENG der ikke er gyldig JSON → erstat med {}.
        Dict-argumenter (ollama-native) og gyldige JSON-strenge røres ikke."""
        if "arguments" not in container:
            return
        args = container.get("arguments")
        if not isinstance(args, str):
            return
        s = args.strip()
        if not s:
            container["arguments"] = {}
            return
        try:
            import json as _json
            parsed = _json.loads(s)
            # Gyldig JSON-streng → PARSE til dict (ollama-native: /api/chat foretrækker
            # ``arguments`` som dict, jf. docstring). FØR (2026-06-29) lod vi strengen stå
            # → ollama RE-PARSER den selv, og en afkortet/grænse-ramt streng (fx write_file
            # med en KÆMPE spec som content) → HTTP 400 'Value looks like object, but can't
            # find closing "}" symbol' → hele runden dør. Sender vi en færdig dict, re-parser
            # ollama aldrig en streng → fejlen er umulig. Ikke-dict (liste/skalar) → {}.
            container["arguments"] = parsed if isinstance(parsed, dict) else {}
        except Exception:
            container["arguments"] = {}  # afkortet/malformet → safe fallback

    def _compact_exchanges(self, exchanges: list[ToolExchange]) -> list[ToolExchange]:
        """Bound Ollama follow-up replay so long tool loops do not 400.

        Ollama cloud accepts large contexts, but repeated structured
        assistant/tool turns with full file contents can still make
        /api/chat reject the payload in later rounds. Keep recent tool
        history and trim each tool result; durable checkpoints retain the
        full local details outside the provider payload.
        """
        bounded = list(exchanges)[-_OLLAMA_MAX_FOLLOWUP_EXCHANGES:]
        compacted: list[ToolExchange] = []
        for exch in bounded:
            results: list[ToolResult] = []
            for tr in exch.results:
                content = str(tr.content or "")
                if len(content) > _OLLAMA_MAX_TOOL_RESULT_CHARS:
                    # SPILD frem for klip (20/9-2026). Før stod her kun «N
                    # chars omitted», og halen var reelt væk — kaldte han om,
                    # fik han samme klip igen. Nu ligger hele resultatet i en
                    # privat fil, og modellen får stien med. Lykkes skrivningen
                    # ikke, klipper vi som før: et resultat må ikke gå tabt
                    # fordi disken sagde nej.
                    i_alt = len(content)
                    hoved = content[:_OLLAMA_MAX_TOOL_RESULT_CHARS]
                    sti, _ref_id = _spild.gem_med_reference(
                        content, vaerktoej=str(tr.tool_name or ""))
                    if sti:
                        content = hoved + _spild.henvisning(
                            sti, vist=_OLLAMA_MAX_TOOL_RESULT_CHARS, i_alt=i_alt)
                        if _ref_id:
                            # Referencen annonceres sammen med stien, saa den
                            # gamle vej ikke er den eneste adgang til indholdet.
                            content += f"\n[ref:{_ref_id}]"
                    else:
                        content = hoved + (
                            f"\n\n[tool result truncated for follow-up context; "
                            f"{i_alt - _OLLAMA_MAX_TOOL_RESULT_CHARS} chars omitted]"
                        )
                results.append(
                    ToolResult(
                        tool_call_id=tr.tool_call_id,
                        tool_name=tr.tool_name,
                        content=content,
                        image_data_url=tr.image_data_url,
                    )
                )
            compacted.append(
                ToolExchange(
                    text=exch.text,
                    tool_calls=list(exch.tool_calls),
                    results=results,
                    reasoning_content=exch.reasoning_content,
                    # Skal baeres igennem: ombygningen skaber et NYT objekt, og
                    # uden disse felter forsvandt bruger-styringen og failover-
                    # provenance sporloest i Ollama-lanen.
                    user_message=exch.user_message,
                    reasoning_translated=exch.reasoning_translated,
                )
            )
        return compacted

    def _serialize_exchanges(self, exchanges: list[ToolExchange]) -> list[dict]:
        """Replay exchanges as structured assistant + role=tool messages.

        For each exchange:
          {"role": "assistant", "content": <text>, "tool_calls": [...]}
          {"role": "tool", "tool_call_id": "...", "name": "...", "content": "..."}
          (one tool message per result)

        No "Continue." or "Please respond" seed prompt — modern models
        infer continuation from the structured turn pattern.
        """
        messages: list[dict] = []
        for exch in self._compact_exchanges(exchanges):
            # En bruger-styring der landede mellem runder: ÉN gang, i sin
            # naturlige position — ikke i halen (se ToolExchange.user_message).
            if exch.user_message:
                messages.append({"role": "user", "content": exch.user_message})
                # En ren styrings-baerer (ingen tekst, ingen kald, ingen svar)
                # maa ikke efterlade et TOMT assistant-turn lige efter
                # brugerens besked. Se ToolExchange.user_message.
                if not exch.text and not exch.tool_calls and not exch.results:
                    continue
            _asst: dict[str, object] = {
                "role": "assistant",
                "content": exch.text,
            }
            # 4. sep 2026 (empty-tool_calls-jagten): en tekst-runde uden tool-kald
            # (hollow-promise-nudge, opsummering) blev replayet som
            # `"tool_calls": []` → DeepSeek/OpenAI-spec afviser HTTP 400
            # "Invalid 'messages[N].tool_calls': empty array" → hele runden
            # afbrudt (10×/dag). Tekst-kun assistant-beskeder har INGEN nøgle.
            _tcs = self._normalize_tool_calls(list(exch.tool_calls))
            if _tcs:
                _asst["tool_calls"] = _tcs
            # Replay thinking-modellens ræsonnering tilbage så deepseek/GLM/...
            # beholder sin tankerække mellem tool-runder (ellers re-tænker den
            # forfra hver runde → tool-spam → tabt svar). Ollama accepterer
            # `thinking` i assistant-beskeder for thinking-modeller.
            if exch.reasoning_content:
                _asst["thinking"] = exch.reasoning_content
            # MN-004: en exchange der blev genbrugt efter failover kommer fra en
            # ANDEN provider. Markeringen baeres ind i beskeden, saa
            # ensure_continuity klassificerer den som oversat — ikke bevaret.
            if exch.reasoning_translated:
                _asst["reasoning_provenance"] = "translated"
                _asst["reasoning_translated"] = True
            messages.append(_asst)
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
        trailing_messages: list[dict] | None = None,
        run_id: str = "",
    ) -> Iterator[FollowupEvent]:
        # 2026-06-13: ollama-followup skal bruge OLLAMA-providerens base_url, ikke
        # visible-lanen (deepseek-API). Ellers POST'er tool-runden ollama-format til
        # deepseek → 401, og members' værktøjsbrug brækker.
        from core.runtime.provider_router import (
            load_provider_router_registry as _lprr,
            _provider_base_url as _pburl,
        )
        base_url = (
            _pburl(provider="ollama", registry=_lprr()) or "http://127.0.0.1:11434"
        ).rstrip("/")

        from core.services import provider_adapter as _pa
        _profile = _pa.resolve_profile(self.provider_id, model)
        messages = (list(base_messages) + self._serialize_exchanges(exchanges)
                    + list(trailing_messages or []))
        _adapted = _pa.adapt_messages_for_profile(
            messages, target_profile=_profile,
            has_tools=bool(tool_definitions), strict=False,
        )
        messages = _adapted.messages
        if _adapted.unresolved_capabilities:
            _log.warning(
                "ollama followup round=%d model=%s uafklarede capabilities: %s",
                round_index, model, ", ".join(_adapted.unresolved_capabilities),
            )

        _options: dict[str, object] = {"num_ctx": 262_144}
        # Lav agentisk temperatur (anti-hallucination). Ollama læser sampling-
        # parametre fra "options". None = udeladt (model-default).
        if temperature is not None:
            _options["temperature"] = float(temperature)
        if top_p is not None:
            _options["top_p"] = float(top_p)
        # Ollamas cloud-modeller hedder `<navn>:cloud`; et bart navn giver 404
        # «model not found». Oversættelsen fandtes (ollama_model_names), men blev
        # kun kaldt på den synlige stream-vej — followup-pumpen sendte det bare
        # navn videre. Jarvis målte det 17/9-2026: autonomous-5365c59c døde på
        # runde 1 med «model 'glm-5.2' not found», og settlement bogførte den
        # som completed. Fail-open: kender ollama navnet, eller kan tag-listen
        # ikke hentes, sendes det uændret.
        try:
            from core.services.ollama_model_names import resolve_model_name as _ollama_navn
            model = _ollama_navn(model)
        except Exception:
            _log.debug("ollama-followup: kunne ikke opløse modelnavn %s", model, exc_info=True)
        payload: dict[str, object] = {
            "model": model,
            "messages": messages,
            "stream": True,
            # Match the first-pass num_ctx so accumulated tool-result rounds
            # don't get truncated. See _VISIBLE_OLLAMA_NUM_CTX in
            # core/services/visible_model.py.
            "options": _options,
        }
        # Mirror first-pass thinking-mode controls so subsequent rounds
        # respect the user's choice (Fast/Think/Deep) for reasoning models
        # like deepseek-v4-flash.
        _mode = (thinking_mode or "think").strip().lower()
        if _mode == "fast":
            payload["think"] = False
        elif _mode == "deep":
            payload["reasoning_effort"] = "high"
        if tool_definitions:
            payload["tools"] = tool_definitions

        req = urllib_request.Request(
            f"{base_url}/api/chat",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        parts: list[str] = []
        reasoning_parts: list[str] = []  # ollama `message.thinking` for thinking-models
        collected_tool_calls: list[dict] = []
        last_exc: BaseException | None = None
        prompt_eval_count = 0
        eval_count = 0
        prompt_eval_cached_count = 0

        attempts = 3
        for attempt in range(attempts):
            try:
                # Two-stage deadline (replaces single read-timeout):
                #
                #   FIRST_BYTE_BUDGET (90s): how long to wait for ANY
                #   data from Ollama. Big prompts → long warmup is OK.
                #
                #   INTER_BYTE_BUDGET (90s, applied via urllib timeout):
                #   once stream is alive, max gap between bytes. If
                #   Ollama freezes mid-stream, the outer visible-run
                #   watchdog still marks the run interrupted. Keep this
                #   at least as generous as the outer 75s silence budget
                #   so the adapter does not preempt productive slow
                #   follow-up rounds.
                #
                # Why this matters: a single 180s read-timeout meant
                # Bjørn waited 3 minutes for "stuck" runs to die. A
                # single 90s timeout killed legitimate slow-warmup
                # responses on big prompts. Two-stage gets both:
                # generous on warmup, fast-fail on freeze.
                #
                # Implementation: urllib's `timeout` IS the per-read
                # deadline (= inter-byte once stream is alive). For
                # the first-byte budget we use a watchdog thread that
                # force-closes the response socket if no bytes arrive
                # within the budget — surfacing as URLError to the
                # outer loop's existing retry/handling.
                FIRST_BYTE_BUDGET_S = 90
                INTER_BYTE_BUDGET_S = 90

                got_first_byte = threading.Event()
                watchdog_response = {"resp": None}

                def _first_byte_watchdog():
                    if got_first_byte.wait(timeout=FIRST_BYTE_BUDGET_S):
                        return  # stream is alive, watchdog done
                    # First-byte budget exceeded — kill the connection.
                    # Closing the response forces the read loop to
                    # raise, which the outer `except` catches normally.
                    r = watchdog_response["resp"]
                    if r is not None:
                        try:
                            r.close()
                        except Exception:
                            pass

                watchdog = threading.Thread(
                    target=_first_byte_watchdog,
                    name="ollama-first-byte-watchdog",
                    daemon=True,
                )
                watchdog.start()

                # A11 (spec §11.1): saw_done = nåede terminal; saw_malformed = sprang
                # ≥1 dårlig chunk over. Slutter streamen uden done EFTER et skip →
                # typed retryable MalformedStreamPayload (4.1's rund-retry fanger den).
                saw_done = False
                saw_malformed = False
                with urllib_request.urlopen(req, timeout=INTER_BYTE_BUDGET_S) as resp:
                    watchdog_response["resp"] = resp
                    for raw_line in resp:
                        # First byte received — disarm the watchdog.
                        # Subsequent reads are governed by urllib's
                        # per-read timeout; the outer visible-run
                        # watchdog is responsible for classifying a
                        # truly silent follow-up round.
                        if not got_first_byte.is_set():
                            got_first_byte.set()
                        # A11 pkt. 1: decode UDEN at rejse (split æøå/emoji → U+FFFD).
                        line = safe_decode_line(raw_line).strip()
                        if not line:
                            continue
                        # A11 pkt. 2: én malformet NDJSON-linje må IKKE dræbe streamen.
                        event, _ok = try_parse_json_line(line)
                        if not _ok:
                            saw_malformed = True
                            _observe_malformed_stream_payload(
                                "ollama", model, round_index,
                                ended_malformed=False, detail=line[:120])
                            continue
                        if event is None:
                            continue
                        msg = event.get("message") or {}
                        delta = str(msg.get("content") or "")
                        if delta:
                            parts.append(delta)
                            yield FollowupDelta(delta=delta)
                        # 2026-06-13: deepseek-v4/GLM/minimax thinking-modeller via
                        # ollama lægger ræsonneringen i `message.thinking` (separat
                        # felt), content er TOM under tool-runder. Uden at læse det
                        # var hver runde text_chars=0, tankerækken gik tabt, og
                        # modellen mistede kontinuitet mellem runder → tool-spam →
                        # tabt endeligt svar. Fang + surface + replay (Bjørn fandt det).
                        think = str(msg.get("thinking") or "")
                        if think:
                            reasoning_parts.append(think)
                            yield FollowupReasoningDelta(delta=think)
                        tc = msg.get("tool_calls") or []
                        if tc:
                            collected_tool_calls.extend(tc)
                        if event.get("done"):
                            prompt_eval_count = int(event.get("prompt_eval_count") or 0)
                            eval_count = int(event.get("eval_count") or 0)
                            prompt_eval_cached_count = int(
                                event.get("prompt_eval_cached_count") or 0
                            )
                            saw_done = True
                            break
                # Make sure watchdog exits cleanly even on early-break
                got_first_byte.set()
                # A11: streamen sluttede UDEN done EFTER et malformet-skip →
                # trunkeret final-JSON. Rejs typed retryable så den klassificeres
                # som malformed_stream_payload (caught af except Exception nedenfor
                # → FollowupFailed → 4.1's rund-retry).
                if not saw_done and saw_malformed:
                    _observe_malformed_stream_payload(
                        "ollama", model, round_index, ended_malformed=True,
                        detail="stream ended without done after malformed chunk")
                    raise MalformedStreamPayload(
                        "Ollama followup stream ended malformed (truncated final JSON)")
                last_exc = None
                break
            except urllib_error.HTTPError as he:
                # Læs provider-body'en så DEN ÆGTE årsag (fx Geminis
                # "missing a thought_signature") når frem til brugeren — ikke kun
                # det nøgne "HTTP Error 400: Bad Request" (Bjørn 2026-06-16).
                _http_body = ""
                try:
                    _http_body = he.read().decode("utf-8", "replace").strip()
                except Exception:
                    _http_body = ""
                if _http_body:
                    setattr(he, "_jarvis_body", _http_body[:300])
                # Diagnostik (Bjørn 29. jun): malformet JSON i request-body'en
                # ("Value looks like object, but can't find closing '}'"). Find hvilke
                # tool_calls der STADIG har streng-arguments (burde være dicts efter
                # _repair_arguments) — så hvis fejlen overlever fixet ved vi hvor den bor.
                if _http_body and ("looks like object" in _http_body or "closing" in _http_body
                                   or "can't find" in _http_body):
                    try:
                        _bad = []
                        for _m in (payload.get("messages") or []):
                            if not isinstance(_m, dict):
                                continue
                            for _tc in (_m.get("tool_calls") or []):
                                _fn = _tc.get("function") if isinstance(_tc, dict) else None
                                for _src in (_tc, _fn):
                                    if isinstance(_src, dict) and isinstance(_src.get("arguments"), str):
                                        _bad.append({"name": (_fn or {}).get("name") if isinstance(_fn, dict) else None,
                                                     "len": len(_src["arguments"]),
                                                     "head": _src["arguments"][:80]})
                        _log.warning("ollama-400-malformed-json round=%d str_arg_tool_calls=%s body=%s",
                                     round_index, _bad[:5], _http_body[:160])
                        from core.services.central_core import central
                        central().observe({"cluster": "loop", "nerve": "malformed_request_body",
                                           "round": int(round_index or 0), "str_arg_count": len(_bad),
                                           "model": str(model or "")})
                    except Exception:
                        pass
                last_exc = he
                code = int(getattr(he, "code", 0) or 0)
                # 429 = rate-limit (Ollama cloud efter mange hurtige tool-runder).
                # Tidligere ikke-retryable → runnet aborterede midt i loopet og
                # tabte det endelige svar. Nu: backoff + retry, respektér
                # Retry-After-headeren hvis sat (2026-06-13, Bjørn så 429-cutoff).
                retryable = code in {429, 502, 503, 504}
                if retryable and attempt < (attempts - 1):
                    if code == 429:
                        try:
                            _ra = float(he.headers.get("Retry-After") or 0)
                        except (ValueError, TypeError, AttributeError):
                            _ra = 0.0
                        # Delt jitter-helper (spec §11.2): mere generøs base for
                        # rate-limit + respektér Retry-After som gulv, men med
                        # jitter så samtidige runs ikke retry'er i lås.
                        backoff = compute_backoff_with_jitter(
                            attempt, base=2.0, retry_after=_ra or None)
                    else:
                        backoff = compute_backoff_with_jitter(attempt)
                    _log.warning(
                        "ollama followup round %d retrying after HTTP %s in %.1fs (attempt %d/%d)",
                        round_index, code, backoff, attempt + 1, attempts,
                    )
                    time.sleep(backoff)
                    continue
                break
            except urllib_error.URLError as ue:
                last_exc = ue
                if attempt < (attempts - 1):
                    _log.warning(
                        "ollama followup round %d retrying after URLError: %s (attempt %d/%d)",
                        round_index,
                        ue,
                        attempt + 1,
                        attempts,
                    )
                    time.sleep(compute_backoff_with_jitter(attempt))
                    continue
                break
            except Exception as e:
                last_exc = e
                break

        if last_exc is not None:
            _body = getattr(last_exc, "_jarvis_body", "")
            _err_text = str(last_exc) or "unknown"
            if _body:
                _err_text = f"{_err_text}: {_body}"
            summary = f"followup-round-{round_index + 1}-timeout"
            if "timed out" not in str(last_exc).lower():
                summary = (
                    f"followup-round-{round_index + 1}-provider-error: {_err_text}"
                )
            _log.error(
                "ollama followup round %d failed: %s", round_index, _err_text, exc_info=True
            )
            _status = (
                int(getattr(last_exc, "code", 0) or 0)
                if isinstance(last_exc, urllib_error.HTTPError)
                else None
            )
            _kind, _ = classify_failure(http_status=_status, error_text=_err_text)
            yield FollowupFailed(
                round_index=round_index,
                error=_err_text,
                summary=summary,
                failure_kind=_kind,
                http_status=_status,
            )
            return

        from core.services.ollama_usage import bogfoer_ollama_kald

        # Inline (ikke import fra visible_model_ollama: cirkulær, fejler i frisk proces — se adf3296bf).
        _tot = max(0, int(prompt_eval_count or 0))
        cache_hit = max(0, min(int(prompt_eval_cached_count or 0), _tot))
        cache_miss = _tot - cache_hit
        bogfoer_ollama_kald(
            provider="ollama",
            model=model,
            input_tokens=prompt_eval_count,
            output_tokens=eval_count,
            cache_hit_tokens=cache_hit,
            cache_miss_tokens=cache_miss,
            lane="agentic_round",
            run_id=run_id,
        )
        if collected_tool_calls:
            yield FollowupToolCalls(tool_calls=collected_tool_calls)
        yield FollowupDone(
            text="".join(parts),
            reasoning_content="".join(reasoning_parts),
        )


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
            from core.auth.copilot_session import get_copilot_session_token
            from core.runtime.settings import load_settings
            from core.services.non_visible_lane_execution import (
                _COPILOT_API_ROOT,
                _github_copilot_request_headers,
                _load_github_copilot_token,
            )
            from core.services.visible_model import _normalize_github_models_model_id

            profile = (load_settings().visible_auth_profile or "default").strip() or "default"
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
        # include_usage styres af HarnessProfile (usage_in_stream == "supported")
        # frem for en hardkodet provider-streng.
        from core.services import provider_adapter as _pa_req
        _req_plan = _pa_req.request_options_for_profile(
            _pa_req.resolve_profile(self.provider_id, model),
            tool_choice=tool_choice,
            has_tools=bool(tool_definitions),
            strict=False,
        )
        if _req_plan.include_usage_in_stream:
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
            if exch.reasoning_content:
                assistant_msg["reasoning_content"] = exch.reasoning_content
            # MN-004: en exchange genbrugt efter provider-failover baerer sin
            # provenance ind i beskedlisten, saa provider_adapter og
            # ensure_continuity klassificerer den som oversat — aldrig bevaret.
            if exch.reasoning_translated:
                assistant_msg["reasoning_provenance"] = "translated"
                assistant_msg["reasoning_translated"] = True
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

        # G3/MN-004: kontinuitet og reasoning-krav styres af HarnessProfile via
        # provider_adapter (aldrig hardkodede er_thinking_model-/provider-tjek).
        from core.services import provider_adapter as _pa
        _profile = _pa.resolve_profile(self.provider_id, model)
        _base_adapted = _pa.adapt_messages_for_profile(
            base_messages, target_profile=_profile,
            has_tools=bool(tool_definitions), strict=False,
        )
        base_messages = _base_adapted.messages
        _continuity_base = _base_adapted.report

        # Halen haeftes paa EFTER historikken saa praefiks-cachen forbliver hel.
        messages = (list(base_messages) + self._serialize_exchanges(exchanges)
                    + list(trailing_messages or []))

        # Belt-and-suspenders paa den samlede beskedliste inkl. exchanges:
        # sikrer profil-kraevet reasoning-felt og fjerner fremmed reasoning for
        # svagere providere. Uafklarede capabilities logges eksplicit.
        _merged_adapted = _pa.adapt_messages_for_profile(
            messages, target_profile=_profile,
            has_tools=bool(tool_definitions), strict=False,
        )
        messages = _merged_adapted.messages
        _continuity_merged = _merged_adapted.report
        if _merged_adapted.unresolved_capabilities:
            _log.warning(
                "%s followup round=%d model=%s uafklarede capabilities: %s",
                self.provider_id, round_index, model,
                ", ".join(_merged_adapted.unresolved_capabilities),
            )
        if _profile.requires_reasoning_replay == "required" and _continuity_merged.lost:
            _log.warning(
                "%s followup round=%d model=%s lost reasoning continuity on %d assistant turn(s)",
                self.provider_id, round_index, model, _continuity_merged.lost,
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
            from core.services.inference_identity import current_identity, new_attempt_id
            # NØGLEN BÆRES EKSPLICIT (7/12-2026): runden kører i en executor-tråd
            # hvis kontekst blev kopieret før identiteten blev bundet. Målt i
            # drift: `agentic_round` stod på 0 % attempt_id mens cheap-lanerne
            # havde 100 %. Hvert fysisk kald er sit eget forsøg, så en frisk
            # nøgle er den ærlige standard her.
            _ident_ag = current_identity()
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
                    attempt_id=str(_ident_ag.get("attempt_id") or "") or new_attempt_id(),
                    producer=str(_ident_ag.get("producer") or "") or "visible_run",
                    purpose="agentic_round",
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


# ── Codex (OpenAI Responses API) adapter ─────────────────────────────────────


class CodexFollowupAdapter:
    """Follow-up via the OpenAI Codex Responses API (chatgpt.com/backend-api).

    Codex does NOT use chat-completions messages — it uses the Responses API
    ``input`` array of typed items. Prior tool rounds replay as ``function_call``
    + ``function_call_output`` items keyed by ``call_id`` (the model's own id for
    the call). Mirrors :class:`OpenAICompatFollowupAdapter` but in Responses-
    native shape. Without this adapter the agentic loop skips openai-codex
    ("provider-not-supported") and ABORTS the run on any tool-calling turn
    (gpt-5.4-mini empty/aborted-tool bug, 2026-06-15).
    """

    provider_id = "openai-codex"

    def _build_input(self, base_messages: list[dict], exchanges: list[ToolExchange],
                     *, trailing_messages: list[dict] | None = None) -> list[dict]:
        items: list[dict] = []
        for m in base_messages:
            role = str(m.get("role") or "user")
            text = str(m.get("content") or "")
            if not text:
                continue
            if role == "assistant":
                items.append({"role": "assistant", "content": [{"type": "output_text", "text": text}]})
            else:  # user / system → input_text
                items.append({"role": role, "content": [{"type": "input_text", "text": text}]})
        for exch in exchanges:
            if exch.text:
                items.append({"role": "assistant", "content": [{"type": "output_text", "text": exch.text}]})
            for tc in exch.tool_calls:
                fn = tc.get("function") or {}
                args = fn.get("arguments")
                if isinstance(args, (dict, list)):
                    args = json.dumps(args, ensure_ascii=False)
                items.append({
                    "type": "function_call",
                    "call_id": str(tc.get("id") or ""),
                    "name": str(fn.get("name") or ""),
                    "arguments": str(args if args is not None else "{}"),
                })
            for tr in exch.results:
                items.append({
                    "type": "function_call_output",
                    "call_id": str(tr.tool_call_id or ""),
                    "output": str(tr.content or ""),
                })
        # Halen SIDST — samme grund som i de to andre adaptere. Uden den her
        # ville den samme runde se forskellig ud alt efter udbyder.
        for m in (trailing_messages or []):
            text = str(m.get("content") or "")
            if not text:
                continue
            items.append({"role": str(m.get("role") or "user"),
                          "content": [{"type": "input_text", "text": text}]})
        return items

    def stream_followup(
        self,
        *,
        model: str,
        base_messages: list[dict],
        exchanges: list[ToolExchange],
        tool_definitions: list[dict] | None = None,
        round_index: int = 0,
        thinking_mode: str = "think",
        trailing_messages: list[dict] | None = None,
    ) -> Iterator[FollowupEvent]:
        from core.services.cheap_provider_runtime import (
            _iter_openai_codex_chat_events,
            CheapProviderError,
        )
        from core.services.visible_model import _provider_router_config

        cfg = _provider_router_config(provider="openai-codex")
        profile = str(cfg.get("auth_profile") or "").strip() or "codex"
        base_url = str(cfg.get("base_url") or "").strip()

        from core.services import provider_adapter as _pa
        _profile = _pa.resolve_profile(self.provider_id, model)
        _base_adapted = _pa.adapt_messages_for_profile(
            base_messages, target_profile=_profile,
            has_tools=bool(tool_definitions), strict=False,
        )
        if _base_adapted.unresolved_capabilities:
            _log.warning(
                "codex followup round=%d model=%s uafklarede capabilities: %s",
                round_index, model, ", ".join(_base_adapted.unresolved_capabilities),
            )
        input_items = self._build_input(
            _base_adapted.messages, exchanges, trailing_messages=trailing_messages)
        collected_tool_calls: list[dict] = []
        try:
            for ev in _iter_openai_codex_chat_events(
                model=model, auth_profile=profile, base_url=base_url,
                message="", tools=tool_definitions or None, input_items=input_items,
            ):
                kind = ev.get("kind")
                if kind == "delta":
                    d = str(ev.get("text") or "")
                    if d:
                        yield FollowupDelta(delta=d)
                elif kind == "tool_call":
                    collected_tool_calls.append({
                        "id": str(ev.get("id") or ""),
                        "type": "function",
                        "function": {
                            "name": str(ev.get("name") or ""),
                            "arguments": str(ev.get("arguments") or ""),
                        },
                    })
                elif kind == "done":
                    if collected_tool_calls:
                        yield FollowupToolCalls(tool_calls=collected_tool_calls)
                    yield FollowupDone(
                        text=str(ev.get("full_text") or ""),
                        reasoning_content="",
                        finish_reason=str(ev.get("finish_reason") or "").strip(),
                    )
        except CheapProviderError as exc:
            _kind, _ = classify_failure(http_status=None, error_text=str(exc))
            yield FollowupFailed(
                round_index=round_index, error=str(exc),
                summary=f"followup-round-{round_index + 1}-codex-error:{exc}",
                failure_kind=_kind, http_status=None,
            )
        except Exception as exc:  # noqa: BLE001 — surface as clean failure
            _kind, _ = classify_failure(http_status=None, error_text=str(exc))
            yield FollowupFailed(
                round_index=round_index, error=str(exc),
                summary=f"followup-round-{round_index + 1}-codex-error:{exc}",
                failure_kind=_kind, http_status=None,
            )
