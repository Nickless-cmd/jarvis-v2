"""Visual memory — webcam snapshots beskrevet af vision-model.

Lag 6 (Sanser der ikke er tekst): 4 gange om dagen tager Jarvis et webcam-
snapshot og sender det til en vision-model der beskriver tone og atmosfære.
Beskrivelsen gemmes som visual_memory og er læsbar via native tool.

Prompt til vision-model:
  "Beskriv hvad du ser i det rum hvor Bjørn og jeg arbejder.
  Fokuser på tone og atmosfære, ikke objekter."

Krav:
- Maksimalt 4 optagelser pr. dag (styret af daemon cadence: 360 min)
- Retention: 30 dage, derefter automatisk sletning
- Vision-model: konfigureres via runtime.json (vision_model_name,
  vision_model_provider), default gemma4:31b-cloud via ollama
- Kill switch: layer_visual_memory_enabled

Privatlivshensyn:
- Intet billede uploades til eksterne tjenester — kun vision-model
  på den konfigurerede provider (typisk lokal ollama)
- Retention er hård: records ældre end 30 dage slettes automatisk
"""

from __future__ import annotations

import base64
import hashlib
import unicodedata
import json
import logging
import time
import urllib.request
from datetime import UTC, datetime, timedelta

from core.eventbus.bus import event_bus
from core.runtime.db import get_runtime_state_value, set_runtime_state_value
from core.runtime.settings import load_settings

logger = logging.getLogger(__name__)

_STATE_KEY = "visual_memory.records"
_MAX_RECORDS = 120           # 4/day × 30 days
_RETENTION_DAYS = 30
_MAX_DESC_CHARS = 300


def _frame_hash(image_b64: str) -> str:
    """Stable SHA-256 identity for the decoded image bytes."""
    frame = base64.b64decode(image_b64, validate=True)
    return f"sha256:{hashlib.sha256(frame).hexdigest()}"


# Hvor langt tilbage prompt-vejen leder efter en mættet beskrivelse. Bevidst
# endelig: findes ingen i vinduet, er sansningen tavs lige nu, og det er mere
# ærligt at sige ingenting end at lade et gammelt indtryk stå som «rummet».
_KIG_TILBAGE = 20
_VISION_TIMEOUT = 90  # qwen2.5vl:3b lokalt bruger ~10-15s; 90s buffer

# Roterende fokus-prompts — én per optagelse (cyklisk efter index).
# Hvert fokus giver modellen et konkret sanseankre så output varierer.
# Alle prompts spørger om stemning, lys, tilstedeværelse og det der springer
# i øjnene — men med forskellig indgangsvinkel så output ikke bliver fladt.
_VISION_PROMPT_PREFIX = (
    "Se på billedet og beskriv HVAD DER ER ANDERLEDES siden sidste gang. "
    "Fokusér på ændringer i lys, skygger, position, stemning og bevægelse — "
    "ikke faste tilstande. SVAR KUN PÅ DANSK. "
    "Undgå generelle vendinger som 'professionelt arbejdsrum' eller 'et rum med ting i'."
)

# Når Jarvis selv vælger at kigge, vil han vide hvad der ER — ikke hvad der har
# ændret sig. Diff-prompten ovenfor hører til den passive kadence, hvor
# billederne kommer i en strøm og forskellen er hele pointen.
_LOOK_PROMPT = (
    "Beskriv hvad du ser lige nu. Vær konkret: rummet, møblerne, lyset, "
    "genstande der falder i øjnene, og om der er mennesker til stede — hvor "
    "mange, hvor de er, hvad de laver. SVAR KUN PÅ DANSK. "
    "Undgå generelle vendinger som 'professionelt arbejdsrum' eller 'et rum med ting i'."
)

_VISION_PROMPTS = [
    (
        "Fokus: LYSETS ÆNDRING. Hvad er anderledes med lyset nu sammenlignet "
        "med før? Er det varmere, koldere, skarpere, svagere? Har farverne "
        "skiftet? Nævn både det der er ændret OG den nye stemning det skaber."
    ),
    (
        "Fokus: BEVÆGELSE OG FORSKYDNING. Hvad har rykket sig? Er nogen "
        "kommet eller gået? Er der nye ting på bordet, stole flyttet, skærme "
        "tændt eller slukket? Nævn det der er anderledes — ikke det der er det samme."
    ),
    (
        "Fokus: KONTRASTERNES FORSKYDNING. Har kontrasterne flyttet sig — "
        "lys/mørke, orden/kaos, tæt/tyndt? Hvad var skarpt før der nu er "
        "blødt? Hvad var tomt der nu er fyldt? Nævn ændringerne først."
    ),
    (
        "Fokus: OVERGANG OG DET DER ER VED AT SKE. Hvad signalerer rummet om "
        "en overgang — noget der er ved at ske, lige er sket, eller er ved at "
        "slutte? Beskriv forskydningen, ikke tilstanden."
    ),
]


