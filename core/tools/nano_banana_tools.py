"""Nano Banana billedgenerering og -redigering via eksisterende AGY CLI (inkluderet abonnement).

## Målt adgangsvej (4/12-2026)

Verificeret live mod ``/home/bs/.local/bin/agy`` (1.5.23):
- ``agy -p "<prompt>" --output-format stream-json --mode accept-edits --settings ...``
  kører non-interaktivt uden brugerprompt, kalder AGY's indbyggede
  ``image-generator``-subagent (``generate_image`` / Nano Banana), og gemmer
  færdige 1024×1024-billeder på disken under
  ``~/.gemini/antigravity-cli/brain/<conversation_id>/``.
- Både text-to-image og image-to-image/redigering med referencebillede er
  verificeret live over denne officielle CLI-rute (inkluderet i abonnementet,
  $0,00 ekstra API-udgift).

## Kontrakt (genbruger ``openrouter_image_tools.py``-mønsteret)

- Samme fejlmodel: kaster aldrig; fejl returneres som ``{"status": "error", "text": ...}``.
- Samme artifact-pipeline via ``core.services.media_artifact``: gemmes i
  ``shared_dir() / memory/generated`` med SHA-256, dimensioner, sidecar-JSON,
  ``register_generated_media`` og ``published_files.note``.
- Samme eventbus-kontrakt: to-arg ``event_bus.publish(_EVENT_KIND, payload)``
  under den tilladte familie ``tool``.
- Ingen betalt fallback: hvis AGY CLI mangler eller fejler, returneres en
  ærlig fejl. Videobudgettet må ALDRIG røres til billeder.
- Referencebilleder valideres gennem ``validate_authorized_media_path`` (ingen
  vilkårlig filadgang, path traversal, SSRF eller credential-lækage).
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any
from uuid import uuid4

from core.services.agent_cli_agy import _ALLOW_SHELL, AgyOutputError, parse_stream
from core.services.media_artifact import (
    EXT_MIME,
    detect_image_info,
    note_media_on_turn,
    save_media_artifact,
    validate_authorized_media_path,
    visibility_warning,
)

logger = logging.getLogger(__name__)

_PROVIDER = "agy-cli"
_FUNDING_SOURCE = "included_subscription"
_EVENT_KIND = "tool.nano_banana_generated"
_DEFAULT_TIMEOUT = 180
_VALID_ASPECT_RATIOS = frozenset({
    "1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "21:9", "4:5", "5:4",
})
_VALID_RESOLUTIONS = frozenset({"512", "1K", "2K", "4K"})


def agy_executable() -> str | None:
    """Find AGY CLI eksekverbar via config, PATH eller standardsti."""
    try:
        from core.runtime.secrets import read_runtime_key
        configured = str(read_runtime_key("agy_cli_executable") or "").strip()
        if configured and Path(configured).is_file():
            return configured
    except Exception:  # konfigurationsnoegle mangler — PATH-soegning er fallback
        pass
    found = shutil.which("agy")
    if found:
        return found
    fallback = Path.home() / ".local" / "bin" / "agy"
    if fallback.is_file():
        return str(fallback)
    return None


def _default_agy_model() -> str:
    """Læs valgfri konfigureret AGY CLI-model (ingen hårdkodede udfasede id'er)."""
    try:
        from core.runtime.secrets import read_runtime_key
        raw = str(read_runtime_key("nano_banana_agy_model") or "").strip()
        if raw:
            return raw
    except Exception:  # model-override mangler — default er gyldig
        pass
    return ""


def discover_agy_capabilities(*, timeout: int = 15) -> dict[str, Any]:
    """Afdæk AGY CLI-tilgængelighed og aktuelle modeller via ``agy models``."""
    exe = agy_executable()
    if not exe:
        return {
            "provider": _PROVIDER,
            "available": False,
            "executable": None,
            "funding_source": _FUNDING_SOURCE,
            "models": [],
            "image_generation_route": "agy -p (image-generator subagent)",
            "reason": "agy CLI ikke fundet i PATH eller ~/.local/bin/agy",
        }

    models: list[dict[str, str]] = []
    version = ""
    error = ""
    try:
        vproc = subprocess.run(
            [exe, "--version"],
            capture_output=True,
            text=True,
            timeout=min(timeout, 10),
            check=False,
        )
        if vproc.returncode == 0:
            version = vproc.stdout.strip().splitlines()[-1].strip() if vproc.stdout.strip() else ""
    except Exception as exc:
        error = str(exc)

    try:
        mproc = subprocess.run(
            [exe, "models"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if mproc.returncode == 0:
            for line in mproc.stdout.splitlines():
                segment = line.rsplit("\r", 1)[-1]
                clean = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", segment).strip()
                if not clean or clean.startswith(("Fetching", "Available")):
                    continue
                parts = re.split(r"\t+|\s{2,}", clean, maxsplit=1)
                if len(parts) == 2 and re.match(r"^[a-z0-9][a-z0-9._-]+$", parts[0]):
                    models.append({"id": parts[0], "label": parts[1].strip()})
        else:
            error = (mproc.stderr or mproc.stdout or f"exit {mproc.returncode}").strip()[:200]
    except Exception as exc:
        error = str(exc)

    return {
        "provider": _PROVIDER,
        "available": True,
        "executable": exe,
        "version": version,
        "funding_source": _FUNDING_SOURCE,
        "image_generation_route": "agy -p --output-format stream-json (image-generator subagent / Nano Banana)",
        "models": models,
        "configured_model": _default_agy_model() or "default",
        "supports_text_to_image": True,
        "supports_image_to_image": True,
        "paid_fallback_enabled": False,
        "error": error or None,
    }


def _extract_conversation_id(stdout: str) -> str:
    for line in stdout.splitlines():
        try:
            ev = json.loads(line)
        except (TypeError, ValueError):  # ugyldigt element springes over
            continue
        if not isinstance(ev, dict):
            continue
        cid = str(ev.get("conversation_id") or "").strip()
        if cid:
            return cid
        res = ev.get("result")
        if isinstance(res, dict) and res.get("conversation_id"):
            return str(res["conversation_id"]).strip()
    return ""


def _parse_paths_from_response(text: str) -> tuple[list[str], str]:
    """Udtræk (paths, model_note) fra AGY-svarets JSON (også hvis indpakket i kodeblok)."""
    raw = str(text or "").strip()
    candidates = [raw]
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, flags=re.DOTALL)
    if fence:
        candidates.insert(0, fence.group(1))
    brace_start = raw.find("{")
    brace_end = raw.rfind("}")
    if brace_start != -1 and brace_end > brace_start:
        candidates.append(raw[brace_start:brace_end + 1])

    for cand in candidates:
        try:
            obj = json.loads(cand)
        except (TypeError, ValueError):  # ugyldigt element springes over
            continue
        if isinstance(obj, dict):
            paths_val = obj.get("paths") or obj.get("images") or obj.get("files") or []
            if isinstance(paths_val, str):
                paths_val = [paths_val]
            paths = [str(p).strip() for p in paths_val if str(p or "").strip()]
            model_note = str(obj.get("model") or "").strip()
            if paths:
                return paths, model_note
    return [], ""


def _allowed_agy_output_roots(conversation_id: str, workdir: Path) -> list[Path]:
    roots = [workdir.resolve()]
    if conversation_id:
        roots.append((Path.home() / ".gemini" / "antigravity-cli" / "brain" / conversation_id).resolve())
    return roots


def _is_under_any(path: Path, roots: list[Path]) -> bool:
    for root in roots:
        try:
            path.relative_to(root)
            return True
        except ValueError:  # ugyldigt element springes over
            continue
    return False


def _discover_brain_images(conversation_id: str) -> list[Path]:
    if not conversation_id:
        return []
    brain_dir = Path.home() / ".gemini" / "antigravity-cli" / "brain" / conversation_id
    if not brain_dir.is_dir():
        return []
    imgs = [
        p for p in brain_dir.iterdir()
        if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
    ]
    imgs.sort(key=lambda p: p.stat().st_mtime)
    return imgs


def _build_agy_prompt(
    *,
    prompt: str,
    references: list[Path],
    aspect_ratio: str | None,
    resolution: str | None,
    n: int,
) -> str:
    parts: list[str] = []
    if references:
        ref_list = ", ".join(str(p) for p in references)
        parts.append(
            "Use the built-in image-generator subagent to EDIT / TRANSFORM the existing "
            f"reference image(s): {ref_list}."
        )
        parts.append(f"Edit instruction: {prompt}")
    else:
        parts.append(
            "Use the built-in image-generator subagent to generate a new image."
        )
        parts.append(f"Image prompt: {prompt}")

    constraints: list[str] = []
    if aspect_ratio:
        constraints.append(f"AspectRatio: {aspect_ratio}")
    if resolution:
        constraints.append(f"Target resolution tier: {resolution}")
    if n > 1:
        constraints.append(f"Generate {n} distinct variations")
    if constraints:
        parts.append("Parameters: " + "; ".join(constraints) + ".")

    parts.append(
        "Do NOT write code or edit repository files. "
        'Reply ONLY with raw JSON: {"paths": ["/absolute/path/to/image"], "model": "nano-banana-via-agy"}'
    )
    return "\n".join(parts)


def _run_agy_subprocess(
    *,
    executable: str,
    prompt: str,
    workdir: Path,
    model: str = "",
    timeout: int = _DEFAULT_TIMEOUT,
) -> subprocess.CompletedProcess[str]:
    cmd = [
        executable,
        "-p", prompt,
        "--output-format", "stream-json",
        "--mode", "accept-edits",
        "--print-timeout", f"{max(30, int(timeout))}s",
        "--settings", json.dumps(_ALLOW_SHELL),
    ]
    chosen_model = str(model or _default_agy_model()).strip()
    if chosen_model and chosen_model.lower() not in ("default", "nano-banana", "nano-banana-via-agy"):
        cmd += ["--model", chosen_model]

    return subprocess.run(
        cmd,
        cwd=str(workdir),
        capture_output=True,
        text=True,
        timeout=max(45, int(timeout) + 15),
        check=False,
    )


def generate_nano_banana_image(
    *,
    prompt: str,
    references: list[str] | None = None,
    aspect_ratio: str | None = None,
    resolution: str | None = None,
    model: str | None = None,
    n: int = 1,
    save_dir: Path | None = None,
    timeout: int = _DEFAULT_TIMEOUT,
    extra_allowed_ref_roots: list[Path] | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Generér eller redigér billeder via Nano Banana (AGY CLI, inkluderet abonnement).

    Kaster aldrig — returnerer altid et dict med ``status: "ok" | "error"``.
    Rører aldrig videobudgettet og falder aldrig tilbage til betalte billed-API'er.
    """
    clean_prompt = str(prompt or "").strip()
    if not clean_prompt:
        return {"status": "error", "text": "prompt er tom"}

    clean_ar: str | None = None
    if aspect_ratio is not None and str(aspect_ratio).strip():
        cand_ar = str(aspect_ratio).strip()
        if cand_ar not in _VALID_ASPECT_RATIOS:
            return {
                "status": "error",
                "text": (
                    f"ugyldig aspect_ratio {cand_ar!r}; understøttede værdier: "
                    + ", ".join(sorted(_VALID_ASPECT_RATIOS))
                ),
            }
        clean_ar = cand_ar

    clean_res: str | None = None
    if resolution is not None and str(resolution).strip():
        cand_res = str(resolution).strip().upper()
        if cand_res not in _VALID_RESOLUTIONS:
            return {
                "status": "error",
                "text": (
                    f"ugyldig resolution {resolution!r}; understøttede værdier: "
                    + ", ".join(sorted(_VALID_RESOLUTIONS))
                ),
            }
        clean_res = cand_res

    try:
        n_int = max(1, min(4, int(n or 1)))
    except Exception:
        n_int = 1

    validated_refs: list[Path] = []
    for raw_ref in (references or []):
        ref_path, err = validate_authorized_media_path(
            str(raw_ref),
            allowed_media_prefix="image/",
            extra_allowed_roots=extra_allowed_ref_roots,
        )
        if ref_path is None:
            return {"status": "error", "text": f"reference afvist: {err}"}
        validated_refs.append(ref_path)

    exe = agy_executable()
    if not exe:
        return {
            "status": "error",
            "text": (
                "AGY CLI ('agy') er ikke tilgængelig på denne maskine. "
                "Nano Banana-ruten via AGY CLI er blokeret (ingen skjult betalt fallback)."
            ),
        }

    gen_id = f"nbimg-{uuid4().hex[:12]}"
    agy_prompt = _build_agy_prompt(
        prompt=clean_prompt,
        references=validated_refs,
        aspect_ratio=clean_ar,
        resolution=clean_res,
        n=n_int,
    )

    with tempfile.TemporaryDirectory(prefix="jarvis-nano-banana-") as tmp:
        workdir = Path(tmp)
        try:
            proc = _run_agy_subprocess(
                executable=exe,
                prompt=agy_prompt,
                workdir=workdir,
                model=str(model or "").strip(),
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:  # returneres som fejl/fallback til kalderen
            return {
                "status": "error",
                "text": f"AGY CLI billedgenerering fik timeout efter {timeout}s.",
            }
        except Exception as exc:  # returneres som fejl/fallback til kalderen
            return {
                "status": "error",
                "text": f"AGY CLI kunne ikke startes: {exc}",
            }

        stdout = proc.stdout or ""
        stderr = (proc.stderr or "").strip()
        if proc.returncode != 0 and not stdout.strip():
            return {
                "status": "error",
                "text": f"AGY CLI fejlede (exit {proc.returncode}): {stderr[:300] or 'uden output'}",
            }

        try:
            parsed = parse_stream(stdout)
        except AgyOutputError as exc:  # returneres som fejl/fallback til kalderen
            return {
                "status": "error",
                "text": f"AGY CLI returnerede intet gyldigt billedsvar: {exc}",
            }

        conv_id = _extract_conversation_id(stdout)
        returned_paths, model_note = _parse_paths_from_response(parsed["text"])
        allowed_roots = _allowed_agy_output_roots(conv_id, workdir)

        candidate_files: list[Path] = []
        for raw_p in returned_paths:
            try:
                rp = Path(raw_p).expanduser().resolve(strict=True)
            except Exception:  # uoploeselig sti springes over
                continue
            if rp.is_file() and _is_under_any(rp, allowed_roots):
                candidate_files.append(rp)

        if not candidate_files and conv_id:
            candidate_files = _discover_brain_images(conv_id)

        # Afgræns til seneste n_int billeder hvis image-generator prøvede flere udkast.
        if len(candidate_files) > n_int:
            candidate_files = candidate_files[-n_int:]

        if not candidate_files:
            return {
                "status": "error",
                "text": (
                    "AGY CLI afsluttede uden nogen gyldig billedfil i sessionens output-mappe. "
                    f"Svar: {parsed['text'][:240]}"
                ),
            }

        effective_model = (
            str(model or "").strip()
            or (model_note if model_note and "unknown" not in model_note.lower() else "")
            or "nano-banana (agy-cli/image-generator)"
        )
        saved_items: list[dict[str, Any]] = []
        for idx, img_file in enumerate(candidate_files):
            raw_bytes = img_file.read_bytes()
            _, _, detected_mime = detect_image_info(
                raw_bytes,
                fallback_mime=EXT_MIME.get(img_file.suffix.lower(), "image/png"),
            )
            saved = save_media_artifact(
                raw_bytes,
                prompt=clean_prompt,
                gen_id=gen_id,
                provider=_PROVIDER,
                model=effective_model,
                mime_type=detected_mime,
                funding_source=_FUNDING_SOURCE,
                cost_usd=0.0,
                job_id=gen_id,
                save_dir=save_dir,
                extra={
                    "kind": "edit" if validated_refs else "generate",
                    "references": [str(p) for p in validated_refs],
                    "aspect_ratio": clean_ar,
                    "resolution": clean_res,
                    "agy_conversation_id": conv_id,
                },
                index=idx,
                total_count=len(candidate_files),
                session_id=session_id,
            )
            if saved.get("status") == "ok":
                saved_items.append(saved)

    if not saved_items:
        return {"status": "error", "text": "Billeder blev genereret af AGY CLI, men kunne ikke gemmes."}

    try:
        from core.eventbus.bus import event_bus
        event_bus.publish(
            _EVENT_KIND,
            {
                "generation_id": gen_id,
                "provider": _PROVIDER,
                "model": effective_model,
                "funding_source": _FUNDING_SOURCE,
                "count": len(saved_items),
                "paths": [g["path"] for g in saved_items],
                "cost_usd": 0.0,
            },
        )
    except Exception as exc:
        logger.debug("nano_banana: event ikke udsendt: %s", exc)

    first = saved_items[0]
    return {
        "status": "ok",
        "generation_id": gen_id,
        "provider": _PROVIDER,
        "model": effective_model,
        "funding_source": _FUNDING_SOURCE,
        "images": [
            {
                "path": item["path"],
                "bytes": item["bytes"],
                "sha256": item["sha256"],
                "media_type": item["media_type"],
                "width": item["width"],
                "height": item["height"],
                "attachment_id": item["attachment_id"],
            }
            for item in saved_items
        ],
        "path": first["path"],
        "bytes": first["bytes"],
        "sha256": first["sha256"],
        "media_type": first["media_type"],
        "width": first["width"],
        "height": first["height"],
        "attachment_id": first["attachment_id"],
        "cost_usd": 0.0,
    }


def edit_nano_banana_image(
    *,
    reference: str,
    prompt: str,
    aspect_ratio: str | None = None,
    resolution: str | None = None,
    model: str | None = None,
    n: int = 1,
    save_dir: Path | None = None,
    timeout: int = _DEFAULT_TIMEOUT,
    extra_allowed_ref_roots: list[Path] | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Redigér et eksisterende autoriseret billede via Nano Banana (AGY CLI)."""
    if not str(reference or "").strip():
        return {"status": "error", "text": "reference er påkrævet (autoriseret lokal filsti)"}
    return generate_nano_banana_image(
        prompt=prompt,
        references=[reference],
        aspect_ratio=aspect_ratio,
        resolution=resolution,
        model=model,
        n=n,
        save_dir=save_dir,
        timeout=timeout,
        extra_allowed_ref_roots=extra_allowed_ref_roots,
        session_id=session_id,
    )


# ---------------------------------------------------------------------------
# Tool executors (samme kontrakt som openrouter_image_tools.py)
# ---------------------------------------------------------------------------


def _exec_nano_banana_image(args: dict[str, Any]) -> dict[str, Any]:
    prompt = str(args.get("prompt") or "").strip()
    if not prompt:
        return {"status": "error", "text": "prompt required"}
    refs = args.get("references") or args.get("input_references")
    if isinstance(refs, str):
        refs = [refs]
    elif not isinstance(refs, list):
        refs = None
    result = generate_nano_banana_image(
        prompt=prompt,
        references=[str(r) for r in refs] if refs else None,
        aspect_ratio=args.get("aspect_ratio"),
        resolution=args.get("resolution"),
        model=args.get("model"),
        n=args.get("n") or 1,
    )
    if result.get("status") == "ok":
        attached = note_media_on_turn(args, result.get("images") or [result])
        dims = (
            f", {result['width']}x{result['height']}"
            if result.get("width") and result.get("height")
            else ""
        )
        return {
            "status": "ok",
            "text": (
                f"Nano Banana billede genereret via AGY CLI ({result['bytes']} bytes, "
                f"{result['media_type']}{dims}, inkluderet abonnement / $0.00) "
                f"gemt i {result['path']}"
                + visibility_warning(attached, len(result.get("images") or [result]), noun="billede(r)")
            ),
            **result,
        }
    return result


def _exec_nano_banana_image_edit(args: dict[str, Any]) -> dict[str, Any]:
    ref = str(
        args.get("reference") or args.get("image_path") or ""
    ).strip()
    if not ref:
        return {"status": "error", "text": "reference required (autoriseret lokal billedsti)"}
    prompt = str(args.get("prompt") or "").strip()
    if not prompt:
        return {"status": "error", "text": "prompt required (hvad skal ændres?)"}
    result = edit_nano_banana_image(
        reference=ref,
        prompt=prompt,
        aspect_ratio=args.get("aspect_ratio"),
        resolution=args.get("resolution"),
        model=args.get("model"),
        n=args.get("n") or 1,
    )
    if result.get("status") == "ok":
        attached = note_media_on_turn(args, result.get("images") or [result])
        return {
            "status": "ok",
            "text": (
                f"Nano Banana billede redigeret via AGY CLI ({result['bytes']} bytes, "
                f"{result['media_type']}, inkluderet abonnement / $0.00) "
                f"gemt i {result['path']}"
                + visibility_warning(attached, len(result.get("images") or [result]), noun="billede(r)")
            ),
            **result,
        }
    return result


NANO_BANANA_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "nano_banana_image",
            "description": (
                "Generate (or transform with references) an image using Nano Banana via the "
                "installed AGY CLI (included subscription quota, $0 API cost — NEVER touches "
                "the earmarked video budget and does not fall back to paid image APIs). "
                "Saves the image into Jarvis's artifact store, registers an attachment_id for "
                "chat and DIL/HTML presentations, and attaches it inline to the turn."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "prompt": {
                        "type": "string",
                        "description": "Detailed description of the image to generate.",
                    },
                    "references": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "Optional authorized local image paths for image-to-image / style or "
                            "composition guidance. External URLs and paths outside authorized "
                            "workspace/attachment directories are rejected."
                        ),
                    },
                    "aspect_ratio": {
                        "type": "string",
                        "description": "Optional aspect ratio: 1:1 | 16:9 | 9:16 | 4:3 | 3:4 | 3:2 | 2:3 | 21:9.",
                    },
                    "resolution": {
                        "type": "string",
                        "description": "Optional target resolution tier: 512 | 1K | 2K | 4K (where supported).",
                    },
                    "model": {
                        "type": "string",
                        "description": "Optional AGY CLI model override (from `agy models`). Omit for default.",
                    },
                    "n": {
                        "type": "integer",
                        "description": "Number of images to generate (1-4). Default 1.",
                    },
                },
                "required": ["prompt"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "nano_banana_image_edit",
            "description": (
                "Edit an existing authorized local image using Nano Banana via the installed "
                "AGY CLI (included subscription quota, $0 API cost). Pass the local reference "
                "image path and clear edit instructions."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "reference": {
                        "type": "string",
                        "description": "Authorized local file path of the image to edit.",
                    },
                    "prompt": {
                        "type": "string",
                        "description": "What to change and what to preserve.",
                    },
                    "aspect_ratio": {
                        "type": "string",
                        "description": "Optional output aspect ratio: 1:1 | 16:9 | 9:16 | 4:3 | 3:4.",
                    },
                    "resolution": {
                        "type": "string",
                        "description": "Optional target resolution tier: 512 | 1K | 2K | 4K.",
                    },
                    "model": {
                        "type": "string",
                        "description": "Optional AGY CLI model override. Omit for default.",
                    },
                    "n": {
                        "type": "integer",
                        "description": "Number of edited variants (1-4). Default 1.",
                    },
                },
                "required": ["reference", "prompt"],
            },
        },
    },
]
