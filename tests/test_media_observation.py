"""`observe_media` — at se sit eget materiale uden at nogen uploader det.

Målt 30/11-2026 under visuel QA af Code Mode pacing: Jarvis kunne finde en
video, kopiere den, udtrække frames og måle dem — men ikke SE dem, fordi
`read_attachment` kun slår op i `channel_attachments`. Denne fil værner den
forbindelse der blev bygget: filsti → frames → `vision_backend.describe`.

Testene er bevidst på SØMMEN (den rigtige `resolve_observable_path` og den
rigtige `_plan_timestamps`), ikke på en mock der ville kunne se alt.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from core.services import media_observation as mo


# ── Adgangsvaernet: fail-closed ──────────────────────────────────────────

def test_ukendt_sti_afvises():
    with pytest.raises(mo.ObservationDenied):
        mo.resolve_observable_path("/etc/passwd")


def test_tom_sti_afvises():
    with pytest.raises(mo.ObservationDenied):
        mo.resolve_observable_path("")


def test_manglende_fil_afvises(tmp_path):
    with pytest.raises(mo.ObservationDenied):
        mo.resolve_observable_path(str(tmp_path / "findes-ikke.png"))


def test_mappe_afvises(tmp_path):
    with pytest.raises(mo.ObservationDenied):
        mo.resolve_observable_path(str(tmp_path))


def test_fil_under_autoriseret_rod_slipper_igennem(tmp_path, monkeypatch):
    """Positiv kontrol: samme funktion, en sti der MA A observeres."""
    rod = tmp_path / "uploads"
    rod.mkdir()
    fil = rod / "frame.png"
    fil.write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 32)
    monkeypatch.setattr(mo, "_allowed_roots", lambda: [rod])
    assert mo.resolve_observable_path(str(fil)) == fil.resolve()


def test_symlink_ud_af_roden_afvises(tmp_path, monkeypatch):
    """En sti der RESOLVES ud af roden maa ikke slippe igennem.

    `is_relative_to` paa den resolvede sti er hele pointen: en symlink inde i
    uploads/ der peger paa /etc/passwd skal afvises, ikke foelge linket.
    """
    rod = tmp_path / "uploads"
    rod.mkdir()
    udenfor = tmp_path / "hemmelig.txt"
    udenfor.write_text("x")
    link = rod / "uskyldig.png"
    link.symlink_to(udenfor)
    monkeypatch.setattr(mo, "_allowed_roots", lambda: [rod])
    with pytest.raises(mo.ObservationDenied):
        mo.resolve_observable_path(str(link))


def test_for_stor_fil_afvises(tmp_path, monkeypatch):
    rod = tmp_path / "uploads"
    rod.mkdir()
    fil = rod / "stor.png"
    fil.write_bytes(b"x" * 64)
    monkeypatch.setattr(mo, "_allowed_roots", lambda: [rod])
    monkeypatch.setattr(mo, "MAX_MEDIA_BYTES", 16)
    with pytest.raises(mo.ObservationDenied):
        mo.resolve_observable_path(str(fil))


# ── Tidsstempler: eksplicitte vinder over fordeling ──────────────────────

def test_eksplicitte_frames_vinder():
    ts = mo._plan_timestamps(duration_s=60.0, frames=[37, 33, 35],
                             count=4, start=None, end=None)
    assert ts == [33.0, 35.0, 37.0]


def test_frames_loftet_holdes():
    ts = mo._plan_timestamps(duration_s=60.0, frames=list(range(50)),
                             count=4, start=None, end=None)
    assert len(ts) == mo.MAX_FRAMES


def test_jaevn_fordeling_over_vindue():
    ts = mo._plan_timestamps(duration_s=60.0, frames=None,
                             count=3, start=10.0, end=20.0)
    assert ts == [10.0, 15.0, 20.0]


def test_vindue_klippes_til_varigheden():
    ts = mo._plan_timestamps(duration_s=10.0, frames=None,
                             count=2, start=0.0, end=999.0)
    assert ts[-1] == 10.0


def test_negativt_tidsstempel_frasorteres():
    ts = mo._plan_timestamps(duration_s=60.0, frames=[-5, 3],
                             count=4, start=None, end=None)
    assert ts == [3.0]


# ── Frame-udtraek: et hul skal vaere synligt ────────────────────────────

def test_manglende_ffmpeg_kaster(monkeypatch):
    monkeypatch.setattr(mo, "_ffmpeg", lambda: None)
    with pytest.raises(RuntimeError):
        mo.extract_frames(Path("/findes/ikke.webm"), [0.0])


def test_fejlet_frame_rapporteres_ikke_droppet(tmp_path, monkeypatch):
    """En frame der ikke kan udtraekkes skal staa som fejl — ikke forsvinde."""
    def _fake_run(*a, **kw):
        return subprocess.CompletedProcess(a[0], 1, "", "kunne ikke dekode")

    monkeypatch.setattr(mo, "_ffmpeg", lambda: "/usr/bin/ffmpeg")
    monkeypatch.setattr(mo.subprocess, "run", _fake_run)
    ud = mo.extract_frames(tmp_path / "x.webm", [1.0, 2.0])
    assert len(ud) == 2
    assert all(f["status"] == "error" for f in ud)


# ── observe_media: skellet mellem maalt og set ──────────────────────────

def test_ukendt_endelse_afvises_som_type(tmp_path, monkeypatch):
    rod = tmp_path / "uploads"
    rod.mkdir()
    fil = rod / "notat.txt"
    fil.write_text("hej")
    monkeypatch.setattr(mo, "_allowed_roots", lambda: [rod])
    out = mo.observe_media(str(fil))
    assert out["status"] == "error"
    assert "ikke et billede" in out["reason"]


def test_billede_gaar_gennem_vision(tmp_path, monkeypatch):
    rod = tmp_path / "uploads"
    rod.mkdir()
    fil = rod / "frame.png"
    fil.write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 32)
    monkeypatch.setattr(mo, "_allowed_roots", lambda: [rod])
    monkeypatch.setattr(
        mo, "_describe_frame",
        lambda path, **kw: {"text": "en moerk baggrund", "provider": "ollama",
                            "model": "gemma4:31b-cloud"},
    )
    out = mo.observe_media(str(fil), question="hvad ser du?")
    assert out["status"] == "ok"
    assert out["kind"] == "image"
    assert out["observations"][0]["text"] == "en moerk baggrund"
    # Graensen skal foelge konklusionen.
    assert any("ingen observation af forløb" in x for x in out["limits"])


def test_billede_med_tomt_visionssvar_fejler_aerligt(tmp_path, monkeypatch):
    """Et tomt modelsvar maa ikke blive rapporteret som en observation."""
    rod = tmp_path / "uploads"
    rod.mkdir()
    fil = rod / "frame.png"
    fil.write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 32)
    monkeypatch.setattr(mo, "_allowed_roots", lambda: [rod])
    monkeypatch.setattr(
        mo, "_describe_frame",
        lambda path, **kw: {"text": " \n\t", "provider": "ollama", "model": "vision"},
    )
    monkeypatch.setattr(
        "core.services.vision_backend.active_visible_target", lambda: ("", ""),
    )

    out = mo.observe_media(
        str(fil), question="hvad ser du?", model="vision", provider="ollama",
    )

    assert out["status"] == "error"
    assert "tomt" in out["reason"]


def test_vision_fejl_er_ikke_en_tom_fil(tmp_path, monkeypatch):
    rod = tmp_path / "uploads"
    rod.mkdir()
    fil = rod / "frame.png"
    fil.write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 32)
    monkeypatch.setattr(mo, "_allowed_roots", lambda: [rod])

    def _boom(path, **kw):
        raise RuntimeError("modellen svarede ikke")

    monkeypatch.setattr(mo, "_describe_frame", _boom)
    out = mo.observe_media(str(fil))
    assert out["status"] == "error"
    assert "vision fejlede" in out["reason"]


def test_video_uden_gyldig_probe_fejler_aerligt(tmp_path, monkeypatch):
    rod = tmp_path / "uploads"
    rod.mkdir()
    fil = rod / "klip.webm"
    fil.write_bytes(b"x" * 64)
    monkeypatch.setattr(mo, "_allowed_roots", lambda: [rod])
    monkeypatch.setattr(mo, "probe_media",
                        lambda p: {"status": "error", "reason": "ugyldig"})
    out = mo.observe_media(str(fil))
    assert out["status"] == "error"
    assert "kunne ikke læse video" in out["reason"]


def test_video_rapporterer_frames_og_graenser(tmp_path, monkeypatch):
    rod = tmp_path / "uploads"
    rod.mkdir()
    fil = rod / "klip.webm"
    fil.write_bytes(b"x" * 64)
    monkeypatch.setattr(mo, "_allowed_roots", lambda: [rod])
    monkeypatch.setattr(mo, "probe_media", lambda p: {
        "status": "ok", "duration_s": 40.0, "format": "matroska,webm",
        "codec": "vp8", "width": 1920, "height": 1080, "nb_frames": 1000,
    })
    monkeypatch.setattr(mo, "extract_frames", lambda p, ts: [
        {"t": t, "status": "ok", "path": str(p), "bytes": 10} for t in ts
    ])
    monkeypatch.setattr(
        mo, "_describe_frame",
        lambda path, **kw: {"text": "fire lanes", "provider": "ollama",
                            "model": "gemma4:31b-cloud"},
    )
    out = mo.observe_media(str(fil), frames=[33, 34, 35])
    assert out["status"] == "ok"
    assert out["kind"] == "video"
    assert out["frames"] == [33.0, 34.0, 35.0]
    assert len(out["observations"]) == 3
    assert any("ØJEBLIKKE" in x for x in out["limits"])


def test_ingen_frame_observerbar_giver_fejl(tmp_path, monkeypatch):
    rod = tmp_path / "uploads"
    rod.mkdir()
    fil = rod / "klip.webm"
    fil.write_bytes(b"x" * 64)
    monkeypatch.setattr(mo, "_allowed_roots", lambda: [rod])
    monkeypatch.setattr(mo, "probe_media", lambda p: {
        "status": "ok", "duration_s": 10.0, "format": "webm",
        "codec": "vp8", "width": 10, "height": 10, "nb_frames": 10,
    })
    monkeypatch.setattr(mo, "extract_frames", lambda p, ts: [
        {"t": t, "status": "error", "reason": "dekodning fejlede"} for t in ts
    ])
    out = mo.observe_media(str(fil), count=2)
    assert out["status"] == "error"
    assert "ingen frames" in out["reason"]


# ── Observability: ingen billeddata i sporet ────────────────────────────

def test_observation_registreres_uden_billeddata(tmp_path, monkeypatch):
    sette: list[dict] = []

    class _FakeCentral:
        def observe(self, event, **kw):
            sette.append(event)

    monkeypatch.setattr(
        "core.services.central_core.central", lambda: _FakeCentral())
    mo._record_observation(
        path="/home/bs/.jarvis-v2/uploads/s/frame.png", kind="image",
        frames=[0.0], model="gemma4:31b-cloud", provider="ollama",
        run_id="r1", session_id="s1", ok=True,
    )
    assert len(sette) == 1
    ev = sette[0]
    assert ev["cluster"] == "vision"
    assert ev["nerve"] == "media_observation"
    # Kun NAVNET, ikke stien og ikke indholdet.
    assert ev["source"] == "frame.png"
    assert "/home/bs" not in str(ev)


# ── Regression: billeddata må ikke tabe mellem service, wrapper og kontekst ─

def test_billeddata_overlever_service_wrapper_og_kontekst(tmp_path, monkeypatch):
    """Regression (30/11-2026): arket blev bygget og derefter smidt væk.

    `_exec_observe_media` returnerede et tekst-kun svar, så Jarvis fik
    værktøjets begrænsningslinjer tilbage og intet billede — «egne øjne» var
    en tom påstand. Testen rammer alle TRE sømme i kæden, så tab i én af dem
    fanges: service → tool-wrapper → multimodal kontekst-assembly.
    """
    rod = tmp_path / "uploads"
    rod.mkdir()
    fil = rod / "frame.png"
    fil.write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 32)
    monkeypatch.setattr(mo, "_allowed_roots", lambda: [rod])
    ark = "data:image/png;base64,QUJD"
    monkeypatch.setattr(mo, "_data_url_for_file", lambda p: ark)
    monkeypatch.setattr(mo, "_record_observation", lambda **kw: None)
    # Modellen kan se → egne øjne (samme regel som read_attachment).
    monkeypatch.setattr(
        "core.services.vision_backend.active_visible_target",
        lambda: ("deepseek", "deepseek-v4-flash"),
    )
    monkeypatch.setattr(
        "core.services.vision_backend.model_can_see", lambda m: True,
    )

    # 1) SERVICE: arket følger med ud af observe_media.
    out = mo.observe_media(str(fil))
    assert out["status"] == "ok"
    assert out["mode"] == "own_eyes"
    assert out["image_data_url"] == ark

    # 2) WRAPPER: den samme URL må ikke tabes her (det var den ægte fejl).
    from core.tools.simple_tools_native import _exec_observe_media
    wrapped = _exec_observe_media({"path": str(fil)})
    assert wrapped["status"] == "ok"
    assert wrapped.get("image_data_url") == ark, (
        "tool-wrapperen tabte billeddata — så når billedet aldrig modellen")

    # 3) KONTEKST-ASSEMBLY: resultatet skal bære billedet ind i modellens tur.
    from core.services.visible_followup_results import to_followup_results
    trs = to_followup_results(
        tool_calls=[{"id": "tc1", "function": {"name": "observe_media"}}],
        round_results=[{"tool_name": "observe_media", "status": "ok",
                        "result": wrapped, "result_text": wrapped["text"]}],
        resolved_texts={0: wrapped["text"]},
    )
    assert len(trs) == 1
    assert trs[0].image_data_url == ark, (
        "kontekst-assembly tabte billeddata — modellen får tekst uden billede")
