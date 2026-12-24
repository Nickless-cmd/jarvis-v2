"""Kodeidentitet: /health melder den commit processen startede paa, og
deploy_efter_commit.sh fejler (rc 3) naar den ikke matcher."""
from __future__ import annotations

import json
import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "deploy_efter_commit.sh"


def _git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout.strip()


def test_boot_commit_er_head_ved_start_og_flytter_sig_ikke(tmp_path):
    from apps.api.jarvis_api import process_identity as pi

    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-qm", "a")
    first = _git(repo, "rev-parse", "HEAD")
    assert pi.read_head_sha(repo) == first
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-qm", "b")
    assert pi.read_head_sha(repo) != first
    # modul-variablen er fastfrosset ved import
    assert len(pi.BOOT_COMMIT) == 40 or pi.BOOT_COMMIT == ""


def test_health_eksponerer_boot_commit(monkeypatch):
    from apps.api.jarvis_api.routes import health as h

    monkeypatch.setattr(h, "BOOT_COMMIT", "a" * 40)
    r = h.health()
    assert r.commit_full == "a" * 40 and r.commit == "a" * 7


def _kør(tmp_path, reported, reported_rt="samme", historik=None):
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    _git(repo, "init", "-q")
    (repo / "scripts" / "deferred_restart.py").write_text("import sys; sys.exit(0)\n")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")
    head = _git(repo, "rev-parse", "HEAD")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    sc = bin_ / "systemctl"
    sc.write_text("#!/bin/sh\necho 'Tue 2099-01-01 00:00:00 UTC'\n")
    sc.chmod(0o755)
    def _server(rapporteret):
        body = json.dumps({"commit_full": head if rapporteret == "head" else rapporteret}).encode()

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200); self.end_headers(); self.wfile.write(body)
            def log_message(self, *a): pass
        s = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        return s

    srv = _server(reported)
    srv_rt = _server(reported if reported_rt == "samme" else reported_rt)
    log = tmp_path / "deploy.log"
    env = {**os.environ, "REPO": str(repo), "LOG": str(log), "PY": "python3", "HISTORIK": str(historik or tmp_path / "historik.log"),
           "PATH": f"{bin_}:{os.environ['PATH']}",
           "HEALTH_URL": f"http://127.0.0.1:{srv.server_port}/health",
           "RUNTIME_HEALTH_URL": f"http://127.0.0.1:{srv_rt.server_port}/health"}
    try:
        p = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, timeout=60)
    finally:
        srv.shutdown()
        srv_rt.shutdown()
    return p.returncode, log.read_text()


def test_script_ok_naar_koerende_commit_matcher(tmp_path):
    rc, log = _kør(tmp_path, "head")
    assert rc == 0 and "FAERDIG" in log


def test_script_fejler_naar_runtime_koerer_en_anden_kode_end_api(tmp_path):
    """Blandet kodeidentitet (målt 23/12-2026: api 758ef7dda, runtime b06e89acb) skal fejle, selv når api'en er på den nye commit."""
    rc, log = _kør(tmp_path, "head", reported_rt="c" * 40)
    assert rc == 3 and "BLANDET" in log and "FAERDIG" not in log


def test_script_fejler_naar_api_er_gammel_men_runtime_er_ny(tmp_path):
    rc, log = _kør(tmp_path, "d" * 40, reported_rt="head")
    assert rc == 3 and "FAERDIG" not in log


def test_script_fejler_naar_koerende_commit_er_en_anden(tmp_path):
    rc, log = _kør(tmp_path, "b" * 40)
    assert rc == 3
    assert "ADVARSEL" in log and "FAERDIG" not in log


def test_default_health_url_peger_paa_8080_ikke_80(tmp_path):
    """Port 80 svarer 308 (redirect) som `curl -fsS` ikke følger; default skal
    pege direkte på API'ets port 8080."""
    kilde = SCRIPT.read_text()
    assert ":80/health" not in kilde
    assert 'HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:8080/health}"' in kilde

    # Verificer også ved kørsel uden HEALTH_URL i miljøet, at curl kaldes med :8080/health.
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    _git(repo, "init", "-q")
    (repo / "scripts" / "deferred_restart.py").write_text("import sys; sys.exit(0)\n")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")
    head = _git(repo, "rev-parse", "HEAD")

    bin_ = tmp_path / "bin"
    bin_.mkdir()
    sc = bin_ / "systemctl"
    sc.write_text("#!/bin/sh\necho 'Tue 2099-01-01 00:00:00 UTC'\n")
    sc.chmod(0o755)

    captured_url = tmp_path / "curl_url.txt"
    fake_curl = bin_ / "curl"
    fake_curl.write_text(
        "#!/bin/sh\n"
        f'printf "%s\\n" "$*" >> "{captured_url}"\n'
        f'printf \'{{"commit_full":"%s"}}\\n\' "{head}"\n'
    )
    fake_curl.chmod(0o755)

    log = tmp_path / "deploy.log"
    env = {
        **os.environ,
        "REPO": str(repo),
        "LOG": str(log),
        "PY": "python3",
        "PATH": f"{bin_}:{os.environ['PATH']}",
    }
    env.pop("HEALTH_URL", None)

    p = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, timeout=60)
    assert p.returncode == 0, log.read_text()
    curl_args = captured_url.read_text().strip()
    assert "http://127.0.0.1:8080/health" in curl_args and "http://127.0.0.1:8011/health" in curl_args   # BEGGE enheder måles
    assert ":80/health" not in curl_args


def test_deploy_efterlader_varig_historik_med_start_og_slut(tmp_path):
    """24/12-2026: «hvem genstartede api'et kl. 21:50?» kunne ikke besvares; nu har hvert deploy en START- og en SLUT-linje med
    commit, bruger, terminal og slutstatus, og linjerne overlever det naeste deploy (append-only)."""
    h = tmp_path / "historik.log"
    (tmp_path / "a").mkdir()
    rc, _ = _kør(tmp_path / "a", "head", historik=h)
    hist = h.read_text().splitlines()
    assert rc == 0 and len(hist) == 2
    assert " START commit=" in hist[0] and "bruger=" in hist[0] and "tty=" in hist[0] and "forælder=" in hist[0]
    assert " SLUT rc=0 commit=" in hist[1]
    # fejlet deploy (forkert kodeidentitet, rc 3) logges ogsaa, og den gamle historik bevares
    (tmp_path / "b").mkdir()
    rc2, _ = _kør(tmp_path / "b", "b" * 40, historik=h)
    hist2 = h.read_text().splitlines()
    assert rc2 == 3 and hist2[:2] == hist and len(hist2) == 4 and " SLUT rc=3 " in hist2[3]
