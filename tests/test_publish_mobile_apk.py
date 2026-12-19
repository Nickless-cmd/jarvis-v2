"""Hvilke APK'er der beholdes når en ny lægges op.

To fejl er sket i den her mappe, i den rækkefølge:

  1. Der blev aldrig ryddet — 1,3 GB i 13 APK'er, én i brug.
  2. Da der endelig blev ryddet, røg ALT på nær den nye, og dermed den eneste
     rullebane der fandtes.

Testene holder på midtvejen: præcis ét skridt tilbage.
"""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

_sti = Path(__file__).resolve().parents[1] / "scripts" / "publish_mobile_apk.py"
_spec = importlib.util.spec_from_file_location("publish_mobile_apk", _sti)
pma = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pma)  # type: ignore[union-attr]

vaelg = pma.vaelg_hvad_der_slettes


def _apk(*koder: int) -> list[str]:
    return [f"jarvis-mobile-{k}.apk" for k in koder]


def test_beholder_den_nye_og_den_forrige():
    behold, slet = vaelg(_apk(127, 128, 129, 130), "jarvis-mobile-130.apk", "jarvis-mobile-129.apk")
    assert behold == _apk(130, 129)
    assert slet == _apk(128, 127)


def test_latest_json_og_andre_filer_roeres_ikke():
    """Oprydningen må kun kende APK'er. Manifestet ligger i samme mappe."""
    _, slet = vaelg(["latest.json", "noter.txt", *_apk(120, 121)],
                    "jarvis-mobile-121.apk", "jarvis-mobile-120.apk")
    assert slet == []


def test_foerste_udgivelse_i_en_tom_mappe():
    behold, slet = vaelg([], "jarvis-mobile-1.apk", None)
    assert behold == ["jarvis-mobile-1.apk"]
    assert slet == []


def test_manifest_der_peger_paa_en_fil_der_er_væk():
    """Sådan så mappen ud EFTER den hårde oprydning: manifestet pegede på 129,
    og 128 fandtes ikke længere. Så skal næstnyeste være rullebanen — ikke
    ingenting."""
    behold, slet = vaelg(_apk(129, 130), "jarvis-mobile-130.apk", "jarvis-mobile-128.apk")
    assert behold == _apk(130, 129)
    assert slet == []


def test_genudgivelse_af_samme_versionscode_taber_ikke_rullebanen():
    """Bygger man 130 om og lægger den op igen, er «forrige» stadig 130. Uden
    dette værn ville 129 blive slettet, og så var der intet at rulle tilbage
    til."""
    behold, slet = vaelg(_apk(128, 129, 130), "jarvis-mobile-130.apk", "jarvis-mobile-130.apk")
    assert behold == _apk(130, 129)
    assert slet == _apk(128)


def test_sorteres_paa_TAL_ikke_paa_tekst():
    """9 > 10 alfabetisk. En tekst-sortering ville beholde den forkerte og
    slette den nyeste rullebane — stille."""
    behold, _ = vaelg(_apk(8, 9, 10, 11), "jarvis-mobile-11.apk", None)
    assert behold == _apk(11, 10)


def test_navnet_udledes_af_versionskoden():
    assert pma.apk_navn(129) == "jarvis-mobile-129.apk"


def test_afviser_apk_med_anden_signatur_end_installeret_app(monkeypatch, tmp_path):
    monkeypatch.setattr(pma, "find_apksigner", lambda: "apksigner")
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(
        a[0], 0, "Signer #1 certificate SHA-256 digest: 0e2d72234ab8381a64885debc46799ef0581c109b165ee34d69066c6fb8c9cef\n", ""
    ))
    with pytest.raises(SystemExit, match="signatur"):
        pma.kontroller_apk_signatur(tmp_path / "ny.apk")


def test_tillader_samme_signatur_som_installeret_app(monkeypatch, tmp_path):
    monkeypatch.setattr(pma, "find_apksigner", lambda: "apksigner")
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(
        a[0], 0, f"Signer #1 certificate SHA-256 digest: {pma.MOBILE_INSTALL_SIGNER_SHA256}\n", ""
    ))
    pma.kontroller_apk_signatur(tmp_path / "ny.apk")


