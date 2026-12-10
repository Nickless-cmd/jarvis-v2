"""Reply decision — Jarvis må vælge IKKE at svare.

Bjørn 2026-12-09: Muse kan vælge at lade være med at svare — fx på et
plain "Modtaget" — i stedet for at svare bare for at svare. Jarvis
manglede den evne: hver indkommende besked startede altid et run.

Reglen er deterministisk og fail-closed. Der er ingen LLM-kald, ingen
DB-adgang og ingen nye rettigheder i dette modul — kun en lukket
whitelist af rene kvitteringer. Alt andet svarer som før.

SVAR (default — alt der ikke er nedenfor):
- spørgsmål (indeholder "?"), opgaver, beslutninger, ny information
- bare "ja"/"nej"/"ok"/"forstået" — det kan være et svar på et
  spørgsmål ("skal jeg sende det?") og dermed en instruks, ikke en
  kvittering. V1 kigger IKKE i historikken, så bekræftelsesord er
  bevidst udeladt; en historik-baseret tier 2 ("ok" efter et udsagn
  er kvittering, "ok" efter et spørgsmål er et go-ahead) er noteret
  som opfølgning i PR-beskrivelsen.
- beskeder med vedhæftninger, links eller mere end en kort kvittering
- alt andet, ved enhver tvivl eller fejl

TIE STILLE (kun når ALLE betingelser holder):
- beskeden er en ren kvittering: "modtaget", "tak", "noteret" eller
  en evaluering af noget allerede leveret ("godt", "fedt", "perfekt")
  — eller kun emoji
- ingen "?", ingen vedhæftning, max 3 ord og max 40 tegn
- reply_skip_enabled er slået til (settings-flag, default True)

Ved stilhed kan kalderen kvittere med én emoji via den eksisterende
`registrer_jarvis_reaktion` i message_feedback — ingen ny lagring,
ingen ny klient-sti. Stilhed må ALDRIG sluge en opgave eller en
beslutning: derfor er skip-mængden lukket, og enhver fejl i
beslutningen falder tilbage til at svare.

V2 (WIP, 2026-12-10): stilhed kræver nu også en medsendt kontekst
(`SvarKontekst`) der viser at intet venter i sessionen — se
`decide_reply` og `samle_svar_kontekst`. `context=None` eller et
fejlet opslag er et svar, aldrig en stilhed.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Rens kvittering, ikke indhold: "tak for det" er en kvittering, "tak
# fordi du sendte rapporten" er ikke — længde- og ord-grænsen nedenfor
# fanger det, ikke en ordbog over alt dansk.
#
# Bevidst snæver v1: kun ord der ALDRIG kan være et go-ahead.
# Bekræftelsesord ("ok", "forstået", "ja", "klart", "enig") er udeladt:
# efter Jarvis' spørgsmål ("skal jeg sende det?") er de en instruks,
# og v1 kigger ikke i historikken. Se PR-beskrivelsen for tier 2.
_ANERKENDELSER: frozenset[str] = frozenset({
    "modtaget",
    "modtaget tak",
    "tak",
    "tak for det",
    "tak skal du have",
    "tak for hjælpen",
    "noteret",
    "godt",
    "fedt",
    "super",
    "perfekt",
    "fint",
    "det er fint",
    "det er godt",
    "skønt",
    "dejligt",
    "godt at vide",
})

# Blast-radius: en kvittering er kort. En lang besked er aldrig en ren
# kvittering, uanset hvad den starter med.
_MAKS_TEGN = 40
_MAKS_ORD = 3

_TAK_MØNSTER = re.compile(r"^tak\b")
_TEGNSÆTNING_SLUT = ".,!…"


@dataclass(slots=True, frozen=True)
class ReplyDecision:
    """Udfaldet af svar-beslutningen for én indkommende besked."""

    reply: bool          # True = kør turen som normalt; False = tie stille
    reason: str          # kort, logbar begrundelse
    reaction: str | None = None  # emoji at kvittere med ved stilhed

# Spejler paste_store.PASTE_REFERENCE_RE (core/services/paste_store.py:27-28):
# ``[paste:<id> +N linjer]``. En frisk brugerbesked bærer normalt ingen
# paste-reference — referencen lever i den PERSISTEREDE besked, og modellen
# ser den ekspanderede tekst (project_paste_for_model). Tjekket er billigt
# bælte-og-seler: står referencen i den indkommende tekst, er beskeden ikke
# en ren kvittering.
_PASTE_REFERENCE_RE = re.compile(r"\[paste:[A-Za-z0-9_-]+\s\+\d+\s+linjer\]")

# Hvor mange rækker den sidste assistent-tur højst må fylde, når vi leder
# efter et ventende spørgsmål. Assistent-turen er de sammenhængende
# ikke-bruger-rækker umiddelbart før den indkommende besked (efter at
# trailing bruger-rækker er sprunget over, se _sidste_assistent_tur).
_SIDSTE_TUR_MAKS_RAEKKER = 6

_TOOL_RESULTAT_RE = re.compile(r"\[tool_result:([A-Za-z0-9_-]+)\]")

@dataclass(slots=True, frozen=True)
class SvarKontekst:
    """Det minimale, autoriserede billede af sessionens ventende tilstand.

    Hvert felt er svaret på ét billigt opslag, samlet af
    ``samle_svar_kontekst`` — aldrig en bred historiklæsning og aldrig et
    LLM-kald. ``True`` betyder "noget venter, så en kvittering kan være et
    svar/go-ahead". Alle felter ``False`` + ``ukendt=False`` betyder "intet
    fundet, og alle opslag lykkedes" — først da må v1-whitelisten tie stille.
    """

    session_id: str = ""
    # Sidste assistent-tur indeholder et spørgsmål (prosa, "?") eller et
    # godkendelses-kort (role="approval_request").
    spoergsmaal_afventer: bool = False
    # Sidste assistent-tur indeholder et pause_and_ask tool-resultat.
    pause_and_ask_afventer: bool = False
    # Et godkendelses-kort venter i DENNE session (approval_runtime).
    godkendelse_afventer: bool = False
    # Sessionen er i plan mode (plan_mode).
    plan_mode: bool = False
    # Et run er live/åbent i DENNE session (run_event_log, proces-lokalt).
    aktivt_run: bool = False
    # En åben side-opgave har DENNE session som arbejds-session.
    aaben_sideopgave: bool = False
    # En fyret, uforbrugt self-wakeup hører til DENNE session.
    fyret_vaekning_afventer: bool = False
    # Mindst ét opslag fejlede eller kunne ikke afgøres — konteksten er
    # ufuldstændig, og det må aldrig læses som "intet venter".
    ukendt: bool = False
    ukendt_aarsag: str = ""

    @classmethod
    def ingen_ventende(cls, session_id: str = "") -> cls:
        """Test-/nødkontekst: alle opslag lykkedes, intet venter.

        Kun til tests og til kaldere der bevisligt ingen session har.
        Produktionskaldere skal bruge ``samle_svar_kontekst``.
        """
        return cls(session_id=session_id)

    def veto_aarsag(self) -> str | None:
        """Første veto-begrundelse, eller ``None`` hvis intet venter."""
        if self.ukendt:
            return f"kontekst ukendt: {self.ukendt_aarsag or 'opslag fejlede'}"
        if self.spoergsmaal_afventer:
            return "sidste assistent-tur stiller et spørgsmål"
        if self.pause_and_ask_afventer:
            return "pause_and_ask afventer svar"
        if self.godkendelse_afventer:
            return "godkendelses-kort afventer svar"
        if self.plan_mode:
            return "sessionen er i plan mode"
        if self.aktivt_run:
            return "run er aktivt i sessionen"
        if self.aaben_sideopgave:
            return "åben side-opgave i sessionen"
        if self.fyret_vaekning_afventer:
            return "fyret wakeup afventer svar"
        return None



def reply_skip_enabled() -> bool:
    """Settings-flag for skip-reply. Ved enhver fejl: slået fra (svar)."""
    try:
        from core.runtime.settings import load_settings
        return bool(load_settings().reply_skip_enabled)
    except Exception:  # Missing/broken settings must disable skipping, so the owner still gets a reply.
        return False


def decide_reply(
    text: str,
    *,
    has_attachments: bool = False,
    enabled: bool | None = None,
    context: SvarKontekst | None = None,
) -> ReplyDecision:
    """Afgør om en indkommende besked kræver et svar. ERSTATTER v1.

    Nyt i v2: før whitelisten overhovedet kigges på, skal konteksten vise
    at INTET venter i sessionen. ``context=None`` eller et fejlet opslag
    (``context.ukendt``) er et svar, ikke en stilhed. Funktionen fejler
    ALDRIG med exception — ved fejl svares der.
    """
    try:
        if enabled is None:
            enabled = reply_skip_enabled()
        if not enabled:
            return ReplyDecision(True, "reply-skip slået fra")
        if has_attachments:
            return ReplyDecision(True, "besked med vedhæftning")
        if not text or not str(text).strip():
            return ReplyDecision(True, "tom besked")
        raw = str(text).strip()
        if "?" in raw:
            return ReplyDecision(True, "besked med spørgsmål")
        normaliseret = _normalisér(raw)
        if not normaliseret:
            return ReplyDecision(True, "ingen tekst efter normalisering")
        if len(normaliseret) > _MAKS_TEGN or len(normaliseret.split()) > _MAKS_ORD:
            return ReplyDecision(True, "for lang til ren kvittering")
        # En paste-reference i selve beskeden er indhold, ikke kvittering.
        if _PASTE_REFERENCE_RE.search(raw):
            return ReplyDecision(True, "besked med paste-reference")
        # ——— Kontekstuel fast-path (del A) ———
        # Mangler konteksten, er den ukendt, eller venter noget → normal run.
        # Vetoerne ligger FØR whitelisten med vilje: et "fint" efter
        # "skal jeg fortsætte?" er et go-ahead, uanset at "fint" står i
        # whitelistens ordliste, og en 👍 efter et spørgsmål er et svar,
        # uanset repertoiret.
        if context is None:
            return ReplyDecision(True, "kontekst mangler — svarer")
        veto = context.veto_aarsag()
        if veto is not None:
            return ReplyDecision(True, veto)
        # ——— v1-whitelist, uændret herfra ———
        emoji = _kun_emoji(normaliseret)
        if emoji is not None:
            return ReplyDecision(False, "kun emoji", reaction=emoji)
        if normaliseret in _ANERKENDELSER:
            reaktion = "🙏" if _TAK_MØNSTER.match(normaliseret) else "🙂"
            return ReplyDecision(False, f"ren kvittering: {normaliseret!r}", reaction=reaktion)
        return ReplyDecision(True, "ikke en ren kvittering")
    except Exception as exc:  # fail-closed: ved tvivl svares der
        logger.debug("reply_decision: fejlede, svarer (%s)", exc)
        return ReplyDecision(True, "beslutning fejlede")

def _normalisér(text: str) -> str:
    """Små bogstaver, samlet whitespace, tegnsætning i slutningen væk."""
    samlet = " ".join(text.lower().split())
    return samlet.rstrip(_TEGNSÆTNING_SLUT).strip()


def _kun_emoji(text: str) -> str | None:
    """Returnér emojien hvis teksten kun er ét understøttet emoji, ellers None.

    Genbruger det kuraterede repertoire fra message_feedback — ingen
    anden emoji-liste. Flere emoji i træk uden mellemrum er ét token og
    matcher ikke repertoiret: så svares der (fail-closed).
    """
    try:
        from core.services.message_feedback import SUPPORTED_REACTIONS
    except Exception:  # Without the curated repertoire no emoji can safely authorize silence.
        return None
    tokens = text.split()
    if len(tokens) != 1:
        return None
    token = tokens[0]
    return token if token in SUPPORTED_REACTIONS else None


def samle_svar_kontekst(session_id: str, *, user_id: str | None = None) -> SvarKontekst:
    """Samle sessionens ventende tilstand i ét billigt, afgrænset opslag.

    Hvert tjek er sit eget try/except: ét fejlet opslag sætter ``ukendt``
    (→ svar) uden at tage de andre tjek med sig, og funktionen kaster
    aldrig. ``user_id`` tages imod for signaturens skyld, men bruges IKKE
    endnu — se CONTEXT_DESIGN.md afsnit 4 om hvorfor det ejer-dækkende
    godkendelses-opslag er fravalgt (Discord-id ≠ internt bruger-id).

    FORUDSÆTNING: kaldes EFTER at den indkommende brugerbesked er
    persisteret (begge kaldere gør det i dag: chat_stream_v2.py:355 +
    discord_gateway.py:1469). ``_sidste_assistent_tur`` regner med at den
    nyeste række er den netop persisterede brugerbesked.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return SvarKontekst(ukendt=True, ukendt_aarsag="ingen session_id")

    # Samles i en mutabel dict og fryses til sidst — SvarKontekst er frozen.
    fund: dict[str, object] = {"session_id": sid}
    ukendt_aarsag = ""

    def _fejl(navn: str, exc: BaseException) -> None:
        nonlocal ukendt_aarsag
        logger.debug("samle_svar_kontekst: %s fejlede (%s)", navn, exc)
        if not ukendt_aarsag:
            ukendt_aarsag = navn

    # 1. Sidste assistent-tur: prosa-spørgsmål, godkendelses-kort,
    #    pause_and_ask. Én bundet SELECT (limit 6) + evt. ét tool-resultat.
    try:
        tur = _sidste_assistent_tur(sid)
        fund["spoergsmaal_afventer"] = tur["spoergsmaal"]
        fund["pause_and_ask_afventer"] = tur["pause_and_ask"]
        if tur["ukendt"]:
            ukendt_aarsag = ukendt_aarsag or "sidste assistent-tur kunne ikke afgøres"
    except Exception as exc:  # noqa: BLE001 — ét tjek må ikke vælte resten
        _fejl("sidste assistent-tur", exc)

    # 2. Ventende godkendelses-kort i DENNE session. Læser den delte
    #    godkendelses-tilstand via approval_runtime (ingen DB-skrivning).
    try:
        from core.services.approval_runtime import pending_for_session, udloeb_tid

        kort = pending_for_session(sid)
        if kort is not None:
            # pending_for_session filtrerer IKKE udløbne kort (se design
            # afsnit 2.1). Et udløbet kort er ikke ventende — men en ukendt
            # frist er det (fail-closed).
            try:
                from datetime import UTC, datetime

                frist = str(udloeb_tid(kort) or "").strip()
                if frist:
                    udloeb = datetime.fromisoformat(frist)
                    if udloeb.tzinfo is None:
                        udloeb = udloeb.replace(tzinfo=UTC)
                    fund["godkendelse_afventer"] = datetime.now(UTC) < udloeb
                else:
                    fund["godkendelse_afventer"] = True
            except Exception:
                fund["godkendelse_afventer"] = True
    except Exception as exc:  # noqa: BLE001
        _fejl("ventende godkendelse", exc)

    # 3. Plan mode. Én SELECT på chat_sessions.plan_mode. fail_closed=True
    #    med vilje: ved DB-fejl svarer funktionen True → veto, i stedet
    #    for at lyve "ikke plan mode".
    try:
        from core.services.plan_mode import session_plan_mode

        fund["plan_mode"] = bool(session_plan_mode(sid, fail_closed=True))
    except Exception as exc:  # noqa: BLE001
        _fejl("plan mode", exc)

    # 4. Aktivt run i sessionen. Ren in-memory dict-læsning (proces-lokalt
    #    — se design afsnit 4). Et returneret run-id er ikke færdigt.
    try:
        from core.services.run_event_log import active_run_for_session

        fund["aktivt_run"] = active_run_for_session(sid) is not None
    except Exception as exc:  # noqa: BLE001
        _fejl("aktivt run", exc)

    # 5. Åben side-opgave med DENNE session som arbejds-session. Læser hele
    #    side-opgave-filen (_load_all) — samme pris som prompt-sektionen
    #    betaler pr. tur i forvejen.
    try:
        from core.services.side_tasks import arbejds_session_for

        fund["aaben_sideopgave"] = arbejds_session_for(sid) is not None
    except Exception as exc:  # noqa: BLE001
        _fejl("åben side-opgave", exc)

    # 6. Fyret, uforbrugt self-wakeup for DENNE session. Ren fillæsning
    #    (list_wakeups). due_wakeups() kaldes ALDRIG her: den MUTERER
    #    (pending → fired) og er en skrive-sti, ikke en læse-sti.
    try:
        from core.services.self_wakeup import list_wakeups

        for post in list_wakeups(status="fired", limit=30):
            post_sid = str((post or {}).get("session_id") or "").strip()
            # Samme hjemme-regel som _kun_denne_samtale
            # (self_wakeup.py:903): tom session_id vises overalt, en anden
            # session skjules. Dens eget hjem får den.
            if not post_sid or post_sid == sid:
                fund["fyret_vaekning_afventer"] = True
                break
    except Exception as exc:  # noqa: BLE001
        _fejl("fyret wakeup", exc)

    return SvarKontekst(
        session_id=sid,
        spoergsmaal_afventer=bool(fund.get("spoergsmaal_afventer", False)),
        pause_and_ask_afventer=bool(fund.get("pause_and_ask_afventer", False)),
        godkendelse_afventer=bool(fund.get("godkendelse_afventer", False)),
        plan_mode=bool(fund.get("plan_mode", False)),
        aktivt_run=bool(fund.get("aktivt_run", False)),
        aaben_sideopgave=bool(fund.get("aaben_sideopgave", False)),
        fyret_vaekning_afventer=bool(fund.get("fyret_vaekning_afventer", False)),
        ukendt=bool(ukendt_aarsag),
        ukendt_aarsag=ukendt_aarsag,
    )

