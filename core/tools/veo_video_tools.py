"""Veo videogenerering (text-to-video & image-to-video) med async job-lifecycle og videobudget-gate.

## Arkitektur og genbrug

- **Credentials & provider-routing**: genbruger ``provider_router.json``
  (provider ``gemini``) og ``core.auth.profiles.get_provider_credentials``.
  Ingen nøgler hardkodes, vises eller logges; nøglen sendes kun i HTTP-headeren
  ``x-goog-api-key`` (aldrig i URL-query).
- **Model-discovery**: kalder ``GET {base_url}/models`` (read-only, gratis) og
  konfiguration — ingen hårdkodede udfasede model-id'er. Hvis nøglen ikke har
  adgang til nogen Veo-modeller (målt 4/12-2026 på nuværende Gemini-nøgle:
  67 modeller, 0 Veo, direkte GET returnerer HTTP 404), returneres en ærlig
  blokeringsfejl FØR nogen budgetreservation oprettes.
- **Budget-gate**: ethvert betalt kald reserverer først atomisk gennem
  ``core.costing.video_budget.reserve_video_budget`` ($10 USD/md akkumulerende,
  Europe/Copenhagen, hard gate, ukendt pris blokeret, ingen auto top-up).
- **Async lifecycle**: persisteret i SQLite via ``core.services.veo_job_store``
  med job-id, provider ``operation_name``, bounded retries, cancel hvor
  understøttet og genoptagelse efter genstart.
- **Artifact-pipeline**: gemmer færdig MP4 i ``shared_dir() / memory/generated``
  via ``core.services.media_artifact`` (SHA-256, sidecar, ``register_generated_media``,
  ``published_files.note``, ``event_bus.publish("tool.veo_video_generated", ...)``).
"""
from __future__ import annotations

import base64
from datetime import datetime
import json
import logging
from pathlib import Path
import time
from typing import Any
import urllib.error
import urllib.parse
import urllib.request
from uuid import uuid4

from core.costing.video_budget import (
    get_video_budget_status,
    release_video_reservation,
    reserve_video_budget,
    settle_video_reservation,
)
from core.services.media_artifact import (
    EXT_MIME,
    note_media_on_turn,
    save_media_artifact,
    validate_authorized_media_path,
    visibility_warning,
)
from core.services import veo_job_store as job_store

logger = logging.getLogger(__name__)

_PROVIDER = "gemini"
_DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
_EVENT_KIND = "tool.veo_video_generated"
_USER_AGENT = "Jarvis-v2/veo-video"
_HTTP_TIMEOUT = 45
_DOWNLOAD_TIMEOUT = 120
_MAX_SUBMIT_RETRIES = 2

# Kendte per-sekund referencepriser (USD/sek) fra ai.google.dev/gemini-api/docs/pricing.
# Modeller/opløsninger der IKKE matcher en kendt post eller en runtime-konfigureret
# prisliste returnerer `None` og blokeres hårdt som ukendt pris — aldrig gættet.
_KNOWN_VEO_PRICING_PER_SECOND: dict[str, dict[str, float]] = {
    "veo-3.1-lite": {"720p": 0.05, "1080p": 0.08},
    "veo-3.1-fast": {"720p": 0.10, "1080p": 0.12, "4k": 0.30},
    "veo-3.1-generate": {"720p": 0.40, "1080p": 0.40, "4k": 0.60},
    "veo-3.0-fast": {"720p": 0.15, "1080p": 0.15},
    "veo-3.0-generate": {"720p": 0.40, "1080p": 0.40},
}

# Kendte kapacitetsprofiler pr. modelfamilie — antager IKKE at alle modeller kan alt.
_KNOWN_MODEL_CAPABILITIES: dict[str, dict[str, Any]] = {
    "veo-3.1-lite": {
        "text_to_video": True,
        "image_to_video": True,
        "supports_audio": True,
        "resolutions": ["720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16"],
        "durations_seconds": [4, 6, 8],
        "supports_cancel": True,
    },
    "veo-3.1-fast": {
        "text_to_video": True,
        "image_to_video": True,
        "supports_audio": True,
        "resolutions": ["720p", "1080p", "4k"],
        "aspect_ratios": ["16:9", "9:16"],
        "durations_seconds": [4, 6, 8],
        "supports_cancel": True,
    },
    "veo-3.1-generate": {
        "text_to_video": True,
        "image_to_video": True,
        "supports_audio": True,
        "resolutions": ["720p", "1080p", "4k"],
        "aspect_ratios": ["16:9", "9:16"],
        "durations_seconds": [4, 6, 8],
        "supports_cancel": True,
    },
    "veo-3.0-fast": {
        "text_to_video": True,
        "image_to_video": True,
        "supports_audio": True,
        "resolutions": ["720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16"],
        "durations_seconds": [4, 6, 8],
        "supports_cancel": True,
    },
    "veo-3.0-generate": {
        "text_to_video": True,
        "image_to_video": True,
        "supports_audio": True,
        "resolutions": ["720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16"],
        "durations_seconds": [4, 6, 8],
        "supports_cancel": True,
    },
}


def _gemini_router_config() -> dict[str, Any]:
    """Læs eksisterende Gemini-provider-entry fra ``provider_router.json``."""
    cfg_path: Path | None = None
    try:
        from core.runtime.paths import runtime_home
        cfg_path = runtime_home() / "config" / "provider_router.json"
    except Exception:
        cfg_path = Path.home() / ".jarvis-v2" / "config" / "provider_router.json"
    try:
        if cfg_path and cfg_path.is_file():
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            for p in data.get("providers") or []:
                if isinstance(p, dict) and str(p.get("provider") or "").strip().lower() == _PROVIDER:
                    return {
                        "provider": _PROVIDER,
                        "base_url": str(p.get("base_url") or _DEFAULT_BASE_URL).rstrip("/"),
                        "auth_profile": str(p.get("auth_profile") or _PROVIDER).strip() or _PROVIDER,
                        "auth_mode": str(p.get("auth_mode") or "api-key").strip(),
                        "enabled": bool(p.get("enabled", True)),
                    }
    except Exception as exc:
        logger.debug("veo_video: kunne ikke laese provider_router.json: %s", exc)
    return {
        "provider": _PROVIDER,
        "base_url": _DEFAULT_BASE_URL,
        "auth_profile": _PROVIDER,
        "auth_mode": "api-key",
        "enabled": True,
    }