def _compare_suffix(previous_desc: str, time_ago_label: str) -> str:
    """Mandatory instruction: always describe what has changed."""
    trimmed = (previous_desc or "").strip().replace("\n", " ")
    if len(trimmed) > 240:
        trimmed = trimmed[:240].rstrip() + "…"
    return (
        f"\n\nForrige beskrivelse ({time_ago_label}): «{trimmed}»\n"
        "BESKRIV HVAD DER ER ÆNDRET SIG siden den forrige observation. "
        "Selv små ændringer er vigtige — lys, skygger, position, temperatur, "
        "stemning. Hvis intet mærkbart er ændret, skriv: 'Intet mærkbart ændret.'"
    )


def _ollama_base_url() -> str:
    """Pull Ollama base URL from provider_router.json (falls back to localhost)."""
    try:
        from core.runtime.provider_router import load_provider_router_registry
        registry = load_provider_router_registry()
        for p in registry.get("providers", []):
            if str(p.get("provider", "")).lower() == "ollama" and p.get("enabled"):
                url = str(p.get("base_url") or "").strip()
                if url:
                    return url.rstrip("/")
    except Exception:
        pass
    return "http://127.0.0.1:11434"


# ---------------------------------------------------------------------------
# Public: daemon tick
# ---------------------------------------------------------------------------


def tick_visual_memory_daemon() -> dict[str, object]:
    """Capture webcam snapshot and describe it via vision model."""
    if not _enabled():
        return {"status": "disabled", "reason": "layer_visual_memory_enabled=false"}

    _prune_old_records()

    # Kadencen er en sansning og tvinger derfor CONFIG-modellen (5/10-2026).
    # Uden force_config låner den øjnene fra den tur der kører lige nu — og er
    # den en tænke-model, skriver den sin egen instruktion ind i «indtrykket».
    # Målt 2/10-2026: dagens eneste visuelle sans var 100% prompt-lækage.
    model, provider = _vision_model(force_config=True)
    if not model:
        return {"status": "no_model", "reason": "vision_model_name not configured"}

    # Capture
    try:
        image_b64, _camera_label = _capture_image()
    except Exception as exc:
        logger.warning("visual_memory: image capture failed: %s", exc)
        return {"status": "capture_failed", "error": str(exc)}

    # Et dødt frame har intet at beskrive — og uden denne gate DIGTEDE modellen
    # et rum ud af en sort flade. Se `_billede_er_doedt` for målingen.
    kvalitet = _billede_er_doedt(image_b64)
    if kvalitet["doedt"]:
        logger.info("visual_memory: dødt frame — ingen beskrivelse (%s)", kvalitet["grund"])
        return {"status": "image_unusable", "reason": kvalitet["grund"]}

    # Describe — feed most recent record for change detection
    existing_records = _load_records()
    previous = existing_records[-1] if existing_records else None
    question = _build_prompt(previous=previous)
    frame_hash = _frame_hash(image_b64)
    try:
        description = _describe_image(
            image_b64,
            model=model,
            provider=provider,
            prompt=question,
            previous=previous,
        )
    except Exception as exc:
        logger.warning("visual_memory: vision model call failed: %s", exc)
        return {"status": "vision_failed", "error": str(exc)}

    if not description:
        return {"status": "empty_description"}

    # Store
    now = datetime.now(UTC).isoformat()
    record = {
        "captured_at": now,
        "description": description,
        "model": model,
        "provider": provider,
    }
    records = existing_records
    records.append(record)
    if len(records) > _MAX_RECORDS:
        records = records[-_MAX_RECORDS:]
    set_runtime_state_value(_STATE_KEY, records)

    arkiveret = _archive_sensory(
        description,
        metadata={
            "source": "visual_memory_daemon",
            "model": model,
            "provider": provider,
            "on_demand": False,
            "question": question,
            "frame_hash": frame_hash,
        },
    )

    try:
        event_bus.publish(
            "cognitive_state.visual_memory_captured",
            {"captured_at": now, "provider": provider},
        )
    except Exception:
        pass

    # «Intet mærkbart ændret.» er et gyldigt udfald af at kigge — men ikke et
    # indtryk. Tick'en skal sige det, ikke bogføre en sansning der ikke blev skrevet.
    return {
        "status": "captured" if arkiveret else "unchanged",
        "captured_at": now,
        "preview": description[:80],
    }


# ---------------------------------------------------------------------------
# Public: read tool surface
# ---------------------------------------------------------------------------


def visual_memory_summary() -> dict[str, object]:
    """Count recent captures without pruning or returning the records."""
    from core.runtime.db_core import get_runtime_state_value_strict

    records = get_runtime_state_value_strict(_STATE_KEY, default=[])
    if not isinstance(records, list):
        raise ValueError("Invalid archive")
    now = datetime.now(UTC)
    earliest = now - timedelta(days=_RETENTION_DAYS)
    active = []
    for record in records:
        raw = record.get("captured_at") if isinstance(record, dict) else None
        if not isinstance(raw, str) or not raw.endswith(("+00:00", "Z")) or "T" not in raw:
            raise ValueError("Invalid capture time")
        capture = datetime.fromisoformat(raw)
        if capture.tzinfo is None or capture > now:
            raise ValueError("Unexpected capture time")
        if capture >= earliest:
            active.append(capture)
    latest = max(active).astimezone(UTC).replace(second=0, microsecond=0) if active else None
    return {"count": len(active), "latest_minute": latest.isoformat() if latest else None}


