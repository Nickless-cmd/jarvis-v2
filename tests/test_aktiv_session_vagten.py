"""Hvem må skrive ind i Bjørns aktive session — og hvem skal gennem vagten.

## Hvad der blev målt 2/10-2026

Bjørn bad om en optælling: hvor mange beskeder sendte Jarvis efter hans sidste?
Svaret var 7 på to timer, hvoraf fem var proaktive — og mødet med Line nævnt
FIRE gange i fire forskellige stemmer. I hans store session (5.521 beskeder
over tre døgn) stod 43 beskeder uden `content_json`, altså indsprøjtet uden om
en egentlig tur.

En AST-gennemgang af hele repoet fandt **to veje ind** i en aktiv session:

* **Vej A** — `notification_bridge.send_session_notification()`: 13 kilder.
  Denne vej HAR vagten (fra 24/5-2026): er sessionen aktiv og `urgent=False`,
  køes beskeden i `session_inbox` og flushes efter turen. To kilder satte
  `urgent=True` og sprang den over.
* **Vej B** — direkte `append_chat_message(role="assistant")`: fire moduler,
  HELT uden vagt. `proactivity_bridge` gjorde det med vilje og skrev det i sin
  egen docstring: «Lander i hans SIDST AKTIVE samtale».

## Hvad der blev gjort

De fire på vej B er flyttet ind gennem vagten — filer der skriver
`role="assistant"` direkte gik fra NI til FEM. Og begge `urgent=True` er
fjernet: `run-closure-gate` sagde ordret «Kig på repoet når du har tid» og
modsagde dermed sit eget flag, og `agent-completion` leverede en under-agents
resultat midt i en tur — køen flushes netop når turen er færdig, så den timing
blev BEDRE, ikke dårligere.

Resultatet: **ingen kilde kan længere skrive midt i Bjørns sætning.** Alle 17
går gennem vagten.

## Hvad denne fil vogter

To skralde-spærrer: hvem der må skrive direkte (fem filer), og hvem der må
springe køen over (nul). Begge kræver en skreven begrundelse for hver post, og
det er svaret på «hvorfor kan DEN ikke vente» — ikke listen — der er pointen.
En ny daemon bliver fanget med fil og linjenummer.

Flaget `urgent` er bevaret: en ægte nødsituation skal kunne bryde ind. Der var
blot ingen blandt de to der brugte det.
"""
from __future__ import annotations

import ast
import pathlib

#: Hvem der må skrive en assistent-besked direkte, og hvorfor netop de.
TILLADTE: dict[str, str] = {
    # De ægte svarveje: her ER beskeden Jarvis' svar på noget Bjørn skrev.
    "apps/api/jarvis_api/routes/chat.py":
        "svarvejen — beskeden er turens eget svar",
    "apps/api/jarvis_api/routes/chat_stream_v2.py":
        "den streamende svarvej — samme sag",
    # Vagten selv og køens udløb — de ER mekanismen.
    "core/services/notification_bridge.py":
        "vagten selv: den skriver først EFTER at have spurgt om sessionen er aktiv",
    # Routine-resultater er forbudt i notification_bridge. Kun den
    # indholdsfri, redigerede driftsfejl må spejles til ejerens app-session.
    "core/services/routine_diagnostics.py":
        "den eneste routine-undtagelse: indholdsfri driftsfejl til ejerens app-session",
    # Tilføjet 6/12-2026. IKKE en undtagelse fra vagtens formål: rutinen skriver
    # sit eget resultat i rutinens EGEN session (`routine-*`), ikke i Bjørns
    # aktive samtale. Målt 15/11-2026: ledger-vejen svarede «skrevet» for en ny
    # session, men der kom ingen række i `chat_messages`, så fladen var tom —
    # derfor skrives der ad den vej der beviseligt materialiserer rækken.
    # Spærren her måler `append_chat_message` og kan ikke se hvilken session
    # den rammer; derfor står filen her med sin begrundelse.
    "core/services/routine_session.py":
        "rutinens egen transcript-session — ikke Bjørns aktive samtale",
}

#: Fjernet 5/10-2026: `core/services/session_inbox.py` — «koeens udloeb:
#: flusher det vagten holdt tilbage, efter Bjoerns tur».
#:
#: Bjoern samme dag: «alle disse beskeder der starter med [SYSTEM — IKKE FRA
#: BJOERN] boer kun vises i mit notifikations feed og ikk dumpe ind i mit
#: chatview». `flush_session` skriver derfor nu gennem
#: `notifikationer.opret()` i stedet for `append_chat_message`, og saa daekker
#: tilladelsen ingenting — praecis det `test_listen_er_ikke_raadnet` findes
#: for. Skal koeen en dag skrive i chatten igen, hoerer linjen tilbage HER,
#: med en ny begrundelse.