def _gemini_credentials() -> tuple[str, str, str]:
    """Returnér ``(api_key, auth_profile, base_url)`` fra Jarvis' auth-lag."""
    router_cfg = _gemini_router_config()
    profile = router_cfg["auth_profile"]
    base_url = router_cfg["base_url"]

    try:
        from core.runtime.secrets import read_runtime_key
        override_profile = str(read_runtime_key("veo_auth_profile") or "").strip()
        if override_profile:
            profile = override_profile
    except Exception:  # valgfri override — fravaer er normal
        pass

    # Forbyd free-tier-kontoen `account2` hvis nogen forsøger at bruge den direkte.
    if profile == "account2":
        raise RuntimeError(
            "veo_auth_profile='account2' er forbudt (free-tier / ToS). Brug 'gemini' eller 'default'."
        )

    for candidate_profile in dict.fromkeys([profile, "gemini", "default"]):
        try:
            from core.auth.profiles import get_provider_credentials
            creds = get_provider_credentials(profile=candidate_profile, provider=_PROVIDER)
            key = str((creds or {}).get("api_key") or "").strip()
            if key:
                return key, candidate_profile, base_url
        except Exception as exc:
            logger.debug("veo_video: auth-profil %r ikke laest: %s", candidate_profile, exc)

    try:
        from core.runtime.secrets import read_runtime_key
        for kname in ("gemini_api_key", "google_api_key", "veo_api_key"):
            key = str(read_runtime_key(kname) or "").strip()
            if key:
                return key, f"runtime.json:{kname}", base_url
    except Exception:  # noegle mangler i runtime.json — kalder falder tilbage
        pass

    return "", profile, base_url


def _normalize_model_id(model: str) -> str:
    m = str(model or "").strip()
    if m.startswith("models/"):
        m = m[len("models/"):]
    return m


def _pricing_catalog() -> dict[str, dict[str, float]]:
    catalog = {k: dict(v) for k, v in _KNOWN_VEO_PRICING_PER_SECOND.items()}
    try:
        from core.runtime.secrets import read_runtime_key
        custom = read_runtime_key("veo_pricing_usd_per_second")
        if isinstance(custom, dict):
            for k, v in custom.items():
                if isinstance(v, dict):
                    catalog[str(k).strip().lower()] = {
                        str(rk).strip().lower(): float(rv)
                        for rk, rv in v.items()
                        if isinstance(rv, (int, float)) and float(rv) > 0
                    }
    except Exception:  # model-katalog utilgaengeligt — tomt katalog er gyldigt
        pass
    return catalog


def _match_family_key(model_id: str, table: dict[str, Any]) -> str | None:
    norm = _normalize_model_id(model_id).lower()
    if norm in table:
        return norm
    # Længste prefix-match først, så `veo-3.1-fast` matcher før `veo-3.1`.
    for key in sorted(table.keys(), key=len, reverse=True):
        if norm.startswith(key):
            return key
    return None


def model_capabilities(model_id: str, *, discovered_entry: dict[str, Any] | None = None) -> dict[str, Any]:
    """Returnér kendte kapabiliteter for modellen — antager ikke alt på ukendte modeller."""
    norm = _normalize_model_id(model_id)
    fam = _match_family_key(norm, _KNOWN_MODEL_CAPABILITIES)
    if fam:
        caps = dict(_KNOWN_MODEL_CAPABILITIES[fam])
    else:
        # Ukendt modelfamilie: konservativ profil (ingen antagelse om 4K eller audio).
        caps = {
            "text_to_video": True,
            "image_to_video": False,
            "supports_audio": False,
            "resolutions": ["720p"],
            "aspect_ratios": ["16:9", "9:16"],
            "durations_seconds": [4, 6, 8],
            "supports_cancel": False,
        }
    if isinstance(discovered_entry, dict):
        methods = discovered_entry.get("supportedGenerationMethods") or []
        caps["supported_methods"] = list(methods)
        caps["display_name"] = str(discovered_entry.get("displayName") or norm)
    caps["model"] = norm
    return caps


def estimate_veo_max_cost_usd(
    model_id: str,
    *,
    duration_seconds: int,
    resolution: str = "720p",
    generate_audio: bool = True,
) -> tuple[float | None, str]:
    """Beregn konservativ maksimalpris i USD, eller ``(None, reason)`` ved ukendt pris.

    Ukendt pris må ALDRIG antages gratis — budget-gaten blokerer ved ``None``.
    """
    norm = _normalize_model_id(model_id)
    res_key = str(resolution or "720p").strip().lower()
    catalog = _pricing_catalog()
    fam = _match_family_key(norm, catalog)
    if not fam:
        return None, f"ukendt prismodel for {norm!r} (ikke i pris-katalog)"
    rates = catalog.get(fam) or {}
    per_sec = rates.get(res_key)
    if per_sec is None or per_sec <= 0:
        return None, f"ukendt pris for {norm!r} ved opløsning {res_key!r}"
    dur = int(duration_seconds)
    if dur <= 0:
        return None, f"ugyldig varighed: {dur}"
    total = round(per_sec * dur, 6)
    basis = (
        f"{fam} @ {res_key} ({'audio' if generate_audio else 'no-audio'}): "
        f"${per_sec:.4f}/s x {dur}s = ${total:.4f} (konservativ maksimalpris)"
    )
    return total, basis


