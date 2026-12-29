"""G2: den autoritative referencekontrakt (DATA-001..004).

Én identitet (``rr:tool_result:<hex>`` + revision) og én opløsningsport for
native tools, PTC, workforce, DIL, HTML og medier.

Lagring — ikke en ny sandhedskilde for bytes
--------------------------------------------
Nyttelasten skrives og læses gennem ``tool_result_store`` (samme atomiske,
0600-beskyttede format), men i undermappen ``tool_results/governed/``. Det er
bevidst: ``read_tool_result`` og ``GET /tool-result/{id}`` læser kun det øverste
niveau uden klient/model-adskillelse, og må derfor ikke kunne nå disse poster.
Her tilføjes kun det de gamle lag mangler: revision, scope, grants, revocation,
TTL og projektioner, i ``reference_index.sqlite3``.

Tillidsgrænse
-------------
``AccessContext`` skal bygges af serveren ud fra den autentificerede kalder.
Kontrakten stoler på dens felter; modellen må aldrig kunne udfylde dem selv.

Retention
---------
Kun referencer med ``ttl_seconds`` udløber. Politikken for de gamle lag
(7 dage) er uændret.
"""
from __future__ import annotations

import contextvars

import base64
import hashlib
import json
import logging
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator, Mapping
from uuid import uuid4

from core.runtime import config as _runtime_config


def __getattr__(name: str):
    """``JARVIS_HOME`` laeses DYNAMISK, ikke som en bundet kopi.

    ``from core.runtime.config import JARVIS_HOME`` binder en kopi ved
    modul-load, saa en monkeypatch af config-modulet (test-isolation) ikke
    ramte kontrakten: producenten skrev til den AEGTE sti mens hydreringen
    laeste test-stien, og referencen svarede ``missing`` (maalt 8/12-2026).
    """
    if name == "JARVIS_HOME":
        return Path(_runtime_config.JARVIS_HOME)
    raise AttributeError(name)
from core.services import tool_result_store
from core.services.jarvis_ui_guard import _er_skalar, _sti_dele

logger = logging.getLogger(__name__)

#: Største nyttelast (bytes). Overskrides den, afvises skrivningen — en
#: reference må aldrig pege på klippede data.
MAX_PAYLOAD_BYTES = 64 * 1024 * 1024
#: Så meget modellen får uden eksplicit ``model_projection`` pr. opslag.
MODEL_INLINE_CHARS = 8_000
#: Bløde lofter pr. (ejer, workspace). KONFIGURERBARE defaults — en skrivning
#: over loftet afvises; intet slettes. Læses gennem retention-politikken.
MAX_REFS_PER_SCOPE = 20_000
MAX_BYTES_PER_SCOPE = 2 * 1024 * 1024 * 1024
#: Pinning kan kun gøre retention KORTERE end holderens loft, aldrig længere.
#: Uden dette loft ville en pin være implicit ubegrænset retention. Lofterne er
#: konfigurerbare defaults; nøglen er ``reference_pin_max_days_<holder_kind>``.
_PIN_MAX_DAYS = {"session": 30, "artifact": 365, "agent_task": 7, "manual": 90}
#: Referencer uden eksplicit ``ttl_seconds`` får denne levetid. Uden den ville
#: de aldrig udløbe — det er implicit ubegrænset retention, som ikke er tilladt.
DEFAULT_REF_TTL_DAYS = 7

_AUDIENCES = frozenset({"model", "client", "audit"})


def _configured_int(key: str, default: int) -> int:
    """Læs en konfigureret grænse gennem husets retention-politik.

    Samme mekanisme som ``retention._configured_days``: værdien hentes fra
    ``load_settings().extra``, ellers bruges defaulten.
    """
    try:
        from core.runtime.settings import load_settings

        return int(load_settings().extra.get(key, default))
    except Exception:  # en konfigurationsfejl maa ikke vaelte en laesning; default er sikker
        return default


def _configured_min1(key: str, default: int) -> int:
    """Konfigureret graense med gulv paa 1 — til kvoter, TTL og pin-lofter.

    Adskilt fra ``_configured_int`` med vilje: et flag skal kunne vaere 0,
    en kvote skal ikke. Uden adskillelsen blev et flag med default 0 altid 1.
    """
    return max(1, _configured_int(key, default))


def _enforce_quota(
    db: sqlite3.Connection, owner_user_id: str, workspace_id: str, *, extra_bytes: int
) -> None:
    """Afvis skrivningen når (ejer, workspace) er over sit loft. Sletter intet.

    Kaldes ALTID inde i en ``BEGIN IMMEDIATE``-transaktion, så tælling og
    indsættelse er serialiseret: to samtidige skrivninger kan ikke begge
    passere et loft som de tilsammen overskrider.
    """
    max_refs = _configured_min1("reference_quota_max_refs", MAX_REFS_PER_SCOPE)
    max_bytes = _configured_min1("reference_quota_max_bytes", MAX_BYTES_PER_SCOPE)
    row = db.execute(
        "SELECT COUNT(*) AS n, COALESCE(SUM(bytes), 0) AS b FROM refs "
        "WHERE owner_user_id=? AND workspace_id=? AND expired=0",
        (owner_user_id, workspace_id),
    ).fetchone()
    if row["n"] >= max_refs:
        raise ValueError(
            f"referencekvoten er nået for {owner_user_id}/{workspace_id}: "
            f"{row['n']} referencer (loft {max_refs})"
        )
    if row["b"] + extra_bytes > max_bytes:
        raise ValueError(
            f"referencekvoten er nået for {owner_user_id}/{workspace_id}: "
            f"{row['b']} + {extra_bytes} bytes over loft {max_bytes}"
        )
