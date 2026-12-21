"""Pure row formatting shared by the existing inbox projection."""
from __future__ import annotations
import logging
from datetime import UTC, datetime
from typing import Any, Final
from core.runtime import db_inbox
from core.services.inbox_state import IKKE_GATENDE_KILDETYPER
logger = logging.getLogger(__name__)

EJER_MAERKE: Final[dict[str, str]] = {
    db_inbox.EJER_JARVIS: "[dig]",
    db_inbox.EJER_HUSET: "[huset]",
    db_inbox.EJER_UKENDT: "[ukendt]",
    # `[bjørn]` (4/10-2026): et menneske har flagget den. Eget maerke, fordi de
    # to betyder noget forskelligt paa linjen — `[dig]` er noget Jarvis selv
    # har lovet, `[bjørn]` er noget nogen har bedt om. Og kun den sidste kan
    # baere et `bloker`.
    db_inbox.EJER_BRUGER: "[bjørn]",
}

#: Linjen er ÉN linje. Spec'ens egen test: `len(linje) < 200`. Loftet findes
#: fordi en post med et jobs output på 112 kB ville trække hele filen med ind i
#: promptens hale, hvis beskrivelsen ikke blev afkortet.
_LINJE_LOFT: Final[int] = 200
_BESKRIVELSE_LOFT: Final[int] = 70


def _kort(tekst: str, loft: int) -> str:
    """Afkort på et ordskel. Den GEMTE post afkortes aldrig — kun linjen."""
    t = " ".join(str(tekst or "").split())
    if len(t) <= loft:
        return t
    skaaret = t[:loft].rsplit(" ", 1)[0]
    return (skaaret or t[:loft]) + "…"


def _bytes_tekst(b: int | None) -> str:
    """`None` ⇒ «stoerrelse ukendt», aldrig «0 B».

    De to kan ikke mappes sammen: `0 B` er en ægte tom fil og et gyldigt svar,
    mens `None` er «filen er væk siden posten blev skrevet». Stod der `0 B` for
    en forsvundet fil, ville man åbne en fil der ikke findes — og tro at jobbet
    ikke skrev noget.
    """
    if b is None:
        return "stoerrelse ukendt"
    b = int(b)
    if b < 1024:
        return f"{b} B"
    if b < 1024 * 1024:
        return f"{b // 1024} kB"
    return f"{b // (1024 * 1024)} MB"


