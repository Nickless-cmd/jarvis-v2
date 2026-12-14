"""OpenAI-compatible followup request construction, extracted without layout changes."""
from __future__ import annotations
import json
from urllib import request as urllib_request

def build_request(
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

