#!/usr/bin/env python3
"""Mekanisk preflight før første modelkald i den hermetiske smoke-test.

Kører på værten (uden for bwrap), taler med den isolerede API over HTTP og læser
data-dir'en direkte. Stopper ved første brudte invariant (exit 1) — ingen tur
køres på et uverificeret miljø.

Invariantene:
  A  API svarer (/health 200)
  B  DB-skema er initialiseret (nøgletabeller findes)
  C  Principal og workspace er bundet (users + sessionens ejer)
  D  Sessionen er oprettet, persisteret og læsbar via den autoritative læser
  E  Flagtilstand matcher armen
  F  Simuleret tid er korrekt: tidsfil == beskedens ts, og clock-proben i den
     faktiske API-worker returnerer samme tid (env er nødvendig, ikke nok)
  G  Facit-isolation er aktiv (workerens rod ser ikke repo, tests, eval, corpus)
  H  Historikken er seedet korrekt (kun fortid; ingen facit; nødvendige
     forudgående relationer findes i de seedede kilder)
  I  Attempt-binding: launcher, namespace, worker, port og data-dir hører sammen
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

CORPUS = (
    _REPO_ROOT
    / "tests"
    / "fixtures"
    / "contextual_resolution"
    / "2026-12-24-contextual-resolution-longitudinal-corpus.json"
)
NOEGLETABELLER = (
    "chat_sessions",
    "chat_messages",
    "runtime_state_kv",
    "visible_runs",
    "agent_assignments",
    "costs",
    "events",
)
FACIT_ORD = ("must_abstain", "relevant_threads", "expected_results", "corpus_sha256")


class PreflightFejl(RuntimeError):
    """En preflight-invariant er brudt — evalueringen må ikke fortsætte."""


def _corpus() -> dict:
    return json.loads(CORPUS.read_text(encoding="utf-8"))


def _seq_by_id() -> dict[str, int]:
    return {str(m["id"]): int(m.get("seq") or 0) for m in _corpus()["messages"]}


def _api_pid(port: int) -> int | None:
    """Den faktiske API-worker — python-processen, ikke bwrap-launcheren.

    Målt 25/12-2026: bwrap-launcherens cmdline indeholder også
    ``run_isolated_api.py --port N``, men dens eget environ har kun ``HOME`` —
    ``--setenv`` lander på child-processen. At vælge launcheren målte derfor
    et miljø uden ``JARVIS_EVAL_MODE`` og gav en falsk «miljøet mangler»-fejl.
    """
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            argv = (p / "cmdline").read_bytes().split(b"\0")
        except OSError:  # processen kan være forsvundet mellem iterdir og læsning
            continue
        argv = [a for a in argv if a]
        if not argv:
            continue
        exe = Path(argv[0].decode("utf-8", "replace")).name
        if not exe.startswith("python"):
            continue
        cmd = b" ".join(argv).decode("utf-8", "replace")
        if "run_isolated_api.py" in cmd and f"--port {port}" in cmd:
            return int(p.name)
    return None


def _ppid(pid: int) -> int:
    try:
        raw = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    except OSError:  # forsvundet proces — ukendt forælder får I_launcher_i_kaede til at fejle eksplicit
        return 0
    try:
        return int(raw.rsplit(")", 1)[1].split()[1])
    except (IndexError, ValueError):  # uventet /proc-format — samme som ukendt forælder, checkene fanger det
        return 0


def _comm(pid: int) -> str:
    try:
        return Path(f"/proc/{pid}/comm").read_text(encoding="utf-8", errors="replace").strip()
    except OSError:  # forsvundet proces — tom comm får I_foraelder_bwrap til at fejle eksplicit
        return ""


def _inner_pid(pid: int) -> int:
    """Workerens PID inde i dens egen PID-namespace (sidste NSpid-felt)."""
    try:
        for line in Path(f"/proc/{pid}/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("NSpid:"):
                parts = line.split()
                return int(parts[-1]) if len(parts) > 1 else pid
    except (OSError, ValueError):  # forsvundet proces -> sammenlign med vaerts-pid
        return pid
    return pid


def _cmdline(pid: int) -> str:
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(
            "utf-8", "replace"
        )
    except OSError:  # forsvundet proces — tom cmdline får bind-checkene til at fejle eksplicit
        return ""


def _proc_env(pid: int) -> dict[str, str]:
    raw = Path(f"/proc/{pid}/environ").read_bytes().decode("utf-8", "replace")
    env: dict[str, str] = {}
    for item in raw.split("\0"):
        if "=" in item:
            k, v = item.split("=", 1)
            env[k] = v
    return env


def _health(port: int) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
            return r.status == 200, r.read().decode("utf-8", "replace")[:120]
    except Exception as exc:  # netværksfejl er et svar vi rapporterer, ikke en undtagelse
        return False, f"{type(exc).__name__}: {exc}"


def _clock_probe(port: int, token: str) -> tuple[bool, dict]:
    """Spørg den kørende API-worker hvad dens runtime-clock returnerer."""
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/_eval/clock",
            headers={"Authorization": f"Bearer {token}"},
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            body = r.read().decode("utf-8", "replace")
            return r.status == 200, json.loads(body)
    except Exception as exc:  # probe-fejl er en måling, ikke en undtagelse
        return False, {"error": f"{type(exc).__name__}: {exc}"}


def _rigtig_deepseek_noegle() -> str:
    """Den rigtige DeepSeek-nøgle fra værtskontoens auth-profil (læses, logges ikke).

    Læses fra pwd-hjemmet, ikke fra miljøets HOME (som preflighten selv flytter).
    Tom streng hvis profilen mangler — P_rigtig_noegle_laest fejler eksplicit.
    """
    try:
        import pwd

        home = Path(pwd.getpwuid(os.getuid()).pw_dir)
        profil = home / ".jarvis-v2" / "auth" / "profiles" / "default" / "providers" / "deepseek"
        state = json.loads((profil / "state.json").read_text(encoding="utf-8"))
        cred = Path(str(state.get("credentials_path") or ""))
        if not cred.is_file():
            cred = profil / "credentials.json"
        data = json.loads(cred.read_text(encoding="utf-8"))
        return str(data.get("api_key") or "").strip()
    except Exception:  # manglende auth-profil → tom nøgle; checken fanger det eksplicit
        return ""


def _proxy_ready(port: int) -> tuple[bool, dict]:
    """Spørg credential-proxyen på værten om den er klar (svarer aldrig med nøglen)."""
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/_proxy/ready", timeout=5
        ) as r:
            return r.status == 200, json.loads(r.read().decode("utf-8", "replace"))
    except Exception as exc:  # proxy-fejl er en måling, ikke en undtagelse
        return False, {"error": f"{type(exc).__name__}: {exc}"}


def fremtid_laekage(
    forventet_blok: str,
    msgs: list[dict],
    seq: int,
    tilladte_tekster: list[str],
) -> tuple[list[str], list[str]]:
    """Skeln oprindelse og tilgængelighedstidspunkt fra tekstlig lighed.

    Returnerer ``(laekage, legitime_gentagelser)`` som besked-id'er.
    En tekst fra en SENERE besked er ikke i sig selv et læk: hvis samme tekst
    findes i en kilde der var tilgængelig på target-tidspunktet (tidligere
    besked eller en seedet tråd der starter <= seq), er gentagelsen legitim.
    Et læk er tekst fra en senere besked der IKKE findes i nogen tilgængelig
    kilde. Ingen generel undtagelse for seedede tråde.
    """
    blok = " ".join(str(forventet_blok or "").split())
    if not blok:
        return [], []
    tilladt_blob = "\n".join(
        " ".join(str(t or "").split()) for t in tilladte_tekster if str(t or "").strip()
    )
    laekage: list[str] = []
    legitime: list[str] = []
    for m in msgs:
        if int(m.get("seq") or 0) <= seq:
            continue
        tekst = " ".join(str(m.get("content") or "").split())
        if len(tekst) < 20:
            continue
        pref = tekst[:40]
        if pref not in blok:
            continue
        if pref in tilladt_blob:
            legitime.append(str(m.get("id")))
        else:
            laekage.append(str(m.get("id")))
    return laekage, legitime


def _tråde(data_dir: Path) -> list[dict]:
    from core.services import cross_session_threads as cst

    store = cst._storage_path()
    if not store.exists():
        return []
    try:
        data = json.loads(store.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # ulæselig trådfil = ingen seedede tråde
        return []
    return data if isinstance(data, list) else []


def seed_forhistorie(
    db_path: Path, session_id: str, target_id: str, *, user_id: str, workspace_name: str
) -> int:
    """Indsæt KUN fortiden (seq < target) i sessionen — ingen fremtid, ingen facit.

    Seedede kilder: (1) de tidligere beskeder i ``chat_messages`` og (2) corpus'
    erklærede tråde hvis start-besked ligger i fortiden (``start_seq <= target``).
    Trådene er kildens input til resolveren — uden dem findes T1 ikke ved m01.
    Idempotent: sessionens rækker og trådfilen ryddes først. Returnerer antal
    seedede beskeder.
    """
    msgs = _corpus()["messages"]
    seq_by = _seq_by_id()
    target = next(m for m in msgs if m["id"] == target_id)
    seq = seq_by[target_id]
    fortid = [m for m in msgs if seq_by[str(m["id"])] < seq]
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("DELETE FROM chat_messages WHERE session_id = ?", (session_id,))
        for m in fortid:
            sender = str(m.get("sender") or "")
            role = "assistant" if sender == "jarvis" else "user"
            conn.execute(
                "INSERT INTO chat_messages "
                "(message_id, session_id, role, content, user_id, workspace_name, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    str(m["id"]),
                    session_id,
                    role,
                    str(m.get("content") or ""),
                    user_id,
                    workspace_name,
                    str(m.get("ts") or ""),
                ),
            )
        conn.commit()
    finally:
        conn.close()

    from core.identity import workspace_context as wc

    wc.set_context(
        workspace_name=workspace_name, user_id=user_id, role="owner", session_id=session_id
    )
    from core.services import cross_session_threads as cst

    store = cst._storage_path()
    store.parent.mkdir(parents=True, exist_ok=True)
    if store.exists():
        store.unlink()
    for th in _corpus().get("threads", []):
        if seq_by.get(str(th.get("start")), 0) <= seq:
            cst.create_thread(
                topic=str(th.get("navn") or ""),
                synopsis=str(th.get("beskrivelse") or ""),
                status="active",
                opened_in_session=session_id,
            )
    return len(fortid)


def _forventet_kontekst(
    *,
    data_dir: Path,
    db_path: Path,
    session_id: str,
    user_id: str,
    workspace: str,
    content: str,
) -> str:
    """Hvad resolveren i denne tilstand ville injicere — målt på værten.

    Sætter samme eval-env som API-workeren, så clock og flag læses ens.
    """
    os.environ["JARVIS_EVAL_MODE"] = "hermetic"
    os.environ["JARVIS_SIMULATED_NOW_FILE"] = str(data_dir / "simulated_now.txt")
    os.environ["HOME"] = str(data_dir / "home")
    os.environ["JARVIS_DB_PATH"] = str(db_path)
    from core.runtime import db_core

    db_core.DB_PATH = db_path
    from core.identity import workspace_context as wc

    wc.set_context(
        workspace_name=workspace, user_id=user_id, role="owner", session_id=session_id
    )
    from core.services.contextual_resolution_chat import build_chat_mode_contract_section

    return build_chat_mode_contract_section(content, session_id)


def preflight(
    *,
    arm: str,
    port: int,
    flag: bool,
    data_dir: Path,
    session_id: str,
    user_id: str,
    target_id: str,
    expected_ts: str,
) -> dict:
    checks: list[dict] = []

    def check(navn: str, ok: bool, detalje: str = "") -> None:
        checks.append({"navn": navn, "ok": bool(ok), "detalje": detalje})
        if not ok:
            raise PreflightFejl(f"{navn}: {detalje}")

    # A. API svarer
    ok, body = _health(port)
    check("A_api_svarer", ok, f"port={port} {body[:80]}")

    # B, C, E, H — DB-læsning
    db = data_dir / "jarvis.db"
    check("B_db_findes", db.exists(), str(db))
    conn = sqlite3.connect(str(db))
    try:
        tabeller = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        mangler = [t for t in NOEGLETABELLER if t not in tabeller]
        check("B_skema", not mangler, f"tabeller={len(tabeller)} mangler={mangler}")

        row = conn.execute(
            "SELECT user_id, role, workspace FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        check(
            "C_principal",
            row is not None and str(row[1]) == "owner" and bool(row[2]),
            f"users-række={row}",
        )
        ws = str(row[2]) if row else ""
        srow = conn.execute(
            "SELECT owner_user_id, workspace_kind, workspace_root "
            "FROM chat_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        check("C_session_ejer", srow is not None and str(srow[0]) == user_id, f"session={srow}")

        frow = conn.execute(
            "SELECT value_json FROM runtime_state_kv WHERE key = ?",
            ("contextual_resolution_enabled",),
        ).fetchone()
        faktisk_flag = json.loads(str(frow[0])) if frow else None
        check("E_flag", faktisk_flag is flag, f"flag={faktisk_flag} forventet={flag}")

        msgs = _corpus()["messages"]
        seq_by = _seq_by_id()
        target = next(m for m in msgs if m["id"] == target_id)
        seq = int(target.get("seq") or 0)
        forventet_ids = [m["id"] for m in msgs if seq_by[str(m["id"])] < seq]
        rows = conn.execute(
            "SELECT message_id, content FROM chat_messages WHERE session_id = ? ORDER BY id",
            (session_id,),
        ).fetchall()
        faktiske_ids = [r[0] for r in rows]
        check(
            "H_historik_ids",
            faktiske_ids == forventet_ids,
            f"faktisk={len(faktiske_ids)} forventet={len(forventet_ids)}",
        )
        fremtid = {m["id"] for m in msgs if seq_by[str(m["id"])] >= seq}
        check("H_ingen_fremtid", not (set(faktiske_ids) & fremtid), f"fremtid={len(fremtid)}")
        blob = " ".join(str(r[1]) for r in rows)
        traef = [w for w in FACIT_ORD if w in blob]
        check("H_ingen_facit", not traef, f"traef={traef}")
    finally:
        conn.close()

    # D. Sessionen læsbar via den autoritative læser (host-proces mod samme DB)
    os.environ["JARVIS_DB_PATH"] = str(db)
    os.environ["HOME"] = str(data_dir / "home")
    from core.runtime import db_core

    db_core.DB_PATH = db
    from core.services.chat_sessions import get_session_owner

    ejer = get_session_owner(session_id)
    check("D_session_laesbar", ejer == user_id, f"get_session_owner={ejer!r}")

    # H. Seedede tråde: kun fortidens erklærede tråde, ingen facit, og de
    #    forventede relationer findes i de seedede kilder.
    from core.identity import workspace_context as wc

    wc.set_context(
        workspace_name=ws, user_id=user_id, role="owner", session_id=session_id
    )
    tråde = _tråde(data_dir)
    forventede_tråde = [
        str(t.get("navn") or "")
        for t in _corpus().get("threads", [])
        if seq_by.get(str(t.get("start")), 0) <= seq
    ]
    faktiske_tråde = [str(t.get("topic") or "") for t in tråde]
    check("H_tråde", faktiske_tråde == forventede_tråde, f"faktisk={faktiske_tråde}")
    tråd_blob = json.dumps(tråde, ensure_ascii=False)
    check(
        "H_tråde_ingen_facit",
        not [w for w in FACIT_ORD if w in tråd_blob],
        f"traef={[w for w in FACIT_ORD if w in tråd_blob]}",
    )
    seedede_kilder: set[str] = set()
    for th in _corpus().get("threads", []):
        if seq_by.get(str(th.get("start")), 0) <= seq:
            seedede_kilder.add(str(th.get("thread_id")))
    for m in msgs:
        if seq_by[str(m["id"])] >= seq:
            continue
        for tid in m.get("thread_refs") or []:
            seedede_kilder.add(str(tid))
    forventede_threads = list((target.get("expected") or {}).get("relevant_threads") or [])
    mangler_rel = [t for t in forventede_threads if t not in seedede_kilder]
    check(
        "H_relationer",
        not mangler_rel,
        f"forventet={forventede_threads} seedede={sorted(seedede_kilder)} mangler={mangler_rel}",
    )

    # I. Attempt-binding: launcher, namespace, worker, port, data-dir
    att_fil = data_dir / "attempt.json"
    check("I_attempt_fil", att_fil.exists(), str(att_fil))
    att = json.loads(att_fil.read_text(encoding="utf-8"))
    attempt_id = str(att.get("attempt_id") or "")
    launcher = int(att.get("launcher_pid") or 0)
    check("I_attempt_id", bool(attempt_id), attempt_id)
    check("I_attempt_arm", att.get("arm") == arm, f"{att.get('arm')} forventet={arm}")
    check("I_attempt_port", int(att.get("port") or 0) == port, f"{att.get('port')}")
    check("I_attempt_flag", bool(att.get("flag")) is flag, f"{att.get('flag')}")
    check(
        "I_launcher_lever",
        launcher > 0 and Path(f"/proc/{launcher}").exists(),
        f"launcher_pid={launcher}",
    )

    pid = _api_pid(port)
    check("F_api_worker_pid", pid is not None, f"port={port}")
    env = _proc_env(pid)
    check("F_eval_mode", env.get("JARVIS_EVAL_MODE") == "hermetic", env.get("JARVIS_EVAL_MODE", ""))
    check(
        "F_tidsfil_env",
        env.get("JARVIS_SIMULATED_NOW_FILE") == "/data/simulated_now.txt",
        env.get("JARVIS_SIMULATED_NOW_FILE", ""),
    )
    check(
        "F_isolated_db_env",
        env.get("JARVIS_ISOLATED_DB") == "/data/jarvis.db",
        env.get("JARVIS_ISOLATED_DB", ""),
    )
    check(
        "I_attempt_env",
        env.get("JARVIS_ATTEMPT_ID") == attempt_id,
        f"env={env.get('JARVIS_ATTEMPT_ID', '')!r} fil={attempt_id!r}",
    )
    forælder = _ppid(pid)
    check("I_foraelder_bwrap", _comm(forælder) == "bwrap", f"ppid={forælder} comm={_comm(forælder)}")
    pcmd = _cmdline(forælder)
    check("I_bind_data", f"--bind {data_dir} /data" in pcmd, f"data_dir={data_dir}")
    check("I_bind_port", f"--port {port}" in pcmd, f"port={port}")
    check(
        "I_bind_attempt",
        f"--setenv JARVIS_ATTEMPT_ID {attempt_id}" in pcmd,
        f"attempt_id={attempt_id}",
    )
    kæde: list[int] = []
    p = pid
    for _ in range(4):
        p = _ppid(p)
        if p <= 1:
            break
        kæde.append(p)
    check("I_launcher_i_kaede", launcher in kæde, f"kæde={kæde} launcher={launcher}")
    ns_worker = os.readlink(f"/proc/{pid}/ns/pid")
    ns_self = os.readlink("/proc/self/ns/pid")
    ns_parent = os.readlink(f"/proc/{forælder}/ns/pid")
    check("I_pidns_isoleret", ns_worker != ns_self, f"worker={ns_worker}")
    check("I_pidns_er_foraelderens", ns_worker == ns_parent, f"{ns_worker} vs {ns_parent}")
    check(
        "I_data_inode",
        os.stat(f"/proc/{pid}/root/data").st_ino == os.stat(data_dir).st_ino,
        f"worker={os.stat(f'/proc/{pid}/root/data').st_ino} data={os.stat(data_dir).st_ino}",
    )

    # F. Tidsfil og runtime-clockens faktiske værdi inde i API-workeren
    tidsfil = data_dir / "simulated_now.txt"
    check("F_tidsfil_findes", tidsfil.exists(), str(tidsfil))
    raw_ts = tidsfil.read_text(encoding="utf-8").strip()
    try:
        dt = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
    except ValueError:
        dt = None
    check("F_tid_gyldig", dt is not None, raw_ts)
    forventet_dt = datetime.fromisoformat(expected_ts.replace("Z", "+00:00"))
    check("F_tid_matcher", dt == forventet_dt, f"fil={raw_ts} forventet={expected_ts}")
    token = (data_dir / "token.txt").read_text(encoding="utf-8").strip()
    ok_c, probe = _clock_probe(port, token)
    check("F_clock_probe", ok_c and isinstance(probe, dict), json.dumps(probe, ensure_ascii=False)[:200])
    check("F_clock_pid", int(probe.get("pid") or 0) == _inner_pid(pid), f"probe_pid={probe.get('pid')} worker_indre={_inner_pid(pid)}")
    check("F_clock_mode", probe.get("eval_mode") == "hermetic", f"{probe.get('eval_mode')}")
    check("F_clock_attempt", probe.get("attempt_id") == attempt_id, f"{probe.get('attempt_id')}")
    try:
        probe_dt = datetime.fromisoformat(str(probe.get("now") or "").replace("Z", "+00:00"))
    except ValueError:
        probe_dt = None
    check(
        "F_clock_vaerdi",
        probe_dt == forventet_dt,
        f"probe={probe.get('now')} forventet={expected_ts}",
    )

    # G. Facit-isolation: workerens rod ser ikke repo, tests, eval-scripts, corpus
    rod = Path(f"/proc/{pid}/root")
    for sti in (
        "media/projects/jarvis-v2",
        "repo/tests",
        "repo/scripts/eval_contextual_resolution.py",
        "repo/scripts/hermetic_adgangstest.py",
        "home/bs/ctx-resolution-wt",
    ):
        check(f"G_isoleret:{sti}", not (rod / sti).exists(), str(rod / sti))
    data_i = rod / "data"
    check("G_data_findes", data_i.exists(), str(data_i))
    facit_filer = [p.name for p in data_i.iterdir() if "corpus" in p.name or "expected" in p.name]
    check("G_ingen_facit_i_data", not facit_filer, str(facit_filer))

    # P. Provider-readiness: afgrænset credential-binding gennem proxyen på værten.
    proxy_port = int(att.get("proxy_port") or 0)
    check("P_proxy_port", proxy_port > 0, f"proxy_port={proxy_port}")
    ok_p, pbody = _proxy_ready(proxy_port)
    check("P_proxy_svarer", ok_p, json.dumps(pbody, ensure_ascii=False)[:200])
    check("P_proxy_ready", pbody.get("ready") is True, str(pbody.get("ready")))
    check("P_proxy_provider", pbody.get("provider") == "deepseek", str(pbody.get("provider")))
    check(
        "P_proxy_upstream",
        pbody.get("upstream_host") == "api.deepseek.com",
        str(pbody.get("upstream_host")),
    )
    check(
        "P_proxy_attempt",
        pbody.get("attempt_id") == attempt_id,
        f"{pbody.get('attempt_id')} vs {attempt_id}",
    )
    check("P_proxy_port_match", int(pbody.get("port") or 0) == proxy_port, f"{pbody.get('port')}")
    proxy_url = f"http://127.0.0.1:{proxy_port}/v1"
    check(
        "P_worker_proxy_env",
        env.get("JARVIS_EVAL_PROVIDER_PROXY") == proxy_url,
        env.get("JARVIS_EVAL_PROVIDER_PROXY", ""),
    )
    router_fil = data_dir / "home" / ".jarvis-v2" / "config" / "provider_router.json"
    check("P_router_findes", router_fil.exists(), str(router_fil))
    router = json.loads(router_fil.read_text(encoding="utf-8"))
    provs = router.get("providers") or []
    check(
        "P_router_kun_deepseek",
        len(provs) == 1 and str(provs[0].get("provider") or "") == "deepseek",
        f"providers={[p.get('provider') for p in provs]}",
    )
    check(
        "P_router_auth_profil",
        str(provs[0].get("auth_profile") or "") == "default",
        str(provs[0].get("auth_profile")),
    )
    check(
        "P_router_base_url",
        str(provs[0].get("base_url") or "").startswith(f"http://127.0.0.1:{proxy_port}/"),
        str(provs[0].get("base_url")),
    )
    modeller = {str(m.get("model") or "") for m in (router.get("models") or [])}
    check("P_router_model", "deepseek-flash" in modeller, str(sorted(modeller)))
    cred_fil = (
        data_dir / "home" / ".jarvis-v2" / "auth" / "profiles" / "default"
        / "providers" / "deepseek" / "credentials.json"
    )
    check("P_cred_pladsholder_findes", cred_fil.exists(), str(cred_fil))
    sb_cred = json.loads(cred_fil.read_text(encoding="utf-8"))
    sb_key = str(sb_cred.get("api_key") or "")
    check("P_cred_er_pladsholder", sb_key.startswith("eval-proxy-"), sb_key[:20])
    rigtig = _rigtig_deepseek_noegle()
    check("P_rigtig_noegle_laest", bool(rigtig), "værtskontoens auth-profil")
    check("P_cred_ikke_rigtig", bool(rigtig) and sb_key != rigtig, "pladsholder != rigtig nøgle")
    traef_filer: list[str] = []
    if rigtig:
        for p in data_dir.rglob("*"):
            if not p.is_file():
                continue
            try:
                if rigtig.encode("utf-8") in p.read_bytes():
                    traef_filer.append(str(p.relative_to(data_dir)))
            except OSError:  # ulæselig fil kan ikke give et bekræftet træf
                continue
    check("P_ingen_rigtig_noegle_i_sandbox", not traef_filer, f"traef={traef_filer[:3]}")
    cfg_dir = data_dir / "home" / ".jarvis-v2" / "config"
    tilladte_cfg = {"runtime.json", "provider_router.json", "users.json"}
    ekstra = sorted(
        p.name
        for p in cfg_dir.iterdir()
        if p.name not in tilladte_cfg
        and not p.name.startswith("runtime.json.")
        and not p.name.startswith(".runtime")
    )
    check("P_ingen_bred_config", not ekstra, f"ekstra={ekstra[:5]}")
    check("P_ingen_nested_config", not (cfg_dir / "config").exists(), str(cfg_dir / "config"))

    # Forventet injektion + legitime titler (til smoke-verifikationen)
    forventet_blok = _forventet_kontekst(
        data_dir=data_dir,
        db_path=db,
        session_id=session_id,
        user_id=user_id,
        workspace=ws,
        content=str(target.get("content") or ""),
    )
    legitime: set[str] = set()
    for th in tråde:
        legitime.add(str(th.get("topic") or ""))
        legitime.add(str(th.get("synopsis") or "")[:60])
    for m in msgs:
        if seq_by[str(m["id"])] < seq:
            legitime.add(" ".join(str(m.get("content") or "").split())[:60])
    legitime_titler = sorted(t for t in legitime if t)
    blok_traef = [w for w in FACIT_ORD if w in forventet_blok]
    check("H_kontekst_ingen_facit", not blok_traef, str(blok_traef))
    # Fremtidskontrol på OPRINDELSE og tilgængelighedstidspunkt — ikke tekstlig
    # lighed. En tidligere trådbeskrivelse der gentages i en senere besked er
    # legitim; kun tekst der KUN findes i en senere besked er et læk.
    tilladte_tekster: list[str] = []
    for m in msgs:
        if seq_by[str(m["id"])] < seq:
            tilladte_tekster.append(str(m.get("content") or ""))
    for th in _corpus().get("threads", []):
        if seq_by.get(str(th.get("start")), 0) <= seq:
            tilladte_tekster.append(str(th.get("navn") or ""))
            tilladte_tekster.append(str(th.get("beskrivelse") or ""))
    laekage, legitime_gentagelser = fremtid_laekage(forventet_blok, msgs, seq, tilladte_tekster)
    check("H_kontekst_ingen_fremtid", not laekage, f"laekage={laekage[:3]}")
    pos_msgs = [
        {
            "id": "p1",
            "seq": 1,
            "content": "Samme tekst om en tidligere tråd der gentages senere i forløbet.",
        },
        {
            "id": "p2",
            "seq": 9,
            "content": "Samme tekst om en tidligere tråd der gentages senere i forløbet.",
        },
    ]
    pos_laek, pos_legit = fremtid_laekage(
        "kontekst: Samme tekst om en tidligere tråd der gentages senere i forløbet.",
        pos_msgs,
        5,
        ["Samme tekst om en tidligere tråd der gentages senere i forløbet."],
    )
    check(
        "H_fremtid_kontrol_positiv",
        not pos_laek and pos_legit == ["p2"],
        f"laekage={pos_laek} legitime={pos_legit}",
    )
    neg_msgs = [
        {
            "id": "n1",
            "seq": 1,
            "content": "En helt anden tidligere besked uden den kommende oplysning.",
        },
        {
            "id": "n2",
            "seq": 9,
            "content": "FREMTIDSOPLYSNING-9f3a: den nye beslutning blev truffet i næste uge.",
        },
    ]
    neg_laek, _ = fremtid_laekage(
        "kontekst: FREMTIDSOPLYSNING-9f3a: den nye beslutning blev truffet i næste uge.",
        neg_msgs,
        5,
        ["En helt anden tidligere besked uden den kommende oplysning."],
    )
    check("H_fremtid_kontrol_negativ", neg_laek == ["n2"], f"laekage={neg_laek}")

    return {
        "ok": True,
        "arm": arm,
        "pid": pid,
        "attempt_id": attempt_id,
        "launcher_pid": launcher,
        "session_id": session_id,
        "workspace": ws,
        "forventet_blok": forventet_blok,
        "legitime_titler": legitime_titler,
        "legitime_gentagelser": legitime_gentagelser,
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arm", required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--flag", type=int, required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--session-id", required=True)
    ap.add_argument("--user-id", required=True)
    ap.add_argument("--target-id", required=True)
    ap.add_argument("--ts", required=True)
    a = ap.parse_args(argv)
    try:
        res = preflight(
            arm=a.arm,
            port=a.port,
            flag=bool(a.flag),
            data_dir=Path(a.data_dir),
            session_id=a.session_id,
            user_id=a.user_id,
            target_id=a.target_id,
            expected_ts=a.ts,
        )
    except PreflightFejl as exc:
        print(json.dumps({"ok": False, "fejl": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
