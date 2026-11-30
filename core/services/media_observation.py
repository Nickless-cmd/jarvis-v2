"""Visuel observation af filer Jarvis selv har adgang til — uden upload.

## Hvorfor den findes

Målt 30/11-2026 under den visuelle QA af Code Mode pacing: Jarvis kunne finde
en video på Bjørns maskine, kopiere den til serveren, udtrække frames med
ffmpeg og måle dem programmatisk — men han kunne ikke SE dem. `read_attachment`
slår kun op i `channel_attachments`, altså i filer der er kommet ind gennem en
samtale. En frame han selv havde lavet, var usynlig for ham indtil Bjørn
uploadede den manuelt.

Det er ikke en manglende vision-infrastruktur. `vision_backend.describe` findes,
virker og vælger model efter den samme regel som resten af syns-værktøjerne.
Det der manglede var **indgangen**: en vej fra en filsti til `describe()`.

## Hvad den ikke er

Den er ikke en ny vision-backend, ikke en ny modelrouting og ikke en ny
adgangskontrol. Den låner alle tre:

  - **Syn:** `vision_backend.describe` — samme øjne som `analyze_image` og
    `read_attachment` bruger.
  - **Adgang:** `_allowed_send_roots()` fra `attachment_service` — de samme
    rødder en fil må sendes fra. Kan den ikke sendes, må den heller ikke ses.
  - **Observability:** `central.observe` med cluster `vision`.

## Adgangsreglen — fail-closed

En fil må kun observeres hvis den ligger under en autoriseret rod. Ukendt eller
uafklaret sti afvises; der gættes ikke. Det er den samme regel som
`validate_send_path`, og den er bevidst delt: en fil der ikke må forlade huset
må heller ikke sendes til en ekstern vision-model.

## Temporal observation

Video behandles som et FORLØB, ikke som ét billede. Frames udtrækkes med
ffmpeg på præcise tidsstempler, og hver frame bærer sit tidsstempel med ind i
svaret. Kalderen kan vælge:

  - `frames`: eksplicitte tidsstempler i sekunder (tæt sampling omkring en
    hændelse).
  - `count` + `start`/`end`: jævn fordeling over et vindue.

Grænsen er eksplicit: et sæt frames er et sæt ØJEBLIKKE. Det er ikke en
observation af bevægelse eller kontinuitet, og svaret siger det selv.
"""
from __future__ import annotations

import base64
import json
import logging
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Samme loft som `attachment_service.MAX_SIZE_BYTES` — en fil der ikke må
# sendes, må heller ikke læses ind i hukommelsen til et vision-kald.
MAX_MEDIA_BYTES = 50 * 1024 * 1024

# Et vision-kald pr. frame koster tid og (på DeepSeek) penge. Loftet er sat
# så et forløb kan dækkes uden at et enkelt kald kan brænde budgettet.
MAX_FRAMES = 12

_VIDEO_SUFFIXES = frozenset({
    ".webm", ".mp4", ".mkv", ".mov", ".avi", ".m4v", ".gif",
})
_IMAGE_SUFFIXES = frozenset({
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".bmp",
})


class ObservationDenied(Exception):
    """Filen må ikke observeres — ukendt ejerskab eller uden for autoriserede rødder."""


def _ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def _ffprobe() -> str | None:
    return shutil.which("ffprobe")


def _allowed_roots() -> list[Path]:
    """De rødder en fil må observeres fra — samme som udlevering bruger.

    Importeres ved kald, ikke ved import: `attachment_service` beregner selv
    genereret-mappen dynamisk, og en statisk kopi ville pege på det forkerte
    træ når HOME flytter sig (målt 27/9-2026).
    """
    from core.services.attachment_service import _allowed_send_roots

    return _allowed_send_roots()