def _http_json(
    method: str,
    url: str,
    *,
    api_key: str,
    body: dict[str, Any] | None = None,
    timeout: int = _HTTP_TIMEOUT,
) -> dict[str, Any]:
    """Lav ét autentificeret JSON-HTTP-kald mod Gemini API. Kaster aldrig."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {
        "x-goog-api-key": api_key,
        "User-Agent": _USER_AGENT,
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            parsed = json.loads(raw) if raw.strip() else {}
            return {"ok": True, "status_code": int(resp.status), "data": parsed}
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")[:500]
        except Exception:  # fejl-body kun til diagnostik — aldrig blokerende
            pass
        return {
            "ok": False,
            "status_code": int(exc.code),
            "error": f"Gemini HTTP {exc.code}: {err_body}",
            "retryable": int(exc.code) in (429, 500, 502, 503, 504),
            "timeout": False,
        }
    except TimeoutError as exc:  # returneres som fejl til kalderen
        return {
            "ok": False,
            "status_code": 0,
            "error": f"Gemini request timeout: {exc}",
            "retryable": False,
            "timeout": True,
        }
    except urllib.error.URLError as exc:
        is_to = isinstance(exc.reason, TimeoutError) or "timed out" in str(exc).lower()
        return {
            "ok": False,
            "status_code": 0,
            "error": f"Gemini connection error: {exc}",
            "retryable": not is_to,
            "timeout": is_to,
        }
    except Exception as exc:  # returneres som fejl til kalderen
        return {
            "ok": False,
            "status_code": 0,
            "error": f"Gemini unexpected error: {exc}",
            "retryable": False,
            "timeout": False,
        }


def _http_download_bytes(url: str, *, api_key: str, timeout: int = _DOWNLOAD_TIMEOUT) -> tuple[bytes | None, str, str]:
    """Download videobytes med API-nøgle i header (aldrig logget)."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("https",):
        return None, "", f"afvist download-URL (kun https tilladt): {parsed.scheme!r}"
    req = urllib.request.Request(
        url,
        method="GET",
        headers={"x-goog-api-key": api_key, "User-Agent": _USER_AGENT},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = str(resp.headers.get("Content-Type") or "video/mp4").split(";", 1)[0].strip()
            return resp.read(), ctype, ""
    except urllib.error.HTTPError as exc:  # returneres som fejl til kalderen
        return None, "", f"video-download HTTP {exc.code}"
    except Exception as exc:  # returneres som fejl til kalderen
        return None, "", f"video-download fejlede: {exc}"


def discover_veo_models(*, timeout: int = 20) -> dict[str, Any]:
    """Afdæk faktisk tilgængelige Veo-modeller via ``GET /v1beta/models`` (gratis, read-only)."""
    try:
        key, profile, base_url = _gemini_credentials()
    except RuntimeError as exc:  # returneres som fejl til kalderen
        return {
            "provider": _PROVIDER,
            "available": False,
            "credential_present": False,
            "auth_profile": "",
            "base_url": _DEFAULT_BASE_URL,
            "models": [],
            "reason": str(exc),
        }

    if not key:
        return {
            "provider": _PROVIDER,
            "available": False,
            "credential_present": False,
            "auth_profile": profile,
            "base_url": base_url,
            "models": [],
            "reason": (
                "Ingen Gemini API-nøgle fundet i Jarvis' auth-lag (profil 'gemini'/'default')."
            ),
        }

    all_models: list[dict[str, Any]] = []
    page_token = ""
    for _ in range(5):
        url = f"{base_url}/models?pageSize=200"
        if page_token:
            url += "&pageToken=" + urllib.parse.quote(page_token)
        res = _http_json("GET", url, api_key=key, timeout=timeout)
        if not res.get("ok"):
            return {
                "provider": _PROVIDER,
                "available": False,
                "credential_present": True,
                "auth_profile": profile,
                "base_url": base_url,
                "models": [],
                "reason": str(res.get("error") or "kunne ikke hente model-liste"),
            }
        data = res.get("data") or {}
        all_models.extend(m for m in (data.get("models") or []) if isinstance(m, dict))
        page_token = str(data.get("nextPageToken") or "").strip()
        if not page_token:
            break

    veo_models: list[dict[str, Any]] = []
    for entry in all_models:
        name = str(entry.get("name") or "")
        display = str(entry.get("displayName") or "")
        methods = entry.get("supportedGenerationMethods") or []
        if (
            "veo" in name.lower()
            or "veo" in display.lower()
            or "predictLongRunning" in methods
        ):
            mid = _normalize_model_id(name)
            caps = model_capabilities(mid, discovered_entry=entry)
            price_720, price_basis = estimate_veo_max_cost_usd(
                mid, duration_seconds=4, resolution="720p", generate_audio=caps["supports_audio"]
            )
            veo_models.append({
                "id": mid,
                "name": name,
                "display_name": display or mid,
                "methods": list(methods),
                "capabilities": caps,
                "sample_4s_720p_max_usd": price_720,
                "pricing_basis": price_basis,
            })

    reason = ""
    if not veo_models:
        reason = (
            f"Gemini API-nøglen (auth-profil '{profile}') er gyldig og returnerede "
            f"{len(all_models)} modeller fra {base_url}/models, men 0 Veo-modeller. "
            "Veo kræver typisk en Gemini Developer API-nøgle på et projekt med aktiv "
            "betaling/Veo-adgang (eller Vertex AI)."
        )

    return {
        "provider": _PROVIDER,
        "available": bool(veo_models),
        "credential_present": True,
        "auth_profile": profile,
        "base_url": base_url,
        "total_api_models": len(all_models),
        "models": veo_models,
        "reason": reason or None,
    }


def _select_veo_model(
    requested_model: str | None,
    discovery: dict[str, Any],
) -> tuple[dict[str, Any] | None, str]:
    """Vælg model ud fra discovery/konfiguration — ingen hårdkodede udfasede id'er."""
    discovered = discovery.get("models") or []
    by_id = {m["id"]: m for m in discovered if isinstance(m, dict) and m.get("id")}

    wanted = _normalize_model_id(requested_model or "")
    if not wanted:
        try:
            from core.runtime.secrets import read_runtime_key
            wanted = _normalize_model_id(str(read_runtime_key("veo_default_model") or ""))
        except Exception:
            wanted = ""

    if not discovered:
        return None, str(discovery.get("reason") or "Ingen Veo-modeller tilgængelige via discovery.")

    if wanted:
        if wanted in by_id:
            return by_id[wanted], ""
        return None, (
            f"Veo-modellen {wanted!r} blev ikke fundet i discovery for den aktive Gemini-nøgle. "
            f"Tilgængelige modeller: {', '.join(sorted(by_id))}"
        )

    # Vælg billigste kendte tilgængelige Veo-model som standard.
    priced = [m for m in discovered if m.get("sample_4s_720p_max_usd") is not None]
    if priced:
        priced.sort(key=lambda m: float(m["sample_4s_720p_max_usd"]))
        return priced[0], ""
    return discovered[0], ""


def _build_predict_payload(
    *,
    prompt: str,
    reference_image_path: Path | None,
    duration_seconds: int,
    aspect_ratio: str,
    resolution: str,
    generate_audio: bool,
    caps: dict[str, Any],
) -> dict[str, Any]:
    instance: dict[str, Any] = {"prompt": prompt}
    if reference_image_path is not None:
        raw = reference_image_path.read_bytes()
        mime = EXT_MIME.get(reference_image_path.suffix.lower(), "image/png")
        instance["image"] = {
            "bytesBase64Encoded": base64.b64encode(raw).decode("ascii"),
            "mimeType": mime,
        }

    params: dict[str, Any] = {
        "aspectRatio": aspect_ratio,
        "durationSeconds": int(duration_seconds),
        "resolution": resolution,
    }
    if caps.get("supports_audio"):
        params["generateAudio"] = bool(generate_audio)

    return {"instances": [instance], "parameters": params}


def submit_veo_video_job(
    *,
    prompt: str,
    reference_image: str | None = None,
    model: str | None = None,
    duration_seconds: int = 4,
    aspect_ratio: str = "16:9",
    resolution: str = "720p",
    generate_audio: bool = True,
    idempotency_key: str | None = None,
    max_retries: int = _MAX_SUBMIT_RETRIES,
    session_id: str = "",
    run_id: str = "",
    user_id: str = "",
    extra_allowed_ref_roots: list[Path] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Start et asynkront Veo-videojob efter discovery, kapacitetstjek og atomisk budgetreservation."""
    clean_prompt = str(prompt or "").strip()
    if not clean_prompt:
        return {"status": "error", "text": "prompt er tom"}

    idem = str(idempotency_key or "").strip() or f"veo-req-{uuid4().hex[:16]}"
    existing_job = job_store.get_job_by_idempotency_key(idem)
    if existing_job is not None:
        return {
            "status": "ok",
            "idempotent_replay": True,
            "job": existing_job,
            "job_id": existing_job["job_id"],
            "text": (
                f"Eksisterende Veo-job {existing_job['job_id']} genbrugt (idempotency_key={idem}, "
                f"status={existing_job['status']})."
            ),
        }

    # Validér evt. referencebillede FØR discovery/reservation (ingen SSRF eller vilkårlig filadgang).
    ref_path: Path | None = None
    if reference_image and str(reference_image).strip():
        ref_path, ref_err = validate_authorized_media_path(
            str(reference_image),
            allowed_media_prefix="image/",
            extra_allowed_roots=extra_allowed_ref_roots,
        )
        if ref_path is None:
            return {"status": "error", "text": f"reference_image afvist: {ref_err}"}

    discovery = discover_veo_models()
    chosen, sel_err = _select_veo_model(model, discovery)
    if chosen is None:
        return {
            "status": "error",
            "blocked": True,
            "reason": "veo_model_unavailable",
            "discovery": discovery,
            "text": sel_err,
        }

    model_id = str(chosen["id"])
    caps = chosen.get("capabilities") or model_capabilities(model_id)

    # Kontrollér modellens kapabiliteter — antag aldrig at alle modeller kan alt.
    if ref_path is not None and not caps.get("image_to_video"):
        return {
            "status": "error",
            "text": f"Modellen {model_id!r} understøtter ikke image-to-video.",
        }
    if generate_audio and not caps.get("supports_audio"):
        return {
            "status": "error",
            "text": f"Modellen {model_id!r} understøtter ikke lydgenerering (sæt generate_audio=false).",
        }
    res_norm = str(resolution or "720p").strip().lower()
    allowed_res = [r.lower() for r in (caps.get("resolutions") or ["720p"])]
    if res_norm not in allowed_res:
        return {
            "status": "error",
            "text": f"Opløsning {resolution!r} understøttes ikke af {model_id!r} (tilladt: {', '.join(allowed_res)}).",
        }
    ar_norm = str(aspect_ratio or "16:9").strip()
    allowed_ar = list(caps.get("aspect_ratios") or ["16:9", "9:16"])
    if ar_norm not in allowed_ar:
        return {
            "status": "error",
            "text": f"Aspect ratio {ar_norm!r} understøttes ikke af {model_id!r} (tilladt: {', '.join(allowed_ar)}).",
        }
    try:
        dur_int = int(duration_seconds)
    except Exception:  # ugyldig varighed returneres som fejl
        return {"status": "error", "text": f"ugyldig duration_seconds: {duration_seconds!r}"}
    allowed_dur = list(caps.get("durations_seconds") or [4, 6, 8])
    if dur_int not in allowed_dur:
        return {
            "status": "error",
            "text": f"Varighed {dur_int}s understøttes ikke af {model_id!r} (tilladt: {allowed_dur}).",
        }

    max_cost, pricing_basis = estimate_veo_max_cost_usd(
        model_id,
        duration_seconds=dur_int,
        resolution=res_norm,
        generate_audio=bool(generate_audio),
    )

    job_id = f"veo-{uuid4().hex[:12]}"
    # ATOMISK BUDGETRESERVATION FØR BETALT PROVIDER-KALD!
    reservation = reserve_video_budget(
        job_id=job_id,
        provider=_PROVIDER,
        model=model_id,
        estimated_max_usd=max_cost,
        pricing_basis=pricing_basis,
        idempotency_key=idem,
        scope="video",
        funding_source="earmarked_budget",
        run_id=run_id,
        user_id=user_id,
        now=now,
    )
    if not reservation.get("allowed"):
        return {
            "status": "error",
            "blocked": True,
            "reason": str(reservation.get("reason") or "budget_blocked"),
            "budget": reservation,
            "text": str(reservation.get("text") or "Videobudget-gate afviste kaldet."),
        }

    reservation_id = str(reservation["reservation_id"])
    kind = "image_to_video" if ref_path is not None else "text_to_video"
    job = job_store.create_job(
        job_id=job_id,
        idempotency_key=idem,
        reservation_id=reservation_id,
        kind=kind,
        prompt=clean_prompt,
        model=model_id,
        duration_seconds=dur_int,
        aspect_ratio=ar_norm,
        resolution=res_norm,
        generate_audio=bool(generate_audio),
        status="reserved",
        max_retries=max(0, min(int(max_retries), 3)),
        funding_source="earmarked_budget",
        estimated_max_usd=max_cost,
        reference_image_path=str(ref_path) if ref_path else "",
        provider=_PROVIDER,
        session_id=session_id,
        run_id=run_id,
        user_id=user_id,
    )

    key, _prof, base_url = _gemini_credentials()
    if not key:
        release_video_reservation(
            reservation_id,
            documented_unbilled=True,
            provider_status="pre_call_failed",
            reason="Gemini-nøgle forsvandt før afsendelse",
            now=now,
        )
        job = job_store.update_job(
            job_id, status="failed", error_message="Manglende Gemini API-nøgle før afsendelse", mark_completed=True
        ) or job
        return {"status": "error", "job": job, "job_id": job_id, "text": job["error_message"]}

    payload = _build_predict_payload(
        prompt=clean_prompt,
        reference_image_path=ref_path,
        duration_seconds=dur_int,
        aspect_ratio=ar_norm,
        resolution=res_norm,
        generate_audio=bool(generate_audio),
        caps=caps,
    )
    url = f"{base_url}/models/{urllib.parse.quote(model_id, safe='')}:predictLongRunning"

    attempts = max(1, job["max_retries"] + 1)
    last_res: dict[str, Any] = {}
    for attempt in range(attempts):
        if attempt > 0:
            job_store.update_job(job_id, retry_count=attempt)
            time.sleep(min(0.5 * attempt, 2.0))
        last_res = _http_json("POST", url, api_key=key, body=payload)
        if last_res.get("ok"):
            data = last_res.get("data") or {}
            op_name = str(data.get("name") or "").strip()
            if not op_name:
                # Tvetydigt 200-svar uden operation_name -> hold reservation i unknown_pending!
                release_video_reservation(
                    reservation_id,
                    documented_unbilled=False,
                    provider_status="ambiguous_response",
                    reason="Provider returnerede 200 uden operation name",
                    now=now,
                )
                job = job_store.update_job(
                    job_id,
                    status="unknown_status",
                    error_message="Provider svarede 200 uden operation_name — reservation fastholdt.",
                    provider_payload=data,
                ) or job
                return {"status": "error", "job": job, "job_id": job_id, "text": job["error_message"]}

            job = job_store.update_job(
                job_id,
                status="submitted",
                operation_name=op_name,
                provider_payload=data,
            ) or job
            return {
                "status": "ok",
                "job": job,
                "job_id": job_id,
                "operation_name": op_name,
                "reservation_id": reservation_id,
                "estimated_max_usd": max_cost,
                "available_usd": reservation.get("available_usd"),
                "text": (
                    f"Veo videojob {job_id} startet ({model_id}, {dur_int}s {res_norm} {ar_norm}, "
                    f"reserveret maks ${max_cost:.4f}). Brug veo_video_status(job_id='{job_id}') "
                    "for status og resultat."
                ),
            }

        code = int(last_res.get("status_code") or 0)
        if last_res.get("timeout"):
            # Timeout efter afsendelse: vi ved IKKE om Google startede jobbet -> HOLD reservation!
            release_video_reservation(
                reservation_id,
                documented_unbilled=False,
                provider_status="submit_timeout_unknown",
                reason=str(last_res.get("error") or "Timeout under submit"),
                now=now,
            )
            job = job_store.update_job(
                job_id,
                status="unknown_status",
                error_message=f"Timeout under afsendelse ({last_res.get('error')}) — reservation fastholdes indtil afklaring.",
            ) or job
            return {"status": "error", "job": job, "job_id": job_id, "text": job["error_message"]}

        if 400 <= code < 500 and code != 429:
            pstat = "model_not_found" if code == 404 else "rejected_4xx"
            release_video_reservation(
                reservation_id,
                documented_unbilled=True,
                provider_status=pstat,
                reason=str(last_res.get("error") or f"HTTP {code}"),
                now=now,
            )
            job = job_store.update_job(
                job_id,
                status="failed",
                error_message=str(last_res.get("error") or f"HTTP {code}"),
                mark_completed=True,
            ) or job
            return {"status": "error", "job": job, "job_id": job_id, "text": job["error_message"]}

        if not last_res.get("retryable"):
            break

    # Bounded retries opbrugt ved 5xx/netværksfejl: ukendt om sidste kald gik igennem hvis 5xx.
    final_code = int(last_res.get("status_code") or 0)
    is_documented_pre_call = final_code == 0 and not last_res.get("timeout")
    release_video_reservation(
        reservation_id,
        documented_unbilled=is_documented_pre_call,
        provider_status="pre_call_failed" if is_documented_pre_call else f"http_{final_code}_unknown",
        reason=str(last_res.get("error") or "Bounded retries opbrugt"),
        now=now,
    )
    final_status = "failed" if is_documented_pre_call else "unknown_status"
    job = job_store.update_job(
        job_id,
        status=final_status,
        error_message=str(last_res.get("error") or "Bounded retries opbrugt"),
        mark_completed=is_documented_pre_call,
    ) or job
    return {"status": "error", "job": job, "job_id": job_id, "text": job["error_message"]}


def _extract_video_output(op_data: dict[str, Any]) -> tuple[bytes | None, str, str]:
    """Udtræk (raw_bytes_or_none, download_uri, mime_type) fra et færdigt LRO-svar."""
    resp = op_data.get("response") if isinstance(op_data.get("response"), dict) else {}

    # Format 1: generateVideoResponse.generatedSamples[0].video.{uri|bytesBase64Encoded}
    gvr = resp.get("generateVideoResponse") if isinstance(resp.get("generateVideoResponse"), dict) else {}
    samples = gvr.get("generatedSamples") or resp.get("generatedSamples") or resp.get("videos") or []
    for item in samples:
        if not isinstance(item, dict):
            continue
        vid = item.get("video") if isinstance(item.get("video"), dict) else item
        mime = str(vid.get("mimeType") or "video/mp4")
        b64 = str(vid.get("bytesBase64Encoded") or "").strip()
        if b64:
            return base64.b64decode(b64), "", mime
        uri = str(vid.get("uri") or vid.get("downloadUri") or "").strip()
        if uri:
            return None, uri, mime
    return None, "", "video/mp4"


def poll_veo_video_job(
    job_id: str,
    *,
    save_dir: Path | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Hent aktuel status for et persisteret Veo-job (genoptager også efter genstart)."""
    job = job_store.get_job(job_id)
    if job is None:
        return {"status": "error", "text": f"Ukendt Veo job_id: {job_id}"}

    if job["status"] in job_store.TERMINAL_JOB_STATUSES:
        return {
            "status": "ok",
            "job": job,
            "job_id": job_id,
            "text": f"Veo-job {job_id} er i sluttillstand '{job['status']}'.",
        }

    op_name = str(job.get("operation_name") or "").strip()
    if not op_name:
        return {
            "status": "ok",
            "job": job,
            "job_id": job_id,
            "text": f"Veo-job {job_id} har intet provider operation_name (status={job['status']}).",
        }

    key, _prof, base_url = _gemini_credentials()
    if not key:
        return {"status": "error", "job": job, "job_id": job_id, "text": "Manglende Gemini API-nøgle ved status-opslag."}

    op_rel = op_name.lstrip("/")
    url = f"{base_url}/{op_rel}"
    res = _http_json("GET", url, api_key=key)
    if not res.get("ok"):
        return {
            "status": "error",
            "job": job,
            "job_id": job_id,
            "text": f"Status-opslag for {job_id} fejlede midlertidigt: {res.get('error')}",
        }

    op_data = res.get("data") or {}
    if not bool(op_data.get("done")):
        job = job_store.update_job(job_id, status="running", provider_payload=op_data) or job
        return {
            "status": "ok",
            "done": False,
            "job": job,
            "job_id": job_id,
            "text": f"Veo-job {job_id} kører stadig (operation={op_name}).",
        }

    # Operationen er færdig — tjek først om provider returnerede en fejl.
    if isinstance(op_data.get("error"), dict) and op_data["error"]:
        err_obj = op_data["error"]
        err_msg = str(err_obj.get("message") or json.dumps(err_obj)[:300])
        err_code = int(err_obj.get("code") or 0)
        # Google fakturerer ikke fejlede/blokerede genereringer når fejl er eksplicit
        # 4xx/safety/invalid; ved ukendt intern fejl fastholdes reservation indtil afklaring.
        documented_unbilled = err_code in (3, 7, 9, 400, 403, 404) or "safety" in err_msg.lower()
        pstat = "safety_blocked_unbilled" if "safety" in err_msg.lower() else (
            "failed_unbilled" if documented_unbilled else "failed_unknown_billing"
        )
        if job.get("reservation_id"):
            release_video_reservation(
                job["reservation_id"],
                documented_unbilled=documented_unbilled,
                provider_status=pstat,
                reason=err_msg,
                now=now,
            )
        job = job_store.update_job(
            job_id,
            status="failed",
            error_message=err_msg,
            provider_payload=op_data,
            mark_completed=True,
        ) or job
        return {
            "status": "error",
            "done": True,
            "job": job,
            "job_id": job_id,
            "text": f"Veo-job {job_id} fejlede: {err_msg}",
        }

    # Færdig med videoresultat — hent og gem artifact.
    raw_bytes, download_uri, mime = _extract_video_output(op_data)
    if raw_bytes is None and download_uri:
        job_store.update_job(job_id, status="downloading", provider_payload=op_data)
        raw_bytes, dl_mime, dl_err = _http_download_bytes(download_uri, api_key=key)
        if dl_err or not raw_bytes:
            # Videoen blev genereret hos provider, men download fejlede — hold reservation!
            return {
                "status": "error",
                "done": False,
                "job": job_store.get_job(job_id) or job,
                "job_id": job_id,
                "text": f"Veo-job {job_id} er færdigt hos provider, men download fejlede ({dl_err}); kør veo_video_status igen.",
            }
        mime = dl_mime or mime

    if not raw_bytes:
        # Færdig uden video (fx safety-filtered output uden billed-bytes).
        if job.get("reservation_id"):
            release_video_reservation(
                job["reservation_id"],
                documented_unbilled=True,
                provider_status="safety_blocked_unbilled",
                reason="Operation done uden videooutput",
                now=now,
            )
        job = job_store.update_job(
            job_id,
            status="failed",
            error_message="Veo returnerede done=true uden noget videooutput.",
            provider_payload=op_data,
            mark_completed=True,
        ) or job
        return {"status": "error", "done": True, "job": job, "job_id": job_id, "text": job["error_message"]}

    # Beregn verificeret forbrug: brug eksplicit provider-beløb hvis tilgængeligt,
    # ellers den verificerede pris for den leverede varighed (højst reserveret beløb).
    verified_cost = float(job.get("estimated_max_usd") or 0.0)
    resp_obj = op_data.get("response") if isinstance(op_data.get("response"), dict) else {}
    if isinstance(resp_obj.get("billedCostUsd"), (int, float)):
        verified_cost = float(resp_obj["billedCostUsd"])

    saved = save_media_artifact(
        raw_bytes,
        prompt=job["prompt"],
        gen_id=job_id,
        provider=_PROVIDER,
        model=job["model"],
        mime_type=mime or "video/mp4",
        funding_source=job["funding_source"],
        cost_usd=verified_cost,
        job_id=job_id,
        duration_seconds=float(job["duration_seconds"]),
        save_dir=save_dir,
        extra={
            "kind": job["kind"],
            "aspect_ratio": job["aspect_ratio"],
            "resolution": job["resolution"],
            "generate_audio": job["generate_audio"],
            "operation_name": op_name,
            "reservation_id": job["reservation_id"],
        },
        session_id=job["session_id"] or None,
    )
    if saved.get("status") != "ok":
        return {"status": "error", "job": job, "job_id": job_id, "text": saved.get("text", "kunne ikke gemme video")}

    if job.get("reservation_id"):
        settle_video_reservation(
            job["reservation_id"],
            actual_cost_usd=verified_cost,
            provider_status="succeeded",
            note=f"Veo video leveret ({saved['bytes']} bytes, sha256={saved['sha256'][:12]})",
            now=now,
        )

    job = job_store.update_job(
        job_id,
        status="completed",
        actual_cost_usd=verified_cost,
        artifact_path=saved["path"],
        attachment_id=saved["attachment_id"],
        sha256=saved["sha256"],
        bytes_size=saved["bytes"],
        mime_type=saved["mime_type"],
        provider_payload=op_data,
        mark_completed=True,
    ) or job

    try:
        from core.eventbus.bus import event_bus
        event_bus.publish(
            _EVENT_KIND,
            {
                "job_id": job_id,
                "provider": _PROVIDER,
                "model": job["model"],
                "path": saved["path"],
                "bytes": saved["bytes"],
                "sha256": saved["sha256"],
                "duration_seconds": job["duration_seconds"],
                "cost_usd": verified_cost,
            },
        )
    except Exception as exc:
        logger.debug("veo_video: event ikke udsendt: %s", exc)

    return {
        "status": "ok",
        "done": True,
        "job": job,
        "job_id": job_id,
        "path": saved["path"],
        "bytes": saved["bytes"],
        "sha256": saved["sha256"],
        "media_type": saved["mime_type"],
        "attachment_id": saved["attachment_id"],
        "cost_usd": verified_cost,
        "text": (
            f"Veo video færdig ({saved['bytes']} bytes, {saved['mime_type']}, "
            f"${verified_cost:.4f}) gemt i {saved['path']}"
        ),
    }


def resume_pending_veo_jobs(*, save_dir: Path | None = None, now: datetime | None = None) -> list[dict[str, Any]]:
    """Genoptag alle ikke-terminale Veo-jobs fra SQLite efter en genstart."""
    results: list[dict[str, Any]] = []
    for job in job_store.list_resumable_jobs():
        results.append(poll_veo_video_job(job["job_id"], save_dir=save_dir, now=now))
    return results


def cancel_veo_video_job(job_id: str, *, now: datetime | None = None) -> dict[str, Any]:
    """Annullér et aktivt Veo-job hvor modellen/provideren understøtter det."""
    job = job_store.get_job(job_id)
    if job is None:
        return {"status": "error", "text": f"Ukendt Veo job_id: {job_id}"}
    if job["status"] in job_store.TERMINAL_JOB_STATUSES:
        return {
            "status": "error",
            "job": job,
            "text": f"Veo-job {job_id} kan ikke annulleres (allerede i tilstand '{job['status']}').",
        }

    caps = model_capabilities(job["model"])
    if not caps.get("supports_cancel"):
        return {
            "status": "error",
            "job": job,
            "text": f"Modellen {job['model']!r} erklærer ikke understøttelse for annullering.",
        }

    op_name = str(job.get("operation_name") or "").strip()
    if not op_name:
        if job.get("reservation_id"):
            release_video_reservation(
                job["reservation_id"],
                documented_unbilled=True,
                provider_status="pre_call_aborted",
                reason="Annulleret før afsendelse til provider",
                now=now,
            )
        job = job_store.update_job(job_id, status="cancelled", mark_completed=True) or job
        return {
            "status": "ok",
            "job": job,
            "job_id": job_id,
            "reservation_released": True,
            "text": f"Veo-job {job_id} annulleret før afsendelse; reservation frigivet.",
        }

    key, _prof, base_url = _gemini_credentials()
    if not key:
        return {"status": "error", "job": job, "text": "Manglende Gemini API-nøgle ved annullering."}

    url = f"{base_url}/{op_name.lstrip('/')}:cancel"
    res = _http_json("POST", url, api_key=key, body={})
    if not res.get("ok"):
        return {
            "status": "error",
            "job": job,
            "text": f"Provider afviste annullering af {job_id}: {res.get('error')}",
        }

    data = res.get("data") or {}
    # Frigiv KUN reservation hvis provider eksplicit bekræfter ubetalt annullering;
    # ellers holdes reservationen i unknown_pending indtil verificering.
    confirmed_unbilled = bool(data.get("unbilled", False)) or str(data.get("billingStatus") or "").upper() == "UNBILLED"
    rel = {"released": False}
    if job.get("reservation_id"):
        rel = release_video_reservation(
            job["reservation_id"],
            documented_unbilled=confirmed_unbilled,
            provider_status="cancelled_unbilled" if confirmed_unbilled else "cancelled_billing_unknown",
            reason="Bruger-annulleret Veo-job",
            now=now,
        )
    job = job_store.update_job(
        job_id,
        status="cancelled",
        provider_payload=data,
        mark_completed=True,
    ) or job
    return {
        "status": "ok",
        "job": job,
        "job_id": job_id,
        "reservation_released": bool(rel.get("released")),
        "text": (
            f"Veo-job {job_id} annulleret. "
            + (
                "Reservation frigivet (bekræftet ubetalt)."
                if rel.get("released")
                else "Reservation fastholdt i unknown_pending indtil provider-fakturering er afklaret."
            )
        ),
    }


# ---------------------------------------------------------------------------
# Tool executors
# ---------------------------------------------------------------------------


def _exec_veo_video_generate(args: dict[str, Any]) -> dict[str, Any]:
    prompt = str(args.get("prompt") or "").strip()
    if not prompt:
        return {"status": "error", "text": "prompt required"}
    session_id = ""
    try:
        from core.services.session_context_resolve import aktiv_session_id
        session_id = str(aktiv_session_id("") or "")
    except Exception:  # session-id er valgfrit — tom er gyldig
        pass

    res = submit_veo_video_job(
        prompt=prompt,
        reference_image=args.get("reference_image") or args.get("image_path"),
        model=args.get("model"),
        duration_seconds=int(args.get("duration_seconds") or 4),
        aspect_ratio=str(args.get("aspect_ratio") or "16:9"),
        resolution=str(args.get("resolution") or "720p"),
        generate_audio=bool(args.get("generate_audio", True)),
        idempotency_key=args.get("idempotency_key"),
        session_id=session_id,
        run_id=str(args.get("_runtime_run_id") or ""),
    )
    if res.get("status") != "ok":
        return res

    # Valgfri kort ventetid hvis kalderen ønsker det (standard: asynkron straks-retur).
    wait_seconds = max(0, min(int(args.get("wait_seconds") or 0), 120))
    if wait_seconds > 0 and not res.get("idempotent_replay"):
        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            polled = poll_veo_video_job(res["job_id"])
            if polled.get("done"):
                if polled.get("status") == "ok":
                    attached = note_media_on_turn(args, [polled])
                    polled["text"] = str(polled.get("text") or "") + visibility_warning(
                        attached, 1, noun="video"
                    )
                return polled
            time.sleep(min(3.0, max(0.2, deadline - time.monotonic())))
    return res


def _exec_veo_video_status(args: dict[str, Any]) -> dict[str, Any]:
    job_id = str(args.get("job_id") or "").strip()
    if not job_id:
        jobs = job_store.list_jobs(limit=int(args.get("limit") or 10))
        return {
            "status": "ok",
            "jobs": jobs,
            "text": f"{len(jobs)} seneste Veo-videojob(s) fundet.",
        }
    polled = poll_veo_video_job(job_id)
    if polled.get("status") == "ok" and polled.get("done") and polled.get("path"):
        attached = note_media_on_turn(args, [polled])
        polled["text"] = str(polled.get("text") or "") + visibility_warning(
            attached, 1, noun="video"
        )
    return polled


def _exec_veo_video_cancel(args: dict[str, Any]) -> dict[str, Any]:
    job_id = str(args.get("job_id") or "").strip()
    if not job_id:
        return {"status": "error", "text": "job_id required"}
    return cancel_veo_video_job(job_id)


def _exec_video_budget_status(args: dict[str, Any]) -> dict[str, Any]:
    budget = get_video_budget_status(limit=int(args.get("limit") or 10))
    include_discovery = bool(args.get("include_discovery", False))
    veo_disc = discover_veo_models() if include_discovery else None
    text = (
        f"Videobudget ({budget['current_month']}, {budget['timezone']}): "
        f"disponibelt ${budget['available_usd']:.2f} "
        f"(samlet tildelt ${budget['total_granted_usd']:.2f}, "
        f"overført ${budget['carryover_usd']:.2f}, "
        f"reserveret ${budget['reserved_usd']:.2f}, "
        f"afregnet ${budget['settled_usd']:.2f}). "
        f"Næste tildeling: ${budget['monthly_allowance_usd']:.2f} ({budget['next_grant_month']})."
    )
    out: dict[str, Any] = {"status": "ok", "budget": budget, "text": text}
    if veo_disc is not None:
        out["veo_discovery"] = veo_disc
    return out


VEO_VIDEO_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "veo_video_generate",
            "description": (
                "Start an asynchronous Veo video generation job (text-to-video or image-to-video) "
                "via Jarvis's Gemini provider route. Performs live model discovery, checks model "
                "capabilities, and atomically reserves conservative max cost against the earmarked "
                "$10/month accumulating video budget BEFORE any paid API call. Blocks on unknown "
                "price, insufficient budget, or unavailable Veo models. Returns a persistent job_id."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "prompt": {"type": "string", "description": "Video generation prompt."},
                    "reference_image": {
                        "type": "string",
                        "description": "Optional authorized local image path for image-to-video.",
                    },
                    "model": {
                        "type": "string",
                        "description": "Optional Veo model ID from discovery. Omit to auto-select cheapest available.",
                    },
                    "duration_seconds": {
                        "type": "integer",
                        "description": "Video duration in seconds (model-dependent, typically 4, 6, or 8). Default 4.",
                    },
                    "aspect_ratio": {
                        "type": "string",
                        "description": "Aspect ratio: 16:9 | 9:16. Default 16:9.",
                    },
                    "resolution": {
                        "type": "string",
                        "description": "Resolution: 720p | 1080p | 4k (model-dependent). Default 720p.",
                    },
                    "generate_audio": {
                        "type": "boolean",
                        "description": "Whether to generate native audio where the model supports it. Default true.",
                    },
                    "idempotency_key": {
                        "type": "string",
                        "description": "Optional idempotency key to prevent duplicate reservations on retry.",
                    },
                    "wait_seconds": {
                        "type": "integer",
                        "description": "Optional bounded seconds to poll before returning (0-120). Default 0 (async).",
                    },
                },
                "required": ["prompt"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "veo_video_status",
            "description": (
                "Poll or resume an asynchronous Veo video job by job_id (survives restarts), "
                "download and register the finished MP4 artifact, and settle the video budget "
                "reservation. Omit job_id to list recent Veo jobs."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "job_id": {"type": "string", "description": "Persistent Veo job_id to inspect/poll."},
                    "limit": {"type": "integer", "description": "When listing jobs, max rows (default 10)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "veo_video_cancel",
            "description": (
                "Cancel an active Veo video job where supported. Releases the budget reservation "
                "only if the provider confirms unbilled cancellation; otherwise holds it in "
                "unknown_pending until verified."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "job_id": {"type": "string", "description": "Persistent Veo job_id to cancel."},
                },
                "required": ["job_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "video_budget_status",
            "description": (
                "Inspect Jarvis's earmarked $10/month accumulating video budget (Europe/Copenhagen), "
                "including monthly grant, carryover, reserved, settled, available balance, next grant, "
                "and optional live Veo capability discovery."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "include_discovery": {
                        "type": "boolean",
                        "description": "Also run read-only live Veo model discovery against the Gemini API.",
                    },
                    "limit": {"type": "integer", "description": "Max recent reservations to include (default 10)."},
                },
            },
        },
    },
]
