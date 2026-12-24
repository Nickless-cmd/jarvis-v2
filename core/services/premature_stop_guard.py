"""Premature-stop-vagt (23/12-2026) — modellen sluttede midt i arbejdet.

## Hvad der var galt

DeepSeek afslutter nogle gange en agentisk tur med én kort sætning og
`finish_reason=stop` uden et værktøjskald: «Jeg går i koden nu. Først læser
jeg …». Løkken bryder ud af sig selv, fordi modellen ikke bad om et værktøj,
og exit-grunden blev `completed` — samme ord som en færdig tur. Hverken Bjørn
eller Centralen kunne skelne «gjort» fra «stoppede midt i».

Målt 23/12-2026 i chat-63e67f8c: 92 ture, median-slutsvar 2377 tegn, 9 under
400 tegn — og alle 9 var præcis dette mønster (hver med 1–4 værktøjskald
tidligere i samme tur). Over 7 dage: 75 af 1009 ture under 400 tegn med
værktøjskald i turen; 31 af dem var løfter om næste handling.

## Hvorfor en EGEN grund og ikke en nudge

Vagten retter ikke svaret og starter ikke turen igen. Den gør exit-grunden
ærlig (`premature-stop` i stedet for `completed`) og skriver en incident, så
mønstret bliver synligt i Centralen. `classify_terminal` kender ikke grunden
og falder tilbage til COMPLETED — turen er stadig afsluttet for brugeren.

## Betingelsen

1. `finish_reason == "stop"` — modellen valgte selv at stoppe (ikke `length`,
   som er trunkering og har sin egen grund).
2. Nul værktøjskald i den afsluttende runde (kalderen står i den gren).
3. Svaret er kort: under `PREMATURE_STOP_MAX_CHARS` tegn.
4. Turen havde mindst ét værktøjskald før — ellers er det bare et kort svar
   på et kort spørgsmål.
5. Ikke sidste runde (der fjerner runtime værktøjerne — så er et kort svar
   tvunget, ikke modellens valg).
6. Svaret slutter ikke med «?» — det er `stopped_with_question`-nerverne.
"""
from __future__ import annotations

import os
import re
import threading

#: Kalibreret 23/12-2026: median-slutsvar 2377 tegn; de 9 korte ture i dag
#: lå på 213–332 tegn. 400 fanger dem og lader normale svar være.
PREMATURE_STOP_MAX_CHARS = 400

_ENV = "JARVIS_PREMATURE_STOP_GUARD"
_STATE_KEY = "premature_stop_guard_enabled"
_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}

NERVE = "premature_stop"
KIND = "turn_ended_early"


def premature_stop_guard_enabled() -> bool:
    """Default TRUE. Env `JARVIS_PREMATURE_STOP_GUARD` vinder; ellers
    runtime-state. Fail-safe: tvivl → True. Kalderen er try/except → fail-open,
    så flaget styrer kun OM vagten forsøger."""
    env = os.environ.get(_ENV)
    if env is not None:
        v = env.strip().lower()
        if v in _TRUTHY:
            return True
        if v in _FALSY:
            return False
    try:
        from core.runtime.db_core import get_runtime_state_value
        return bool(get_runtime_state_value(_STATE_KEY, True))
    except Exception:  # runtime-state utilgængelig → fail-safe: vagten aktiv
        return True


def er_premature_stop(
    *,
    finish_reason: str,
    final_text: str,
    tool_calls_in_turn: int,
    is_last_round: bool = False,
) -> bool:
    """True hvis turen stoppede midt i arbejdet uden at modellen bad om et værktøj.

    Ren funktion; enhver tvivl → False. Self-safe.
    """
    try:
        if is_last_round:
            return False
        if str(finish_reason or "").strip().lower() != "stop":
            return False
        if int(tool_calls_in_turn or 0) <= 0:
            return False
        t = str(final_text or "").strip()
        if not t or len(t) >= PREMATURE_STOP_MAX_CHARS:
            return False
        if t.endswith("?"):
            return False
        return True
    except Exception:  # tvivl om input → ikke premature (fail-open til normal break)
        return False