def resolve_observable_path(path: str) -> Path:
    """Returnér den resolvede sti, eller kast `ObservationDenied`.

    Fail-closed: en sti der ikke kan resolves, ikke findes, eller ligger uden
    for de autoriserede rødder afvises. Der gættes ikke på et ejerskab.
    """
    raa = str(path or "").strip()
    if not raa:
        raise ObservationDenied("tom sti")
    try:
        fuld = Path(raa).expanduser().resolve()
    except (OSError, RuntimeError) as exc:
        raise ObservationDenied(f"sti kan ikke resolves: {exc}") from exc
    if not fuld.exists():
        raise ObservationDenied(f"findes ikke: {fuld}")
    if not fuld.is_file():
        raise ObservationDenied(f"ikke en fil: {fuld}")
    if fuld.stat().st_size > MAX_MEDIA_BYTES:
        raise ObservationDenied(
            f"for stor: {fuld.stat().st_size} bytes > {MAX_MEDIA_BYTES}")
    tilladte = [r.resolve() for r in _allowed_roots()]
    if not any(fuld.is_relative_to(r) for r in tilladte):
        raise ObservationDenied(
            f"uden for autoriserede rødder: {fuld} (tilladte: "
            + ", ".join(str(r) for r in tilladte) + ")")
    return fuld


