"""Fjern runtime'ens interne markører fra den tekst brugeren ser.

## Hvorfor den findes

Gaterne taler til Jarvis i hans egen tur. `decision_signal_staging` lægger
noten i `_exchange_text()` — assistent-turen som modellen får tilbage næste
runde — og holder den ude af `_a_parts`, så både det persisterede svar og
resolution-tjekket forbliver rene. Det virker efter hensigten.

Men noten står dermed i modellens *egne forrige ord*. Målt 12/9-2026 på
runtime: 82 af 2.830 ture (2,9 %) indeholdt markøren i det synlige svar — med
**3.924 forekomster** fordelt på de 82, altså ~48 gentagelser pr. ramt besked.
Ingen kodesti skriver dem dertil; alle otte `_a_parts.append`-steder er enten
modellens tekst eller en eksplicit vagt-besked. Modellen efterligner det
mønster den ser i sin egen hale — samme mekanik som afbrydelses-stubben i
`interruption_notice_parroting`.

Derfor kan kilden alene ikke bære garantien. En model kan efterligne hvad som
helst den ser, og signalet *skal* blive ved med at nå Jarvis. Så vagten sidder
hvor garantien kan gives: mellem teksten og skærmen.

## Hvorfor en scanner og ikke et regex

Markøren indeholder sine egne klammer:

    [decision-signal: interceptor (verification: [interceptor:verification] R2 …)]

Et ikke-grådigt `\\[decision-signal:.*?\\]` stopper ved det INDRE `]` og
efterlader « R2 blød surface — uverificerede mutationer)]» på skærmen — altså
netop den støj vi fjerner, minus sit navn. Et grådigt `.*\\]` æder alt frem til
det sidste `]` i hele beskeden. Klammetælling er den eneste form der klarer
begge, og den er kort nok til at læse.
"""
from __future__ import annotations

import re

# Tid er prompt-kontekst, ikke synlig svartekst. Transcript-rendereren sætter
# bevidst dette præfiks på både user- og assistant-ture, så Jarvis kan mærke
# rækkefølge og afstand i tid. Modellen kan efterligne formen i sit svar; ved
# den synlige grænse fjerner vi derfor kun ét eller flere præfikser HELT i
# starten. Tidsangivelser senere i svaret er almindeligt indhold og bevares.
_SYNLIGT_TIDSPRAEFIKS = re.compile(
    r"^\s*\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}\]\s*"
)
_TIDSPRAEFIKS_MASKE = "[dddd-dd-dd dd:dd]"

# Præfikser der markerer en intern note. Alt fra præfikset til dets balancerede
# slut-klamme fjernes. Holdt som en liste fordi gaterne er flere organer, og
# den næste der får en stemme skal kunne tilføjes ét sted.
INTERNE_PRAEFIKSER: tuple[str, ...] = (
    "[decision-signal:",
    "[interceptor:",
)

# Længste note vi tror på. En «[» der IKKE er en note må ikke kunne holde
# ubegrænset tekst tilbage i strømmen — så hellere slippe den igennem end at
# tie resten af svaret ihjel.
MAKS_NOTE = 600


def _slut_paa_note(tekst: str, start: int) -> int | None:
    """Indeks EFTER den klamme der lukker noten der begynder på `start`.

    None hvis noten ikke er lukket inden for `MAKS_NOTE` — så ved kalderen at
    der enten mangler tekst (strøm) eller at det ikke var en note (færdig tekst).
    """
    dybde = 0
    for i in range(start, min(len(tekst), start + MAKS_NOTE)):
        c = tekst[i]
        if c == "[":
            dybde += 1
        elif c == "]":
            dybde -= 1
            if dybde == 0:
                return i + 1
    return None


def _foerste_markoer(tekst: str, fra: int = 0) -> int:
    """Indeks på den tidligste interne markør fra `fra`, eller -1."""
    fund = [tekst.find(p, fra) for p in INTERNE_PRAEFIKSER]
    fund = [i for i in fund if i >= 0]
    return min(fund) if fund else -1


def _fjern_tidsstempler_fra_start(tekst: str) -> str:
    """Fjern gentagne transcript-tider, men kun ved outputtets begyndelse."""
    while True:
        fund = _SYNLIGT_TIDSPRAEFIKS.match(tekst)
        if fund is None:
            return tekst
        tekst = tekst[fund.end():]


