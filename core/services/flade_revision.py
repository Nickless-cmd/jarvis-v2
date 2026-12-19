"""G5 lag 1: durable flade-revisioner.

DIL's ``control``, ``form`` og ``scene`` har lokal state — men den er FLYGTIG:
den forsvinder ved re-render, og der findes ingen måde at gemme en redigeret
flade eller hente den tilbage. Det er hullet mellem «lokal interaktion» og
«redigerbare flader med revisioner».

Denne fil lukker hullet med det mindste ærlige lag: en append-only liste af
nummererede revisioner pr. flade-identitet, gemt gennem ``state_store`` og
serialiseret med ``med_laas``, så ``jarvis-api`` og ``jarvis-runtime`` ikke
overskriver hinandens skrivninger.

Hvad den IKKE gør — og hvorfor det er bevidst
----------------------------------------------
* Den evaluerer ikke udtryk. Værdierne er allerede evalueret af DIL's
  ``_eval_udtryk``/``vurderUdtryk``; her gemmes kun resultatet.
* Den er ikke en ny sandhedskilde for fladens bytes. Kun state-laget.
* Den validerer ikke mod fladens skema ud over bind-navne og skalartyper.
  Skemaet kan ændre sig mellem versioner, og en gammel revision skal stadig
  kunne læses tilbage — derfor er kontrollen strukturel, ikke semantisk.

Historikken er append-only: en revision kan ikke ændres eller slettes. Det er
den samme regel som ``execution_budget_transitions``, af samme grund: en
redigeret flade skal kunne spores tilbage til hver tilstand den har haft.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

from core.runtime.state_store import (
    PrivateStoreError,
    load_json_private_strict,
    med_laas,
    save_json_private,
)

#: Filnavn uden endelse — ``state_store`` tilføjer ``.json`` og ``.lock``.
_STATE_NAVN = "flade_revisioner"

#: Samme navnerum som DIL's bind-stier (``udtryk.ts:gyldigBindSti``).
_BIND = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")

#: ``state`` er reserveret i DIL — målt: «Invalid widget binding path "state"».
#: En bind der hedder ``state`` ville kollidere med selve state-laget.
_FORBUDTE = frozenset({"state"})

_MAX_BINDS = 32
_MAX_TEKST = 500
_MAX_REVISIONER_PR_FLADE = 200

#: Et helt flade-snapshot efter en visuel redigering.
#:
#: ``state`` bærer de scalarværdier brugeren kan flytte. En visuel redigering
#: ændrer fladens FORM — tekst, rækkefølge, geometri — og den kan ikke presses
#: ned i state uden at miste det den beskriver (state afviser lister og
#: objekter med vilje). Snapshottet ligger derfor ved siden af state i SAMME
#: revision: rollback af form og værdier hører til samme nummer, og der findes
#: stadig kun ét lager.
_MAX_SPEC_BYTES = 128 * 1024
_MAX_SPEC_DEPTH = 32
_MAX_SPEC_NODES = 4096

Scalar = str | int | float | bool


class RevisionFejl(ValueError):
    """Ugyldig revision — afvises før den når disken."""


class RevisionKonflikt(RevisionFejl):
    """Klientens forventede grundlag er ikke længere det nyeste.

    En samtidig skrivning eller en forældet fane skal ikke overskrive den
    nyeste revision i tavshed — konflikten skal tilbage til brugeren, som så
    vælger eksplicit (rollback eller overskriv).
    """


class RevisionUtilgaengelig(RevisionFejl):
    """The authoritative history could not be safely read or written."""


@dataclass(frozen=True)
class FladeRevision:
    """Én nummereret tilstand af en flade, med sin oprindelse."""

    flade_id: str
    typ: str
    revision: int
    state: dict[str, Scalar]
    owner: str
    workspace: str
    mandate: str
    foraelder: int | None
    created_at: str
    session_id: str = ""
    besked_id: str = ""
    #: Fladens form efter en visuel redigering. ``None`` = uændret form.
    spec: dict[str, Any] | None = None

    def til_json(self) -> dict[str, Any]:
        return {
            "revision": self.revision,
            "state": self.state,
            "spec": self.spec,
            "owner": self.owner,
            "workspace": self.workspace,
            "mandate": self.mandate,
            "foraelder": self.foraelder,
            "created_at": self.created_at,
            "session_id": self.session_id,
            "besked_id": self.besked_id,
        }

    @classmethod
    def fra_json(cls, flade_id: str, typ: str, raa: Mapping[str, Any]) -> "FladeRevision":
        foraelder = raa.get("foraelder")
        return cls(
            flade_id=flade_id,
            typ=typ,
            revision=int(raa["revision"]),
            state=dict(raa.get("state") or {}),
            owner=str(raa.get("owner") or ""),
            workspace=str(raa.get("workspace") or ""),
            mandate=str(raa.get("mandate") or ""),
            foraelder=(int(foraelder) if foraelder is not None else None),
            created_at=str(raa.get("created_at") or ""),
            session_id=str(raa.get("session_id") or ""),
            besked_id=str(raa.get("besked_id") or ""),
            spec=(dict(raa["spec"]) if isinstance(raa.get("spec"), dict) else None),
        )


def flade_identitet(
    typ: str,
    binds: list[str] | tuple[str, ...] | Mapping[str, Any],
    *,
    session_id: str,
    besked_id: str,
    instans: str = "0",
) -> str:
    """Stabil, host-genereret identitet for én konkret flade-instans.

    Type + sorterede bind-navne beskriver fladens STRUKTUR — ikke dens
    identitet. To flader med identiske bind-navne er to forskellige flader, og
    de må ikke dele state, historik eller retention-loft (målt 8/12-2026: den
    gamle nøgle gjorde præcis det).

    Identiteten bindes derfor til den præsentation fladen lever i: samtalen,
    beskeden og dens plads blandt beskedens flader. Det er den samme
    præsentationsidentitet resten af flade-laget kender (`besked_id` findes
    allerede i `flade_log` og i Desk's render-kontekst).

    ``session_id`` og ``besked_id`` er PÅKRÆVET. Uden dem findes der ingen
    autoritativ præsentationsidentitet — og så skal fladen ikke kunne gemme
    frem for at falde tilbage til en delt nøgle. Det er den fail-closed
    retning: hellere ingen historik end forkert historik.

    Bevidst IKKE en hash af indholdet: en redigeret værdi er samme flade, og
    skal blive revision 2 — ikke en ny flade.
    """
    sid = str(session_id or "").strip()
    bid = str(besked_id or "").strip()
    if not sid or not bid:
        raise RevisionFejl(
            "flade-identitet kræver session_id og besked_id: uden dem er fladen "
            "ikke entydigt identificeret, og to flader med samme struktur ville "
            "dele historik"
        )
    # Behold de eksisterende ID'er for normale presentationer, men afvis
    # tvetydige input: separatoren bruges i det historiske hash-format.
    if any("|" in part for part in (str(typ).strip(), sid, bid, str(instans or "0").strip())):
        raise RevisionFejl("flade-identitet indeholder en ugyldig separator")
    # Bind-navnene indgår BEVIDST IKKE i identiteten (målt 8/12-2026, GPT's
    # review): klienten sender alle binds ved læsning, men kun de ændrede ved
    # skrivning. Hashede vi dem, fik samme flade to identiteter — og en
    # revision kunne lande på en anden flade end den der blev læst. Navnene
    # valideres stadig i `_valider_state`; de beskriver strukturen, ikke
    # identiteten.
    raa = f"{str(typ).strip()}|{sid}|{bid}|{str(instans or '0').strip()}".encode(
        "utf-8"
    )
    return "flade:" + hashlib.sha256(raa).hexdigest()[:24]


def _valider_state(state: Mapping[str, Any]) -> dict[str, Scalar]:
    if not isinstance(state, Mapping):
        raise RevisionFejl("state skal være et objekt")
    if len(state) > _MAX_BINDS:
        raise RevisionFejl(f"state har {len(state)} nøgler (max {_MAX_BINDS})")
    rent: dict[str, Scalar] = {}
    for navn, vaerdi in state.items():
        n = str(navn)
        if not _BIND.match(n):
            raise RevisionFejl(f"ugyldigt bind-navn: {n!r}")
        if n in _FORBUDTE:
            raise RevisionFejl(f"bind-navnet {n!r} er reserveret af DIL")
        if isinstance(vaerdi, float) and not math.isfinite(vaerdi):
            raise RevisionFejl(f"talværdien for {n!r} skal være endelig")
        if isinstance(vaerdi, bool) or isinstance(vaerdi, (int, float)):
            rent[n] = vaerdi
        elif isinstance(vaerdi, str):
            if len(vaerdi) > _MAX_TEKST:
                raise RevisionFejl(f"tekstværdien for {n!r} er for lang")
            try:
                vaerdi.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise RevisionFejl(f"tekstværdien for {n!r} er ugyldig") from exc
            rent[n] = vaerdi
        else:
            # Lister og objekter hører i `data`, ikke i state: en revision er
            # et øjebliksbillede af de værdier brugeren kan flytte, ikke en
            # kopi af hele fladen.
            raise RevisionFejl(
                f"værdien for {n!r} er {type(vaerdi).__name__}; kun skalarer"
            )
    return rent


def _valider_spec(spec: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Et helt flade-snapshot, eller ``None`` når formen ikke er ændret.

    Snapshotet er klientens eget billede af fladen, så det valideres på form og
    størrelse — ikke på indhold. Det er stadig kun ET lager: revisionen bærer
    både state og form, så en rollback altid rammer begge.
    """
    if spec is None:
        return None
    if not isinstance(spec, Mapping):
        raise RevisionFejl("spec skal være et objekt")
    pending: list[tuple[Any, int]] = [(spec, 0)]
    nodes = 0
    while pending:
        value, depth = pending.pop()
        nodes += 1
        if nodes > _MAX_SPEC_NODES or depth > _MAX_SPEC_DEPTH:
            raise RevisionFejl("spec er for kompleks")
        if isinstance(value, Mapping):
            if len(value) > _MAX_SPEC_NODES - nodes:
                raise RevisionFejl("spec er for kompleks")
            pending.extend((child, depth + 1) for child in value.values())
        elif isinstance(value, (list, tuple)):
            if len(value) > _MAX_SPEC_NODES - nodes:
                raise RevisionFejl("spec er for kompleks")
            pending.extend((child, depth + 1) for child in value)
    try:
        raa = json.dumps(dict(spec), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        antal_bytes = len(raa.encode("utf-8"))
    except (TypeError, ValueError, RecursionError) as exc:
        raise RevisionFejl("spec skal indeholde gyldig JSON") from exc
    if antal_bytes > _MAX_SPEC_BYTES:
        raise RevisionFejl(f"spec er for stor (max {_MAX_SPEC_BYTES} bytes)")
    ud: Any = json.loads(raa)
    if not isinstance(ud, dict):
        raise RevisionFejl("spec skal være et JSON-objekt")
    return ud


def _historik(post: Any) -> list[dict[str, Any]]:
    """Reject damaged nested history rather than silently deleting or hiding it."""
    if not isinstance(post, dict) or not isinstance(post.get("revisioner"), list):
        raise RevisionUtilgaengelig("revisionshistorikken er ugyldig")
    revisioner = post["revisioner"]
    seen: set[int] = set()
    for row in revisioner:
        if not isinstance(row, dict) or not isinstance(row.get("state"), dict):
            raise RevisionUtilgaengelig("revisionshistorikken er ugyldig")
        try:
            nummer = int(row["revision"])
            if isinstance(row["revision"], bool) or nummer < 1 or nummer in seen:
                raise ValueError
            _valider_state(row["state"])
            _valider_spec(row.get("spec"))
            FladeRevision.fra_json("", str(post.get("typ") or ""), row)
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise RevisionUtilgaengelig("revisionshistorikken er ugyldig") from exc
        seen.add(nummer)
    return revisioner


def _alle(flade_id: str, *, owner: str, workspace: str) -> list[FladeRevision]:
    try:
        raa = load_json_private_strict(_STATE_NAVN, {})
    except (OSError, ValueError, UnicodeError) as exc:
        raise RevisionUtilgaengelig("revisionshistorikken kan ikke læses") from exc
    if not isinstance(raa, dict):
        raise RevisionUtilgaengelig("revisionshistorikken er ugyldig")
    if flade_id not in raa:
        return []
    post = raa[flade_id]
    revisioner = _historik(post)
    typ = str(post.get("typ") or "")
    ud: list[FladeRevision] = []
    for r in revisioner:
        if str(r.get("owner") or "") != str(owner):
            continue
        if str(r.get("workspace") or "") != str(workspace):
            continue
        ud.append(FladeRevision.fra_json(flade_id, typ, r))
    return ud


def gem_revision(
    typ: str,
    state: Mapping[str, Any],
    *,
    owner: str,
    workspace: str,
    mandate: str,
    session_id: str,
    besked_id: str,
    instans: str = "0",
    expected_base_revision: int | None = None,
    spec: Mapping[str, Any] | None = None,
) -> FladeRevision:
    """Gem en ny revision af fladens state. Returnerer den gemte revision.

    Atomisk: hele «læs, find næste nummer, skriv» ligger inde i ``med_laas``, så
    to processer ikke kan give samme nummer til to forskellige tilstande.
    """
    rent = _valider_state(state)
    rent_spec = _valider_spec(spec)
    flade_id = flade_identitet(
        typ, rent, session_id=session_id, besked_id=besked_id, instans=instans
    )
    with med_laas(_STATE_NAVN):
        # A missing file is normal, but unreadable or corrupt state must not
        # silently become an empty object and overwrite existing history.
        try:
            raa = load_json_private_strict(_STATE_NAVN, {})
        except (OSError, ValueError, UnicodeError) as exc:
            raise RevisionUtilgaengelig("revisionshistorikken kan ikke læses") from exc
        if not isinstance(raa, dict):
            # Korrupt fil: vi nægter at overskrive den, fordi det ville slette
            # alle eksisterende revisioner uden et spor.
            raise RevisionUtilgaengelig(
                f"state/{_STATE_NAVN}.json er ikke et objekt — nægter at overskrive"
            )
        if flade_id not in raa:
            post = {"typ": str(typ), "revisioner": []}
        else:
            post = raa[flade_id]
        revisioner = _historik(post)
        seneste = max(
            (int(r.get("revision") or 0) for r in revisioner if isinstance(r, dict)),
            default=0,
        )
        # Konflikten opdages inde i låsen, hvor `seneste` er sandheden — ikke
        # udenfor, hvor en anden skriver kan være kommet imellem.
        if expected_base_revision is not None and int(expected_base_revision) != seneste:
            raise RevisionKonflikt(
                f"revision {int(expected_base_revision)} er ikke det nyeste "
                f"grundlag: nyeste er {seneste}"
            )
        ny = FladeRevision(
            flade_id=flade_id,
            typ=str(typ),
            revision=seneste + 1,
            state=rent,
            spec=rent_spec,
            owner=str(owner),
            workspace=str(workspace),
            mandate=str(mandate),
            foraelder=(seneste or None),
            created_at=datetime.now(timezone.utc).isoformat(),
            session_id=str(session_id),
            besked_id=str(besked_id),
        )
        revisioner.append(ny.til_json())
        # Loftet klipper de ÆLDSTE — men PR. EJER/WORKSPACE, ikke globalt.
        # Målt 8/12-2026: et globalt snit betød at en flittig brugers
        # aktivitet kunne fortrænge en andens historik, selv om de to aldrig
        # så hinandens revisioner. Revisionstallet er stadig globalt (fladen
        # er én ressource med én historik); det er kun RETENTIONEN der er
        # adskilt.
        grupper: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for r in revisioner:
            if not isinstance(r, dict):
                continue
            noegle = (str(r.get("owner") or ""), str(r.get("workspace") or ""))
            grupper.setdefault(noegle, []).append(r)
        behold: list[dict[str, Any]] = []
        for raekker in grupper.values():
            behold.extend(raekker[-_MAX_REVISIONER_PR_FLADE:])
        behold.sort(key=lambda r: int(r.get("revision") or 0))
        post["typ"] = str(typ)
        post["revisioner"] = behold
        raa[flade_id] = post
        # Never create a store that our bounded strict reader cannot reopen.
        # Counting incrementally also avoids constructing a second giant string.
        from core.runtime import state_store
        size = 0
        for chunk in json.JSONEncoder(ensure_ascii=False, default=str).iterencode(raa):
            size += len(chunk.encode("utf-8"))
            if size > state_store.PRIVATE_STATE_MAX_BYTES:
                raise RevisionUtilgaengelig("revisionshistorikken er for stor")
        try:
            save_json_private(_STATE_NAVN, raa)
        except (OSError, PrivateStoreError) as exc:
            raise RevisionUtilgaengelig("revisionshistorikken kan ikke gemmes") from exc
    return ny


def hent_seneste(
    flade_id: str, *, owner: str, workspace: str
) -> FladeRevision | None:
    """Nyeste revision for denne ejer/workspace, eller ``None``."""
    alle = _alle(flade_id, owner=owner, workspace=workspace)
    return max(alle, key=lambda r: r.revision) if alle else None


def hent_revision(
    flade_id: str, revision: int, *, owner: str, workspace: str
) -> FladeRevision | None:
    """En bestemt revision — historikken kan læses tilbage, ikke kun seneste."""
    for r in _alle(flade_id, owner=owner, workspace=workspace):
        if r.revision == int(revision):
            return r
    return None


def liste_revisioner(
    flade_id: str, *, owner: str, workspace: str, limit: int = 50
) -> list[FladeRevision]:
    """Revisioner nyeste først, højst ``limit``."""
    alle = sorted(
        _alle(flade_id, owner=owner, workspace=workspace),
        key=lambda r: r.revision,
        reverse=True,
    )
    return alle[: max(1, int(limit))]