def get_visual_memories(*, limit: int = 10) -> list[dict[str, object]]:
    """Return most recent visual memory records (newest first)."""
    _prune_old_records()
    records = _load_records()
    return list(reversed(records[-limit:]))


def get_latest_visual_memory_for_prompt() -> str:
    """Return the most recent visual memory as a quiet prompt hint."""
    if not _enabled():
        return ""
    records = _load_records()
    if not records:
        return ""

    # Kadencen svarer «Intet mærkbart ændret.» naar den ikke ser noget nyt.
    # Maalt 18/9-2026: 59 af 120 poster var netop den, og de FIRE nyeste var
    # det — saa `records[-1]` gav Jarvis en sætning uden indhold om rummet,
    # mens beskrivelsen fra 11:41 laa én raekke bagved og aldrig blev laest.
    # Vi tager derfor den nyeste MAETTEDE post og siger dens rigtige alder.
    from core.services.sensory_archive import er_maettet

    latest = records[-1]
    valgt = None
    for kandidat in reversed(records[-_KIG_TILBAGE:]):
        if er_maettet(kandidat.get("description")):
            valgt = kandidat
            break
    if valgt is None:
        # Ingen maettet beskrivelse i vinduet: sansningen er reelt tavs. Sig
        # ingenting frem for at grave noget frem fra i forgaars.
        return ""

    desc = str(valgt.get("description") or "").strip()
    uaendret_siden = valgt is not latest
    captured_at = str(valgt.get("captured_at") or "")
    time_label = ""
    if captured_at:
        try:
            dt = datetime.fromisoformat(captured_at.replace("Z", "+00:00"))
            minutes_ago = int((datetime.now(UTC) - dt.astimezone(UTC)).total_seconds() / 60)
            time_label = " " + _coarse_age_label(minutes_ago)
        except Exception:
            pass
    # Uden dette led ville en to timer gammel beskrivelse laese som rummet NU.
    # Halen «og uaendret siden» er sand: de nyere poster sagde netop det.
    hale = ", uændret siden" if uaendret_siden else ""
    return f"[rum{time_label}]: {desc[:_MAX_DESC_CHARS]}{hale}"


def _coarse_age_label(minutes_ago: int) -> str:
    """Bucket minutes-since into coarse labels so prompt cache stays stable.

    Per-minute labels ("for 7t siden") were the worst pre-catalog cache breaker:
    they roll every hour, invalidating ~10k tokens of stable prefix every time.
    These buckets only update at major boundaries (15m, 1h, 3h, 12h, 24h, days).
    """
    if minutes_ago < 5:
        return "(lige nu)"
    if minutes_ago < 15:
        return "(for få min siden)"
    if minutes_ago < 60:
        return "(inden for sidste time)"
    if minutes_ago < 180:
        return "(for et par timer siden)"
    if minutes_ago < 720:
        return "(tidligere i dag)"
    if minutes_ago < 1440:
        return "(for et stykke tid siden)"
    days = minutes_ago // 1440
    if days < 7:
        return f"(for {days} dag{'e' if days != 1 else ''} siden)"
    return "(for over en uge siden)"