def _muligt_tidsstempel_i_start(tekst: str) -> bool:
    """Sand når ``tekst`` stadig kan være en delt start på tidsformatet."""
    kandidat = tekst.lstrip()
    if not kandidat:
        return True
    if len(kandidat) > len(_TIDSPRAEFIKS_MASKE):
        return False
    for faktisk, forventet in zip(kandidat, _TIDSPRAEFIKS_MASKE):
        if forventet == "d":
            if not faktisk.isdigit():
                return False
        elif faktisk != forventet:
            return False
    return True


def fjern_interne_markoerer(tekst: str) -> str:
    """Teksten uden runtime-noter, med tomme linjer ryddet op efter sig.

    En uafsluttet markør i halen fjernes OGSÅ: bliver et svar klippet midt i en
    note, er en halv note lige så meget støj som en hel.
    """
    if not tekst:
        return tekst
    tekst = _fjern_tidsstempler_fra_start(tekst)
    return _fjern_markoerer_faerdig(tekst)


def _fjern_markoerer_faerdig(
    tekst: str,
    *,
    ved_start: bool = True,
    sidste_tegn: str = "",
    hale_fra_note: bool = False,
) -> str:
    """Færdigtekst-rensning uden startfilter; bruges efter streamens start."""
    if not tekst:
        return tekst
    # Faerdig tekst er bare en strøm der slutter med det samme. At bygge den
    # paa samme funktion er det eneste der garanterer at det brugeren SER under
    # streaming, og det der GEMMES bagefter, er den samme tekst — to
    # implementeringer ville droppe ud af sync ved foerste saerlige tilfaelde.
    klar, hale, note_i_hale = _skrub_stroem(
        tekst,
        ved_start=ved_start,
        sidste_tegn=sidste_tegn,
        hale_fra_note=hale_fra_note,
    )
    if klar:
        sidste_tegn = klar[-1]
        ved_start = False
    j = _foerste_markoer(hale)
    if j >= 0:
        # Uafsluttet note i halen er støj — fjern den og kun det tomrum der
        # rørte ved den i slutningen.
        hale = _splejs_tomrum(
            hale[:j], "", ved_start=ved_start, ved_slut=True, sidste_tegn=sidste_tegn,
        )
        return klar + hale
    if note_i_hale:
        # Tomrum tilbage efter en fjernet note ved slutningen af svaret.
        hale = _splejs_tomrum(
            hale, "", ved_start=ved_start, ved_slut=True, sidste_tegn=sidste_tegn,
        )
    return klar + hale


_EFTERSTILLET_TOMRUM = re.compile(r"([^\s]?)([ \t]+)\n")
_HALETOMRUM = re.compile(r"[ \t\r\n]+$")
_STARTTOMRUM = re.compile(r"^[ \t\r\n]+")


def _fjern_efterstillet_tomrum(tekst: str) -> str:
    """Fjerner mellemrum foran linjeskift, men bevarer markdowns haarde
    linjeskift («tekst  \\n»: mindst to mellemrum efter et tegn) — de er
    BETYDNING, ikke tomrum, og at fjerne dem aendrer hvordan svaret renderes."""
    def _erstat(m: "re.Match[str]") -> str:
        tegn, tomrum = m.group(1), m.group(2)
        # Ved bufferens start er tegnet foran sendt i et tidligere delta (halen
        # starter altid lige efter sidste ikke-tomme tegn) — derfor «er der et».
        har_tegn = bool(tegn) or m.start() == 0
        if har_tegn and tomrum.endswith("  ") and "\t" not in tomrum:
            return m.group(0)
        return tegn + "\n"
    return _EFTERSTILLET_TOMRUM.sub(_erstat, tekst)


def _splejs_tomrum(
    foer: str,
    efter: str,
    *,
    ved_start: bool,
    ved_slut: bool,
    sidste_tegn: str = "",
) -> str:
    """Ryd KUN tomrummet i sømmen hvor en intern markør blev fjernet.

    Almindelig prosa uden markører passerer aldrig gennem denne funktion og
    forbliver derfor byte-for-byte uændret (acceptkrav 33).
    """
    m_foer = _HALETOMRUM.search(foer)
    venstre_ws = m_foer.group(0) if m_foer else ""
    venstre_krop = foer[: m_foer.start()] if m_foer else foer

    m_efter = _STARTTOMRUM.match(efter)
    hoejre_ws = m_efter.group(0) if m_efter else ""
    hoejre_krop = efter[m_efter.end():] if m_efter else efter

    if not venstre_krop and ved_start:
        return hoejre_krop
    if not hoejre_krop and ved_slut:
        return venstre_krop
    mellem = venstre_ws + hoejre_ws
    if not mellem:
        return venstre_krop + hoejre_krop
    anker = venstre_krop[-1] if venstre_krop else sidste_tegn
    if anker:
        renset = _klap_tomrum_sammen(anker + mellem)[1:]
    else:
        renset = _klap_tomrum_sammen(mellem)
    return venstre_krop + renset + hoejre_krop


