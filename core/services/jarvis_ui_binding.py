"""Binding of native surface references before validation."""
from __future__ import annotations

import json
import re
from collections.abc import Mapping

_REF = re.compile(r"^\{ref:(?P<tool>[A-Za-z0-9_-]+)\.(?P<sti>[^{}]+)\}$")


#: Den vedvarende referenceform: ``{ref:rr:tool_result:<32 hex>@<rev>.<sti>}``.
#: Den ejes af ``reference_contract.bind_dil`` og læses fra kontrakten, som
#: autoriserer forfra ved hvert kald og overlever genstart. Den ældre form
#: ``{ref:<tool>.<sti>}`` nedenfor læser ``tool_result_binding_store`` — en
#: PROCESLOKAL store — og er derfor kun gyldig i samme tur.
_NY_REF_FORM = "{ref:rr:"


def _oversaet_bind_fejl(fejl: str) -> str:
    """Kontraktens fejlform → ``_bind_refs``' (nodePath=foraelder, property=navn).

    Kontrakten kender ikke ``property``, men testen der vogter fejlformen gør,
    og en degraderet blok skal melde samme sted som før.
    """
    mø = re.search(r"nodePath=(?P<sti>[^;]+);", fejl)
    if not mø:
        return fejl
    sti = mø.group("sti")
    foraelder, _, navn = sti.rpartition(".")
    if not foraelder:
        return fejl
    return fejl.replace(f"nodePath={sti};", f"nodePath={foraelder}; property={navn};")


def _bind_vedvarende(data: object) -> tuple[object, list[str]]:
    """Løs ``{ref:<id>@<rev>.<sti>}`` gennem den vedvarende kontrakt.

    Kaldes kun naar teksten faktisk baerer den nye form: kontrakten aabner en
    SQLite-forbindelse, og de fleste DIL-blokke har ingen referencer.
    Uden en verificeret runtime-kontekst afvises bindingen — en reference uden
    ejer kan ikke autoriseres, og saa maa blokken degraderes frem for at vise
    data ingen har adgang til.
    """
    try:
        from core.runtime.config import JARVIS_HOME
        from core.services.reference_contract import (
            create_reference_contract,
            entrypoint_audience,
            principal_from_runtime,
        )
    except ImportError:  # kontrakten utilgaengelig: referencen staar uloest => haard fejl
        return data, ["binding: nodePath=$; grund=referencelaget er utilgaengeligt"]
    # Denne funktion ER den autoritative renderingsgraense: dens uddata gaar til
    # klienten, ikke til modellen. Audience erklaeres derfor her og ikke af den
    # der kalder — og ikke som «model», for model-audience faar et summary i
    # stedet for payloaden (maalt 8/12-2026: `grund=missing`, fordi stien ikke
    # findes i et summary). Ejerskabet haandhaeves fortsat af ``_owned``.
    with entrypoint_audience("client"):
        caller = principal_from_runtime()
    if not str(getattr(caller, "user_id", "") or "").strip():
        return data, ["binding: nodePath=$; grund=ingen verificeret runtime-identitet"]
    contract = create_reference_contract(JARVIS_HOME)
    bundet, fejl = contract.bind_dil(data, caller=caller)
    if fejl:
        return data, [_oversaet_bind_fejl(f) for f in fejl]
    return bundet, []


def _bind_refs(
    tekst: str,
    *,
    tool_results: Mapping[str, object] | None,
    run_id: str,
) -> tuple[str, list[str]]:
    from core.services.jarvis_ui_guard import _sti_dele, _er_skalar

    try:
        data = json.loads(tekst)
    except ValueError:  # ikke JSON: intet at binde, validering melder det selv
        return tekst, []
    # Neither a same-run result nor ownership of a durable resource classifies
    # individual fields for the client. Until a field-level binding contract
    # exists, both reference syntaxes fail closed at the presentation boundary.
    def contains_reference(value: object) -> bool:
        if isinstance(value, str):
            return '{ref:' in value
        if isinstance(value, list):
            return any(contains_reference(item) for item in value)
        if isinstance(value, dict):
            return any(contains_reference(item) for item in value.values())
        return False

    try:
        from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted
        protected = _unclassified_checkpoint_restricted()
    except Exception:
        protected = True
    if protected and contains_reference(data):
        return tekst, ['binding: nodePath=$; grund=referencefeltet er ikke klassificeret til visning']
    oprindelig = data
    if _NY_REF_FORM in tekst:
        data, vedvarende_fejl = _bind_vedvarende(data)
        if vedvarende_fejl:
            return tekst, vedvarende_fejl

    def _hent_resultat(tool_id: str) -> object | None:
        if tool_results is not None:
            return tool_results.get(tool_id)
        try:
            from core.services.tool_result_binding_store import hent
        except ImportError:  # store utilgængelig: referencen står uløst => hård fejl
            return None
        return hent(run_id, tool_id)

    fejl: list[str] = []
    aendret = False

    def _gaa(vaerdi: object, node_path: str, property_name: str) -> object:
        nonlocal aendret
        if isinstance(vaerdi, dict):
            return {
                key: _gaa(item, f"{node_path}.{key}", str(key))
                for key, item in vaerdi.items()
            }
        if isinstance(vaerdi, list):
            return [
                _gaa(item, f"{node_path}[{i}]", f"[{i}]")
                for i, item in enumerate(vaerdi)
            ]
        if not isinstance(vaerdi, str) or "{ref:" not in vaerdi:
            return vaerdi

        match = _REF.fullmatch(vaerdi)
        grund = ""
        fundet: object | None = None
        if not match:
            grund = "referenceformat eller bind-sti er ugyldig"
        else:
            dele = _sti_dele(match.group("sti"))
            if dele is None:
                grund = "bind-stien er ugyldig"
            else:
                fundet = _hent_resultat(match.group("tool"))
                if fundet is None:
                    grund = "tool-resultatet findes ikke i samme tur"
                else:
                    for del_ in dele:
                        if isinstance(del_, int):
                            if not isinstance(fundet, list) or del_ >= len(fundet):
                                grund = "stien findes ikke i tool-resultatet"
                                break
                            fundet = fundet[del_]
                        else:
                            if not isinstance(fundet, Mapping) or del_ not in fundet:
                                grund = "stien findes ikke i tool-resultatet"
                                break
                            fundet = fundet[del_]
                    if not grund and not _er_skalar(fundet):
                        grund = "den fundne værdi er ikke en skalar"
        if grund:
            parent = node_path.rsplit(".", 1)[0] if "." in node_path else "$"
            fejl.append(
                f"binding: nodePath={parent}; property={property_name}; "
                f"reference={vaerdi}; grund={grund}"
            )
            return vaerdi
        aendret = True
        return fundet

    bundet = _gaa(data, "$", "$")
    if fejl:
        return tekst, fejl
    if not aendret:
        # Den vedvarende vej kan have bundet ALT (saa ``_gaa`` ikke finder en
        # eneste ``{ref:}`` tilbage). Uden denne gren blev dens arbejde kastet
        # vaek og den oprindelige tekst returneret — maalt 8/12-2026.
        if bundet == oprindelig:
            return tekst, []
    return json.dumps(bundet, ensure_ascii=False), []