def probe_media(path: Path) -> dict[str, Any]:
    """Tekniske egenskaber ved filen — varighed, format, frame-antal.

    Det er en MÅLING, ikke en observation. Den siger at filen kan afspilles,
    ikke at den ser rigtig ud. Svaret bærer den skelnen videre.
    """
    ffprobe = _ffprobe()
    if not ffprobe:
        return {"status": "unavailable", "reason": "ffprobe mangler"}
    try:
        out = subprocess.run(
            [ffprobe, "-v", "error", "-print_format", "json",
             "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=30, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        # Returneres til kalderen som `status: error` — fejlen forsvinder ikke,
        # men der er ingen delvis ffprobe-læsning at falde tilbage på.
        return {"status": "error", "reason": str(exc)}
    if out.returncode != 0:
        return {"status": "error", "reason": (out.stderr or "").strip()[:400]}
    try:
        data = json.loads(out.stdout or "{}")
    except json.JSONDecodeError as exc:
        # Ugyldig JSON betyder at filen ikke kunne læses som medie; det
        # rapporteres som fejl, ikke som en tom probe.
        return {"status": "error", "reason": f"ugyldig ffprobe-json: {exc}"}
    fmt = data.get("format") or {}
    video = next(
        (s for s in (data.get("streams") or []) if s.get("codec_type") == "video"),
        {},
    )
    try:
        varighed = float(fmt.get("duration") or video.get("duration") or 0.0)
    except (TypeError, ValueError):
        varighed = 0.0
    return {
        "status": "ok",
        "duration_s": round(varighed, 3),
        "format": str(fmt.get("format_name") or ""),
        "codec": str(video.get("codec_name") or ""),
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "nb_frames": int(video.get("nb_frames") or 0),
    }


def _plan_timestamps(
    *, duration_s: float, frames: list[float] | None,
    count: int, start: float | None, end: float | None,
) -> list[float]:
    """Hvilke tidspunkter skal der samples på? Eksplicitte vinder over fordeling."""
    if frames:
        ts = sorted({round(float(t), 3) for t in frames if float(t) >= 0})
        return ts[:MAX_FRAMES]
    n = max(1, min(int(count or 4), MAX_FRAMES))
    lo = 0.0 if start is None else max(0.0, float(start))
    hi = duration_s if end is None else min(duration_s, float(end))
    if hi <= lo:
        hi = duration_s if duration_s > lo else lo + 1.0
    if n == 1:
        return [round(lo, 3)]
    step = (hi - lo) / (n - 1)
    return [round(lo + i * step, 3) for i in range(n)]


def extract_frames(
    path: Path, timestamps: list[float], *, out_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Træk ÉN frame pr. tidsstempel. Returnerer sti + tidsstempel pr. frame.

    Fejler en enkelt frame, rapporteres den som fejlet — de øvrige beholdes.
    Et hul i forløbet skal være synligt, ikke skjules ved at droppe rækken.
    """
    ffmpeg = _ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg mangler — kan ikke udtrække frames")
    mappe = out_dir or Path(tempfile.mkdtemp(prefix="jarvis-observe-"))
    mappe.mkdir(parents=True, exist_ok=True)
    ud: list[dict[str, Any]] = []
    for i, t in enumerate(timestamps):
        maal = mappe / f"frame_{i:02d}_{t:.3f}.png"
        try:
            res = subprocess.run(
                [ffmpeg, "-y", "-loglevel", "error", "-ss", f"{t:.3f}",
                 "-i", str(path), "-frames:v", "1", "-update", "1", str(maal)],
                capture_output=True, text=True, timeout=60, check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            ud.append({"t": t, "status": "error", "reason": str(exc)})
            continue
        if res.returncode != 0 or not maal.exists() or maal.stat().st_size == 0:
            ud.append({
                "t": t, "status": "error",
                "reason": (res.stderr or "tom frame").strip()[:300],
            })
            continue
        ud.append({"t": t, "status": "ok", "path": str(maal),
                   "bytes": maal.stat().st_size})
    return ud


def build_contact_sheet(
    frames: list[dict[str, Any]], *, cols: int = 2, cell_w: int = 720,
) -> str | None:
    """Læg frames i ét grid med tidsstempler — ét billede, hele forløbet.

    Hvorfor et ark og ikke ét billede pr. frame: et tool-resultat bærer ÉT
    `image_data_url`, og et forløb er flere øjeblikke. Arket lader den seende
    model se hele sekvensen i én kontekst i stedet for at betale for N kald.

    Tidsstemplet brændes ind i cellen, så rækkefølgen ikke skal gættes ud fra
    positionen alene. Returnerer en `data:`-URL, eller None hvis arkets
    størrelse overstiger det konteksten må bære.
    """
    from PIL import Image, ImageDraw, ImageFont

    brugbare = [f for f in frames if f.get("status") == "ok" and f.get("path")]
    if not brugbare:
        return None
    try:
        foerste = Image.open(brugbare[0]["path"])
        forhold = (foerste.height / foerste.width) if foerste.width else 9 / 16
    except Exception:
        forhold = 9 / 16
    celle_h = max(1, int(cell_w * forhold))
    raekker = (len(brugbare) + cols - 1) // cols
    ark = Image.new("RGB", (cols * cell_w, raekker * celle_h), (16, 16, 16))
    draw = ImageDraw.Draw(ark)
    try:
        font = ImageFont.load_default(size=28)
    except Exception:
        font = ImageFont.load_default()
    for i, f in enumerate(brugbare):
        try:
            billede = Image.open(f["path"]).convert("RGB").resize(
                (cell_w, celle_h), Image.LANCZOS)
        except Exception:
            # En frame der ikke kan åbnes udelades fra arket; de øvrige
            # beholdes, og svaret tæller hvor mange der faktisk kom med.
            continue
        x = (i % cols) * cell_w
        y = (i // cols) * celle_h
        ark.paste(billede, (x, y))
        # Tidsstempel med mørk baggrund så det er læsbart på både lys og mørk
        # frame — en hvid tekst på hvid baggrund ville være usynlig.
        tekst = f"t={f.get('t')}s"
        boks = draw.textbbox((0, 0), tekst, font=font)
        draw.rectangle(
            [x + 6, y + 6, x + 14 + (boks[2] - boks[0]), y + 14 + (boks[3] - boks[1])],
            fill=(0, 0, 0),
        )
        draw.text((x + 10, y + 8), tekst, fill=(255, 255, 255), font=font)

    import io as _io
    buf = _io.BytesIO()
    # JPEG holder arket under kontekst-loftet; PNG på 12 frames kan blive
    # megabytes stort for et skærmbillede uden gennemsigtighed.
    ark.save(buf, format="JPEG", quality=82)
    data = buf.getvalue()
    if not data or len(data) > 6 * 1024 * 1024:
        return None
    return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")


def _data_url_for_file(path: Path) -> str | None:
    """`data:`-URL for en billedfil — samme form som `image_data_url`.

    Loftet er det samme som `attachment_service._MAX_DIRECT_IMAGE_BYTES`:
    billedet skal kunne ligge i konteksten, ikke kun på disken.
    """
    try:
        data = Path(path).read_bytes()
    except OSError:
        # Kan filen ikke læses, er der ingen data-URL — None lader kalderen
        # falde tilbage til vision-vejen i stedet for at fejle hårdt.
        return None
    if not data or len(data) > 6 * 1024 * 1024:
        return None
    endelse = Path(path).suffix.lower().lstrip(".") or "png"
    mime = {"jpg": "jpeg"}.get(endelse, endelse)
    return f"data:image/{mime};base64," + base64.b64encode(data).decode("ascii")


def _describe_frame(path: str, *, question: str, model: str, provider: str) -> dict[str, Any]:
    """Send én frame gennem de øjne der er valgt lige nu."""
    from core.services.vision_backend import describe

    data = Path(path).read_bytes()
    b64 = base64.b64encode(data).decode("ascii")
    out = describe(image_b64=b64, model=model, prompt=question, provider=provider)
    return {"text": str(out.get("text") or "").strip(),
            "provider": out.get("provider", ""), "model": out.get("model", "")}


def observe_media(
    path: str,
    *,
    question: str = "",
    frames: list[float] | None = None,
    count: int = 4,
    start: float | None = None,
    end: float | None = None,
    model: str = "",
    provider: str = "",
    run_id: str = "",
    session_id: str = "",
) -> dict[str, Any]:
    """Se på en fil — ét billede eller et forløb af frames.

    Returnerer et svar der SKELNER mellem hvad der er målt og hvad der er set:

      ``probe``      tekniske egenskaber (måling, ikke observation)
      ``frames``     hvilke tidspunkter der blev samplet, og om de lykkedes
      ``observations`` hvad vision-modellen faktisk SÅ, pr. frame
      ``limits``     hvad observationen IKKE dækker

    Kaster `ObservationDenied` når filen ikke må observeres. Alle andre fejl
    returneres som `status: error` med årsagen — en mislykket observation må
    ikke ligne en tom fil.
    """
    fuld = resolve_observable_path(path)
    suffix = fuld.suffix.lower()
    er_video = suffix in _VIDEO_SUFFIXES

    # Øjnene vælges efter samme regel som resten af syns-værktøjerne: den
    # valgte model hvis den kan se, ellers den konfigurerede vision-model.
    if not model:
        from core.services.vision_backend import resolve_vision_target

        provider, model, _src = resolve_vision_target()

    # Kan den model der svarer SELV se, skal pixels i HANS kontekst — ikke en
    # beskrivelse en anden model skrev før spørgsmålet fandtes. Det er samme
    # regel som `read_attachment` (2026-09-06). Kan han ikke se, går vi
    # vision-vejen som hidtil.
    egne_oejne = False
    egne_provider, egne_model = "", ""
    try:
        from core.services.vision_backend import active_visible_target, model_can_see

        egne_provider, egne_model = active_visible_target()
        egne_oejne = bool(egne_model and model_can_see(egne_model))
    except Exception:
        logger.debug("observe_media: kunne ikke afgøre om modellen kan se",
                     exc_info=True)

    sporgsmaal = " ".join(str(question or "").split()).strip() or (
        "Beskriv hvad du ser i dette billede, konkret og på dansk."
    )

    probe = probe_media(fuld) if er_video else {
        "status": "ok", "kind": "image", "bytes": fuld.stat().st_size,
    }

    if not er_video:
        if suffix not in _IMAGE_SUFFIXES:
            return {
                "status": "error",
                "reason": f"ikke et billede eller en video: {suffix or '(uden endelse)'}",
                "path": str(fuld),
            }
        if egne_oejne:
            _ark = _data_url_for_file(fuld)
            if _ark:
                _record_observation(
                    path=str(fuld), kind="image", frames=[0.0], model=egne_model,
                    provider=egne_provider, run_id=run_id, session_id=session_id,
                    ok=True, extra={"mode": "own_eyes"},
                )
                return {
                    "status": "ok",
                    "kind": "image",
                    "mode": "own_eyes",
                    "path": str(fuld),
                    "probe": probe,
                    "text": f"[{fuld.name} — billedet er vedlagt nedenfor; se selv]",
                    "image_data_url": _ark,
                    "limits": [
                        "Ét stillbillede — der er ingen observation af forløb.",
                        "Billedet er dit eget input; tolkningen er din, ikke en "
                        "anden models.",
                    ],
                }
        try:
            obs = _describe_frame(str(fuld), question=sporgsmaal,
                                  model=model, provider=provider)
        except Exception as exc:
            logger.warning("observe_media: vision fejlede for %s: %s", fuld, exc)
            return {"status": "error", "reason": f"vision fejlede: {exc}",
                    "path": str(fuld), "probe": probe}
        if not str(obs.get("text") or "").strip():
            return {
                "status": "error",
                "reason": "vision returnerede et tomt observationssvar",
                "path": str(fuld),
                "probe": probe,
            }
        _record_observation(
            path=str(fuld), kind="image", frames=[0.0], model=model,
            provider=provider, run_id=run_id, session_id=session_id,
            ok=True,
        )
        return {
            "status": "ok",
            "kind": "image",
            "path": str(fuld),
            "probe": probe,
            "observations": [{"t": 0.0, **obs}],
            "limits": [
                "Ét stillbillede — der er ingen observation af forløb.",
                "Vision-modellen beskriver; den måler ikke.",
            ],
        }

    if probe.get("status") != "ok":
        return {"status": "error", "reason": f"kunne ikke læse video: {probe.get('reason')}",
                "path": str(fuld), "probe": probe}

    varighed = float(probe.get("duration_s") or 0.0)
    ts = _plan_timestamps(duration_s=varighed, frames=frames, count=count,
                          start=start, end=end)
    if not ts:
        return {"status": "error", "reason": "ingen tidsstempler at sample",
                "path": str(fuld), "probe": probe}

    try:
        udtrukne = extract_frames(fuld, ts)
    except Exception as exc:
        logger.warning("observe_media: frame-udtræk fejlede for %s: %s", fuld, exc)
        return {"status": "error", "reason": f"frame-udtræk fejlede: {exc}",
                "path": str(fuld), "probe": probe}

    observationer: list[dict[str, Any]] = []
    if egne_oejne:
        _ark = build_contact_sheet(udtrukne)
        if _ark:
            _ok = sum(1 for f in udtrukne if f.get("status") == "ok")
            _record_observation(
                path=str(fuld), kind="video", frames=ts, model=egne_model,
                provider=egne_provider, run_id=run_id, session_id=session_id,
                ok=_ok > 0, extra={"mode": "own_eyes", "frames_ok": _ok,
                                   "frames_total": len(ts)},
            )
            return {
                "status": "ok",
                "kind": "video",
                "mode": "own_eyes",
                "path": str(fuld),
                "probe": probe,
                "frames": ts,
                "text": (
                    f"[{fuld.name} — kontaktark med {_ok} frames vedlagt "
                    "nedenfor; se selv. Tidsstempler er brændt ind i cellerne]"
                ),
                "image_data_url": _ark,
                "limits": [
                    f"{_ok} af {len(ts)} frames i arket — det er ØJEBLIKKE, "
                    "ikke en observation af bevægelse eller kontinuitet.",
                    "Mellemliggende frames er ikke set; en kortvarig fejl mellem "
                    "to samples kan derfor være usynlig.",
                    "Tekniske egenskaber (probe) er målt, ikke set.",
                    "Arket er dit eget input; tolkningen er din.",
                ],
            }
    for f in udtrukne:
        if f.get("status") != "ok":
            observationer.append({"t": f["t"], "status": "error",
                                  "reason": f.get("reason", "")})
            continue
        try:
            obs = _describe_frame(f["path"], question=sporgsmaal,
                                  model=model, provider=provider)
            observationer.append({"t": f["t"], "status": "ok", **obs})
        except Exception as exc:
            logger.warning("observe_media: vision fejlede ved t=%s: %s", f["t"], exc)
            observationer.append({"t": f["t"], "status": "error",
                                  "reason": f"vision fejlede: {exc}"})

    lykkedes = sum(1 for o in observationer if o.get("status") == "ok")
    _record_observation(
        path=str(fuld), kind="video", frames=ts, model=model, provider=provider,
        run_id=run_id, session_id=session_id, ok=lykkedes > 0,
        extra={"frames_ok": lykkedes, "frames_total": len(ts)},
    )
    if lykkedes == 0:
        return {
            "status": "error",
            "reason": "ingen frames kunne observeres",
            "path": str(fuld), "probe": probe, "observations": observationer,
        }
    return {
        "status": "ok",
        "kind": "video",
        "path": str(fuld),
        "probe": probe,
        "frames": ts,
        "observations": observationer,
        "limits": [
            f"{lykkedes} af {len(ts)} frames observeret — det er ØJEBLIKKE, "
            "ikke en observation af bevægelse eller kontinuitet.",
            "Mellemliggende frames er ikke set; en kortvarig fejl mellem to "
            "samples kan derfor være usynlig.",
            "Tekniske egenskaber (probe) er målt, ikke set.",
        ],
    }


def _record_observation(
    *, path: str, kind: str, frames: list[float], model: str, provider: str,
    run_id: str, session_id: str, ok: bool, extra: dict[str, Any] | None = None,
) -> None:
    """Observability: ét spor pr. observation, uden billeddata i loggen.

    Stien logges som navn, ikke som indhold — selve billedet må ikke havne i
    en bredt læst trace. Det er kilden og metoden der skal kunne efterprøves.
    """
    try:
        from core.services.central_core import central

        central().observe({
            "cluster": "vision",
            "nerve": "media_observation",
            "run_id": str(run_id or ""),
            "session_id": str(session_id or ""),
            "kind": kind,
            "source": Path(path).name,
            "frames": [round(float(t), 3) for t in frames],
            "model": str(model or ""),
            "provider": str(provider or ""),
            "ok": bool(ok),
            **(extra or {}),
        })
    except Exception:
        logger.debug("media_observation: kunne ikke registrere observation",
                     exc_info=True)

    # DURABEL post (målt 30/11-2026): `central.observe` skriver kun til en
    # in-memory ringbuffer, så observationsposten kunne IKKE læses tilbage fra
    # databasen. Eventbus'en ER husets durable event-lag — samme `events`-tabel
    # som resten af systemet. Uden denne linje er «skrevet» en påstand.
    # Billeddata må aldrig med: kun kildenavn, frames og metoden.
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish("vision.observation", {
            "run_id": str(run_id or ""),
            "session_id": str(session_id or ""),
            "kind": kind,
            "source": Path(path).name,
            "frames": [round(float(t), 3) for t in frames],
            "model": str(model or ""),
            "provider": str(provider or ""),
            "ok": bool(ok),
            **(extra or {}),
        })
    except Exception:
        # Best-effort: en manglende telemetri-post må ikke vælte observationen,
        # men den skal kunne ses i loggen frem for at forsvinde.
        logger.warning("media_observation: durable post fejlede", exc_info=True)


def build_media_observation_surface() -> dict[str, Any]:
    return {
        "active": True,
        "ffmpeg": bool(_ffmpeg()),
        "ffprobe": bool(_ffprobe()),
        "max_frames": MAX_FRAMES,
        "max_bytes": MAX_MEDIA_BYTES,
        "roots": [str(r) for r in _allowed_roots()],
    }
