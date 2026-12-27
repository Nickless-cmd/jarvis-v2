"""Durable CI results and the exact session that subscribed to them."""
from __future__ import annotations

import logging

from core.runtime import state_store
from core.services import inbox_binding, wake_gateway

logger = logging.getLogger(__name__)
_RESULTS = "ci-inbox-results"
SOURCE = "ci_svar"


def results():
    return state_store.load_json(_RESULTS, {})


def remember(source_id, outcome):
    with state_store.med_laas(_RESULTS):
        saved = results()
        if source_id not in saved:
            saved[source_id] = outcome
            state_store.save_json_strict(_RESULTS, saved)


def resolve_authority(source_id, occurrence_id):
    result = results().get(source_id)
    if not result or result.get("rejected") or not result.get("scope") or occurrence_id not in {"result", "wake"}:
        return None
    scope = inbox_binding.InboxScope(**result["scope"])
    return inbox_binding.SourceAuthority(
        scope, SOURCE, source_id, occurrence_id, f"ci-subscription:{source_id}", 1,
        wake_allowed=occurrence_id == "wake",
    )


def source_event(post, event):
    binding = post["binding"]
    return (
        event in {"accepted", "terminal"}
        and binding["occurrence_id"] == "wake"
        and resolve_authority(binding["source_id"], "wake")
        == inbox_binding.authority_from_dict(binding)
    )


def _register(source_id, occurrence, owner, text):
    decision = inbox_binding.evaluate_authority(SOURCE, source_id, occurrence, action="register")
    if not decision.allowed:
        raise RuntimeError(f"{occurrence}: {decision.reason}")
    response = wake_gateway.anmod_om_vaekning(
        kilde=SOURCE, sag=source_id, tekst=text, bruger_id=owner,
        source_kind=SOURCE, source_id=source_id, occurrence_id=occurrence,
    )
    if response["status"] not in {"queued", "deduped"}:
        raise RuntimeError(f"{occurrence}: {response['reason']}")
    return response["kilde_id"]


def _deliver(source_id, result):
    owner = result.get("scope", {}).get("owner_id")
    if not owner:
        raise RuntimeError("abonnementet mangler verificeret ejer og session")
    text = result["text"]
    post_id = _register(source_id, "result", owner, text)
    _register(
        source_id, "wake", owner,
        f"{text}\n\nLæs CI-svaret i inbox. Kvittér med inbox_ack(id={post_id!r}), "
        f"og afslut derefter med inbox_done(id={post_id!r}).",
    )


def deliver_pending():
    delivered = 0
    errors = []
    for source_id, result in results().items():
        if result.get("delivered") or result.get("rejected"):
            continue
        # A legacy answer cannot acquire an owner or session through retries.
        # Keep the original result, without attributing it to the current user.
        scope = result.get("scope")
        if not isinstance(scope, dict) or not all(
            isinstance(scope.get(key), str) and scope[key].strip() for key in ("owner_id", "session_id")
        ):
            with state_store.med_laas(_RESULTS):
                saved = results()
                record = saved.get(source_id)
                if record != result or record.get("delivered") or record.get("rejected"):
                    continue
                record["rejected"] = "missing_scope"
                state_store.save_json_strict(_RESULTS, saved)
            logger.warning("CI-svar afvist: abonnementet mangler verificeret ejer eller session")
            errors.append({"id": source_id, "error": "missing_scope"})
            continue
        error = ""
        try:
            _deliver(source_id, result)
        except Exception as exc:
            logger.warning("CI-levering %s fejlede: %s", source_id, exc)
            error = str(exc)[:200] or type(exc).__name__
            errors.append({"id": source_id, "error": error})
        with state_store.med_laas(_RESULTS):
            saved = results()
            record = saved[source_id]
            if record.get("delivered"):
                continue
            if error:
                record["error"] = error
            else:
                record.pop("error", None)
                record["delivered"] = True
                delivered += 1
            state_store.save_json_strict(_RESULTS, saved)
    return {"status": "delvist" if errors else "ok", "antal": delivered, "fejl": errors}