def _sidste_assistent_tur(session_id: str) -> dict[str, bool]:
    """Den sidste assistent-tur før den indkommende besked: spørgsmål?

    Læser højst 6 rækker med ``recent_chat_session_messages`` — den
    bundne læser som ``get_chat_session``s docstring foreskriver for nye
    kaldere (``chat_sessions.py:839``: ``get_chat_session`` er UDFaset og
    returnerer HELE historikken; den må ikke bruges her). Gå baglæns fra
    den nyeste række, spring trailing bruger-rækker over (den netop
    persisterede indkommende besked + evt. tidligere ubesvarede), og saml
    de sammenhængende ikke-bruger-rækker: dét er den sidste assistent-tur.

    Veto hvis turen indeholder:
    * en assistent-række med "?" (prosa-spørgsmål — "skal jeg fortsætte?"),
    * en ``approval_request``-række (godkendelses-kortet som række),
    * en tool-række hvis resultat er ``pause_and_ask``.
    En tool-række der ikke kan opløses (resultatet er væk/prunet) giver
    ``ukendt=True`` — vi gætter ikke på at spørgsmålet er væk.
    """
    from core.services.chat_sessions import recent_chat_session_messages

    rækker = recent_chat_session_messages(session_id, limit=_SIDSTE_TUR_MAKS_RAEKKER)
    spoergsmaal = False
    pause_and_ask = False
    ukendt = False
    i = len(rækker) - 1
    # Spring den indkommende besked (+ evt. tidligere bruger-rækker) over.
    while i >= 0 and str((rækker[i] or {}).get("role") or "") == "user":
        i -= 1
    # Saml den sidste assistent-tur: sammenhængende ikke-bruger-rækker.
    while i >= 0:
        række = rækker[i] or {}
        rolle = str(række.get("role") or "")
        if rolle == "user":
            break
        if rolle == "assistant":
            if "?" in str(række.get("content") or ""):
                spoergsmaal = True
        elif rolle == "approval_request":
            spoergsmaal = True
        elif rolle == "tool":
            resultat = _toolraekke_er_pause_and_ask(str(række.get("content") or ""))
            if resultat is None:
                ukendt = True
            elif resultat:
                pause_and_ask = True
        # Andre roller (compact_marker er filtreret fra i læseren) ignoreres.
        i -= 1
    return {"spoergsmaal": spoergsmaal, "pause_and_ask": pause_and_ask, "ukendt": ukendt}

