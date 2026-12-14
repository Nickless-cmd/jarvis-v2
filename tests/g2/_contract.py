"""Implementerings-uafhængig kontraktgrænseflade til G2-acceptgrundlaget.

Formål
------
Accepttestene i ``tests/g2/`` må ikke afhænge af ikke-eksisterende moduler ved
import-tidspunktet (nul ``ImportError`` ved pytest collection), og de må ikke
låse G2-implementationen til interne tabelnavne eller klassenavne.

Når en fremtidig G2-implementation skal verificeres mod dette acceptgrundlag
uden at ændre testfilerne, kan den enten:
1. Eksponere en fabrik ``create_reference_contract(storage_root: Path)`` i et
   af de kanoniske kandidatmoduler nedenfor, ELLER
2. Sætte miljøvariablen ``JARVIS_G2_CONTRACT_FACTORY="modul.sti:funktion"``.

Ved baseline (før G2-implementationen findes):
- Som standard fejler ``require_g2_contract`` meningsfuldt (RØD / FAILED) med
  præcis henvisning til kravet og eventuel målt baseline-mangel i eksisterende
  kode, så baseline-målingen dokumenterer at acceptgrundlaget diskriminerer.
- Sættes ``JARVIS_G2_BASELINE_SKIP=1``, bruges ``pytest.importorskip`` så en
  pipeline der eksplicit ønsker skip-semantik kan måle mod fraværende modul.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import importlib
import os
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, runtime_checkable

import pytest

BASELINE_VERSION = "1.0.0"

#: Kanoniske modul-kandidater som en fremtidig G2-implementation kan levere.
CANONICAL_CONTRACT_MODULES: tuple[str, ...] = (
    "core.services.reference_contract",
    "core.services.g2_reference_contract",
    "core.services.authoritative_reference_store",
)

#: Gyldig 1x1 RGB PNG (67 bytes) til deterministiske medietests uden ekstern I/O.
TINY_PNG_BYTES: bytes = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00"
    b"\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00"
    b"\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)

#: Minimal gyldig MP4 ftyp-header til mediekontrakt-tests.
TINY_MP4_BYTES: bytes = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2"

#: Minimal gyldig MP3-frame-header (ID3v2) til lydkontrakt-tests.
TINY_AUDIO_BYTES: bytes = b"ID3\x03\x00\x00\x00\x00\x00\x00\xff\xfb\x90\x00"


@dataclass(frozen=True)
class AccessContext:
    """Identitet, scope og publikum for enhver læsning eller skrivning."""

    user_id: str | None
    workspace_id: str | None
    audience: str = "model"  # "model" | "client" | "audit"
    session_id: str | None = None
    run_id: str | None = None
    agent_id: str | None = None
    parent_agent_id: str | None = None
    lane: str = "visible"
    grants: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReferenceDescriptor:
    """Kanonisk, uigennemsigtig referencekuvert på tværs af alle flader."""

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
    """Typet udfald af én autoriseret reference-opløsning."""

    status: str  # "ok"|"denied"|"revoked"|"expired"|"missing"|"corrupted"|"revision_not_found"
    audience: str
    ref: ReferenceDescriptor | None = None
    payload: Any = None
    complete: bool | None = None
    untrusted: bool = False
    reason: str = ""


@runtime_checkable
class G2ReferenceContract(Protocol):
    """Minimal adfærdsprotokol som ethvert G2-referencelag skal opfylde."""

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
        ...

    def resolve(
        self,
        ref_id: str,
        *,
        caller: AccessContext | None,
        revision: int | None = None,
        path: str | None = None,
        selection: Mapping[str, Any] | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> ResolutionResult:
        ...

    def revoke(
        self,
        ref_id: str,
        *,
        caller: AccessContext,
        reason: str = "",
    ) -> None:
        ...

    def grant(
        self,
        ref_id: str,
        *,
        grantor: AccessContext,
        grantee_agent_id: str | None = None,
        grantee_workspace_id: str | None = None,
        audience: str = "model",
        read_only: bool = True,
        selection: Mapping[str, Any] | None = None,
    ) -> str:
        ...

    def revoke_grant(self, grant_id: str, *, caller: AccessContext) -> None:
        ...

    def run_retention(self, *, now_epoch: float | None = None) -> int:
        ...

    def render_model_token(self, ref: ReferenceDescriptor) -> str:
        ...

    def render_history_messages(
        self,
        turns: list[dict[str, Any]],
        *,
        compact_epoch: int = 0,
    ) -> list[dict[str, Any]]:
        ...

    def hydrate_for_html(
        self,
        ref_id: str,
        *,
        revision: int,
        caller: AccessContext,
    ) -> Mapping[str, Any]:
        ...

    def bind_dil(
        self,
        spec: Mapping[str, Any],
        *,
        caller: AccessContext,
    ) -> tuple[Mapping[str, Any], list[str]]:
        ...


def _resolve_factory() -> Callable[[Path], G2ReferenceContract] | None:
    """Find en G2-kontraktfabrik uden top-level import af manglende moduler."""
    override = str(os.environ.get("JARVIS_G2_CONTRACT_FACTORY") or "").strip()
    if override:
        if ":" not in override:
            pytest.fail(
                f"JARVIS_G2_CONTRACT_FACTORY skal have formen 'modul:fabrik', fik {override!r}",
                pytrace=False,
            )
        mod_name, attr_name = override.split(":", 1)
        try:
            mod = importlib.import_module(mod_name)
        except ModuleNotFoundError as exc:
            if os.environ.get("JARVIS_G2_BASELINE_SKIP") == "1":
                pytest.importorskip(mod_name, reason=f"G2-kontraktmodul mangler: {exc}")
            return None
        factory = getattr(mod, attr_name, None)
        if not callable(factory):
            pytest.fail(
                f"JARVIS_G2_CONTRACT_FACTORY {override!r} peger ikke på en callable",
                pytrace=False,
            )
        return factory

    for mod_name in CANONICAL_CONTRACT_MODULES:
        try:
            mod = importlib.import_module(mod_name)
        except ModuleNotFoundError:
            continue
        factory = getattr(mod, "create_reference_contract", None)
        if callable(factory):
            return factory
    return None


def require_g2_contract_factory(
    *,
    req_id: str,
    behavior: str,
    baseline_note: str = "",
) -> Callable[[Path], G2ReferenceContract]:
    """Returnér G2-fabrikken eller fejl meningsfuldt ved baseline.

    Håndterer fraværende G2-moduler uden ``ImportError`` ved collection.
    """
    factory = _resolve_factory()
    if factory is not None:
        return factory

    if os.environ.get("JARVIS_G2_BASELINE_SKIP") == "1":
        pytest.importorskip(
            CANONICAL_CONTRACT_MODULES[0],
            reason=f"[{req_id}] G2-referencelaget er endnu ikke implementeret: {behavior}",
        )

    extra = f" Baseline-observation: {baseline_note}" if baseline_note else ""
    pytest.fail(
        f"[BASELINE-RØD · {req_id}] G2-referencelaget er endnu ikke implementeret "
        f"(forventet adfærd: {behavior}).{extra}",
        pytrace=False,
    )


def open_g2_contract(
    storage_root: Path,
    *,
    req_id: str,
    behavior: str,
    baseline_note: str = "",
) -> G2ReferenceContract:
    """Åbn en frisk G2-kontraktinstans bundet til ``storage_root``."""
    factory = require_g2_contract_factory(
        req_id=req_id,
        behavior=behavior,
        baseline_note=baseline_note,
    )
    return factory(storage_root)


def get_field(obj: Any, name: str, default: Any = None) -> Any:
    """Læs felt uafhængigt af om implementationen returnerer dataclass eller dict."""
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def tamper_persisted_bytes(storage_root: Path, sentinel: bytes, replacement: bytes) -> bool:
    """Find en gemt fil under ``storage_root`` der indeholder ``sentinel`` og flip bytes.

    Implementation-uafhængig: antager intet om filnavne, undermapper eller format.
    """
    assert len(sentinel) == len(replacement), "sentinel og replacement skal have samme længde"
    for path in sorted(storage_root.rglob("*")):
        if not path.is_file():
            continue
        raw = path.read_bytes()
        if sentinel in raw:
            path.write_bytes(raw.replace(sentinel, replacement, 1))
            return True
    return False


def make_large_dataset(rows: int = 500) -> dict[str, Any]:
    """Deterministisk syntetisk datasæt til adskillelses- og hydrerings-tests."""
    records = [
        {
            "row_id": i,
            "region": f"region-{i % 5}",
            "amount_dkk": round(100.0 + i * 1.25, 2),
            "private_customer_note": f"KLIENT_INTERN_NOTE_{i:04d}",
        }
        for i in range(rows)
    ]
    return {
        "schema": "sales-ledger/v1",
        "row_count": rows,
        "columns": [
            {"name": "row_id", "type": "integer"},
            {"name": "region", "type": "string"},
            {"name": "amount_dkk", "type": "number", "unit": "DKK"},
            {"name": "private_customer_note", "type": "string"},
        ],
        "rows": records,
    }
