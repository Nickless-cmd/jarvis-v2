"""Visible-run request identity, shared with the runtime orchestrator."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class VisibleRun:
    run_id: str
    lane: str
    provider: str
    model: str
    user_message: str
    session_id: str | None = None
    autonomous: bool = False  # True = heartbeat-triggered, no user present
    # Brugerens egne ord UDEN indsat tredjepartstekst. `user_message` er allerede
    # ekspanderet (paste-markoeren er vaek), saa samtykke-klassifikatoren kan ikke
    # selv se forskel. None = ingen paste → hele user_message er hans egen.
    consent_text: str | None = None
    trust_all: bool = False   # True = auto-approve all tool calls without prompting
    thinking_mode: str = "think"  # "fast" | "think" | "deep" — for reasoning models
    # True naar tilstanden blev VALGT af resolve_thinking_mode ud fra beskedens
    # ordlyd, ikke af Bjoern i composeren. Klassifikatoren ser kun brugerens
    # tekst: et "1" der saetter 11 runders filkirurgi i gang laeses som samtale
    # og giver "fast" — og siden 4/9 betyder fast reelt INGEN taenkning paa
    # DeepSeek. Et eksplicit valg respekteres altid; et gaet maa gerne rettes
    # naar turen viser sig at vaere arbejde (se _thinking_for_round).
    thinking_adaptive: bool = False
    local_tool_exec: bool = False  # Path B: emit tool_call to client + wait on broker
                                   # instead of running tools server-side (default OFF).
    # Hvem koerslen tilhoerer. ROLLEN kan ikke slaas op i den detached traad —
    # `effective_role()` laeser en ContextVar der ikke foelger med derind, saa
    # Bjoerns egne ture blev bogfoert som `visible-member` (maalt 13/9 kl.
    # 13:44 paa hans «Forsæt»). Brugeren fanges derfor HER, hvor konteksten
    # stadig gaelder, og foelger med koerslen.
    user_id: str = ""
    # HVEM startede turen. Vokabularet er `autonomous_sessions.ORIGINS`
    # (dream, council, work, outreach, recurring, heartbeat, scheduled,
    # wakeup, autonomous) — tom for en almindelig brugertur.
    #
    # Vaerdien BLEV allerede beregnet (`normalize_origin`) og brugt til at
    # route sessionen, men landede aldrig paa koerslen. Veto-gaten maatte
    # derfor bruge `autonomous`-flaget som stedfortraeder, og det virker kun
    # saa laenge ENHVER system-startet tur gaar gennem `start_autonomous_run`.
    # Den dag én ikke goer, vender kategorifejlen tilbage: 105 blokerede
    # raekker hvor «brugerens besked» var «Du er i en droemmetilstand…».
    origin: str = ""
    # HVOR FRA turen blev skrevet: "desk", "mobil", "discord", "telegram" —
    # tom når klienten ikke siger det. `origin` ovenfor siger HVEM der startede
    # (dream, council, heartbeat …); den her siger hvilken FLADE Bjørn sad ved.
    #
    # Findes fordi et godkendelses-kort ellers ikke kan finde vej hjem. Bjørn
    # 20/9-2026: «jeg sidder og laver noget med ham i desk og så står han bare
    # og hænger, indtil jeg kigger på min telefon og så ligger der et approval
    # card». Routeren valgte enhed efter en rangliste; nu kan den i stedet
    # følge turen tilbage til den flade den kom fra.
    surface: str = ""
    # Hvilket tool-scope turen kørte med: "chat", "code" eller "" (klient uden
    # mode-signal). Feltet findes fordi scopet indtil 14/11-2026 KUN var en
    # parameter gennem `start_visible_run` og aldrig landede på rækken — så
    # efter kørslen var det usynligt hvilken prompt-variant turen havde brugt.
    # Hver eneste cache-diagnose det døgn (min, Claudes, Codex') gættede sig
    # frem ud fra `system_len` i telemetrien, fordi den direkte kilde ikke
    # fandtes. Scopet skifter promptens FØRSTE tegn, så to varianter deler
    # intet cache-prefix; uden feltet kan man ikke afgøre om et koldt prefix
    # skyldes et reelt scope-skift eller noget andet.
    tool_scope: str = ""


# Preserve the historical pickle/import path; the orchestrator re-exports this
# exact class and remains the lookup location for existing serialized objects.
VisibleRun.__module__ = "core.services.visible_runs"


