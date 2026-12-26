"""Enheder — list, fjern, registrér denne computer, og tænd/sluk reglen.

Codex' «Administrer forbindelser» (codex-remote-control.md §6): hver enhed kan
fjernes for sig, og fjernelsen slår igennem med det samme. Logikken bor i
`core.runtime.db_devices`; reglen i `core.identity.kode_adgang`.

Alt kræver den indloggede bruger og gælder KUN brugerens egne enheder. At
registrere en computer og at tænde/slukke reglen kræver totrinskoden — det er
dér adgangen til code mode bliver givet.
"""
from __future__ import annotations

import logging
import time

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _bruger() -> str:
    from core.identity.workspace_context import current_user_id
    uid = (current_user_id() or "").strip()
    if not uid:
        raise HTTPException(status_code=401, detail="Ikke logget ind")
    return uid


def _totp(uid: str, kode: str) -> None:
    from core.services.device_pairing import TotpFejl, kraev_totp
    try:
        kraev_totp(uid, kode)
    except TotpFejl as e:
        raise HTTPException(status_code=e.kode, detail=str(e)) from e


def _app_id_for_registrering(fra_kroppen: str) -> str:
    """Desk-installationens id — fra tokenets claim, ellers fra kroppen.

    ## Hvorfor fallbacken findes (20/9-2026)

    Bjørn stod i desk på sin egen computer og kunne ikke tænde reglen. Svaret
    var «Denne klient er ikke en desk-installation (intet app_id) — tænd
    reglen fra desk på din computer, så den selv bliver tilføjet.» Han VAR i
    desk på sin computer. Beskeden bad om noget der ikke kunne lade sig gøre.

    Målt på hans eget token: claims er `exp, iat, iss, role, sub`. Der er
    intet `app_id`, fordi claim'en kun sættes af Google-login-flowet, og hans
    token er ældre end det. Uden en fallback er reglen permanent utændelig
    for enhver desk hvis token blev udstedt ad en anden vej.

    ## Hvorfor det ikke svækker noget

    Begge ruter der bruger den her, kræver totrinskoden FØRST, og modulets
    egen docstring siger hvorfor: «det er dér adgangen til code mode bliver
    givet». En kalder der kan nå hertil, har allerede ejerens token OG en
    gyldig kode — altså begge faktorer. At han så oplyser sit eget app-id i
    stedet for at bære det i en claim, flytter ingen grænse.

    Claim'en vinder når den findes, så en token-bunden desk ikke kan omskrive
    sin egen identitet via kroppen.
    """
    from core.identity.workspace_context import current_token_enhed
    _, fra_token = current_token_enhed()
    return (fra_token or "").strip() or (fra_kroppen or "").strip()


def _denne() -> dict:
    """Er klienten der spørger, selv en tilføjet enhed?"""
    from core.identity.kode_adgang import kode_tilladt
    from core.identity.workspace_context import current_token_enhed
    enhed, app_id = current_token_enhed()
    art = "telefon" if enhed else ("computer" if app_id and app_id != "jarvis-mobile" else "ukendt")
    from core.runtime.db_devices import maa_bruge_kode
    from core.identity.workspace_context import current_user_id
    return {
        "type": art,
        "tilfoejet": maa_bruge_kode(current_user_id() or "", enhed=enhed, app_id=app_id),
        "kode_tilladt": kode_tilladt(),
    }


@router.get("/enheder")
def enheder() -> dict:
    """Mine enheder, om reglen er tændt, og om DENNE klient er tilføjet."""
    from core.runtime.db_devices import kraev_aktivt, liste
    uid = _bruger()
    return {"enheder": liste(uid), "kraev_aktivt": kraev_aktivt(), "denne": _denne()}


@router.delete("/enheder/{enheds_id}")
def fjern_enhed(enheds_id: str) -> dict:
    """Fjern én af mine enheder. En telefon mister al adgang med det samme."""
    from core.runtime.db_devices import fjern
    if not fjern(enheds_id, _bruger()):
        raise HTTPException(status_code=404, detail="Enheden findes ikke (eller er allerede fjernet)")
    return {"ok": True}