def look_around_now(
    *,
    where: str = "",
    prompt_override: str = "",
    arkiver: bool = True,
) -> dict[str, object]:
    """On-demand capture — Jarvis chooses to look. Bypasses cadence-limit.

    Returns {status, description, captured_at} or {status, error}.
    Called from the `look_around` tool.

    `arkiver=False` giver beskrivelsen UDEN at spejle den i Sansernes Arkiv.
    Brugt af sanse-daemonens atmosphere- og mixed-grene (6/10-2026): de skriver
    deres EGEN post og ejer dermed modaliteten. Uden flaget skrev hver
    atmosphere-sansning TO rækker med samme tekst — én `visual` (herfra) og én
    `atmosphere` (fra kalderen) — og `count(modality='visual')` talte dem begge.
    """
    if not _enabled():
        return {"status": "disabled", "reason": "layer_visual_memory_enabled=false"}
    _prune_old_records()
    # Også et bevidst kig er en sansning: config-modellen, ikke tur-modellen.
    # Samme grund som i `tick_visual_memory_daemon` — se `_vision_model`.
    model, provider = _vision_model(force_config=True)
    if not model:
        return {"status": "no_model", "reason": "vision_model_name not configured"}

    try:
        image_b64, camera_label = _capture_image(where)
    except ValueError as exc:
        # Ukendt kameranavn — sig hvilke der findes i stedet for at gætte.
        return {"status": "unknown_camera", "error": str(exc)}
    except Exception as exc:
        logger.warning("look_around: image capture failed: %s", exc)
        return {"status": "capture_failed", "error": str(exc)}

    # Timestamp successful image acquisition, before vision-model latency.
    now = datetime.now(UTC).isoformat()
    # Et dødt frame har intet at beskrive. Uden denne gate DIGTEDE modellen et
    # rum ud af en sort flade (målt 5/10-2026). Se `_billede_er_doedt`.
    kvalitet = _billede_er_doedt(image_b64)
    if kvalitet["doedt"]:
        logger.info("look_around: dødt frame — ingen beskrivelse (%s)", kvalitet["grund"])
        return {"status": "image_unusable", "reason": kvalitet["grund"], "camera": camera_label}

    existing_records = _load_records()
    # Et bevidst kig skal beskrive rummet. Sammenligningen med forrige optagelse
    # hører til den passive kadence — her fik den værktøjet til at svare
    # «Intet mærkbart ændret.» på et spørgsmål om hvad der var at se.
    prompt_to_use = prompt_override.strip() or _LOOK_PROMPT
    frame_hash = _frame_hash(image_b64)
    try:
        description = _describe_image(
            image_b64,
            model=model,
            provider=provider,
            prompt=prompt_to_use,
            previous=None,
        )
    except Exception as exc:
        # Vision-modellen fejlede (fx cloud-model 403 uden ollama-nøgle, timeout,
        # provider nede). Kameraet virkede — degradér pænt i stedet for en rå
        # traceback op gennem look_around-tool'et. Samme høflighed som daemon-stien.
        logger.warning("look_around: vision model call failed: %s", exc)
        return {"status": "vision_failed", "error": str(exc), "model": model, "provider": provider}
    if not description:
        return {"status": "empty_description"}

    # Persist as a new visual memory record
    record = {
        "captured_at": now,
        "description": description,
        "model": model,
        "provider": provider,
        "on_demand": True,
        "camera": camera_label,
    }
    records = existing_records
    records.append(record)
    if len(records) > _MAX_RECORDS:
        records = records[-_MAX_RECORDS:]
    set_runtime_state_value(_STATE_KEY, records)

    if arkiver:
        _archive_sensory(
            description,
            metadata={
                "source": "look_around",
                "model": model,
                "provider": provider,
                "on_demand": True,
                "camera": camera_label,
                "custom_prompt": bool(prompt_to_use),
                "question": prompt_to_use,
                "frame_hash": frame_hash,
            },
        )

    try:
        event_bus.publish(
            "cognitive_state.visual_memory_captured",
            {"captured_at": now, "provider": provider, "on_demand": True},
        )
    except Exception:
        pass
    from core.services.routine_visible_fence import note_visual_capture
    note_visual_capture(now)
    return {
        "status": "captured",
        "captured_at": now,
        "description": description,
        "camera": camera_label,
        "question": prompt_to_use,
        "frame_hash": frame_hash,
    }


def build_visual_memory_surface() -> dict[str, object]:
    """MC observability surface."""
    _prune_old_records()
    records = _load_records()
    latest = records[-1] if records else None
    # Fladen beskriver SANSINGS-laget, og lagets øjne er config-modellen
    # (5/10-2026). Uden force_config kunne feltet `configured_model` vise den
    # valgte tur-model — et mærke der løj om hvad laget faktisk bruger.
    model, provider = _vision_model(force_config=True)
    return {
        "enabled": _enabled(),
        "configured_model": model or "(ikke konfigureret)",
        "record_count": len(records),
        "latest_captured_at": str(latest.get("captured_at") or "") if latest else "",
        "latest_description": str(latest.get("description") or "")[:120] if latest else "",
        "summary": (
            f"{len(records)} visual memories, seneste: {str(latest.get('captured_at') or '')[:19]}"
            if records else "Ingen visual memories endnu"
        ),
    }


# ---------------------------------------------------------------------------
# Internal: image capture
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# Dødt frame — bærer billedet information? (se `_billede_er_doedt`)
# ---------------------------------------------------------------------------

#: Et frame uden struktur bærer ingen information. Målt 5/10-2026 i gråtoner
#: (std): helt sort 0,00 · sort med svag støj 0,50 · næsten sort 0,56 ·
#: mørkt rum med ét lysglimt 3,87 · lyst rum 39,87. Springet mellem «dødt» og
#: «levende» er syvfoldigt, så grænsen ligger roligt i den tomme dal.
_MINDSTE_STRUKTUR = 1.0