def _toolraekke_er_pause_and_ask(indhold: str) -> bool | None:
    """Er denne tool-række et pause_and_ask-resultat?

    Tool-rækker bærer kun en kvittering i teksten (``[tool_result:<id>]``);
    det fulde output ligger i ``tool_result_store`` (se
    ``chat_sessions._load_tool_result_for_reconstruct``, :25: store-formatet
    er en dict med ``tool_name`` og ``result``).

    Returnerer ``True``/``False``, eller ``None`` hvis rækken ikke kan
    opløses (ukendt id, manglende resultat, ulæselig store) — kalderen
    behandler ``None`` som ukendt, ikke som "ikke pause_and_ask".
    """
    match = _TOOL_RESULTAT_RE.search(indhold or "")
    if not match:
        # Ikke en tool-resultat-kvittering: intet at opløse, intet veto.
        # (En rå pause_and_ask-streng i selve indholdet fanges også her:
        #  klienterne parser den samme markør fra streamen.)
        return "pause_and_ask" in (indhold or "")
    try:
        from core.services.tool_result_store import get_tool_result

        data = get_tool_result(match.group(1))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    if str(data.get("tool_name") or "") == "pause_and_ask":
        return True
    resultat = data.get("result")
    if isinstance(resultat, dict):
        return str(resultat.get("kind") or "") == "pause_and_ask"
    if isinstance(resultat, str):
        return "pause_and_ask" in resultat
    return False
