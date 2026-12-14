"""Værktøjskaldets UDFALD: ``ok``, ``error`` eller ``unknown`` — én fælles kontrakt.

TRE tilstande, ikke to. Forskellen er ikke kosmetisk:

    ok       Observeret succes. Kaldet blev udført, og intet i resultatet siger
             at det fejlede.
    error    Observeret fejl. Kilden SELV siger at kaldet fejlede: en
             fejlmarkering fra adapteren, ``status`` i error/denied, en
             exit-kode der ikke er nul, eller en timeout.
    unknown  Utilstrækkelig evidens til at afgøre udfaldet. Der kom intet
             resultat tilbage, eller resultatet bærer ingen læsbar dom.

HVORFOR ``unknown`` FINDES
--------------------------
Før denne kontrakt blev et kald UDEN resultat bogført som ``ok``: begge
skrivesteder spurgte ``"error" if is_error else "ok"``, og et tomt resultat
har per definition ingen ``is_error``. Manglende evidens blev dermed
rapporteret som observeret succes — samme fejlklasse som «tomt lager er ikke
en måling», bare spejlvendt.

``unknown`` må hverken tælle som succes eller automatisk afvise en leverance.
Det er en tredje tilstand, ikke et gråt område: den siger PRÆCIS at vi ikke
ved det, så en læser kan vælge at undersøge i stedet for at gætte. Den
faglige godkendelse af en leverance forbliver semantisk og læser ikke dette
felt som en dom.

LIVSCYKLUS ER IKKE UDFALD
-------------------------
``queued`` og ``running`` er rækkens livscyklus — «kalder lige nu» — og siger
intet om udfaldet. Kun de tre værdier i :data:`OUTCOMES` er terminale domme.
En læser der tæller succes skal filtrere på dem, ikke på alt hvad der ikke er
``error``.
"""
from __future__ import annotations

import json
from typing import Any

#: Observeret succes.
OK = "ok"
#: Observeret fejl.
ERROR = "error"
#: Utilstrækkelig evidens til at afgøre udfaldet.
UNKNOWN = "unknown"

#: De tre terminale udfald. Rækkefølgen er vilkårlig; mængden er kontrakten.
OUTCOMES: tuple[str, ...] = (OK, ERROR, UNKNOWN)

#: Ikke-terminale livscyklus-tilstande. De er IKKE udfald.
LIFECYCLE: frozenset[str] = frozenset({"queued", "running", "starting"})

#: Værdier i et resultats ``status``-felt der ER en observeret fejl.
_ERROR_STATUS = frozenset({"error", "denied", "failed", "failure", "rejected"})
#: Værdier i et resultats ``status``-felt der ER en observeret succes.
#:
#: ``completed`` og ``done`` står IKKE her (skærpet 6/12-2026 efter review):
#: de beskriver at noget er AFLUTTET, ikke at det LYKKEDES. Codex' ``completed``
#: betyder «kommandoen kørte færdig», og dommen ligger i ``exit_code``. Står
#: de her, bliver et afsluttet-men-fejlet kald til succes.
_OK_STATUS = frozenset({"ok", "success", "succeeded"})

#: Felter der bærer en exit-kode, uanset hvilken adapter der skrev dem.
_EXIT_FELTER = ("exit", "exit_code", "returncode", "exit_status")
#: Felter der bærer en fejlbeskrivelse.
_FEJL_FELTER = ("error", "fejl", "error_message")
#: Felter der bærer resultatets INDHOLD — ikke en dom om udfaldet.
_INDHOLD_FELTER = ("text", "output", "stdout", "result", "content")


def _parset(tool_out: Any) -> dict[str, Any] | None:
    """Resultatet som dict — eller ``None`` hvis det ikke er et JSON-objekt.

    En ren tekst er et gyldigt resultat, men den bærer ingen felter vi kan
    dømme på. ``None`` betyder derfor «ikke et objekt», ikke «tomt».
    """
    if isinstance(tool_out, dict):
        return tool_out
    if not isinstance(tool_out, str):
        return None
    tekst = tool_out.strip()
    if not tekst.startswith("{"):
        return None
    try:
        blob = json.loads(tekst)
    except (ValueError, TypeError):  # ugyldig JSON er ikke et objekt — teksten er stadig et resultat
        return None
    return blob if isinstance(blob, dict) else None


def _exit_kode(kode: Any) -> int | None:
    """Exit-koden som heltal — eller ``None`` hvis værdien ikke ER en kode.

    ``bool`` er ikke en exit-kode, men ``int(False) == 0``, så en boolsk
    ``False`` blev læst som «kommandoen lykkedes» og ``True`` som fejl. Det er
    en typefejl der ser ud som en dom. Samme med fraktionale floats:
    ``int(0.5) == 0``. Målt 6/12-2026 efter review: begge gav ``ok``.

    En hel float (``0.0``, ``2.0``) accepteres — den ER numerisk en kode. Kun
    det der ikke kan være en exit-kode afvises, og afvisning betyder «ukendt»,
    ikke «nul».
    """
    if isinstance(kode, bool):
        return None
    if isinstance(kode, int):
        return kode
    if isinstance(kode, float):
        return int(kode) if kode.is_integer() else None
    if isinstance(kode, str):
        try:
            return int(kode.strip())
        except (TypeError, ValueError):  # ikke et heltal i tekstform
            return None
    return None