def test_local_publish_manifest_binds_exact_apk_sha256(monkeypatch, tmp_path):
    import hashlib
    import json
    import zipfile

    apk = tmp_path / 'fixture.apk'
    with zipfile.ZipFile(apk, 'w') as archive:
        archive.writestr('lib/arm64-v8a/libfixture.so', b'synthetic fixture')
    published = tmp_path / 'published'
    published.mkdir()
    monkeypatch.setattr(pma, 'kontroller_apk_signatur', lambda _apk: None)
    monkeypatch.setattr(pma, 'apk_version', lambda _apk: (7, '1.0'))
    assert pma.hovedet(['--apk', str(apk), '--version', '1.0', '--version-code', '7', '--notes', 'fixture', '--dir', str(published)]) == 0
    manifest = json.loads((published / 'latest.json').read_text())
    assert manifest['sha256'] == hashlib.sha256(apk.read_bytes()).hexdigest()
    assert (published / manifest['filename']).read_bytes() == apk.read_bytes()


def test_republish_same_version_with_different_bytes_preserves_current_release(monkeypatch, tmp_path):
    import json
    import zipfile

    apk = tmp_path / 'fixture.apk'
    with zipfile.ZipFile(apk, 'w') as archive:
        archive.writestr('lib/arm64-v8a/libfixture.so', b'new bytes')
    published = tmp_path / 'published'
    published.mkdir()
    current = published / 'jarvis-mobile-7.apk'
    current.write_bytes(b'old release')
    original_manifest = json.dumps({'version': '1.0', 'version_code': 7, 'filename': current.name})
    (published / 'latest.json').write_text(original_manifest)
    monkeypatch.setattr(pma, 'kontroller_apk_signatur', lambda _apk: None)
    monkeypatch.setattr(pma, 'apk_version', lambda _apk: (7, '1.0'))
    with pytest.raises(SystemExit):
        pma.hovedet(['--apk', str(apk), '--version', '1.0', '--version-code', '7', '--notes', 'fixture', '--dir', str(published)])
    assert current.read_bytes() == b'old release'
    assert (published / 'latest.json').read_text() == original_manifest


def test_failed_upload_removes_partial_staging_without_changing_manifest(monkeypatch, tmp_path):
    import zipfile
    apk = tmp_path / 'fixture.apk'
    with zipfile.ZipFile(apk, 'w') as archive:
        archive.writestr('lib/arm64-v8a/libfixture.so', b'synthetic fixture')
    published = tmp_path / 'published'
    published.mkdir()
    (published / 'latest.json').write_text('{"filename":"old.apk"}')
    monkeypatch.setattr(pma, 'kontroller_apk_signatur', lambda _apk: None)
    monkeypatch.setattr(pma, 'apk_version', lambda _apk: (7, '1.0'))
    original_run = subprocess.run
    def fail_copy(argv, *args, **kwargs):
        if argv[0] == 'cp':
            Path(argv[-1]).write_bytes(b'partial')
            return subprocess.CompletedProcess(argv, 1, '', 'fixture failure')
        return original_run(argv, *args, **kwargs)
    monkeypatch.setattr(pma.subprocess, 'run', fail_copy)
    with pytest.raises(SystemExit):
        pma.hovedet(['--apk', str(apk), '--version', '1.0', '--version-code', '7', '--notes', 'fixture', '--dir', str(published)])
    assert (published / 'latest.json').read_text() == '{"filename":"old.apk"}'
    assert list(published.glob('.jarvis-upload-*.tmp')) == []