RODMAPPER = ("core", "apps/api")


def _filer_der_skriver_assistent() -> dict[str, list[int]]:
    """Alle kaldesteder der kalder `append_chat_message(role="assistant")`."""
    ud: dict[str, list[int]] = {}
    for rod in RODMAPPER:
        for p in sorted(pathlib.Path(rod).rglob("*.py")):
            if "__pycache__" in str(p):
                continue
            try:
                tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError:
                continue
            for n in ast.walk(tree):
                if not isinstance(n, ast.Call):
                    continue
                navn = getattr(n.func, "attr", None) or getattr(n.func, "id", None)
                if navn != "append_chat_message":
                    continue
                for kw in n.keywords:
                    if kw.arg == "role" and "assistant" in ast.unparse(kw.value):
                        ud.setdefault(str(p), []).append(n.lineno)
    return ud


def test_kun_de_tilladte_skriver_direkte_i_en_session():
    """Skralde-spærren. En ny fil her betyder en ny kilde der kan banke på
    midt i en sætning — præcis det Bjørn bad om at få skilt fra."""
    fundet = _filer_der_skriver_assistent()
    nye = {f: linjer for f, linjer in fundet.items() if f not in TILLADTE}
    assert not nye, (
        "nye direkte skrivere uden daemon-vagten — send dem gennem "
        f"notification_bridge.send_session_notification() i stedet: {nye}"
    )


def test_listen_er_ikke_raadnet():
    """En tilladelse til en fil der ikke længere skriver er en tilladelse der
    stille dækker noget andet næste gang filen vokser."""
    fundet = _filer_der_skriver_assistent()
    foraeldede = sorted(set(TILLADTE) - set(fundet))
    assert not foraeldede, (
        f"disse står på listen men skriver ikke længere: {foraeldede}"
    )


def test_de_fire_flyttede_gaar_gennem_vagten():
    """De fire fra vej B, navngivet. Et nyt `append_chat_message` i en af dem
    ville ikke blive fanget af spærren ovenfor hvis nogen samtidig føjede filen
    til TILLADTE — så de nævnes her, hvor begrundelsen ikke kan skrives væk.

    `autonomous_run_digest.py` er flyttet UD af denne liste 6/12-2026. Den går
    ikke længere gennem `send_session_notification`, men til INDBOKKEN
    (`registrer_kilde(kildetype="digest")`, ændret 13/11-2026 efter målingen om
    18 «🌙 Hjerteslag»-klumper i døgnet). Den måles i stedet i
    `test_referatet_gaar_til_indbakken_ikke_til_chatten`.
    """
    flyttede = {
        "core/services/proactivity_bridge.py": "proactivity-bridge",
        "core/services/heartbeat_delivery.py": "heartbeat-propose-bridge",
        "core/services/tiny_webchat_execution_pilot.py": "proactive-execution-pilot",
    }
    for sti, kilde in flyttede.items():
        kode = pathlib.Path(sti).read_text()
        assert sti not in TILLADTE, f"{sti} må ikke få en tilladelse"
        assert "send_session_notification" in kode, (
            f"{sti} går ikke gennem vagten længere"
        )
        assert kilde in kode, (
            f"{sti} mistede sit source-mærke '{kilde}' — uden det kan en "
            "levering ikke spores tilbage til sin kilde i journalen"
        )


def test_ingen_af_de_fire_tilfoejede_en_mobil_push():
    """Vagten pusher som standard. De fire pushede IKKE før, og flytningen må
    ikke give Bjørn fire nye push-kilder — det var det modsatte af formålet.

    `autonomous_run_digest.py` er ikke med her (6/12-2026): den går ikke
    gennem vagten længere, og en vagt der kræver et kald den bevidst har
    forladt ville bare tvinge den tilbage i chat-kanalen.
    """
    for sti in (
        "core/services/proactivity_bridge.py",
        "core/services/heartbeat_delivery.py",
        "core/services/tiny_webchat_execution_pilot.py",
    ):
        tree = ast.parse(pathlib.Path(sti).read_text())
        kald = [
            n for n in ast.walk(tree)
            if isinstance(n, ast.Call)
            and (getattr(n.func, "attr", None) or getattr(n.func, "id", None))
            == "send_session_notification"
        ]
        assert kald, f"{sti} kalder ikke vagten"
        for k in kald:
            kw = {a.arg: ast.unparse(a.value) for a in k.keywords if a.arg}
            assert kw.get("push") == "False", (
                f"{sti} ville tilføje en mobil-push: {kw}"
            )