def classify(tool_out: Any = None, *, is_error: bool | None = None) -> str:
    """Afgør kaldets udfald ud fra den evidens der faktisk findes.

    ``is_error`` er adapterens EGEN dom, når den har en. ``True`` er en
    observeret fejl og vinder over alt andet; ``False`` er en observeret
    succes. ``None`` betyder «adapteren kunne ikke afgøre det», og så læses
    resultatet i stedet.

    Grænsen går mellem «der er intet signal» og «der er et signal vi ikke kan
    læse». Et resultat uden status, uden exit-kode og uden fejlfelt tælles som
    ``ok``: værktøjet returnerede indhold, og intet i det siger at det fejlede.

    Men findes der et status- eller exit-felt hvis værdi vi IKKE kan tolke —
    en ukendt status-streng, eller ``exit_code: null`` — så er det
    utilstrækkelig evidens, ikke succes. Før 6/12-2026 faldt begge tilfælde
    igennem til ``ok``, og et tomt objekt ``{}`` blev også ``ok``: alt
    ulæseligt så ud som observeret succes. Målt og rettet samme dag.
    """
    if is_error is True:
        return ERROR

    if tool_out is None:
        return UNKNOWN
    if isinstance(tool_out, str) and not tool_out.strip():
        return UNKNOWN

    blob = _parset(tool_out)
    lav_status = ""
    ukendt_exit = False
    set_nul_exit = False

    # ── 2. Fejl-EVIDENS i payloaden vinder over enhver succes ──────────────
    # Også over ``is_error=False``: en adapter der hardcoder ``False`` må ikke
    # kunne overtrumfe et ``status: "error"`` der står lige ved siden af.
    # (Skærpet 6/12-2026 efter review; målt: 17 rækker med MANDATE_DENIED stod
    # som ``ok``.)
    if blob is not None:
        if blob.get("timed_out") is True:
            return ERROR

        for felt in _FEJL_FELTER:
            vaerdi = blob.get(felt)
            if isinstance(vaerdi, str) and vaerdi.strip():
                return ERROR

        for felt in _EXIT_FELTER:
            if felt not in blob:
                continue
            kode = blob.get(felt)
            if kode is None:
                # ``null`` = exit-koden er ikke sat endnu. Hverken nul eller fejl.
                ukendt_exit = True
                continue
            tal = _exit_kode(kode)
            if tal is None:
                # Bool eller fraktionel float: værdien KAN ikke være en
                # exit-kode. Det er ikke nul, og det er ikke fejl — det er
                # utilstrækkelig evidens. (Målt 6/12-2026: ``false`` og
                # ``0.5`` gav begge ``ok`` før denne grænse.)
                ukendt_exit = True
                continue
            if tal != 0:
                return ERROR
            set_nul_exit = True

        status = blob.get("status")
        if isinstance(status, str):
            lav_status = status.strip().lower()
            if lav_status in _ERROR_STATUS:
                return ERROR
            if lav_status and lav_status not in _OK_STATUS:
                # Status-strengen er livscyklus (``DONE``, ``completed``,
                # ``in_progress``) eller en vi ikke kender. Den er ikke i sig
                # selv en dom — og den må ikke SKYGGE for adapterens egen dom
                # nedenfor. Målt 6/12-2026: AGY sender ``outcome.status =
                # step.state = "DONE"``, så ``classify(…, is_error=False)``
                # returnerede ``unknown`` her og nåede aldrig step 3 — et
                # observeret vellykket AGY-kald blev dermed ikke-ok i DB.
                # En observeret nul-exit ER stadig en dom og må ikke overses
                # fordi status-strengen er en anden.
                if set_nul_exit:
                    return OK

    # ── 3. Positiv succes-evidens ──────────────────────────────────────────
    if is_error is False:
        # Adapterens EGEN observerede dom, efter at payloaden har haft
        # mulighed for at modsige den.
        return OK

    if blob is not None:
        if lav_status in _OK_STATUS:
            return OK
        if set_nul_exit:
            return OK
        if ukendt_exit:
            return UNKNOWN
        # Indhold uden en dom er ikke en dom. ``{}`` og ``{"text": …}`` hører
        # her: der ER noget, men intet siger at kaldet lykkedes.
        return UNKNOWN

    # ── 4. Bar tekst uden envelope ─────────────────────────────────────────
    # Ikke-tom tekst er ikke i sig selv succes. Succes kræver at en
    # tool-execution-envelope har bekræftet det — og uden et objekt er der
    # ingen envelope at læse dommen fra.
    return UNKNOWN


def summarize(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Tæl terminale udfald — og livscyklus for sig.

    Formålet er at én læser ikke kan opfinde sin egen opgørelse. Rækker der
    stadig er ``queued``/``running`` tælles i ``i_gang`` og indgår ALDRIG i
    ``ok``: et kald der ikke er afsluttet er ikke et bevis på noget.
    """
    ud: dict[str, int] = {OK: 0, ERROR: 0, UNKNOWN: 0, "i_gang": 0}
    for rad in rows or []:
        status = str((rad or {}).get("status") or "").strip().lower()
        if status in LIFECYCLE:
            ud["i_gang"] += 1
        elif status in ud:
            ud[status] += 1
        else:
            # En ukendt streng er ikke en succes. Den er præcis hvad feltet
            # findes for at kunne sige højt.
            ud[UNKNOWN] += 1
    return ud


def is_success(status: str) -> bool:
    """Er dette en observeret succes? Kun ``ok`` er."""
    return str(status or "").strip().lower() == OK


def is_failure(status: str) -> bool:
    """Er dette en observeret fejl? Kun ``error`` er."""
    return str(status or "").strip().lower() == ERROR


def is_indeterminate(status: str) -> bool:
    """Er udfaldet uafgjort? ``unknown`` — og enhver livscyklus-tilstand."""
    lav = str(status or "").strip().lower()
    return lav == UNKNOWN or lav in LIFECYCLE