def record_premature_stop(
    *,
    run_id: str,
    session_id: str,
    provider: str = "",
    model: str = "",
    text: str = "",
    tool_calls_in_turn: int = 0,
    round_index: int = 0,
) -> int | None:
    """Skriv incidenten til Centralen. Self-safe — fejl må aldrig vælte turen."""
    try:
        from core.runtime.db_central_incidents import record_central_incident
        uddrag = " ".join(str(text or "").split())[:200]
        msg = (
            f"premature stop: modellen sluttede med finish_reason=stop og "
            f"intet værktøjskald efter {int(tool_calls_in_turn or 0)} værktøjskald "
            f"({len(str(text or '').strip())} tegn, runde {int(round_index or 0)}, "
            f"{provider}/{model}) — «{uddrag}»"
        )
        return record_central_incident(
            cluster="runtime", nerve=NERVE, kind=KIND, severity="warning",
            message=" ".join(msg.split()), run_id=str(run_id or ""),
            session_id=str(session_id or ""), dedup=False,
        )
    except Exception:  # incident-skrivning må ikke vælte turen den måler
        return None


# ---- Skub: lad turen FORTSAETTE naar modellen lovede en handling og stoppede ---------------------------------------
#
# 24/12-2026: vagten ovenfor navngiver kun stoppet; Bjoern oplever det som «cutoffs» («Du stoppet igen!!», 19:08).
# Et stop skubbes kun hvis svaret LOVER en naeste handling («Jeg gaar i koden nu. Foerst laeser jeg …») — et kort,
# faerdigt svar («Faerdig — alt er pushet.») skal ikke tvinges til et vaerktoejskald. Hoejst MAX_SKUB pr. run.

MAX_SKUB = 2

_LOVER = re.compile(
    r"\b(jeg\s+(vil|skal|gaar|går|laeser|læser|kigger|tjekker|starter|henter|undersoeger|undersøger|proever|prøver|"
    r"retter|laver|bygger|koerer|kører)|lad\s+mig|foerst\b|først\b|naeste\b|næste\b|dernaest|dernæst)",
    re.IGNORECASE,
)
_FAERDIG = re.compile(
    r"\b(faerdig|færdig|gennemfoert|gennemført|pushet|deployet|committet|afsluttet|det\s+er\s+gjort|alt\s+er)\b",
    re.IGNORECASE,
)
_skub_lock = threading.Lock()
_skub_antal: dict[str, int] = {}
_SKUB_HUKOMMELSE = 512


def lover_naeste_handling(tekst: str) -> bool:
    """Sand hvis svaret lover en handling og ikke melder noget faerdigt. Konservativ: tvivl giver falsk."""
    t = " ".join(str(tekst or "").split())
    return bool(t) and bool(_LOVER.search(t)) and not _FAERDIG.search(t)


def naeste_skub(run_id: str, tekst: str) -> str:
    """Noten til naeste runde, eller ``""`` (intet skub). Taeller pr. run, og loftet er MAX_SKUB. Self-safe."""
    try:
        rid = str(run_id or "")
        if not rid or not lover_naeste_handling(tekst):
            return ""
        with _skub_lock:
            n = _skub_antal.get(rid, 0)
            if n >= MAX_SKUB:
                return ""
            if len(_skub_antal) >= _SKUB_HUKOMMELSE:
                for k in list(_skub_antal)[: _SKUB_HUKOMMELSE // 2]:
                    _skub_antal.pop(k, None)
            _skub_antal[rid] = n + 1
        uddrag = " ".join(str(tekst).split())[:160]
        return (
            "Runtime-note (ikke fra brugeren): din forrige runde sluttede uden et vaerktoejskald, men du havde lovet en "
            f"naeste handling — «{uddrag}». Udfoer den nu med det naeste vaerktoejskald. Er du i virkeligheden faerdig, "
            "saa skriv et fuldt svar der siger hvad der er gjort, og hvad der er tilbage."
        )
    except Exception:  # self-safe: et skub der fejler er bare intet skub
        return ""