def test_referatet_gaar_til_indbakken_ikke_til_chatten():
    """`autonomous_run_digest` blev flyttet fra chatten til indbakken 13/11-2026.

    Målt før flytningen: 18 baggrundsrun i døgnet gav 18 «🌙 Hjerteslag»-klumper
    midt i samtalen. Kontrakten er derfor `registrer_kilde(kildetype="digest")`
    — posten er SYNLIG i prompten under «REFERATER (til orientering)» men står
    i `IKKE_GATENDE_KILDETYPER`, så den kan aldrig nægte en mutation.

    Den må ikke kalde `send_session_notification`: det ville flytte den tilbage
    til præcis den kanal den blev flyttet ud af, og vagten ovenfor kan ikke se
    forskel på en flytning frem og en flytning tilbage.
    """
    sti = "core/services/autonomous_run_digest.py"
    kode = pathlib.Path(sti).read_text()
    assert sti not in TILLADTE, f"{sti} må ikke skrive direkte i en session"
    assert "registrer_kilde" in kode, "referatet skal gennem indbakken"
    assert 'kildetype="digest"' in kode, (
        "referatet skal registreres som 'digest' — den kildetype er det der "
        "gør posten orienterende og ikke-gatende"
    )
    # AST, ikke tekstscan: filens docstring FORTÆLLER at den tidligere skrev
    # gennem `send_session_notification`. En rå substring-test ville fælde sin
    # egen dokumentation — det er samme målefejl som vagten ovenfor lige er
    # blevet rettet for.
    tree = ast.parse(kode)
    kald = [
        n for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and (getattr(n.func, "attr", None) or getattr(n.func, "id", None))
        == "send_session_notification"
    ]
    assert not kald, (
        "referatet må ikke tilbage i chat-kanalen — den blev flyttet ud "
        f"13/11-2026 (kald fundet på linje {[k.lineno for k in kald]})"
    )


# ── urgent=True: ingen kilder tilbage ────────────────────────────────────

#: `urgent=True` springer kø-vagten over og skriver MIDT i en sætning. Flaget
#: er bevaret med vilje — en ægte nødsituation (sikkerhedsalarm, en fejl der
#: kræver handling nu) skal kunne bryde ind. Men 2/10-2026 var der nul ægte
#: nødsituationer blandt de to der brugte det, så sættet er tomt. Vil man
#: tilføje en, skal man kunne skrive HVORFOR den ikke kan vente til Bjørns
#: sætning er færdig — og det svar hører her.
AKUTTE_UNDTAGELSER: dict[str, str] = {}


def _urgent_kaldesteder() -> dict[str, str]:
    """Alle `send_session_notification(..., urgent=<ikke False>)` i produktion."""
    ud: dict[str, str] = {}
    for rod in RODMAPPER:
        for p in sorted(pathlib.Path(rod).rglob("*.py")):
            if "__pycache__" in str(p):
                continue
            try:
                tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError:
                continue
            for n in ast.walk(tree):
                if not isinstance(n, ast.Call):
                    continue
                navn = getattr(n.func, "attr", None) or getattr(n.func, "id", None)
                if navn != "send_session_notification":
                    continue
                kw = {k.arg: ast.unparse(k.value) for k in n.keywords if k.arg}
                if kw.get("urgent", "False") != "False":
                    ud[f"{p}:{n.lineno}"] = kw["urgent"]
    return ud


def test_ingen_kilde_springer_koe_vagten_over():
    """Begge tidligere brugere er fjernet 2/10-2026.

    `run-closure-gate` sagde ordret «Kig på repoet når du har tid» og var
    markeret akut — beskeden modsagde sit eget flag. `agent-completion`
    leverede en under-agents resultat midt i en tur; køen flushes netop når
    turen er færdig, så den timing blev BEDRE, ikke dårligere.
    """
    fundet = _urgent_kaldesteder()
    uventede = {k: v for k, v in fundet.items() if k not in AKUTTE_UNDTAGELSER}
    assert not uventede, (
        "en kilde springer kø-vagten over og kan skrive midt i en sætning. "
        "Er det ægte akut, så skriv begrundelsen i AKUTTE_UNDTAGELSER: "
        f"{uventede}"
    )


def test_flaget_findes_stadig_til_en_aegte_noedsituation():
    """Sættet er tomt, men muligheden må ikke være fjernet — ellers kan en
    sikkerhedsalarm ikke bryde ind når den skal."""
    import inspect

    from core.services.notification_bridge import send_session_notification

    assert "urgent" in inspect.signature(send_session_notification).parameters