def _token_med_app_id(uid: str, app_id: str, request: Request = None) -> dict:
    """Udsted et friskt token der BAERER `app_id` — og giv det til klienten.

    ## Hvorfor det her er noedvendigt (29/9-2026)

    Registreringen har haft en fallback siden 20/9: findes der intet
    `app_id`-claim, tages det fra kroppen. Den blev tilfoejet fordi Bjoerns
    token er aeldre end Google-login-flowet og kun har `exp, iat, iss, role,
    sub`.

    Men KONTROLLEN (`kode_adgang.kode_tilladt` -> `maa_bruge_kode`) laeser kun
    claim'et. Maalt paa CT105 samme dag med enheden registreret og aktiv:

        maa_bruge_kode(app_id="e74bd42a-…")  -> True    (det registreringen gemte)
        maa_bruge_kode(app_id="")            -> False   (det tokenet giver)

    Enheden kunne altsaa tilfoejes, men aldrig genkendes. Hullet blev lukket
    den ene vej og glemt den anden.

    ## Hvorfor claim'et og ikke en header

    En header kunne enhver med tokenet saette, og saa var reglen ingen regel.
    Registreringens fallback er kun forsvarlig fordi totrinskoden kraeves
    FOERST — begge faktorer er brugt naar vi naar hertil. Derfor bindes
    `app_id` til tokenet netop her og ingen andre steder.

    `token_renewal.renew` bevarer allerede `app_id` gennem fornyelser, saa
    bindingen overlever. Rollen arves fra det token der spoerger — det her
    udsteder aldrig mere end kalderen allerede havde.
    """
    try:
        import uuid
        from core.identity.workspace_context import current_role
        from core.runtime.jarvisx_auth import issue_token, verify_token
        from core.services.bridge_identity import samme_identitet
        generation = None
        principal = uid
        if request is not None and request.headers.get('authorization'):
            claims = verify_token(request.headers['authorization'])
            # Tokenet udstedes for kalderens EGEN principal (`sub`; K for en kanonisk token, L for legacy) — ikke for kontekst-id'et — så generationen
            # passer og tilbagekaldelsen (`_husk_jti`) nøgles på det id tokenet faktisk bærer. Samme ejer kræves (L↔K), aldrig en fremmed.
            if not samme_identitet(claims.get('sub'), uid):
                return {}
            principal = str(claims.get('sub') or '').strip() or uid
            generation = claims.get('canonical_generation')
        jti = uuid.uuid4().hex
        args = {"user_id": principal, "role": (current_role() or "member"),
                "extra_claims": {"jti": jti, "app_id": app_id}}
        if generation is not None:
            args['canonical_generation'] = generation
        ud = issue_token(**args)
        try:
            from core.runtime.token_renewal import _husk_jti
            _husk_jti(principal, jti)
        except Exception:  # jti-bogen er til tilbagekaldelse; et token der
            # ikke naaede at blive husket er stadig gyldigt og kan fornys.
            pass
        return {"token": ud["token"], "expires_at": ud["expires_at"]}
    except Exception:
        # Registreringen LYKKEDES. Kan vi ikke udstede tokenet, skal svaret
        # stadig vaere et ja — klienten kan hente et nyt ad den almindelige
        # vej. Et halvt nej her ville se ud som om enheden ikke blev tilfoejet.
        logger.warning("auth_enheder: kunne ikke udstede token med app_id")
        return {}


class TotpReq(BaseModel):
    totp: str = ""
    navn: str = ""
    #: Desk sender sit eget app-id her når tokenet ikke bærer claim'en.
    #: Se `_app_id_for_registrering` for hvorfor det er sikkert.
    app_id: str = ""


class BrowserAnmodningReq(BaseModel):
    app_id: str
    navn: str = "Browser"


class BrowserBeslutningReq(BaseModel):
    godkend: bool


def _kraev_betroet_desk(uid: str) -> str:
    from core.identity.workspace_context import current_token_enhed
    from core.runtime.db_devices import er_betroet_desk

    enhed, app_id = current_token_enhed()
    if enhed or not er_betroet_desk(uid, app_id):
        raise HTTPException(
            status_code=403,
            detail="Denne handling skal godkendes fra en allerede tilføjet Jarvis Desk.",
        )
    return app_id