def _billede_er_doedt(image_b64: str) -> dict[str, object]:
    """Bærer billedet information — eller er det en død flade?

    ## Hvorfor det ikke er nok at spørge modellen

    Målt 5/10-2026: tre poster i Sansernes Arkiv var ikke sanseindtryk.
    Modellen havde fået et dødt frame og DIGTEDE et rum i stedet for at sige
    at der ikke var noget at se:

      «Da billedet er helt sort, bliver sanseoplevelsen ikke visuel, men
       flytter sig i stedet ind i det, der sker i fraværet af lys.»
      «Jeg kan desværre ikke se noget billede ... Hvis du uploader billedet
       igen, vil jeg meget gerne beskrive stemningen ...»

    Værn i arkivet kunne fange dem, men det ville være at lede efter
    formuleringer — og formuleringer er uendelige. GENERATOREN er at et dødt
    frame overhovedet når modellen. Er der intet at se, skal der ikke
    beskrives: ingen model, intet indtryk, ingen post.

    ## Hvad der måles

    Standardafvigelsen i gråtoner — ikke gennemsnittet. Et mørkt rum er ikke
    det samme som et dødt frame: målt 17/9-2026 beskrev arkivet «kun en svag
    kornet tekstur anes», og den sansning er ægte. Struktur er signalet, og
    en ensartet flade har ingen, uanset hvor lys den er.

    Returnerer ``{"doedt": bool, "std": float | None, "grund": str}``. Et
    frame der ikke kan afkodes regnes som dødt — hvad vi ikke kan måle, kan
    modellen heller ikke se.
    """
    import numpy as _np

    try:
        import cv2

        raa = base64.b64decode(image_b64, validate=False)
        graa = cv2.imdecode(_np.frombuffer(raa, dtype=_np.uint8), cv2.IMREAD_GRAYSCALE)
    except Exception as exc:  # hvad vi ikke kan måle, kan modellen heller ikke se
        return {"doedt": True, "std": None, "grund": f"måling fejlede: {exc}"}

    if graa is None:
        return {"doedt": True, "std": None, "grund": "frame kunne ikke afkodes"}
    std = float(graa.std())

    if std < _MINDSTE_STRUKTUR:
        return {
            "doedt": True,
            "std": std,
            "grund": f"ingen struktur i frame (std {std:.2f} < {_MINDSTE_STRUKTUR})",
        }
    return {"doedt": False, "std": std, "grund": ""}


# ---------------------------------------------------------------------------
# Kameraregister: hvilke øjne findes, og hvad hedder de på dansk
#
# Ét sted der ved hvilke kameraer huset har, så look_around-værktøjet og de
# passive sanse-daemoner aldrig kan nå at kigge hvert sit sted hen. Kan
# overskrives i runtime-config med ``visual_memory_cameras``.
# ---------------------------------------------------------------------------

# Kameraer der findes i huset. "kind" siger hvordan billedet hentes:
# ha = Home Assistant camera_proxy, webcam = lokal /dev/video-enhed.
_BUILTIN_CAMERAS: dict[str, dict[str, object]] = {
    "stue": {
        "kind": "ha",
        "entity": "camera.camera_hub_g2hpro_9a57",
        "label": "stuen",
        "aliases": ["stuen", "aqara", "indendørs", "inde", "living room", "hub"],
    },
    "hoveddor": {
        "kind": "ha",
        "entity": "camera.kamera_over_hoveddor",
        "label": "over hoveddøren (udendørs)",
        "aliases": ["hoveddør", "hoveddøren", "udenfor", "ude", "udendørs", "indkørsel"],
    },
    "dorklokke": {
        "kind": "ha",
        "entity": "camera.x7_smart_doorbell",
        "label": "dørklokken (udendørs)",
        "aliases": ["dørklokke", "dørklokken", "doorbell", "entré", "indgang"],
    },
    "webcam": {
        "kind": "webcam",
        "entity": "",
        "label": "webcam på maskinen",
        "aliases": ["kamera", "usb", "lokalt"],
    },
}

_DEFAULT_CAMERA = "stue"


def _fold(text: str) -> str:
    """Sammenlign navne uden at snuble over æøå, store bogstaver og bindestreger."""
    lowered = str(text or "").strip().lower()
    # Dansk skrives paa to maader — «hoveddøren» og «hoveddoeren» skal ramme det
    # samme kamera. Begge former foldes derfor ned til den samme enkle vokal.
    for dansk, enkel in (("ø", "o"), ("oe", "o"), ("æ", "a"), ("ae", "a"),
                         ("å", "a"), ("aa", "a")):
        lowered = lowered.replace(dansk, enkel)
    decomposed = unicodedata.normalize("NFKD", lowered)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return "".join(c for c in stripped if c.isalnum())


def known_cameras() -> dict[str, dict[str, object]]:
    """Alle kendte kameraer — config vinder over det indbyggede kort."""
    settings = load_settings()
    configured = settings.extra.get("visual_memory_cameras")
    if isinstance(configured, dict) and configured:
        out: dict[str, dict[str, object]] = {}
        for key, value in configured.items():
            if isinstance(value, dict):
                out[str(key)] = dict(value)
        if out:
            return out
    return {key: dict(value) for key, value in _BUILTIN_CAMERAS.items()}


def default_camera() -> str:
    """Nøglen på det kamera der bruges når ingen har sagt hvor der skal kigges."""
    settings = load_settings()
    configured = str(settings.extra.get("visual_memory_default_camera") or "").strip()
    known = known_cameras()
    if configured and configured in known:
        return configured

    # Bagudkompatibilitet: den gamle enkelt-kamera-config peger stadig et sted hen.
    legacy_source = str(settings.extra.get("visual_memory_source") or "").strip()
    if legacy_source == "webcam" and "webcam" in known:
        return "webcam"
    legacy_entity = str(settings.extra.get("visual_memory_ha_camera_entity") or "").strip()
    if legacy_entity:
        for key, cam in known.items():
            if str(cam.get("entity") or "").strip() == legacy_entity:
                return key

    return _DEFAULT_CAMERA if _DEFAULT_CAMERA in known else next(iter(known), "")


