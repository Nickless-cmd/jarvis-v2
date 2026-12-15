"""Shared followup image and trace helpers."""
from __future__ import annotations

import json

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



def normalize_assistant_tool_calls(tool_calls: list[dict]) -> list[dict]:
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


