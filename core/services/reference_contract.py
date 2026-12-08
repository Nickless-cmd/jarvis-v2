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

from core.services import tool_result_store
from core.services.jarvis_ui_guard import _er_skalar, _sti_dele

logger = logging.getLogger(__name__)

#: Største nyttelast (bytes). Overskrides den, afvises skrivningen — en
#: reference må aldrig pege på klippede data.
MAX_PAYLOAD_BYTES = 64 * 1024 * 1024
#: Så meget modellen får uden eksplicit ``model_projection`` pr. opslag.
MODEL_INLINE_CHARS = 8_000

_AUDIENCES = frozenset({"model", "client", "audit"})
#: Metadata der må vises til model/audit. Alt andet (stier, signerede URL'er,
#: ukendte nøgler) holdes tilbage.
_SAFE_METADATA = ("width", "height", "duration_ms", "page_count", "row_count")
_SENSITIVE_KEY = re.compile(r"path|url|uri|token|ticket|secret|credential|signature", re.I)
_KIND = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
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
    ) -> ReferenceDescriptor:
        if not str(owner_user_id or "").strip() or not str(workspace_id or "").strip():
            raise ValueError("owner_user_id og workspace_id er påkrævet")
        if not _KIND.match(str(kind)) or not _MEDIA_TYPE.match(str(media_type)):
            raise ValueError("ugyldig kind eller media_type")
        encoding, stored, raw = _encode(payload)
        if len(raw) > MAX_PAYLOAD_BYTES:
            raise ValueError(f"nyttelast over {MAX_PAYLOAD_BYTES} bytes")
        projection = None if model_projection is None else _dumps(model_projection)
        provenance_json = _dumps(dict(provenance or {}))
        metadata_json = _dumps(dict(metadata or {}))
        created = datetime.now(UTC)
        expires = None if ttl_seconds is None else created.timestamp() + ttl_seconds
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
                previous = None
                if logical:
                    previous = db.execute(
                        "SELECT ref_id, revision FROM refs WHERE owner_user_id=? AND "
                        "workspace_id=? AND logical_id=? ORDER BY revision DESC LIMIT 1",
                        (owner_user_id, workspace_id, logical),
                    ).fetchone()
                ref_id = previous["ref_id"] if previous else f"rr:tool_result:{uuid4().hex}"
                revision = previous["revision"] + 1 if previous else 1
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
        return (
            caller.user_id == row["owner_user_id"]
            and caller.workspace_id == row["workspace_id"]
            and (not caller.agent_id or self._is_producer(row, caller))
        )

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
            elif caller.agent_id and not self._is_producer(row, caller):
                continue
            valid.append(grant)
        return valid

    def _owned(self, db: sqlite3.Connection, ref_id: str, caller: Any) -> sqlite3.Row:
        """Seneste revision, hvis kalderen selv råder over referencen."""
        row = self._row(db, ref_id, None)
        if row is None or not self._identified(caller) or not self._direct(row, caller):
            raise PermissionError("kalderen råder ikke over referencen")
        return row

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
            grant_id = f"grant-{uuid4().hex}"
            db.execute(
                "INSERT INTO grants (grant_id, ref_id, revision, grantee_agent_id, "
                "grantee_workspace_id, audience, row_ids) VALUES (?,?,?,?,?,?,?)",
                (grant_id, ref_id, row["revision"], grantee_agent_id,
                 grantee_workspace_id, audience, row_ids),
            )
        return grant_id

    def revoke_grant(self, grant_id: str, *, caller: Any) -> None:
        with self._connect(write=True) as db:
            grant = db.execute(
                "SELECT ref_id FROM grants WHERE grant_id=?", (grant_id,)
            ).fetchone()
            if grant is None:
                raise PermissionError("ukendt grant")
            self._owned(db, grant["ref_id"], caller)
            db.execute("UPDATE grants SET revoked=1 WHERE grant_id=?", (grant_id,))

    def revoke(self, ref_id: str, *, caller: Any, reason: str = "") -> None:
        """Tilbagekald alle revisioner. Kan ikke gøres af en model-kontekst."""
        with self._connect(write=True) as db:
            self._owned(db, ref_id, caller)
            if caller.audience == "model":
                raise PermissionError("model-kontekst kan ikke tilbagekalde referencer")
            db.execute(
                "UPDATE refs SET revoked_reason=? WHERE ref_id=?",
                (reason or "tilbagekaldt", ref_id),
            )

    def run_retention(self, *, now_epoch: float | None = None) -> int:
        now = time.time() if now_epoch is None else now_epoch
        with self._connect(write=True) as db:
            due = db.execute(
                "SELECT ref_id, revision, storage_key FROM refs "
                "WHERE expired=0 AND expires_at IS NOT NULL AND expires_at<=?",
                (now,),
            ).fetchall()
            for row in due:
                self._payload_path(row["storage_key"]).unlink(missing_ok=True)
                db.execute(
                    "UPDATE refs SET expired=1, projection=NULL WHERE ref_id=? AND revision=?",
                    (row["ref_id"], row["revision"]),
                )
        return len(due)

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
            view = json.loads(row["projection"])
            if path:
                view = _walk(view, path)
            view, _ = _page(view, offset, limit)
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
            if not (direct or grants):
                raise _Refused("denied", "ingen adgang")
            if row["revoked_reason"] is not None:
                raise _Refused("revoked", row["revoked_reason"])
            if row["expired"] or (row["expires_at"] is not None and row["expires_at"] <= time.time()):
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


def create_reference_contract(storage_root: Path) -> ReferenceContract:
    """Kanonisk fabrik. I drift er ``storage_root`` Jarvis-hjemmet."""
    return ReferenceContract(storage_root)