def resolve_camera(where: str = "") -> tuple[str, dict[str, object]]:
    """Slå et menneskeligt stednavn op. Tom streng giver standardkameraet.

    Rejser ValueError med de gyldige navne, så en forkert gætning bliver til en
    brugbar besked i stedet for et tavst forkert kamera.
    """
    known = known_cameras()
    if not known:
        raise ValueError("ingen kameraer er konfigureret")

    wanted = str(where or "").strip()
    if not wanted:
        key = default_camera()
        return key, dict(known.get(key) or {})

    folded = _fold(wanted)
    for key, cam in known.items():
        if _fold(key) == folded:
            return key, dict(cam)
        if _fold(str(cam.get("entity") or "")) == folded:
            return key, dict(cam)
        if _fold(str(cam.get("label") or "")) == folded:
            return key, dict(cam)
        for alias in cam.get("aliases") or []:
            if _fold(str(alias)) == folded:
                return key, dict(cam)

    # Delvist match — «stue» skal ramme «stuen», «hoveddør» skal ramme «hoveddoren».
    for key, cam in known.items():
        haystack = [key, str(cam.get("label") or "")] + [
            str(a) for a in (cam.get("aliases") or [])
        ]
        for candidate in haystack:
            folded_candidate = _fold(candidate)
            if folded_candidate and (
                folded in folded_candidate or folded_candidate in folded
            ):
                return key, dict(cam)

    raise ValueError(
        "ukendt kamera «%s» — kendte kameraer: %s" % (wanted, ", ".join(sorted(known)))
    )


def capture_from_camera(where: str = "") -> tuple[str, str, str]:
    """Hent et billede. Returnerer (base64-jpeg, kamera-nøgle, læsbart navn)."""
    key, cam = resolve_camera(where)
    label = str(cam.get("label") or key)
    kind = str(cam.get("kind") or "ha").strip()

    if kind == "webcam":
        return _capture_webcam(), key, label

    entity = str(cam.get("entity") or "").strip()
    if not entity:
        raise RuntimeError(f"kamera «{key}» mangler entity_id")
    return _capture_ha_camera(entity_id=entity), key, label


def describe_cameras() -> str:
    """Én linje pr. kamera — til værktøjsbeskrivelser og prompten."""
    known = known_cameras()
    if not known:
        return "(ingen kameraer konfigureret)"
    fallback = default_camera()
    lines = []
    for key in sorted(known):
        cam = known[key]
        marker = " (standard)" if key == fallback else ""
        lines.append("%s — %s%s" % (key, cam.get("label") or key, marker))
    return "\n".join(lines)


def _capture_image(where: str = "") -> tuple[str, str]:
    """Hent et billede fra et navngivet kamera. Returnerer (base64-jpeg, kameranavn).

    Tom ``where`` betyder standardkameraet. Bad nogen om et bestemt kamera og det
    fejler, bobler fejlen op — ellers ville et spørgsmål om hoveddøren tavst blive
    besvaret med et billede af stuen.
    """
    try:
        image_b64, _key, label = capture_from_camera(where)
        return image_b64, label
    except ValueError:
        raise
    except Exception as exc:
        if str(where or "").strip():
            raise
        logger.warning(
            "visual_memory: standardkamera fejlede (%s), falder tilbage til webcam", exc
        )
        return _capture_webcam(), "webcam"


def _capture_source() -> str:
    """Return 'ha_camera' or 'webcam' based on runtime config."""
    settings = load_settings()
    return str(settings.extra.get("visual_memory_source") or "webcam").strip()


def _ha_camera_entity() -> str:
    """Return HA camera entity_id from runtime config."""
    settings = load_settings()
    return str(settings.extra.get("visual_memory_ha_camera_entity") or "camera.camera_hub_g2hpro_9a57").strip()


def _capture_ha_camera(entity_id: str = "") -> str:
    """Fetch snapshot from Home Assistant camera and return as base64 JPEG string."""
    settings = load_settings()
    ha_url = str(settings.extra.get("home_assistant_url") or "").strip()
    ha_token = str(settings.extra.get("home_assistant_token") or "").strip()
    entity_id = str(entity_id or "").strip() or _ha_camera_entity()

    if not ha_url or not ha_token:
        raise RuntimeError("home_assistant_url eller home_assistant_token ikke konfigureret")

    # HA camera_proxy endpoint returns the live camera image directly
    url = f"{ha_url.rstrip('/')}/api/camera_proxy/{entity_id}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {ha_token}",
            "User-Agent": "Jarvis-VisualMemory/1.0",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        content_type = str(resp.headers.get("Content-Type") or "").lower()
        image_bytes = resp.read()

    if not image_bytes or len(image_bytes) < 1024:
        raise RuntimeError(
            f"HA kamera returnerede for lille payload ({len(image_bytes)} bytes)"
        )
    if content_type and not content_type.startswith("image/"):
        raise RuntimeError(
            f"HA kamera returnerede non-image content-type: {content_type}"
        )

    return base64.b64encode(image_bytes).decode("ascii")