def _alder_dage(fra_iso: str, nu_ts: float) -> int | None:
    """Hele dage siden `fra_iso`. `None` når tidsstemplet ikke kan læses.

    Fald mod `None`, ikke mod 0: et uparsabelt tidsstempel der blev 0 dage ville
    se ud som «lige nu», og en forfalden post ville forsvinde i støjen. Det er
    samme retning som `fejlretningen_skal_standse` — fald mod det der kan ses.
    """
    s = str(fra_iso or "").strip()
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        # Uparsabelt skal SES. Sker det systematisk, mangler hver post sit
        # forfald, og uden linjen ville det aldrig stå nogen steder.
        logger.warning("inbox_view: kunne ikke laese tidsstempel %r", s[:40])
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=UTC)
    return max(0, int((nu_ts - d.timestamp()) // 86400))


def _post(
    *,
    post_id: str,
    status: str,
    beskrivelse: str,
    ejer: str,
    nu_ts: float,
    kildetype: str = "",
    udfald: str = "",
    output_sti: str = "",
    output_bytes: int | None = None,
    har_artefakt: bool = False,
    forfalden_dage: int | None = None,
    alder_dage: int | None = None,
    tid_tekst: str = "",
    bloker: bool = False,
    udloebet: bool = False,
    importance: str = "normal",
    vist_at: str = "",
    created_at: str = "",
) -> dict[str, Any]:
    """Byg én post med de seks felter — og ÉN linje, uden payload.

    Felt 5 er «henvisning og størrelse, NÅR der findes et artefakt». Uden fil
    bruges det typede kilde-id, og der opdigtes ingen sti: skemaet må ikke kræve
    en outputfil der ikke findes.
    """
    maerke = EJER_MAERKE.get(ejer, EJER_MAERKE[db_inbox.EJER_UKENDT])
    from core.services.inbox_importance import normalize_importance
    importance_n = normalize_importance(importance)
    dele = [post_id, status]
    if importance_n in {"high", "critical"}:
        dele.append(importance_n.upper())
    if tid_tekst:
        dele.append(tid_tekst)
    if forfalden_dage is not None and forfalden_dage > 0:
        dele.append(f"{forfalden_dage}d forfalden")
    if udfald:
        dele.append(udfald)
    dele.append(f"«{_kort(beskrivelse, _BESKRIVELSE_LOFT)}»")
    if har_artefakt:
        dele.append(f"→ {output_sti} ({_bytes_tekst(output_bytes)})")
    dele.append(maerke)
    linje = _kort("  ".join(d for d in dele if d), _LINJE_LOFT)
    return {
        "id": post_id,
        "kildetype": kildetype,
        "status": status,
        "beskrivelse": str(beskrivelse or ""),   # den GEMTE afkortes ikke
        "udfald": udfald,
        "output_sti": output_sti if har_artefakt else "",
        "output_bytes": output_bytes if har_artefakt else None,
        "ejer": ejer,
        "ejer_maerke": maerke,
        "forfalden_dage": forfalden_dage,
        "alder_dage": alder_dage,
        "importance": importance_n,
        "vist_at": str(vist_at or ""),
        "created_at": str(created_at or ""),
        # Bruger-poster gater kun naar `bloker` er sat. Uden `bloker`-leddet
        # ville visningen sige «kraever handling: nej» om en post gaten
        # faktisk naegter paa — to svar om samme post.
        #
        # Og kildetypen taeller med (4/10-2026). Feltet blev udledt af EJEREN
        # alene, mens skriveren (`inbox_state.registrer_kilde`) ogsaa kraever at
        # kildetypen ikke staar i `IKKE_GATENDE_KILDETYPER`. De to var derfor
        # uenige om praecis de poster hvor uenigheden kan ses: beslutnings-poster
        # baerer nu `[dig]`, og uden dette led ville visningen paastaa at de
        # kraever handling, mens gaten — der laeser raekkens EGET flag — aldrig
        # kunne naegte paa dem. ÉN definition, hentet fra skriveren.
        # En UDLØBET post må ikke gate (5/10-2026). Uden dette led ville
        # visningen sige «kraever handling: ja» om en post hvis frist er
        # passeret — og da gaten læser den SAMME beregnede tilstand i
        # `db_inbox._post_fra_raekke`, ville de to flader igen være uenige om
        # præcis den post hvor uenigheden kan ses. Det var fejlen 4/10, ét
        # felt til.
        "kraever_handling": (not udloebet and (
            (ejer == db_inbox.EJER_JARVIS
             and kildetype not in IKKE_GATENDE_KILDETYPER)
            or (ejer == db_inbox.EJER_BRUGER and bloker))),
        "dubletter": 1,
        "kilde_ider": [post_id],
        "linje": linje,
    }




def _meta_source_id(
    raekke: dict[str, Any],
    kilde_meta: dict[int, dict[str, Any]] | None,
) -> str:
    if not kilde_meta:
        return ""
    meta = kilde_meta.get(id(raekke))
    if not meta:
        return ""
    return str(meta.get("source_id") or "").strip()


def _tilfoej_kilde_meta(
    post: dict[str, Any],
    raekke: dict[str, Any],
    kilde_meta: dict[int, dict[str, Any]] | None,
    *,
    kilde_id: str = "",
) -> dict[str, Any]:
    if kilde_id:
        post["kilde_id"] = kilde_id
    if kilde_meta:
        meta = kilde_meta.get(id(raekke))
        if meta:
            for noegle in (
                "source_kind",
                "source_id",
                "occurrence_id",
                "authority_ref",
                "authority_revision",
                "home",
            ):
                if noegle in meta:
                    post[noegle] = meta[noegle]
            if not post.get("kilde_id") and meta.get("source_id"):
                post["kilde_id"] = str(meta["source_id"])
    return post


