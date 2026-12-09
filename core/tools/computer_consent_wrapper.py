"""Consent wrapper shared by registered computer tools."""
import logging
from typing import Any

logger = logging.getLogger(__name__)

def _med_samtykke(navn: str, fn):
    def _indpakket(args: dict[str, Any]) -> dict[str, Any]:
        try:
            from core.services import computer_use_samtykke as cs
            sid = str(args.get("_runtime_session_id") or "")
            # `_runtime_trust_all` er den samme vej godkendelsen kommer tilbage
            # ad som for phone_adb: kortet besvares, kaldet køres igen med
            # flaget sat. Da noterer vi samtykket for resten af samtalen.
            if bool(args.get("_runtime_trust_all")):
                cs.giv_samtykke(sid)
            elif not cs.har_samtykke(sid):
                return {
                    "status": "approval_needed",
                    "tool_name": navn,
                    "message": (
                        "Jarvis vil styre din mus og dit tastatur. "
                        "Siger du ja, gælder det resten af denne samtale — "
                        "du kan altid afbryde i desk."
                    ),
                    "command": f"{navn} {args.get('x', '')} {args.get('y', '')}".strip(),
                }
        except Exception:
            logger.warning("computer-use-samtykke kunne ikke afgøres for %s — "
                           "kaldet slippes IKKE igennem", navn, exc_info=True)
            return {"status": "error", "error": "samtykke kunne ikke afgøres"}
        return fn(args)
    return _indpakket