def _capture_webcam(device_index: int = 0) -> str:
    """Capture one frame from webcam and return as base64 JPEG string."""
    import cv2  # type: ignore

    cap = cv2.VideoCapture(device_index)
    if not cap.isOpened():
        raise RuntimeError(f"Kan ikke åbne webcam /dev/video{device_index}")
    try:
        # Warm up: skip first few frames (webcam auto-exposure needs a moment)
        for _ in range(5):
            cap.read()
        ret, frame = cap.read()
        if not ret or frame is None:
            raise RuntimeError("Webcam returnerede ingen frame")
        _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
        return base64.b64encode(buf.tobytes()).decode("ascii")
    finally:
        cap.release()


# ---------------------------------------------------------------------------
# Internal: vision model call
# ---------------------------------------------------------------------------


def _describe_image(
    image_b64: str,
    *,
    model: str,
    provider: str,
    prompt: str | None = None,
    previous: dict[str, object] | None = None,
) -> str:
    """Send image to vision model and return description."""
    if provider == "ollama":
        return _describe_via_ollama(
            image_b64, model=model, prompt=prompt, previous=previous
        )
    if provider == "deepseek":
        from core.services.vision_backend import describe_via_deepseek

        if prompt is None:
            prompt = _build_prompt(previous=previous)
        return describe_via_deepseek(image_b64, model=model, prompt=prompt)
    raise RuntimeError(f"visual_memory: unsupported vision provider: {provider}")


def _previous_time_label(captured_at: str) -> str:
    try:
        dt = datetime.fromisoformat(captured_at.replace("Z", "+00:00"))
        minutes_ago = int((datetime.now(UTC) - dt.astimezone(UTC)).total_seconds() / 60)
    except Exception:
        return "tidligere"
    if minutes_ago < 2:
        return "lige før"
    if minutes_ago < 60:
        return f"for {minutes_ago} min siden"
    if minutes_ago < 1440:
        return f"for {minutes_ago // 60}t siden"
    return f"for {minutes_ago // 1440}d siden"