#: Metadata der må vises til model/audit. Alt andet (stier, signerede URL'er,
#: ukendte nøgler) holdes tilbage.
_SAFE_METADATA = ("width", "height", "duration_ms", "page_count", "row_count")
_SENSITIVE_KEY = re.compile(r"path|url|uri|token|ticket|secret|credential|signature", re.I)
# G2 (Bjoern 9/12-2026): moensteret tillod ikke kolon, men selve id'et er
# ``rr:tool_result:<32 hex>`` og `{ref:...}`-syntaksen tillader kolon. De to
# moenstre var uenige, saa et id der blev ANNOUNCERET til modellen kunne ikke
# slaaes op som kind. Kolon er nu tilladt i praecis den form id'et har.
_KIND = re.compile(r"^[A-Za-z][A-Za-z0-9_:-]{0,63}$")
_MEDIA_TYPE = re.compile(r"^[A-Za-z0-9.+-]{1,64}/[A-Za-z0-9.+-]{1,96}$")
_DIL_REF = re.compile(
    r"^\{ref:(?P<id>rr:tool_result:[0-9a-f]{32})@(?P<rev>[0-9]{1,9})\.(?P<sti>[^{}]+)\}$"
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS refs (
    ref_id TEXT NOT NULL, revision INTEGER NOT NULL,
    owner_user_id TEXT NOT NULL, workspace_id TEXT NOT NULL, logical_id TEXT,
    storage_key TEXT NOT NULL, encoding TEXT NOT NULL, digest TEXT NOT NULL,
    kind TEXT NOT NULL, media_type TEXT NOT NULL, bytes INTEGER NOT NULL,
    created_at TEXT NOT NULL, expires_at REAL,
    provenance TEXT NOT NULL, metadata TEXT NOT NULL,
    projection TEXT, projection_digest TEXT, client_only INTEGER NOT NULL,
    expired INTEGER NOT NULL DEFAULT 0, revoked_reason TEXT,
    PRIMARY KEY (ref_id, revision)
);
CREATE UNIQUE INDEX IF NOT EXISTS refs_logical
    ON refs (owner_user_id, workspace_id, logical_id, revision)
    WHERE logical_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS grants (
    grant_id TEXT PRIMARY KEY, ref_id TEXT NOT NULL, revision INTEGER NOT NULL,
    grantee_agent_id TEXT, grantee_workspace_id TEXT, audience TEXT NOT NULL,
    row_ids TEXT, revoked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pins (
    pin_id TEXT PRIMARY KEY, ref_id TEXT NOT NULL, revision INTEGER NOT NULL,
    holder_kind TEXT NOT NULL, holder_id TEXT NOT NULL, policy TEXT,
    expires_at REAL NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS pins_ref ON pins (ref_id, revision);
"""


@dataclass(frozen=True)
class AccessContext:
    """Samme felter som kontraktens; enhver strukturelt ens kontekst accepteres."""

    user_id: str | None
    workspace_id: str | None
    audience: str = "model"
    session_id: str | None = None
    run_id: str | None = None
    agent_id: str | None = None
    parent_agent_id: str | None = None
    lane: str = "visible"
    grants: tuple[str, ...] = ()
    #: ``runtime`` = bygget af ``principal_from_runtime`` fra ContextVars.
    #: ``asserted`` = konstrueret af kalderen selv. Se ``_require_runtime_principal``.
    provenance: str = "asserted"


#: Markør for at kontrakten måles ISOLERET af test-infrastrukturen.
#: Default ``False`` = FAIL-CLOSED: en principal hvis identitet ingen levende
#: runtime-kontekst kan bekræfte får ingen adgang. Kun ``tests/conftest.py``
#: sætter den; produktionskode har ingen vej til det (en vagt-test afviser
#: navnet uden for ``tests/``). Det er forskellen mellem en sikkerhed der er
#: en EGENSKAB ved produktionsvejen og en der er en indstilling nogen kan slå
#: fra — den forskel Bjørn krævede 8/12-2026.
_TEST_HARNESS: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "reference_test_harness", default=False
)


@contextmanager
def test_harness(active: bool = True) -> Iterator[None]:
    """Kør kontrakten som test-infrastrukturen gør: uden runtime-kontekst.

    Bruges af ``tests/conftest.py`` (autouse) og af de tests der bevidst
    simulerer produktionskonteksten ved at slå den FRA.
    """
    token = _TEST_HARNESS.set(bool(active))
    try:
        yield
    finally:
        _TEST_HARNESS.reset(token)


def _in_test_harness() -> bool:
    """Kun en kørende pytest-test kan måle kontrakten isoleret.

    ContextVar'en alene er ikke nok: en produktionsproces kunne sætte den.
    ``PYTEST_CURRENT_TEST`` sættes af pytest selv og findes KUN mens en test
    kører, så markøren kan ikke aktiveres i en produktionsproces — heller ikke
    af kode der kalder ``test_harness()`` direkte.
    """
    if not _TEST_HARNESS.get():
        return False
    return bool(os.environ.get("PYTEST_CURRENT_TEST"))


#: Audience for det aktuelle entrypoint. Sættes af den AUTORITATIVE indgang
#: (klient-ruten, værktøjsvejen), aldrig af modellen eller klienten selv.
#: Samme disciplin som ``eventbus.context._current_actor``.
_entrypoint_audience: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "reference_entrypoint_audience", default=None
)


@contextmanager
def entrypoint_audience(audience: str) -> Iterator[None]:
    """Sæt audience for dette scope. Kun den autoritative entrypoint må kalde denne."""
    if audience not in _AUDIENCES:
        raise ValueError(f"ukendt audience: {audience!r}")
    token = _entrypoint_audience.set(audience)
    try:
        yield
    finally:
        _entrypoint_audience.reset(token)


def _agent_id_from_scope(actor: Mapping[str, Any]) -> str | None:
    """Barnets agent-id: aktøren først, ellers `child_authority`s ContextVar.

    Rækkefølgen er ikke kosmetik. Aktøren er den AUTHENTIFICEREDE principal og
    staar stærkest naar den findes. Findes den ikke — hvilket er tilfaeldet i
    drift — er ContextVar'en det eneste bevis paa at en agent faktisk kører,
    og den saettes kun af spawn-graensen. Uden dette faldt et barn tilbage til
    foraeldrens identitet, og en agent blev behandlet som ejeren.
    """
    direct = str(actor.get("agent_id") or actor.get("actor_id") or "").strip()
    if direct:
        return direct
    try:
        from core.services.child_authority import current_agent_identity

        ident = current_agent_identity()
    except Exception:  # noqa: BLE001 — en manglende identitet maa ikke kaste her; den giver None
        return None
    return str(getattr(ident, "agent_id", "") or "").strip() or None


def _runtime_identity() -> dict[str, str | None]:
    """Den levende, autoritative identitet — læst ved HVERT kald.

    ``workspace_name`` har altid en værdi (defaulten «bjorn»), så dens
    tilstedeværelse beviser intet. Kun ``user_id`` og aktøren kan være tomme,
    og derfor er det dem der afgør om der overhovedet FINDES en verificeret
    identitet i scope.
    """
    from core.eventbus.context import get_actor
    from core.identity import workspace_context as _ws

    actor = get_actor() or {}
    # Produktionens aktør-dict bruger ``principal_id`` og ``state``
    # (mcp_server.py:1122, nexus_surface.py:107, nexus_events/asgi.py:178).
    # Den er den AUTHENTIFICEREDE principal og stærkere end workspace_context,
    # som middlewareen kun sætter når der findes en bruger.
    actor_principal = str(actor.get("principal_id") or "").strip() or None
    return {
        "user_id": actor_principal or str(_ws.current_user_id() or "").strip() or None,
        "workspace_id": str(_ws.current_workspace_name() or "").strip() or None,
        "session_id": str(_ws.current_session_id() or "").strip() or None,
        # Produktionens aktør-dict har ingen agent-nøgle (maalt 9/12-2026), saa
        # et barns identitet naaede ALDRIG kontrakten: `child_authority` satte
        # sin ContextVar, men her blev der laest fra aktøren. Barnet arvede
        # dermed foraeldrens brugerkontekst og blev behandlet som ejeren.
        # ContextVar'en er den autoritative kilde — den saettes kun af
        # `execute_agent_task` ved spawn-graensen, ikke af en kalder.
        "agent_id": _agent_id_from_scope(actor),
        "actor_state": str(actor.get("state") or "").strip().lower() or None,
    }


def _verify_principal(caller: Any) -> str | None:
    """Afvigelsesgrund, eller ``None`` hvis principalen er forenelig med runtime.

    ``provenance`` er en ANNOTATION, ikke et bevis: enhver kalder kan skrive
    ``"runtime"`` på et objekt det selv har konstrueret. Beviset er
    sammenligningen med de levende ContextVars, som kun transport-grænsen og
    kørslen selv sætter. Findes der en verificeret bruger i konteksten, må
    principalen ikke afvige fra den — uanset hvad den påstår om sin oprindelse.
    """
    live = _runtime_identity()
    # En aktør der selv melder «unauthenticated» må ikke give adgang — uanset
    # hvad principalen påstår. Det er den gren middlewareen kan efterlade.
    if live["actor_state"] in {"unauthenticated", "denied"}:
        return "runtime-konteksten er uautentificeret"
    if live["user_id"] is None:
        # Ingen verificeret identitet i scope. FAIL-CLOSED: principalens egne
        # felter er en PÅSTAND, og en påstand er ikke et bevis. Undtagelsen er
        # test-harnesset, som det låste acceptgrundlag kræver for at måle
        # kontrakten isoleret.
        if not _in_test_harness():
            return "principalen er ikke fra autoritativ runtime-kontekst"
        return None
    if str(getattr(caller, "user_id", "") or "").strip() != live["user_id"]:
        return "principalens bruger afviger fra runtime-konteksten"
    if live["workspace_id"] and (
        str(getattr(caller, "workspace_id", "") or "").strip() != live["workspace_id"]
    ):
        return "principalens workspace afviger fra runtime-konteksten"
    # En agentidentitet kan kun bruges hvis runtime KAN bevise den. Er der
    # ingen agent i konteksten, må en påstand om at være én afvises — ellers
    # kunne enhver kode i brugerens scope udgive sig for en vilkårlig agent.
    claimed_agent = str(getattr(caller, "agent_id", "") or "").strip() or None
    if claimed_agent and claimed_agent != live["agent_id"]:
        return "principalens agentidentitet kan ikke bevises i runtime-konteksten"
    declared = _entrypoint_audience.get()
    if declared and str(getattr(caller, "audience", "") or "") != declared:
        return "principalens audience afviger fra entrypointens"
    # ``provenance`` gates der BEVIDST ikke på: feltet er en annotation enhver
    # kalder kan skrive på sit eget objekt. Beviset er sammenligningen ovenfor.
    return None


def _require_mandate(caller: Any, operation: str) -> str | None:
    """Afvigelsesgrund hvis principalens mandat ikke dækker ``operation``.

    Et menneske handler på sit EJERSKAB, som ``_owned`` håndhæver. En AGENT
    handler på et MANDAT, og det skal være aktivt og dække operationen —
    ellers ville en agentidentitet i sig selv være et ejerprivilegie, hvilket
    den ikke er. Læses gennem ``session_mandate`` (samme lager som
    ``mandate_grant``), så der ikke opstår en parallel myndighed.
    """
    if _in_test_harness():
        return None
    # Almindelig resultatlagring som KONSEKVENS af en allerede autoriseret
    # operation er ikke en ny myndighed (Bjoern 8/12-2026). Den maa derfor ikke
    # kraeve en ny ejergodkendelse — men kun naar runtime selv baerer en
    # agentidentitet der siger netop det. Uden identitet gaelder reglen som foer.
    if operation.rsplit(":", 1)[-1] in {"put", "pin"}:
        from core.services.child_authority import current_agent_identity
        _ident = current_agent_identity()
        if _ident is not None and _ident.authority == "internal":
            return None
    agent_id = str(getattr(caller, "agent_id", "") or "").strip()
    if not agent_id:
        # Menneske/klient: ejerskab er mandatet, og ``_owned`` håndhæver det.
        return None
    from core.services import session_mandate as _sm

    session_id = str(getattr(caller, "session_id", "") or "").strip()
    # ``verify_coverage`` og ikke ``active``: den tjekker SEGLET og at mandatet
    # er givet af ejeren. Uden det kunne et mandat ændres i filen uden om
    # ``grant()`` og stadig dække operationen.
    for record in _sm.active(session_id):
        mandate_id = str(record.get("mandate_id") or "").strip()
        if not mandate_id:
            continue
        ok, _reason = _sm.verify_coverage(
            mandate_id, operation, session_id=session_id
        )
        if ok:
            return None
    return f"agentens mandat dækker ikke {operation}"


def principal_from_runtime(audience: str | None = None, *, lane: str = "visible") -> AccessContext:
    """Byg principalen udelukkende fra autoritativ runtime-kontekst.

    Der findes ingen identitetsparametre med vilje: ``user_id``,
    ``workspace_id``, ``session_id`` og ``agent_id`` læses fra ContextVars
    som kun transport-grænsen og kørslen selv sætter. En model eller klient
    kan derfor ikke deklarere sin egen identitet gennem værktøjsargumenter —
    samme disciplin som ``eventbus.context.get_actor``.
    """
    from core.eventbus.context import get_actor
    from core.identity import workspace_context as _ws
    from core.tools.tool_scoping import current_tool_scope

    # Samme laesning som verifikationen bruger — ellers kunne fabrikken og
    # kontrollen se forskellige identiteter i den samme kontekst.
    live = _runtime_identity()
    # Den autoritative entrypoint vinder over argumentet. Argumentet er kun en
    # fallback for kald uden for en entrypoint (CLI, tests) — ellers kunne en
    # kalder vaelge sin egen audience og fx udgive sig for at vaere klienten.
    authoritative = _entrypoint_audience.get()
    if authoritative:
        chosen = authoritative
    elif live["user_id"] is not None:
        # Produktion uden en entrypoint-derklaering: kalderens argument maa
        # IKKE eskalere til en bredere audience. «client» giver raa data og
        # skriveadgang, saa den skal erklaeres af den autoritative indgang --
        # ikke vaelges af den der kalder. «model» er den snaevreste.
        chosen = "model"
    else:
        chosen = audience if audience in _AUDIENCES else "model"
    return AccessContext(
        user_id=live["user_id"],
        workspace_id=live["workspace_id"],
        audience=chosen,
        session_id=live["session_id"],
        agent_id=live["agent_id"],
        lane=lane,
        provenance="runtime",
    )


@dataclass(frozen=True)
class ReferenceDescriptor:
    id: str
    revision: int
    digest: str
    kind: str
    media_type: str
    bytes: int
    created_at: str
    provenance: Mapping[str, Any] = field(default_factory=dict)
    scope: Mapping[str, Any] = field(default_factory=dict)
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ResolutionResult:
    status: str  # ok|denied|revoked|expired|missing|corrupted|revision_not_found
    audience: str
    ref: ReferenceDescriptor | None = None
    payload: Any = None
    complete: bool | None = None
    untrusted: bool = False
    reason: str = ""


class _Refused(Exception):
    """Internt: afbryd et opslag med en typet status."""

    def __init__(self, status: str, reason: str) -> None:
        super().__init__(reason)
        self.status = status
        self.reason = reason


def _sha256(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()



def _type_name(v: Any) -> str:
    """JSON-typenavn for en vaerdi — bruges af projektionen."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, int):
        return "integer"
    if isinstance(v, float):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, Mapping):
        return "object"
    if isinstance(v, (list, tuple)):
        return "array"
    if isinstance(v, bytes):
        return "bytes"
    return type(v).__name__


def semantic_projection(
    payload: Any,
    *,
    max_fields: int = 24,
    max_items: int = 3,
    max_chars: int = 80,
) -> dict[str, Any]:
    """Modellens semantiske projektion — deterministisk, uden modelinferens.

    Projektionen beskriver FORMEN frem for indholdet: feltnavne, datatyper,
    antal raekker, afgraensede vaerdier, status og fejl. Det lader modellen
    vaelge en sti (``resolve(path=...)``) eller filtrere gennem PTC i stedet for
    at faa hele datasae ttet ind i konteksten — og den koster nul inferens at
    bygge: samme payload giver altid samme projektion, byte for byte.

    Smalle resultater projiceres ikke (se ``put``): direkte levering er bedre
    end en beskrivelse af noget man lige saa godt kunne have faaet.
    """

    def _vaerdi(v: Any) -> Any:
        if isinstance(v, bool) or v is None:
            return v
        if isinstance(v, (int, float)):
            return v
        if isinstance(v, str):
            return v if len(v) <= max_chars else v[:max_chars] + "…"
        if isinstance(v, Mapping):
            return {"type": "object", "fields": len(v)}
        if isinstance(v, (list, tuple)):
            return {"type": "array", "rows": len(v)}
        if isinstance(v, bytes):
            return {"type": "bytes", "bytes": len(v)}
        return {"type": _type_name(v)}

    def _form(v: Any) -> dict[str, Any]:
        if isinstance(v, Mapping):
            keys = list(v.keys())
            ud: dict[str, Any] = {"type": "object", "fields": len(keys)}
            ud["keys"] = {str(k): _type_name(v[k]) for k in keys[:max_fields]}
            if len(keys) > max_fields:
                ud["more_keys"] = len(keys) - max_fields
            smaa = {
                str(k): _vaerdi(v[k])
                for k in keys[:max_fields]
                if isinstance(v[k], (str, int, float, bool)) or v[k] is None
            }
            if smaa:
                ud["values"] = smaa
            return ud
        if isinstance(v, (list, tuple)):
            ud = {"type": "array", "rows": len(v)}
            if v:
                ud["item_type"] = _type_name(v[0])
                ud["sample"] = [_vaerdi(x) for x in list(v)[:max_items]]
            return ud
        if isinstance(v, bytes):
            return {"type": "bytes", "bytes": len(v)}
        return {"type": _type_name(v), "value": _vaerdi(v)}

    return _form(payload)


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def _encode(payload: Any) -> tuple[str, str, bytes]:
    """(encoding, tekst til lager, de præcise bytes digesten dækker)."""
    if isinstance(payload, (bytes, bytearray)):
        raw = bytes(payload)
        return "base64", base64.b64encode(raw).decode("ascii"), raw
    if isinstance(payload, str):
        return "text", payload, payload.encode("utf-8")
    text = _dumps(payload)
    return "json", text, text.encode("utf-8")


def _row_ids(selection: Mapping[str, Any]) -> set[Any]:
    """Eneste understøttede selektion er ``{"row_ids": [...]}`` — alt andet afvises."""
    ids = selection.get("row_ids") if isinstance(selection, Mapping) else None
    if set(selection) != {"row_ids"} or not isinstance(ids, (list, tuple)):
        raise _Refused("denied", "ukendt selektionsform")
    if not all(isinstance(i, (int, str)) and not isinstance(i, bool) for i in ids):
        raise _Refused("denied", "row_ids skal være tal eller tekst")
    return set(ids)


def _select_rows(payload: Any, ids: set[Any]) -> dict[str, Any]:
    rows = payload.get("rows") if isinstance(payload, Mapping) else payload
    if not isinstance(rows, list):
        raise _Refused("denied", "datasættet har ingen rækker at vælge i")
    chosen = [r for r in rows if isinstance(r, Mapping) and r.get("row_id") in ids]
    return {"rows": chosen}


def _walk(payload: Any, path: str) -> Any:
    parts = _sti_dele(path)
    if parts is None:
        raise _Refused("missing", "ugyldig sti")
    for part in parts:
        if isinstance(part, int):
            if not isinstance(payload, list) or part >= len(payload):
                raise _Refused("missing", "stien findes ikke")
        elif not isinstance(payload, Mapping) or part not in payload:
            raise _Refused("missing", "stien findes ikke")
        payload = payload[part]
    return payload


def _page(payload: Any, offset: int, limit: int | None) -> tuple[Any, bool]:
    """Udsnit af liste, tekst, bytes eller ``rows``. Returnerer (udsnit, alt med)."""
    if offset == 0 and limit is None:
        return payload, True
    if offset < 0 or (limit is not None and limit < 0):
        raise _Refused("denied", "negativ offset/limit")
    end = None if limit is None else offset + limit
    if isinstance(payload, (list, str, bytes)):
        part = payload[offset:end]
        return part, len(part) == len(payload)
    if isinstance(payload, Mapping) and isinstance(payload.get("rows"), list):
        part = payload["rows"][offset:end]
        return {**payload, "rows": part}, len(part) == len(payload["rows"])
    raise _Refused("denied", "indholdet kan ikke pagineres")


class ReferenceContract:
    """Implementation af ``G2ReferenceContract``. Holder ingen tilladelser i RAM."""

    def __init__(self, storage_root: Path) -> None:
        self._root = Path(storage_root)
        results = self._root / "tool_results"
        self._payloads = results / "governed"
        tool_result_store._sikr_privat_rod(results)
        tool_result_store._sikr_privat_rod(self._payloads)
        self._db = self._root / "reference_index.sqlite3"
        os.close(os.open(self._db, os.O_RDWR | os.O_CREAT, 0o600))
        with self._connect() as db:
            db.executescript(_SCHEMA)

    @contextmanager
    def _connect(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._db, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if db.in_transaction:
                db.commit()
        finally:
            db.close()  # en ikke-committet transaktion rulles tilbage

    # ── skrivning ────────────────────────────────────────────────────────

    def put(
        self,
        *,
        payload: Any,
        kind: str,
        media_type: str,
        owner_user_id: str,
        workspace_id: str,
        provenance: Mapping[str, Any],
        model_projection: Any = None,
        client_only: bool = False,
        logical_id: str | None = None,
        ttl_seconds: int | None = None,
        metadata: Mapping[str, Any] | None = None,
        caller: Any = None,
    ) -> ReferenceDescriptor:
        if not str(owner_user_id or "").strip() or not str(workspace_id or "").strip():
            raise ValueError("owner_user_id og workspace_id er påkrævet")
        if caller is None:
            # Intet principal-argument: byg den fra runtime-konteksten frem for
            # at springe kontrollen over. Et udeladt argument må ikke være en
            # gratis omvej om sikkerheden.
            caller = principal_from_runtime()
        _deviation = _verify_principal(caller)
        if _deviation:
            raise PermissionError(_deviation)
        _mandat = _require_mandate(caller, "reference:write")
        if _mandat:
            raise PermissionError(_mandat)
        # Findes der en verificeret identitet i scope, må ejer- og
        # workspace-påstanden ikke afvige fra den. Her bliver `put` fail-closed
        # i produktion uden at bryde bibliotekskald uden kontekst.
        _live = _runtime_identity()
        if _live["user_id"] is not None:
            if str(owner_user_id).strip() != _live["user_id"]:
                raise PermissionError("ejeren afviger fra runtime-konteksten")
            if _live["workspace_id"] and str(workspace_id).strip() != _live["workspace_id"]:
                raise PermissionError("workspace afviger fra runtime-konteksten")
            _claimed = str(dict(provenance or {}).get("agent_id") or "").strip() or None
            if _claimed and _claimed != _live["agent_id"]:
                raise PermissionError(
                    "provenance.agent_id kan ikke bevises i runtime-konteksten"
                )
        if not _KIND.match(str(kind)) or not _MEDIA_TYPE.match(str(media_type)):
            raise ValueError("ugyldig kind eller media_type")
        encoding, stored, raw = _encode(payload)
        if len(raw) > MAX_PAYLOAD_BYTES:
            raise ValueError(f"nyttelast over {MAX_PAYLOAD_BYTES} bytes")
        projection = None if model_projection is None else _dumps(model_projection)
        provenance_json = _dumps(dict(provenance or {}))
        metadata_json = _dumps(dict(metadata or {}))
        created = datetime.now(UTC)
        # Enhver reference har en effektiv udløbspolitik. Uden en eksplicit TTL
        # arves politikken for de gamle lag — ellers ville referencen aldrig udløbe.
        _max_ttl = _configured_min1("reference_max_ttl_days", 365) * 86_400
        effective_ttl = (
            _configured_min1("reference_default_ttl_days", DEFAULT_REF_TTL_DAYS) * 86_400
            if ttl_seconds is None
            else int(ttl_seconds)
        )
        # Et ubegraenset TTL ville gøre retentionen valgfri for den enkelte
        # skrivning. Loftet afvises eksplicit frem for at blive klemt stille.
        if effective_ttl > _max_ttl:
            raise ValueError(
                f"ttl_seconds over loftet paa {_max_ttl} sekunder"
            )
        if effective_ttl <= 0:
            raise ValueError("ttl_seconds skal vaere positiv")
        expires = created.timestamp() + effective_ttl
        logical = str(logical_id).strip() if logical_id else None

        storage_key = tool_result_store.save_tool_result(
            str(kind),
            {"_runtime_user_id": owner_user_id},
            stored,
            created_at=created.isoformat(),
            root=self._payloads,
            summary="[styret reference]",  # aldrig uddrag af nyttelasten
            max_chars=len(stored),
            extra_fields={"governed_by": "reference_contract", "workspace_id": workspace_id},
        )
        try:
            with self._connect(write=True) as db:
                _enforce_quota(db, owner_user_id, workspace_id, extra_bytes=len(raw))
                previous = None
                reuse_id = None
                next_revision = 1
                if logical:
                    # Genbrug bindes til SAMME producent: ellers kunne en agent
                    # skrive en ny revision paa en andens ref_id og dermed
                    # kapre identiteten (og «seneste»-visningen).
                    _mine = str(dict(provenance or {}).get("agent_id") or "")
                    _cands = db.execute(
                        "SELECT ref_id, revision, provenance FROM refs WHERE "
                        "owner_user_id=? AND workspace_id=? AND logical_id=? "
                        "ORDER BY revision DESC",
                        (owner_user_id, workspace_id, logical),
                    ).fetchall()
                    if _cands:
                        # Revisionstallet er FAELLES for den logiske identitet
                        # (den unikke indeks er owner+workspace+logical+revision).
                        # Kun ref_id-genbrug er bundet til samme producent.
                        next_revision = max(int(r["revision"]) for r in _cands) + 1
                        previous = next(
                            (
                                r for r in _cands
                                if str(json.loads(r["provenance"]).get("agent_id") or "") == _mine
                            ),
                            None,
                        )
                    if previous is not None:
                        reuse_id = previous["ref_id"]
                        # En tilbagekaldt identitet må ikke genoplives af en ny
                        # revision: så ville revocation kun gælde indtil næste
                        # skrivning. Revisionstællingen fortsætter, ref_id frigives.
                        if db.execute(
                            "SELECT 1 FROM refs WHERE ref_id=? AND "
                            "revoked_reason IS NOT NULL LIMIT 1",
                            (reuse_id,),
                        ).fetchone() is not None:
                            reuse_id = None
                ref_id = reuse_id or f"rr:tool_result:{uuid4().hex}"
                revision = next_revision
                # Deterministisk projektion naar nyttelasten er for stor til
                # direkte levering: modellen faar FORMEN og en adresse til den
                # fulde revision i stedet for en indholdslos summary. Under
                # MODEL_INLINE_CHARS bevares direkte levering — der er intet at
                # vinde ved at projicere et resultat man kunne have faaet helt.
                # Kun STRUKTUREREDE nyttelaster projiceres. En raa tekst er
                # allerede sin egen form, og modellen skal kunne side gennem
                # den (offset/limit) — en projektion ville erstatte dataene
                # med en beskrivelse af dem og goere paging umuligt.
                if (
                    projection is None
                    and len(raw) > MODEL_INLINE_CHARS
                    and isinstance(payload, (Mapping, list, tuple))
                ):
                    projection = _dumps({
                        **semantic_projection(payload),
                        "full": f"{ref_id}@{revision}",
                    })
                db.execute(
                    "INSERT INTO refs (ref_id, revision, owner_user_id, workspace_id, "
                    "logical_id, storage_key, encoding, digest, kind, media_type, bytes, "
                    "created_at, expires_at, provenance, metadata, projection, "
                    "projection_digest, client_only) VALUES (" + ",".join("?" * 18) + ")",
                    (
                        ref_id, revision, owner_user_id, workspace_id, logical,
                        storage_key, encoding, _sha256(raw), kind, media_type, len(raw),
                        created.isoformat(), expires, provenance_json, metadata_json,
                        projection,
                        None if projection is None else _sha256(projection.encode("utf-8")),
                        int(bool(client_only)),
                    ),
                )
                row = self._row(db, ref_id, revision)
        except BaseException:
            self._payload_path(storage_key).unlink(missing_ok=True)
            raise
        return self._descriptor(row)

    # ── autorisation ─────────────────────────────────────────────────────

    @staticmethod
    def _identified(caller: Any) -> bool:
        return bool(
            caller is not None
            and str(caller.user_id or "").strip()
            and str(caller.workspace_id or "").strip()
            and caller.audience in _AUDIENCES
        )

    @staticmethod
    def _row(db: sqlite3.Connection, ref_id: str, revision: int | None) -> sqlite3.Row | None:
        if revision is None:
            return db.execute(
                "SELECT * FROM refs WHERE ref_id=? ORDER BY revision DESC LIMIT 1", (ref_id,)
            ).fetchone()
        return db.execute(
            "SELECT * FROM refs WHERE ref_id=? AND revision=?", (ref_id, revision)
        ).fetchone()

    @staticmethod
    def _is_producer(row: sqlite3.Row, caller: Any) -> bool:
        return json.loads(row["provenance"]).get("agent_id") == caller.agent_id

    def _direct(self, row: sqlite3.Row, caller: Any) -> bool:
        """Adgang uden grant: ejer, eget workspace, og agenter kun til eget arbejde."""
        if (
            caller.user_id != row["owner_user_id"]
            or caller.workspace_id != row["workspace_id"]
        ):
            return False
        producer = json.loads(row["provenance"]).get("agent_id")
        if not producer:
            return True
        # Referencen er produceret af en agent: rådighed kræver at kalderen ER
        # den agent. En manglende agentidentitet må IKKE falde tilbage til
        # ejerprivilegier — det var netop hvad `not caller.agent_id or …` gjorde.
        return bool(caller.agent_id) and str(producer) == str(caller.agent_id)

    def _grants(self, db: sqlite3.Connection, row: sqlite3.Row, caller: Any) -> list[sqlite3.Row]:
        """De af kalderens grant-strenge der faktisk gælder netop dette opslag."""
        if caller.user_id != row["owner_user_id"]:
            return []
        valid = []
        for grant_id in tuple(caller.grants or ()):
            grant = db.execute(
                "SELECT * FROM grants WHERE grant_id=? AND ref_id=? AND revision=? "
                "AND audience=? AND revoked=0",
                (str(grant_id), row["ref_id"], row["revision"], caller.audience),
            ).fetchone()
            if grant is None:
                continue
            if caller.workspace_id != (grant["grantee_workspace_id"] or row["workspace_id"]):
                continue
            if grant["grantee_agent_id"]:
                if caller.agent_id != grant["grantee_agent_id"]:
                    continue
            elif json.loads(row["provenance"]).get("agent_id") and not self._is_producer(row, caller):
                # En grant UDEN agent-binding må ikke omgå producer-kravet:
                # så kunne man fravælge agentidentitet og alligevel læse en
                # anden agents data.
                continue
            valid.append(grant)
        return valid

    def _owned(self, db: sqlite3.Connection, ref_id: str, caller: Any) -> sqlite3.Row:
        """Den seneste revision som KALDEREN SELV råder over.

        Rådighed vurderes pr. revision med vilje: en anden producents nyere
        revision på samme ``ref_id`` må ikke fratage denne producent rådighed
        over sin egen — ellers ville en skrivning fra en anden agent være en
        utilsigtet måde at fratage nogen adgang på.
        """
        _deviation = _verify_principal(caller)
        if _deviation:
            raise PermissionError(_deviation)
        if not self._identified(caller):
            raise PermissionError("kalderen er ikke identificeret")
        rows = db.execute(
            "SELECT * FROM refs WHERE ref_id=? ORDER BY revision DESC", (ref_id,)
        ).fetchall()
        if not rows:
            raise PermissionError("ukendt reference")
        for row in rows:
            if self._direct(row, caller):
                return row
        raise PermissionError("kalderen råder ikke over referencen")

    def grant(
        self,
        ref_id: str,
        *,
        grantor: Any,
        grantee_agent_id: str | None = None,
        grantee_workspace_id: str | None = None,
        audience: str = "model",
        read_only: bool = True,
        selection: Mapping[str, Any] | None = None,
    ) -> str:
        """Delegér læseadgang til den revision der er den seneste lige nu."""
        if not read_only:
            raise ValueError("kun skrivebeskyttede grants understøttes")
        if audience not in _AUDIENCES:
            raise ValueError(f"ukendt audience: {audience!r}")
        row_ids = None
        if selection is not None:
            try:
                row_ids = _dumps(sorted(_row_ids(selection), key=repr))
            except _Refused as exc:
                raise ValueError(exc.reason) from exc
        _mandat = _require_mandate(grantor, "reference:grant")
        if _mandat:
            raise PermissionError(_mandat)
        with self._connect(write=True) as db:
            row = self._owned(db, ref_id, grantor)
            # En model må ikke give (sig selv) mere end den selv kan se.
            if grantor.audience == "model" and (
                audience != "model"
                or row["client_only"]
                or (row_ids is not None and row["projection"] is not None)
                or grantee_workspace_id not in (None, row["workspace_id"])
            ):
                raise PermissionError("model-kontekst kan ikke udvide sin egen adgang")
            # Ingen kontekst må delegere data den ikke selv må se: audit ser kun
            # metadata, og kan derfor ikke udstede et grant paa en client_only-
            # eller projektionsreference.
            if grantor.audience == "audit" and (
                row["client_only"] or row["projection"] is not None
            ):
                raise PermissionError(
                    "audit-kontekst kan ikke delegere data den ikke selv maa se"
                )
            grant_id = f"grant-{uuid4().hex}"
            db.execute(
                "INSERT INTO grants (grant_id, ref_id, revision, grantee_agent_id, "
                "grantee_workspace_id, audience, row_ids) VALUES (?,?,?,?,?,?,?)",
                (grant_id, ref_id, row["revision"], grantee_agent_id,
                 grantee_workspace_id, audience, row_ids),
            )
        return grant_id

    def revoke_grant(self, grant_id: str, *, caller: Any) -> None:
        _mandat = _require_mandate(caller, "reference:revoke")
        if _mandat:
            raise PermissionError(_mandat)
        with self._connect(write=True) as db:
            grant = db.execute(
                "SELECT ref_id FROM grants WHERE grant_id=?", (grant_id,)
            ).fetchone()
            if grant is None:
                raise PermissionError("ukendt grant")
            self._owned(db, grant["ref_id"], caller)
            if caller.audience == "model":
                raise PermissionError("model-kontekst kan ikke tilbagekalde grants")
            db.execute("UPDATE grants SET revoked=1 WHERE grant_id=?", (grant_id,))

    def revoke(self, ref_id: str, *, caller: Any, reason: str = "") -> None:
        """Tilbagekald alle revisioner. Kan ikke gøres af en model-kontekst."""
        _mandat = _require_mandate(caller, "reference:revoke")
        if _mandat:
            raise PermissionError(_mandat)
        with self._connect(write=True) as db:
            self._owned(db, ref_id, caller)
            if caller.audience == "model":
                raise PermissionError("model-kontekst kan ikke tilbagekalde referencer")
            db.execute(
                "UPDATE refs SET revoked_reason=? WHERE ref_id=?",
                (reason or "tilbagekaldt", ref_id),
            )

    # ── pinning (differentieret retention) ───────────────────────────────

    def pin(
        self,
        ref_id: str,
        *,
        caller: Any,
        holder_kind: str,
        holder_id: str,
        ttl_seconds: int | None = None,
    ) -> str:
        """Bind én konkret revision til en holder (samtale, artefakt, agentopgave).

        Pinning beskytter revisionen mod oprydning og holder den læsbar indtil
        pinnen udløber — men den kan ALDRIG genoplive en revokeret reference,
        overtrumfe ejerens politik eller forlænge ud over holderens loft.
        ``ttl_seconds`` kan kun gøre levetiden kortere end loftet.
        """
        if holder_kind not in _PIN_MAX_DAYS:
            raise ValueError(f"ukendt holder_kind: {holder_kind!r}")
        if not str(holder_id or "").strip():
            raise ValueError("holder_id er påkrævet")
        _mandat = _require_mandate(caller, "reference:pin")
        if _mandat:
            raise PermissionError(_mandat)
        cap = (
            _configured_min1(
                f"reference_pin_max_days_{holder_kind}", _PIN_MAX_DAYS[holder_kind]
            )
            * 86_400
        )
        ttl = cap if ttl_seconds is None else max(1, min(int(ttl_seconds), cap))
        with self._connect(write=True) as db:
            row = self._owned(db, ref_id, caller)
            if caller.audience == "model":
                raise PermissionError("model-kontekst kan ikke pinne referencer")
            if row["revoked_reason"] is not None:
                raise PermissionError("en revokeret reference kan ikke pinnes")
            # ``expired`` sættes først af retention-sweepen. En reference hvis
            # TTL er passeret må ikke kunne genoplives ved at pinne den i vinduet
            # før sweepen har kørt.
            if row["expired"] or (
                row["expires_at"] is not None and row["expires_at"] <= time.time()
            ):
                raise PermissionError("en udløbet reference kan ikke pinnes")
            pin_id = f"pin-{uuid4().hex}"
            db.execute(
                "INSERT INTO pins (pin_id, ref_id, revision, holder_kind, holder_id, "
                "policy, expires_at, created_at) VALUES (?,?,?,?,?,?,?,?)",
                (
                    pin_id, row["ref_id"], row["revision"], holder_kind, str(holder_id),
                    f"{holder_kind}:{_PIN_MAX_DAYS[holder_kind]}d",
                    time.time() + ttl, datetime.now(UTC).isoformat(),
                ),
            )
        return pin_id

    def unpin(self, pin_id: str, *, caller: Any) -> None:
        """Frigiv en pin når holderen slettes. Kun ejer/audit."""
        _mandat = _require_mandate(caller, "reference:unpin")
        if _mandat:
            raise PermissionError(_mandat)
        with self._connect(write=True) as db:
            pin = db.execute("SELECT ref_id FROM pins WHERE pin_id=?", (pin_id,)).fetchone()
            if pin is None:
                raise PermissionError("ukendt pin")
            self._owned(db, pin["ref_id"], caller)
            if caller.audience == "model":
                raise PermissionError("model-kontekst kan ikke frigive pins")
            db.execute("DELETE FROM pins WHERE pin_id=?", (pin_id,))

    @staticmethod
    def _pinned(db: sqlite3.Connection, row: sqlite3.Row, *, now: float) -> bool:
        return db.execute(
            "SELECT 1 FROM pins WHERE ref_id=? AND revision=? AND expires_at>? LIMIT 1",
            (row["ref_id"], row["revision"], now),
        ).fetchone() is not None

    def run_retention(self, *, now_epoch: float | None = None) -> int:
        """Ryd udløbne og revokerede revisioner. Pinnede overlever til pinnen udløber.

        En revokering overtrumfer altid en pin: sikkerhed går forud for historik.
        """
        now = time.time() if now_epoch is None else now_epoch
        removed = 0
        with self._connect(write=True) as db:
            # 1. Revokerede ryddes straks — pinning må ikke tilsidesætte revocation.
            revoked = db.execute(
                "SELECT ref_id, revision, storage_key FROM refs "
                "WHERE revoked_reason IS NOT NULL AND expired=0"
            ).fetchall()
            # 2. Udløbne uden en gyldig pin.
            due = db.execute(
                "SELECT r.ref_id, r.revision, r.storage_key FROM refs r "
                "WHERE r.expired=0 AND r.expires_at IS NOT NULL AND r.expires_at<=? "
                "AND NOT EXISTS (SELECT 1 FROM pins p WHERE p.ref_id=r.ref_id "
                "AND p.revision=r.revision AND p.expires_at>?)",
                (now, now),
            ).fetchall()
            for row in list(revoked) + list(due):
                self._payload_path(row["storage_key"]).unlink(missing_ok=True)
                db.execute(
                    "UPDATE refs SET expired=1, projection=NULL WHERE ref_id=? AND revision=?",
                    (row["ref_id"], row["revision"]),
                )
                removed += 1
            # 3. Udløbne pins ryddes, så indekset ikke vokser uden læser.
            db.execute("DELETE FROM pins WHERE expires_at<=?", (now,))
        return removed

    # ── læsning ──────────────────────────────────────────────────────────

    def _payload_path(self, storage_key: str) -> Path:
        return tool_result_store._result_path(storage_key, self._payloads)

    def _load(self, row: sqlite3.Row) -> Any:
        """Hent og verificér bytes mod INDEKSETS digest. Fail-closed."""
        record = tool_result_store.get_tool_result(
            row["storage_key"], user_id=row["owner_user_id"], root=self._payloads
        )
        try:
            if record is None:
                if os.path.lexists(self._payloads / f"{row['storage_key']}.json"):
                    raise ValueError("posten kan ikke læses")
                raise _Refused("missing", "de lagrede bytes findes ikke")
            stored = record["result"]
            if row["encoding"] == "base64":
                raw = base64.b64decode(stored, validate=True)
            else:
                raw = stored.encode("utf-8")
            if _sha256(raw) != row["digest"]:
                raise ValueError("digest passer ikke")
            if row["encoding"] == "json":
                return json.loads(raw)
            return raw if row["encoding"] == "base64" else stored
        except _Refused:
            raise
        except Exception as exc:
            logger.warning("reference_contract: %s er korrupt: %s", row["ref_id"], exc)
            raise _Refused("corrupted", "lagret indhold matcher ikke referencen") from exc

    def _scrub(self, value: Any, row: sqlite3.Row) -> Any:
        """Fjern lagerroden og registrerede stier/URL'er fra det modellen får."""
        hidden = [str(self._root.resolve()), str(self._root)]
        hidden += [
            v for k, v in json.loads(row["metadata"]).items()
            if isinstance(v, str) and v and _SENSITIVE_KEY.search(str(k))
        ]
        hidden.sort(key=len, reverse=True)

        def clean(item: Any) -> Any:
            if isinstance(item, str):
                for secret in hidden:
                    item = item.replace(secret, "[skjult]")
                return item
            if isinstance(item, Mapping):
                return {clean(k): clean(v) for k, v in item.items()}
            if isinstance(item, list):
                return [clean(v) for v in item]
            return item

        return clean(value)

    def _summary(self, row: sqlite3.Row) -> dict[str, Any]:
        """Metadata uden indhold."""
        meta = json.loads(row["metadata"])
        safe = {
            k: meta[k] for k in _SAFE_METADATA
            if isinstance(meta.get(k), (int, float))
        }
        return {
            "kind": row["kind"], "media_type": row["media_type"],
            "bytes": row["bytes"], **safe,
        }

    def _model_view(
        self, row: sqlite3.Row, payload: Any, *, path: str | None, offset: int, limit: int | None
    ) -> tuple[Any, bool]:
        """Modellens syn: projektionen, ellers et afgrænset udsnit."""
        if row["projection"] is not None:
            if _sha256(row["projection"].encode("utf-8")) != row["projection_digest"]:
                raise _Refused("corrupted", "model-projektionen matcher ikke referencen")
            # En EKSPLICIT sti eller et EKSPLICIT udsnit er en PTC-forespoergsel:
            # kalderen vil arbejde paa de AUTORISEREDE data, ikke paa
            # beskrivelsen af dem. Uden denne gren blev path/offset/limit
            # virkningsloese saa snart referencen havde en projektion, og
            # modellen kunne hverken inspicere, filtrere eller aggregere
            # gennem referencen (uafhaengigt review 9/12-2026).
            #
            # ADSKILLELSE (Bjoern 9/12-2026): projektionen er KONTEKSTBESPARELSE,
            # ikke autorisation. Autorisationsbestemte raekke- og feltbegraensninger
            # (client_only, grants, `_select_rows`) er allerede haandhaevet OVENFOR,
            # saa `payload` er netop de data kalderen maa se. PTC-forespoergslen
            # arbejder paa dem — men udsnittet der RETURNERES er stadig afgraenset
            # af MODEL_INLINE_CHARS, saa et enkelt kald ikke traekker hele
            # datasaeettet ind i konteksten. Projektionen bruges kun naar der IKKE
            # er en eksplicit forespoergsel (standardvisningen).
            if path or offset or limit is not None:
                view = _walk(payload, path) if path else payload
                view, everything = _page(view, offset, limit)
                size = len(view) if isinstance(view, str) else len(_dumps(view))
                if size > MODEL_INLINE_CHARS:
                    return {**self._summary(row), "truncated": True}, False
                return view, everything and not path
            view = json.loads(row["projection"])
            return view, False
        if isinstance(payload, bytes):
            return self._summary(row), False
        view = _walk(payload, path) if path else payload
        view, everything = _page(view, offset, limit)
        size = len(view) if isinstance(view, str) else len(_dumps(view))
        if size > MODEL_INLINE_CHARS:
            return {**self._summary(row), "truncated": True}, False
        return view, everything and not path

    def resolve(
        self,
        ref_id: str,
        *,
        caller: Any,
        revision: int | None = None,
        path: str | None = None,
        selection: Mapping[str, Any] | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> ResolutionResult:
        """Eneste læseport. Autoriserer forfra ved hvert kald.

        ``revision=None`` betyder udtrykkeligt «seneste»; ``result.ref.revision``
        siger hvilken der blev leveret.
        """
        audience = str(getattr(caller, "audience", "") or "")
        try:
            if not self._identified(caller):
                raise _Refused("denied", "kalderen er ikke identificeret")
            _deviation = _verify_principal(caller)
            if _deviation:
                raise _Refused("denied", _deviation)
            with self._connect() as db:
                latest = self._row(db, ref_id, None)
                if latest is None:
                    raise _Refused("missing", "ukendt reference")
                row = latest if revision is None else self._row(db, ref_id, revision)
                if row is None:
                    if not (self._direct(latest, caller) or self._grants(db, latest, caller)):
                        raise _Refused("denied", "ingen adgang")
                    raise _Refused("revision_not_found", "revisionen findes ikke")
                direct = self._direct(row, caller)
                grants = self._grants(db, row, caller)
                pinned = self._pinned(db, row, now=time.time())
            if not (direct or grants):
                raise _Refused("denied", "ingen adgang")
            if row["revoked_reason"] is not None:
                raise _Refused("revoked", row["revoked_reason"])
            # En gyldig pin holder revisionen læsbar efter ref'ens egen TTL —
            # men en revokering ovenfor overtrumfer altid pinnen.
            if row["expired"] or (
                row["expires_at"] is not None
                and row["expires_at"] <= time.time()
                and not pinned
            ):
                raise _Refused("expired", "referencen er udløbet")
            if audience == "model" and row["client_only"] and not grants:
                raise _Refused("denied", "kun for klienten")

            payload = self._load(row)
            # «Af egen ret» = kalderen må se rådata uden grant. Ellers begrænser
            # et selektions-grant, medmindre et ubegrænset grant også gælder.
            by_right = direct and not (
                audience == "model" and (row["client_only"] or row["projection"] is not None)
            )
            scoped = {i for g in grants if g["row_ids"] for i in json.loads(g["row_ids"])}
            full_grant = any(g["row_ids"] is None for g in grants)
            wanted = None if selection is None else _row_ids(selection)
            selected = False
            if not by_right and not full_grant and any(g["row_ids"] for g in grants):
                if wanted is not None and not wanted <= scoped:
                    raise _Refused("denied", "uden for den bevilgede selektion")
                wanted = scoped if wanted is None else wanted
                selected = True
            elif (
                wanted is not None and audience == "model"
                and row["projection"] is not None and not row["client_only"]
            ):
                raise _Refused("denied", "modellen har kun adgang til projektionen")

            if audience == "audit":
                view, complete = self._summary(row), False
            else:
                if wanted is not None:
                    payload = _select_rows(payload, wanted)
                # Modellen får kun rådata forbi projektionen med et eksplicit grant.
                if audience == "model" and not (selected or row["client_only"]):
                    view, complete = self._model_view(
                        row, payload, path=path, offset=offset, limit=limit
                    )
                else:
                    view = _walk(payload, path) if path else payload
                    view, everything = _page(view, offset, limit)
                    complete = everything and wanted is None and not path
                    if (
                        audience == "model" and not isinstance(view, bytes)
                        and len(_dumps(view)) > MODEL_INLINE_CHARS
                    ):
                        view, complete = {**self._summary(row), "truncated": True}, False
            if audience == "model":
                view = self._scrub(view, row)

            producer_agent = json.loads(row["provenance"]).get("agent_id")
            untrusted = bool(
                any(g["grantee_agent_id"] for g in grants)
                or (row["kind"] == "agent_evidence" and caller.agent_id != producer_agent)
            )
            return ResolutionResult(
                status="ok", audience=audience,
                ref=self._descriptor(row, redacted=audience != "client"),
                payload=view, complete=complete, untrusted=untrusted,
            )
        except _Refused as exc:  # kontrolvej, ikke fejl: afvisningen bæres i returværdien
            return ResolutionResult(status=exc.status, audience=audience, reason=exc.reason)

    def _descriptor(self, row: sqlite3.Row, *, redacted: bool = False) -> ReferenceDescriptor:
        provenance = json.loads(row["provenance"])
        metadata = json.loads(row["metadata"])
        if redacted:
            provenance = self._scrub(provenance, row)
            metadata = {k: v for k, v in self._summary(row).items() if k in _SAFE_METADATA}
        return ReferenceDescriptor(
            id=row["ref_id"], revision=row["revision"], digest=row["digest"],
            kind=row["kind"], media_type=row["media_type"], bytes=row["bytes"],
            created_at=row["created_at"], provenance=provenance,
            scope={"owner_user_id": row["owner_user_id"], "workspace_id": row["workspace_id"]},
            metadata=metadata,
        )

    # ── flader ───────────────────────────────────────────────────────────

    def render_model_token(self, ref: ReferenceDescriptor) -> str:
        """Ren funktion af den uforanderlige kuvert — intet disk-opslag, ingen sti."""
        return (
            f"[ref:{ref.id}@{ref.revision} — {ref.kind}, {ref.media_type}, "
            f"{ref.bytes} bytes, {ref.digest[:19]}]"
        )

    def render_history_messages(
        self, turns: list[dict[str, Any]], *, compact_epoch: int = 0
    ) -> list[dict[str, Any]]:
        """Fjern kun den interne ``ref``-nøgle. Alt andet bevares ordret.

        Funktionen læser aldrig lageret, så revocation og udløb kan ikke ændre
        et cachet prefix. ``compact_epoch`` medfører derfor ingen omskrivning her;
        compaction ejes fortsat af ``tool_result_lifecycle``.
        """
        return [
            {k: deepcopy(v) for k, v in turn.items() if k != "ref"}
            for turn in turns
        ]

    def hydrate_for_html(
        self, ref_id: str, *, revision: int, caller: Any
    ) -> Mapping[str, Any]:
        """Datapakke som parent-vinduet rækker videre til widgetten (ingen URL'er)."""
        if getattr(caller, "audience", None) != "client":
            return {"status": "denied", "id": ref_id, "revision": revision, "payload": None}
        result = self.resolve(ref_id, revision=revision, caller=caller)
        packet: dict[str, Any] = {
            "status": result.status, "id": ref_id, "revision": revision, "payload": None,
        }
        if result.status != "ok" or result.ref is None:
            return packet
        payload, encoding = result.payload, "json"
        if isinstance(payload, bytes):
            payload, encoding = base64.b64encode(payload).decode("ascii"), "base64"
        packet.update(
            payload=payload, encoding=encoding, kind=result.ref.kind,
            media_type=result.ref.media_type, digest=result.ref.digest,
            complete=result.complete, untrusted=result.untrusted,
        )
        return packet

    def bind_dil(
        self, spec: Mapping[str, Any], *, caller: Any
    ) -> tuple[Mapping[str, Any], list[str]]:
        """Indsæt skalarer for ``{ref:<id>@<rev>.<sti>}``. Én fejl => intet bindes.

        Den ældre ``{ref:<tool>.<sti>}``-form ejes stadig af ``jarvis_ui_guard``.
        """
        errors: list[str] = []

        def visit(value: Any, where: str) -> Any:
            if isinstance(value, Mapping):
                return {k: visit(v, f"{where}.{k}") for k, v in value.items()}
            if isinstance(value, list):
                return [visit(v, f"{where}[{i}]") for i, v in enumerate(value)]
            if not isinstance(value, str) or "{ref:" not in value:
                return value
            match = _DIL_REF.match(value)
            if not match or match.end() != len(value):
                errors.append(f"binding: nodePath={where}; grund=ugyldigt referenceformat")
                return value
            result = self.resolve(match["id"], revision=int(match["rev"]), caller=caller)
            reason = result.status if result.status != "ok" else ""
            found = None
            if not reason:
                try:
                    found = _walk(result.payload, match["sti"])
                except _Refused as exc:
                    reason = exc.reason
                else:
                    if not _er_skalar(found):
                        reason = "den fundne værdi er ikke en skalar"
            if reason:
                errors.append(f"binding: nodePath={where}; reference={value}; grund={reason}")
                return value
            return found

        bound = visit(spec, "$")
        return (deepcopy(dict(spec)) if errors else bound), errors


# ── producent-broen ───────────────────────────────────────────────────────
# Den ENE vej fra et tool-resultat til en reference. Ligger her og ikke i den
# enkelte producent, saa alle producenter (tool-gateway, spill storage, medier,
# legacy-adaptere) faar samme principal, samme kvote og samme revisionstal.
#
# Principalen bygges af ``principal_from_runtime`` — der findes ingen
# identitetsparametre, saa en producent kan ikke erklaere hvem den er. Er der
# ingen verificeret runtime-kontekst, afvises skrivningen (fail-closed).

#: Hvilke tool-resultater der maa blive referencer. Bevidst en liste og ikke
#: «alt»: en reference er en varig, autoriseret kopi, og et vilkaarligt
#: resultat maa ikke blive det ved et uheld.
REFERENCE_KINDS = frozenset(
    {"tool_result", "recall", "memory", "spill", "media", "program-result"}
)


def reference_from_tool_result(
    *,
    tool_name: str,
    result: Any,
    contract: ReferenceContract | None = None,
    kind: str = "tool_result",
    media_type: str = "application/json",
    logical_id: str | None = None,
    ttl_seconds: int | None = None,
    metadata: Mapping[str, Any] | None = None,
    model_projection: Any = None,
    client_only: bool = False,
    caller: Any = None,
) -> ReferenceDescriptor | None:
    """Gør et tool-resultat til en autoriseret reference — eller ``None``.

    ``None`` betyder «denne vej producerer ikke referencer nu», og kalderen
    falder tilbage til den gamle adfaerd. Det sker kun naar der ikke findes en
    verificeret runtime-kontekst: en reference uden ejer ville vaere en fil
    ingen kan autorisere adgang til.

    Fejl der SKAL ses (kvote, ugyldig kind, TTL over loftet) kastes videre —
    de er ikke «ingen reference», de er en afvist skrivning.
    """
    if kind not in REFERENCE_KINDS:
        raise ValueError(f"ukendt reference-kind: {kind!r}")
    principal = caller if caller is not None else principal_from_runtime()
    # Uden bruger OG workspace kan referencen ikke ejes. Det er ikke en fejl i
    # kalderen — det er en koersel uden for en verificeret kontekst (en CLI, en
    # test, en worker uden transport-graense), og dér skal den gamle vej bruges.
    if not str(getattr(principal, "user_id", "") or "").strip():
        return None
    if not str(getattr(principal, "workspace_id", "") or "").strip():
        return None
    store = (
        contract
        if contract is not None
        else create_reference_contract(Path(_runtime_config.JARVIS_HOME))
    )
    provenance = {
        "producer": str(tool_name or "").strip() or "unknown",
        "agent_id": getattr(principal, "agent_id", None),
        "run_id": getattr(principal, "run_id", None),
        "session_id": getattr(principal, "session_id", None),
        "lane": getattr(principal, "lane", "visible"),
    }
    return store.put(
        payload=result,
        kind=kind,
        media_type=media_type,
        owner_user_id=str(principal.user_id),
        workspace_id=str(principal.workspace_id),
        provenance={k: v for k, v in provenance.items() if v is not None},
        model_projection=model_projection,
        client_only=client_only,
        logical_id=logical_id,
        ttl_seconds=ttl_seconds,
        metadata=dict(metadata or {}),
        caller=principal,
    )


class ReferenceViewRefused(Exception):
    """En autoriseret reference blev afvist eller fejlede — den gamle vej maa IKKE aabnes.

    Forskellen er hele pointen (Bjoern 9/12-2026): et LILLE resultat leveres
    direkte, og det er legitimt. Men naar resultatet er stort NOK til at vaere
    blevet en reference, og referencen derefter afvises, udloeber eller fejler,
    maa den gamle vej ikke levere raadata — saa ville afvisningen vaere en
    alternativ adgangsvej til praecis det data referencen beskyttede.
    """


def model_view_for_result(
    tool_name: str, result: Any, *, limit: int = MODEL_INLINE_CHARS
) -> str | None:
    """Afgraenset modelvisning for et resultat der er blevet en reference.

    Legacy-adapterne (rutine-koersler, follow-up-lanen) formaterer et
    vaerktoejsresultat direkte til modellen. Uden dette ville de foere raadata
    tilbage i modelkonteksten selv naar den nye vej allerede har leveret en
    afgraenset projektion (Bjoern 8/12-2026).

    Tre udfald, bevidst adskilt:

    ``None``            resultatet er lille nok til direkte levering — den
                        gamle vej gaelder uaendret. Det er den ENESTE grund
                        til at returnere ``None``.
    ``str``             referencen blev oprettet og laest; teksten er
                        projektionen plus adressen til den fulde revision.
    ``ReferenceViewRefused`` (kastet)
                        resultatet var stort nok til at blive en reference,
                        men referencen kunne ikke oprettes eller laeses.
                        Kalderen skal fejle lukket — ikke falde tilbage.
    """
    try:
        raw_size = (
            len(result) if isinstance(result, str)
            else len(json.dumps(result, ensure_ascii=False, default=str))
        )
    except Exception:  # noqa: BLE001 — en nyttelast der ikke kan serialiseres
        # er ikke et stort resultat; den gamle vej haandterer den uaendret
        return None
    if raw_size <= limit:
        return None

    # Herfra er resultatet STORT: det skal gennem referencen, og enhver fejl
    # er en afvisning — ikke en aabning tilbage til raadata.
    try:
        ref = reference_from_tool_result(
            tool_name=tool_name, result=result, kind="tool_result"
        )
    except Exception as exc:  # noqa: BLE001 — afvist skrivning er en afvisning
        raise ReferenceViewRefused(
            f"referencen kunne ikke oprettes: {type(exc).__name__}: {exc}"
        ) from exc
    if ref is None:
        raise ReferenceViewRefused(
            "ingen verificeret runtime-kontekst — referencen blev ikke oprettet"
        )
    try:
        store = create_reference_contract(Path(_runtime_config.JARVIS_HOME))
        out = store.resolve(ref.id, caller=principal_from_runtime("model"))
    except Exception as exc:  # noqa: BLE001 — en fejlet resolve er en afvisning
        raise ReferenceViewRefused(
            f"referencen kunne ikke laeses: {type(exc).__name__}: {exc}"
        ) from exc
    if out.status != "ok" or out.payload is None:
        raise ReferenceViewRefused(
            f"referencen blev afvist: status={out.status}"
        )
    payload = out.payload
    text = (
        payload if isinstance(payload, str)
        else json.dumps(payload, ensure_ascii=False, default=str)
    )
    return (
        f"[{tool_name}] {text}\n"
        f"[ref:{ref.id}@{ref.revision} — {ref.kind}, {ref.media_type}, "
        f"{ref.bytes} bytes]"
    )


def create_reference_contract(storage_root: Path) -> ReferenceContract:
    """Kanonisk fabrik. I drift er ``storage_root`` Jarvis-hjemmet."""
    return ReferenceContract(storage_root)