def _ryd_tomrum(tekst: str) -> str:
    """Noten stod i sit eget afsnit. Fjerner man den, står der tre tomme
    linjer tilbage — et hul der ligner en fejl i svaret."""
    tekst = _fjern_efterstillet_tomrum(tekst)
    tekst = re.sub(r"\n{3,}", "\n\n", tekst)
    return tekst.strip()


def _uden_markoerord(tekst: str) -> str:
    """Teksten med selve markoer-ordene fjernet, men indholdet bevaret."""
    for p in INTERNE_PRAEFIKSER:
        tekst = tekst.replace(p, "")
    return tekst


class StroemSkrubber:
    """Samme fjernelse, men på en strøm hvor markøren kan være delt over flere
    deltaer.

    En note ankommer sjældent i ét stykke. Derfor holdes en hale tilbage så
    snart den kan være begyndelsen på en markør, og slippes først når det er
    afgjort. Garantien er: ingen delvis markør forlader nogensinde skrubberen.
    """

    def __init__(self) -> None:
        self._hale = ""
        self._start_hale = ""
        self._start_afgjort = False
        self._fjernede_starttid = False
        self._har_udsendt = False
        self._sidste_tegn = ""
        self._hale_fra_note = False

    def foed(self, stykke: str) -> str:
        """Den del af `stykke` der trygt kan sendes videre nu."""
        if not self._start_afgjort:
            self._start_hale += stykke or ""
            foer = self._start_hale
            self._start_hale = _fjern_tidsstempler_fra_start(self._start_hale)
            if self._start_hale != foer:
                self._fjernede_starttid = True
            if self._fjernede_starttid:
                # Mellemrummet efter en komplet markør kan ankomme i sit eget
                # delta. Det hører stadig til præfikset, ikke til svaret.
                self._start_hale = self._start_hale.lstrip()
            if _muligt_tidsstempel_i_start(self._start_hale):
                return ""
            self._start_afgjort = True
            stykke = self._start_hale
            self._start_hale = ""
        return self._foed_krop(stykke)

    def _foed_krop(self, stykke: str) -> str:
        """Eksisterende markørfilter efter at outputtets start er afgjort."""
        self._hale += stykke or ""
        klar, self._hale, self._hale_fra_note = _skrub_stroem(
            self._hale,
            ved_start=not self._har_udsendt,
            sidste_tegn=self._sidste_tegn,
            hale_fra_note=self._hale_fra_note,
        )
        if klar:
            self._har_udsendt = True
            self._sidste_tegn = klar[-1]
        if len(self._hale) > MAKS_NOTE:
            # Loftet. En aegte note er ~110 tegn og ALTID lukket; en «[» der
            # holder 600+ tegn er ikke en note, men den kan tie resten af
            # svaret ihjel saa laenge vi venter paa en lukkeklamme der aldrig
            # kommer. Saa slippes indholdet — kun selve markoer-ordet falder
            # vaek, for det er det Bjoern ikke skal se.
            frigivet = _uden_markoerord(self._hale)
            self._hale = ""
            self._hale_fra_note = False
            if frigivet:
                self._har_udsendt = True
                self._sidste_tegn = frigivet[-1]
            return klar + frigivet
        return klar

    def skyl(self) -> str:
        """Resten, når strømmen er slut. Uafsluttede noter ryger."""
        klar = ""
        if not self._start_afgjort:
            foer = self._start_hale
            self._start_hale = _fjern_tidsstempler_fra_start(self._start_hale)
            if self._start_hale != foer:
                self._fjernede_starttid = True
            if self._fjernede_starttid:
                self._start_hale = self._start_hale.lstrip()
            kandidat = self._start_hale.lstrip()
            er_afbrudt_tid = bool(kandidat) and _muligt_tidsstempel_i_start(self._start_hale)
            if not er_afbrudt_tid and self._start_hale:
                klar = self._foed_krop(self._start_hale)
            self._start_hale = ""
            self._start_afgjort = True
        rest = _fjern_markoerer_faerdig(
            self._hale,
            ved_start=not self._har_udsendt,
            sidste_tegn=self._sidste_tegn,
            hale_fra_note=self._hale_fra_note,
        )
        self._hale = ""
        self._hale_fra_note = False
        if rest:
            self._har_udsendt = True
            self._sidste_tegn = rest[-1]
        return klar + rest