def test_concurrent_publish_is_refused_before_touching_release(monkeypatch, tmp_path):
    import threading
    import zipfile
    apk = tmp_path / 'fixture.apk'
    with zipfile.ZipFile(apk, 'w') as archive:
        archive.writestr('lib/arm64-v8a/libfixture.so', b'synthetic fixture')
    published = tmp_path / 'published'
    published.mkdir()
    monkeypatch.setattr(pma, 'kontroller_apk_signatur', lambda _apk: None)
    monkeypatch.setattr(pma, 'apk_version', lambda _apk: (7, '1.0'))
    original = pma._kald
    entered, release = threading.Event(), threading.Event()
    def blocking(host, cmd, *, dry):
        if 'sha256sum' in cmd and '.jarvis-upload-' in cmd and not entered.is_set():
            entered.set()
            assert release.wait(5)
        return original(host, cmd, dry=dry)
    monkeypatch.setattr(pma, '_kald', blocking)
    args = ['--apk', str(apk), '--version', '1.0', '--version-code', '7', '--notes', 'fixture', '--dir', str(published)]
    errors = []
    def first():
        try: pma.hovedet(args)
        except BaseException as e: errors.append(e)
    worker = threading.Thread(target=first)
    worker.start()
    assert entered.wait(5)
    try:
        with pytest.raises(SystemExit):
            pma.hovedet(args)
    finally:
        release.set()
        worker.join(5)
    assert not worker.is_alive()
    assert errors == []
    assert not (published / '.publish.lock').exists()


def test_crashed_publisher_leaves_fail_closed_lock(monkeypatch, tmp_path):
    import sys
    import zipfile
    apk = tmp_path / 'fixture.apk'
    with zipfile.ZipFile(apk, 'w') as archive:
        archive.writestr('lib/arm64-v8a/libfixture.so', b'synthetic fixture')
    published = tmp_path / 'published'
    published.mkdir()
    started = tmp_path / 'started'
    worker_code = '''
import importlib.util, pathlib, sys, time
spec = importlib.util.spec_from_file_location('fixture_publisher', sys.argv[1])
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.kontroller_apk_signatur = lambda _: None
m.apk_version = lambda _: (7, '1.0')
original = m._kald
def blocking(host, cmd, *, dry):
    if 'sha256sum' in cmd and '.jarvis-upload-' in cmd:
        pathlib.Path(sys.argv[4]).write_text('started')
        time.sleep(60)
    return original(host, cmd, dry=dry)
m._kald = blocking
m.hovedet(['--apk', sys.argv[2], '--version', '1.0', '--version-code', '7', '--notes', 'fixture', '--dir', sys.argv[3]])
'''
    proc = subprocess.Popen([sys.executable, '-c', worker_code, str(_sti), str(apk), str(published), str(started)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        import time
        deadline = time.monotonic() + 10
        while not started.exists() and time.monotonic() < deadline:
            time.sleep(.02)
        assert started.exists()
        proc.kill()
        proc.wait(timeout=5)
        assert (published / '.publish.lock').is_dir()
        monkeypatch.setattr(pma, 'kontroller_apk_signatur', lambda _apk: None)
        monkeypatch.setattr(pma, 'apk_version', lambda _apk: (7, '1.0'))
        with pytest.raises(SystemExit):
            pma.hovedet(['--apk', str(apk), '--version', '1.0', '--version-code', '7', '--notes', 'fixture', '--dir', str(published)])
        assert not (published / 'latest.json').exists()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


def test_manifest_write_failure_preserves_previous_manifest(monkeypatch, tmp_path):
    import zipfile
    apk = tmp_path / 'fixture.apk'
    with zipfile.ZipFile(apk, 'w') as archive:
        archive.writestr('lib/arm64-v8a/libfixture.so', b'synthetic fixture')
    published = tmp_path / 'published'
    published.mkdir()
    old = '{"version_code":6,"filename":"old.apk"}'
    (published / 'latest.json').write_text(old)
    monkeypatch.setattr(pma, 'kontroller_apk_signatur', lambda _apk: None)
    monkeypatch.setattr(pma, 'apk_version', lambda _apk: (7, '1.0'))
    original = pma._kald
    def fail_manifest(host, command, *, dry):
        if command.startswith('cat > '):
            # Interrupt after partially writing the actual manifest destination.
            import shlex
            destination = shlex.split(command.splitlines()[0])[2]
            Path(destination).write_text('{')
            raise SystemExit('fixture interruption')
        return original(host, command, dry=dry)
    monkeypatch.setattr(pma, '_kald', fail_manifest)
    with pytest.raises(SystemExit):
        pma.hovedet(['--apk', str(apk), '--version', '1.0', '--version-code', '7', '--notes', 'fixture', '--dir', str(published)])
    assert (published / 'latest.json').read_text() == old