@router.post("/enheder/browser-anmodning")
def anmod_om_browser(req: BrowserAnmodningReq) -> dict:
    """Browseren beder om Code Mode; en betroet Desk skal afgøre anmodningen."""
    from core.runtime.db_devices import opret_browser_anmodning

    try:
        item = opret_browser_anmodning(_bruger(), req.app_id, navn=req.navn)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "request_id": item["id"], "state": item["status"],
        "expires_in": max(0, int(float(item["udloeber"]) - time.time())),
    }


@router.get("/enheder/browser-anmodning/{request_id}")
def browser_anmodning_status(request_id: str, request: Request = None) -> dict:
    """Browserens poll; et godkendt svar bærer et nyt browser-bundet token."""
    from core.runtime.db_devices import browser_anmodning

    item = browser_anmodning(request_id, _bruger())
    if not item:
        raise HTTPException(status_code=404, detail="Anmodningen findes ikke")
    svar = {"state": item["status"]}
    if item["status"] == "approved":
        svar.update(_token_med_app_id(item["user_id"], item["app_id"], request))
    return svar


@router.get("/enheder/browser-anmodninger")
def browser_anmodninger() -> dict:
    """Pending browser-anmodninger, kun synlige fra en betroet Desk."""
    from core.runtime.db_devices import ventende_browser_anmodninger

    uid = _bruger()
    _kraev_betroet_desk(uid)
    return {"anmodninger": ventende_browser_anmodninger(uid)}


@router.post("/enheder/browser-anmodning/{request_id}/beslutning")
def afgoer_browser(request_id: str, req: BrowserBeslutningReq) -> dict:
    """Desk-godkendelse erstatter TOTP for denne konkrete browser-challenge."""
    from core.runtime.db_devices import afgoer_browser_anmodning

    uid = _bruger()
    _kraev_betroet_desk(uid)
    item = afgoer_browser_anmodning(request_id, uid, godkend=req.godkend)
    if not item:
        raise HTTPException(status_code=404, detail="Anmodningen findes ikke")
    return {"ok": True, "state": item["status"]}


@router.post("/enheder/denne-computer")
def registrer_denne_computer(req: TotpReq, request: Request = None) -> dict:
    """Tilføj den desk-installation der spørger (dens app_id) — med totrinskode."""
    from core.runtime.db_devices import registrer_computer
    uid = _bruger()
    _totp(uid, req.totp)   # koden FØRST — den er den anden faktor
    app_id = _app_id_for_registrering(req.app_id)
    try:
        svar = dict(registrer_computer(uid, app_id, navn=req.navn or "Computer"))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    # Uden claim'et er enheden tilfoejet men usynlig for kontrollen.
    svar.update(_token_med_app_id(uid, app_id, request))
    return svar


class KravReq(BaseModel):
    aktiv: bool
    totp: str = ""
    navn: str = ""
    #: Som i `TotpReq` — desk oplyser sit app-id når claim'en mangler.
    app_id: str = ""


@router.put("/enheds-krav")
def saet_enheds_krav(req: KravReq, request: Request = None) -> dict:
    """Tænd/sluk reglen «code mode kræver en tilføjet enhed». Kun ejeren.

    Tændes den fra en desk, registreres DEN computer først — ellers ville man
    låse sig selv ude af code mode i samme øjeblik.
    """
    from core.identity.workspace_context import current_role
    from core.runtime.db_devices import registrer_computer, saet_kraev
    uid = _bruger()
    if (current_role() or "") != "owner":
        raise HTTPException(status_code=403, detail="Kun ejeren kan ændre reglen")
    _totp(uid, req.totp)
    if req.aktiv:
        app_id = _app_id_for_registrering(req.app_id)
        try:
            registrer_computer(uid, app_id, navn=req.navn or "Denne computer")
        except ValueError as e:
            raise HTTPException(
                status_code=400,
                detail=f"{e} — tænd reglen fra desk på din computer, så den selv bliver tilføjet.",
            ) from e
    saet_kraev(req.aktiv, af=uid)
    svar = {"ok": True, "kraev_aktivt": req.aktiv}
    if req.aktiv:
        svar.update(_token_med_app_id(uid, app_id, request))
    return svar