def _build_prompt(previous: dict[str, object] | None = None, prompt_index: int | None = None) -> str:
    """Assemble the full vision prompt: prefix + rotating focus + optional compare."""
    if prompt_index is None:
        prompt_index = int(time.time() // 3600) % len(_VISION_PROMPTS)
    focus = _VISION_PROMPTS[prompt_index % len(_VISION_PROMPTS)]
    parts = [_VISION_PROMPT_PREFIX, focus]
    if previous:
        prev_desc = str(previous.get("description") or "").strip()
        prev_at = str(previous.get("captured_at") or "")
        if prev_desc and prev_at:
            parts.append(_compare_suffix(prev_desc, _previous_time_label(prev_at)))
    # Append emotion-concept perception focus (Layer 2b live perception)
    try:
        from core.services.affect_modulation import compute_concept_perception_focus
        concept_focus = compute_concept_perception_focus()
        if concept_focus:
            parts.append(concept_focus)
    except Exception:
        pass
    return "\n\n".join(parts)


def _describe_via_ollama(
    image_b64: str,
    *,
    model: str,
    prompt: str | None = None,
    previous: dict[str, object] | None = None,
) -> str:
    """Call Ollama generate API with image payload."""
    if prompt is None:
        prompt = _build_prompt(previous=previous)
    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "images": [image_b64],
        "stream": False,
        "options": {
            "num_predict": 150,
            "temperature": 1.1,
            "seed": int(time.time()),  # unique seed → no cached repetition
        },
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{_ollama_base_url()}/api/generate",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=_VISION_TIMEOUT) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    # HOVEDBOGEN (målt 24/11-2026): dette kald gik kun til `observe` nedenfor,
    # som er en in-memory ring-buffer — den forsvandt ved genstart og efterlod
    # ingen række i `costs`. Samme fejlklasse som inner-llm-enrichment.
    try:
        from core.services.ollama_usage import bogfoer_ollama_kald

        _ind = int((data or {}).get("prompt_eval_count") or 0)
        _ud = int((data or {}).get("eval_count") or 0)
        _tot = max(0, _ind)
        _hit = max(
            0, min(int((data or {}).get("prompt_eval_cached_count") or 0), _tot)
        )
        bogfoer_ollama_kald(
            provider="ollama",
            model=model,
            input_tokens=_ind,
            output_tokens=_ud,
            cache_hit_tokens=_hit,
            cache_miss_tokens=_tot - _hit,
            lane="vision",
        )
    except Exception as _bog_exc:  # noqa: BLE001
        import logging as _logging

        _logging.getLogger(__name__).warning(
            "visual_memory: kunne ikke bogfoere ollama-kald: %s", _bog_exc
        )

    # SAMLET EGRESS: vision-model-kald udenom cost-ledger → rapportér (shadow, egress-frit).
    try:
        from core.services.central_llm_egress import observe as _egress_observe
        _egress_observe(lane="vision", provider="ollama", model=model,
                        purpose="extract", autonomous=True, source="visual_memory:describe")
    except Exception:
        pass
    text = str(data.get("response") or "").strip()
    if len(text) > _MAX_DESC_CHARS:
        # Klip ved en SAETNINGSGRAENSE — ikke blindt ved tegnet.
        #
        # Maalt 6/10-2026: 818 poster (30% af arkivet) var klippet midt i en
        # saetning, fordi `num_predict: 150` tillader ~450-600 tegn mens
        # graensen her er 300. Et halvt led LIGNER et indtryk — det har
        # laengde, og «…» laeses som stil — men det er et svar der aldrig
        # blev faerdigt, arkiveret som om det var en sansning.
        #
        # Maalt mod alle 818 foer aendringen: 0 ville blive tomme, 813 bliver
        # kortere men HELE. «…» betyder herefter praecis: her blev der klippet
        # midt i noget — et helt indtryk slutter uden.
        from core.services.sensory_archive import klip_ved_saetningsgraense
        hel = klip_ved_saetningsgraense(text, _MAX_DESC_CHARS)
        text = hel if hel else text[:_MAX_DESC_CHARS].rstrip() + "…"
    return text


# ---------------------------------------------------------------------------
# Internal: storage helpers
# ---------------------------------------------------------------------------


def _load_records() -> list[dict[str, object]]:
    payload = get_runtime_state_value(_STATE_KEY, default=[])
    if not isinstance(payload, list):
        return []
    return payload


def _prune_old_records() -> None:
    records = _load_records()
    cutoff = (datetime.now(UTC) - timedelta(days=_RETENTION_DAYS)).isoformat()
    kept = [r for r in records if str(r.get("captured_at") or "") >= cutoff]
    if len(kept) != len(records):
        set_runtime_state_value(_STATE_KEY, kept)


def _vision_model(*, force_config: bool = False) -> tuple[str, str]:
    """Return (model_name, provider) — den valgte model vinder over config.

    Har Bjørn valgt en syns-model i composeren, skal look_around kigge gennem de
    øjne han har valgt. Uden et aktivt valg — daemon-stien, hvor ingen tur kører
    — gælder runtime-config som før.

    Når force_config=True, springes den aktive visible model over — brug til
    sansningsværktøjer (look_around, natrutine) hvor thinking-modeller som
    deepseek-v4-flash lækker reasoning ind i impressionen. Se arkiv-tjek
    2/10-2026: dagens eneste visuelle sans var 100% prompt-lækage.

    KOBLET TIL 5/10-2026: `tick_visual_memory_daemon`, `look_around_now` og
    `build_visual_memory_surface` sender nu force_config=True. Indtil da var
    parameteren bygget men kaldt af ingen — og sansnings-vejen lånte derfor den
    valgte tur-models øjne. Den valgte model gælder stadig for læsning af
    billeder Bjørn selv sender (attachment_service); grænsen går mellem at LÆSE
    et billede nogen gav mig, og at PRODUCERE et sanseindtryk.
    """
    if not force_config:
        try:
            from core.services.vision_backend import (
                active_visible_target,
                model_can_see,
                resolve_vision_provider,
            )
            chosen_provider, chosen_model = active_visible_target()
            if chosen_model and model_can_see(chosen_model):
                return chosen_model, (chosen_provider or resolve_vision_provider(chosen_model))
        except Exception:
            pass

    settings = load_settings()
    model = str(settings.extra.get("vision_model_name") or "").strip()
    provider = str(settings.extra.get("vision_model_provider") or "").strip()
    if not model:
        # qwen2.5vl:7b — lokal vision model, dansk, bedre kvalitet end 3b
        # Kræver ~8.6 GiB RAM i Ollama-LXC'en — fungerer fra 12 GB opefter.
        # Fald-tilbage til qwen2.5vl:3b hvis RAM er knapt.
        # (gemma4:31b-cloud var tidligere default men cloud-timeouts > 45s)
        model = "qwen2.5vl:7b"
    if not provider:
        provider = "ollama"
    return model, provider


def _enabled() -> bool:
    settings = load_settings()
    return bool(settings.extra.get("layer_visual_memory_enabled", True))


def _archive_sensory(description: str, *, metadata: dict[str, object]) -> bool:
    """Mirror every visual memory into Sansernes Arkiv.

    Returnerer False når posten blev sprunget over som kvittering (fx «Intet
    mærkbart ændret.») — kalderen skal kunne sige at der ikke var noget nyt,
    i stedet for at bogføre et indtryk der ikke blev skrevet. Tavs ved fejl.
    """
    try:
        from core.services.sensory_archive import record_visual
        record = record_visual(description, metadata=dict(metadata))
        return not record.get("skipped")
    except Exception as exc:
        logger.debug("visual_memory: archive mirror failed: %s", exc)
        return False