def _skrub_stroem(
    buffer: str,
    *,
    ved_start: bool = False,
    sidste_tegn: str = "",
    hale_fra_note: bool = False,
) -> tuple[str, str, bool]:
    """Indre strømskrubber der kun rører tomrum i sømmen efter fjernede noter."""
    fjernede_i_kald = False
    note_ved_halen = hale_fra_note
    if hale_fra_note and buffer:
        # Tidligere delta efterlod en fjernet note ved halens slutning; ryd
        # overgangen ind i den tekst der nu er ankommet, så længe der er tale
        # om selve sømmen i starten af bufferen.
        m_start = _STARTTOMRUM.match(buffer)
        if m_start and m_start.end() < len(buffer):
            # Der er ankommet ikke-tomt indhold efter sømmen — medmindre det er
            # endnu en note, som while-løkken nedenfor så rydder sammen med den.
            if _foerste_markoer(buffer) != m_start.end():
                buffer = _splejs_tomrum(
                    "", buffer, ved_start=ved_start, ved_slut=False, sidste_tegn=sidste_tegn,
                )
                note_ved_halen = False

    while True:
        j = _foerste_markoer(buffer)
        if j < 0:
            break
        slut = _slut_paa_note(buffer, j)
        if slut is None:
            break  # uafsluttet note — resten af bufferen holdes tilbage
        fjernede_i_kald = True
        efter = buffer[slut:]
        if not efter.strip():
            note_ved_halen = True
        buffer = _splejs_tomrum(
            buffer[:j],
            efter,
            ved_start=ved_start,
            ved_slut=False,
            sidste_tegn=sidste_tegn,
        )

    j = _foerste_markoer(buffer)
    if j >= 0:
        # Uafsluttet note: hold den og tomrummet foran den tilbage.
        krop = buffer[:j]
    else:
        # Kunne halen vaere begyndelsen paa en markoer? «[dec» er ikke en
        # markoer endnu, men sender vi den, kan vi ikke traekke den tilbage.
        hold = _muligt_praefiks(buffer)
        krop = buffer[: len(buffer) - len(hold)]
    skaering = len(krop.rstrip())
    klar = buffer[:skaering]
    hale = buffer[skaering:]
    # Hvis vi ikke fjernede en note i dette kald og der ikke var en uafklaret
    # note-hale der strakte sig ind i den nuværende hale, skal halen ikke røres.
    if not fjernede_i_kald and klar:
        note_ved_halen = False
    elif fjernede_i_kald and klar and hale and not hale.isspace():
        note_ved_halen = False
    return klar, hale, note_ved_halen


def fjern_interne_markoerer_stroem(buffer: str) -> tuple[str, str]:
    """(klar-til-udsendelse, hale-der-skal-holdes-tilbage).

    ## Den ene invariant der baerer det hele

    **Tomrum sendes aldrig ud foer vi ved hvad der foelger.** Alt andet falder
    ud af den. En note staar i sit eget afsnit, saa naar den klippes vaek, skal
    de to blanke linjer omkring den blive til én — og det kan kun afgoeres naar
    teksten efter noten er ankommet. Holder vi afsluttende tomrum tilbage, er
    den blanke linje stadig i bufferen naar noten dukker op i naeste delta.

    Uden interne markører røres tomrum slet ikke — slutprosa bevares
    byte-for-byte (acceptkrav 33).
    """
    klar, hale, _ = _skrub_stroem(buffer)
    return klar, hale


def _klap_tomrum_sammen(tekst: str) -> str:
    """Tre eller flere linjeskift bliver til ét afsnitsbrud.

    Koeres paa HELE bufferen hver gang, ogsaa paa den hale der endnu ikke er
    sendt — derfor kan et hul der opstaar hen over to deltaer stadig naa at
    lukke sig. Roerer kun tomrum, aldrig tegn.
    """
    tekst = _fjern_efterstillet_tomrum(tekst)
    return re.sub(r"\n{3,}", "\n\n", tekst)


def _muligt_praefiks(buffer: str) -> str:
    """Den slut-stump der kunne være starten på en markør — ellers «»."""
    for p in INTERNE_PRAEFIKSER:
        for n in range(min(len(p) - 1, len(buffer)), 0, -1):
            if buffer.endswith(p[:n]):
                return buffer[-n:]
    return ""
