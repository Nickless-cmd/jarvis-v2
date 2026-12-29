"""Verificerede tilstandsskift for desk-broen: channel.bridge_offline og channel.bridge_recovered.

Kun registret selv udsender dem, og kun når det HAR SET en forbindelse forsvinde eller vende tilbage. Cacheudløb og
læsefejl er ingen forbindelse og giver aldrig offline eller recovered; en proces uden historik gætter ikke en
«recovered» ved første forbindelse.

Hver hændelse hører til ÉN forbindelse og bærer dens generation (registrets ``reg_seq``), så en forsinket oprydning fra
en ældre generation kan genkendes og aldrig lukker eller åbner den nyere. Emnet er et uigennemsigtigt navn pr.
(ejer, klient) med et tilfældigt salt pr. proces: det afslører hverken ejer-id eller klient-id i den delte visning, og
to ejere med samme klientnavn deler aldrig en episode. Prisen er at emnet skifter ved en genstart af processen.
"""
from __future__ import annotations

import hashlib
import logging
import secrets
from typing import Any

logger = logging.getLogger(__name__)

_NONCE = secrets.token_hex(8)  # pr. proces; se modulets docstring


def subject_for(user_key: str, client_key: str) -> str:
    digest = hashlib.sha256(f"{_NONCE}|{user_key}|{client_key}".encode("utf-8")).hexdigest()[:10]
    return f"bridge-{digest}"


def publish_offline(*, user_key: str, client_key: str, generation: int, reason: str) -> None:
    _emit("channel.bridge_offline", {
        "subject": subject_for(user_key, client_key), "generation": int(generation), "reason": str(reason),
    })


def publish_recovered(*, user_key: str, client_key: str, generation: int, previous_generation: int) -> None:
    _emit("channel.bridge_recovered", {
        "subject": subject_for(user_key, client_key), "generation": int(generation),
        "previous_generation": int(previous_generation),
    })


def _emit(kind: str, payload: dict[str, Any]) -> None:
    """Læg hændelsen på bussen. Aldrig en fejl tilbage til registret: tilstandsskift er observation, ikke kontrol."""
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish(kind, payload)
    except Exception as exc:  # bussen er nede: registret skal stadig kunne registrere og afregistrere
        logger.warning("bridge_state_events: kunne ikke udsende %s (%s)", kind, exc)
