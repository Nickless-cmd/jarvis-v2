"""OS-håndhævet testisolation: pytest kører i et bwrap-namespace uden produktions-state.

`tests/conftest.py` kalder `ensure_isolated()` ved load. Findes en produktionsdatabase
på maskinen, og er processen ikke allerede i namespace'et, re-exec'er den pytest under
bwrap hvor produktions-state-mapperne er erstattet af tomme, read-only tmpfs. Det gør
den almindelige `pytest`-kørsel — agenternes såvel som min egen — til den isolerede
vej; et frivilligt shell-script ville ikke være nok, fordi den almindelige kørsel så
stadig kunne ramme prod.

Grænsen er mount-namespace'et, ikke et miljøflag: hverken barn, børnebarn eller et
direkte `sqlite3.connect` uden `db_core`-import kan åbne filen, uanset HOME,
JARVIS_HOME, JARVIS_STATE_DIR, symlink eller relativ sti. Værnet i `db_core` er kun
et tripwire mod utilsigtede skrivninger i den almindelige kørsel.

Rodfilsystemet bindes READ-ONLY (`--ro-bind / /`); kun /tmp er tmpfs. Ingen generel
skrivbar binding af værten.

PID-grænse — TO niveauer, som ikke må forveksles:

* **Samlet testgrænse** (`TEST_PIDS_MAX`): et `systemd-run --user --scope -p TasksMax=N`
  lagt UDEN for bwrap, før `--unshare-pid`. Den dækker HELE testtræet — nested bwrap
  og subprocesser inklusive (målt 17/12/2026: nested bwrap står i samme scope,
  `pids.max` = N, `pids.current` 7, og en fork-bombe rammes af kernen).
* **Individuel agent-grænse**: den sætter `agent_sandbox` selv, pr. sandbox. Den kan
  IKKE oprettes herfra — inde i et pid-namespace svarer `systemd-run --user`
  «No data available» på sd-bus-forbindelsen (målt 17/12/2026), så agenten bruger
  RLIMIT_NPROC inde i sit eget user-namespace (se `agent_sandbox.nproc_limit`).

Den samlede grænse er altså ikke en erstatning for agentens egen, og omvendt.
"""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

#: Sat af bwrap-argv'en; markerer at processen allerede er i namespace'et.
NS_ENV = "JARVIS_TEST_NS"
#: Stien til den produktionsdatabase der blev maskeret — bruges til fail-closed kontrol.
PROD_ENV = "JARVIS_TEST_NS_PROD"

#: Samlet PID-grænse for hele testhierarkiet — cgroup TasksMax på yder-scope'et.
#: Scope'et lægges UDEN for bwrap: inde i et pid-namespace kan `systemd-run --user`
#: ikke forbinde til bruger-manageren (målt 17/12/2026), så den individuelle
#: agent-scope kan ikke oprettes derinde.
TEST_PIDS_MAX = 512

REPO_ROOT = Path(__file__).resolve().parents[2]


def prod_state_dirs(environ: dict | None = None, home: Path | None = None) -> list[Path]:
    """De state-mapper der kan rumme produktionsdatabasen, ud fra miljøet.

    Dækker både standardstien (`$HOME/.jarvis-v2/state`) og de to env-styringer
    i `core.runtime.config`: `JARVIS_HOME/state` og `JARVIS_STATE_DIR`.
    """
    env = os.environ if environ is None else environ
    hjem = Path(home) if home is not None else Path(env.get("HOME") or Path.home())
    kandidater = [hjem / ".jarvis-v2" / "state"]
    if env.get("JARVIS_STATE_DIR"):
        kandidater.append(Path(env["JARVIS_STATE_DIR"]).expanduser())
    if env.get("JARVIS_HOME"):
        kandidater.append(Path(env["JARVIS_HOME"]).expanduser() / "state")
    ud: list[Path] = []
    set_: set[Path] = set()
    for k in kandidater:
        try:
            n = k.resolve()
        except OSError:
            n = k
        if n not in set_:
            set_.add(n)
            ud.append(n)
    return ud


def prod_db_paths(environ: dict | None = None, home: Path | None = None) -> list[Path]:
    """Produktionsdatabasens fil pr. kandidat-mappe (inkl. WAL/SHM-søskende)."""
    ud: list[Path] = []
    for d in prod_state_dirs(environ, home):
        ud += [d / "jarvis.db", d / "jarvis.db-wal", d / "jarvis.db-shm"]
    return ud


def prod_db_exists(environ: dict | None = None, home: Path | None = None) -> bool:
    """Findes en produktionsdatabase på denne maskine?"""
    return any(p.exists() for p in prod_db_paths(environ, home))


def mount_fstype(path: Path | str) -> str | None:
    """Fstype for det mount der dækker `path` (nærmeste mountpunkt), eller None.

    Læses fra `/proc/self/mountinfo` — den faktiske kerne-tilstand, ikke et flag.
    Det er dét der afgør om maskeringen findes: en tom mappe er ikke en tmpfs.
    """
    target = str(path)
    bedste_len = -1
    bedste: str | None = None
    try:
        tekst = Path("/proc/self/mountinfo").read_text(encoding="utf-8", errors="replace")
    except OSError:  # mountinfo findes ikke her (fx ikke-Linux) → ingen måling, ikke «ikke maskeret»
        return None
    for linje in tekst.splitlines():
        dele = linje.split(" - ", 1)
        if len(dele) != 2:
            continue
        felter = dele[0].split()
        if len(felter) < 5:
            continue
        punkt = felter[4]
        if not (target == punkt or target.startswith(punkt.rstrip("/") + "/")):
            continue
        if len(punkt) > bedste_len:
            rest = dele[1].split()
            if rest:
                bedste_len = len(punkt)
                bedste = rest[0]
    return bedste


def masking_verified(prod_dirs: list[Path] | None = None) -> bool:
    """Er hver eksisterende produktions-state-mappe dækket af en tmpfs?

    Miljøflaget `JARVIS_TEST_NS` alene erklærer intet: denne funktion måler den
    faktiske mount-tabel. Er maskeringen der ikke, er processen ikke isoleret.
    """
    dirs = list(prod_dirs if prod_dirs is not None else prod_state_dirs())
    if not dirs:
        return False
    return all(mount_fstype(d) == "tmpfs" for d in dirs if d.exists()) and any(
        d.exists() for d in dirs
    )


def _scope_env(environ: dict | None = None) -> dict[str, str]:
    """Miljøet `systemd-run --user` skal bruge.

    En systemd-service har ofte hverken `XDG_RUNTIME_DIR` eller
    `DBUS_SESSION_BUS_ADDRESS` (målt 17/12/2026: uden dem fejler kaldet med
    «$DBUS_SESSION_BUS_ADDRESS and $XDG_RUNTIME_DIR not defined»).
    """
    env = dict(os.environ if environ is None else environ)
    runtime = f"/run/user/{os.getuid()}"
    if not env.get("XDG_RUNTIME_DIR") and os.path.isdir(runtime):
        env["XDG_RUNTIME_DIR"] = runtime
    if not env.get("DBUS_SESSION_BUS_ADDRESS") and os.path.exists(f"{runtime}/bus"):
        env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={runtime}/bus"
    return env


def scope_prefix(limit: int = TEST_PIDS_MAX) -> list[str]:
    """`systemd-run --user --scope -p TasksMax=N` — den SAMLEDE grænse for testtræet.

    Returnerer `[]` når systemd-run ikke findes (fx CI uden systemd). Lægges først i
    argv'en, altså uden for bwrap.
    """
    exe = shutil.which("systemd-run")
    if not exe:
        return []
    return [exe, "--user", "--scope", "--quiet", "--collect", "-p", f"TasksMax={int(limit)}"]


def stop_scope(unit: str) -> bool:
    """Stop en transient scope-unit (``<unit>.scope``). Returnerer om kaldet lykkedes.

    MÅLT 20/12-2026: ``systemctl --user stop <unit>`` uden ``.scope``-suffiks giver
    exit 5 («Unit … .service not loaded»), og en dræbt ``systemd-run``-wrapper
    efterlader kommandoen kørende i scope'en. Kun stop af selve scope-enheden
    dræber hele cgroup'en.
    """
    exe = shutil.which("systemctl")
    if not exe:
        return False
    try:
        svar = subprocess.run(
            [exe, "--user", "stop", f"{unit}.scope"],
            env=_scope_env(),
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):  # systemctl svarer ikke → intet stop muligt
        return False
    return svar.returncode == 0


def run_in_own_scope(
    argv: list[str],
    *,
    timeout_s: float,
    cwd: str | None = None,
    env: dict[str, str] | None = None,
    tasks_max: int = TEST_PIDS_MAX,
    unit_prefix: str = "jarvis-maaling",
) -> subprocess.CompletedProcess:
    """Kør ``argv`` i sin EGEN cgroup-scope, uden for kaldeprocessens cgroup.

    MÅLT 20/12-2026: ``desk_render_capability`` og ``desk_pacing_capability`` startede
    ``npx vitest run`` med ``subprocess.run`` inde i runtime-processen, så vitest'
    hukommelse blev bogført på ``jarvis-runtime.service``s cgroup (``MemoryMax=7 GiB``).
    Ni OOM-kills fra 16. til 20. december fulgte; fire havde aktive Vitest-underprocesser
    i cgroup'en.

    To ting skal begge på plads, og den anden er let at overse:

    1. Processen skal i en ANDEN cgroup — ``systemd-run --user --scope``.
    2. Ved timeout skal hele scope'en stoppes. ``subprocess.run(timeout=)`` dræber kun
       det direkte barn, og MÅLT: dræbes ``systemd-run`` med SIGKILL, lever kommandoen
       videre i scope'en. Derfor ``stop_scope()``, som stopper enheden.

    Findes ``systemd-run`` ikke (CI uden systemd), kører kommandoen direkte — som før.
    Kaster ``subprocess.TimeoutExpired`` efter at scope'en er stoppet.
    """
    prefix = scope_prefix(tasks_max)
    if not prefix:
        return subprocess.run(
            argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout_s
        )
    unit = f"{unit_prefix}-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    # Python kan selv forsvinde, før timeout-vagten når at stoppe alle
    # testprocesser. Giv hele gruppen et uafhængigt loft i systemd.
    limits = [
        "-p", f"RuntimeMaxSec={max(1, math.ceil(timeout_s)) + 5}s",
        "-p", "MemoryMax=4G", "-p", "MemorySwapMax=512M",
    ]
    fuld = [*prefix, *limits, f"--unit={unit}", "--", *argv]
    proc = subprocess.Popen(
        fuld,
        cwd=cwd,
        env=_scope_env(env),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        ud, fejl = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        stop_scope(unit)
        proc.kill()
        proc.communicate()
        raise
    return subprocess.CompletedProcess(fuld, proc.returncode, ud, fejl)


def current_pids_max() -> int | None:
    """`pids.max` for den cgroup processen står i (numerisk), eller None.

    Måler den faktiske kerne-tilstand — ikke om et flag er sat.
    """
    try:
        sti = Path("/proc/self/cgroup").read_text(encoding="utf-8").strip().split("::", 1)[-1]
    except OSError:  # /proc/self/cgroup kan ikke læses → ingen cgroup at måle
        return None
    try:
        tekst = (Path("/sys/fs/cgroup") / sti.lstrip("/") / "pids.max").read_text(encoding="utf-8").strip()
    except OSError:  # cgroup-v2-hierarkiet er ikke monteret her → ingen grænse målt
        return None
    return int(tekst) if tekst.isdigit() else None


def scope_verified(limit: int = TEST_PIDS_MAX) -> bool:
    """Er den samlede grænse sat? `pids.max` ≤ limit betyder en overordnet cgroup
    håndhæver den for hele undertræet — nested bwrap og subprocesser inklusive."""
    nuværende = current_pids_max()
    return nuværende is not None and nuværende <= limit


#: Produktions-state-stierne som processen SÅ DEM VED START. Gaten må ikke læse
#: den aktuelle `HOME`: en test der monkeypatcher HOME (fx for at isolere en
#: kanari-fil) ville ellers få målingen til at pege på en tom tmp-mappe og
#: fejlagtigt slukke RLIMIT_NPROC-fallbacket — eller det modsatte.
_STARTUP_PROD_DIRS: list[Path] = prod_state_dirs()


def nproc_fallback_allowed() -> bool:
    """Er RLIMIT_NPROC-fallbacket tilladt i DENNE proces?

    Kraever to målte forhold, ikke et flag og ikke et pid-namespace:
    1. hver produktions-state-mappe (fra processtart) er dækket af tmpfs
       (mountinfo), og
    2. en overordnet cgroup håndhæver ``pids.max <= TEST_PIDS_MAX``.

    Uden for det er agent-sandbokens pids-kontrakt fail-closed: RLIMIT_NPROC er
    svagere end cgroup (en agent kan lave et nested user-namespace og få en frisk
    ucounts-tælling, målt 17/12/2026).
    """
    return masking_verified(_STARTUP_PROD_DIRS) and scope_verified()


def bwrap_launcher(bwrap: str | None = None) -> str:
    """En bwrap-sti uden for AppArmor-profilen `bwrap//&unpriv_bwrap`.

    Målt 17/12-2026: containeren bærer profilen `bwrap//&unpriv_bwrap`, og den
    arves af børn. Inde i vores namespace nægter den at oprette nestede navnerum,
    så agent-sandbokens egen bwrap (som de 20 parking-tests bruger) fejler med
    «No permissions to create a new namespace». En kopi af binæret på en anden
    sti er ikke bundet til profilen og kan derfor oprette det nestede navnerum.
    """
    ægte = bwrap or shutil.which("bwrap")
    if not ægte:
        return ""
    kopi = Path(tempfile.gettempdir()) / f"jarvis-bwrap-{os.getuid()}"
    try:
        src = Path(ægte)
        if not kopi.exists() or kopi.stat().st_size != src.stat().st_size:
            shutil.copy2(src, kopi)
            os.chmod(kopi, 0o755)
        return str(kopi)
    except OSError:  # kopien kan ikke skrives (fx read-only /tmp) → den ægte bwrap er stadig en gyldig launcher
        return ægte


_WORKTREE_MAPPE = "agent-worktrees"


def _worktree_under_shadowed(cwd: str | None, dirs: list[Path]) -> Path | None:
    """Worktree-roden ``<state>/agent-worktrees/<agent>/<assignment>`` hvis ``cwd`` ligger i en.

    Agenternes worktrees lever inde i den state-mappe som maskeringen ellers dækker helt, så
    ``--chdir`` til dem fejlede med «Can't chdir ... No such file or directory» (målt 18/12-2026:
    tre agentforsøg døde på det). Returnerer ``None`` for enhver anden sti — også den skyggede
    mappe selv, som rummer produktionsbasen.
    """
    if not cwd:
        return None
    try:
        p = Path(cwd).resolve()
    except OSError:  # en cwd der ikke kan opløses ligger ikke i en worktree — intet at binde
        return None
    for d in dirs:
        try:
            rel = p.relative_to(Path(d).resolve())
        except (ValueError, OSError):  # ikke under denne skyggede mappe (eller uopløselig) — prøv den næste
            continue
        if len(rel.parts) >= 3 and rel.parts[0] == _WORKTREE_MAPPE:
            return Path(d).joinpath(*rel.parts[:3])
    return None


def build_bwrap_argv(
    python_exe: str,
    pytest_args: list[str],
    *,
    prod_dirs: list[Path] | None = None,
    cwd: str | None = None,
    bwrap: str | None = None,
    pids_limit: int = TEST_PIDS_MAX,
) -> list[str]:
    """Byg bwrap-argv'en: ro-bind hele roden, tom read-only tmpfs over hver prod-state.

    Mounts anvendes i rækkefølge, så `--tmpfs` oven på `--ro-bind / /` skygger
    den ægte mappe. En symlink til basen peger ind i den skyggede mappe og er
    dermed også usynlig. `--remount-ro` gør den tomme tmpfs skrivebeskyttet, så
    en direkte sqlite3.connect (der ellers ville oprette filen) også fejler.

    `--unshare-pid` er nødvendig for at et NESTET bwrap-namespace kan mounte sin
    egen /proc (målt 17/12/2026: uden den fejler agent-sandboken på
    «Can't mount proc on /newroot/proc»).

    `scope_prefix()` ligger FØRST — uden for bwrap, før `--unshare-pid`: det er
    den samlede PID-grænse, og den kan kun etableres der (inde i et pid-namespace
    når `systemd-run --user` ikke bruger-manageren).
    """
    argv: list[str] = [
        *scope_prefix(pids_limit),
        bwrap_launcher(bwrap) or "bwrap",
        "--unshare-pid",
        "--ro-bind", "/", "/",
        "--dev", "/dev",
        "--proc", "/proc",
        "--tmpfs", "/tmp",
    ]
    dirs = list(prod_dirs if prod_dirs is not None else prod_state_dirs())
    wt = _worktree_under_shadowed(cwd, dirs)
    for d in dirs:
        argv += ["--tmpfs", str(d)]
    if wt is not None:
        # Bindet lægges FØR --remount-ro, så mount-punktet kan oprettes i tmpfs'en. Kun
        # worktree'ets eget træ bindes tilbage; resten af state — inkl. jarvis.db — er skygget.
        argv += ["--bind", str(wt), str(wt)]
    for d in dirs:
        argv += ["--remount-ro", str(d)]
    prod_default = str(Path(dirs[0] if dirs else (Path.home() / ".jarvis-v2" / "state")) / "jarvis.db")
    argv += [
        "--setenv", NS_ENV, "1",
        "--setenv", PROD_ENV, prod_default,
        "--die-with-parent",
        "--chdir", str(cwd or REPO_ROOT),
        python_exe, "-m", "pytest", *pytest_args,
    ]
    return argv


def _restore_original_fds() -> None:
    """Giv stdout/stderr tilbage til de oprindelige fds før exec.

    pytest's capture har allerede dup2'et fd 1/2 til temp-filer når conftest
    importeres (målt 17/12/2026: re-exec'ets output forsvandt i capture-filen,
    så en grøn kørsel gav 0 bytes output). FDCapture gemmer originalen i
    `targetfd_save`; dup den tilbage før exec, så den nye proces skriver til
    det rigtige sted.
    """
    try:
        import gc
    except Exception:  # gc er indbygget; værn mod en ødelagt interpreter-tilstand
        return
    try:
        from _pytest.capture import FDCapture
    except Exception:  # pytest findes ikke (fx fra script-indgangen)
        return
    for obj in gc.get_objects():
        if isinstance(obj, FDCapture):
            save = getattr(obj, "targetfd_save", None)
            tfd = getattr(obj, "targetfd", None)
            if isinstance(save, int) and isinstance(tfd, int):
                try:
                    os.dup2(save, tfd)
                except OSError:  # fd kan være lukket; så er der intet at gendanne
                    pass


def _cache_args() -> list[str]:
    """Send pytest-cachen til /tmp (tmpfs inde i namespace'et, skrivbar).

    Roden er read-only, så `.pytest_cache` i repoet kan ikke skrives — uden
    dette får hver kørsel to advarsler og cachen virker ikke.
    """
    return ["-o", f"cache_dir={Path(tempfile.gettempdir()) / 'jarvis-pytest-cache'}"]


def ensure_isolated(pytest_args: list[str], *, python_exe: str | None = None) -> bool:
    """Re-exec pytest under bwrap hvis en produktionsdatabase findes og ikke er maskeret.

    Returnerer True hvis processen allerede er isoleret (eller intet er at beskytte),
    ellers erstattes processen af den isolerede. Fejler lukket: kan isolationen ikke
    etableres mens en produktionsdatabase findes, kastes en fejl frem for at køre
    uisoleret.

    Afgørelsen bygger på målinger — findes basen, er den reelt maskeret, og er den
    samlede PID-grænse sat — ikke på om `JARVIS_TEST_NS` står i miljøet.
    """
    synlig = [d for d in prod_state_dirs() if (d / "jarvis.db").exists()]
    if not synlig:
        if os.environ.get(NS_ENV) == "1":
            if not masking_verified():
                raise RuntimeError(
                    "test-isolation: JARVIS_TEST_NS=1 men ingen produktions-state er "
                    "maskeret med tmpfs — flaget alene erklærer ingen isolation. "
                    "Nægter at køre."
                )
            if not scope_verified():
                raise RuntimeError(
                    "test-isolation: JARVIS_TEST_NS=1 men den samlede PID-grænse er "
                    f"ikke sat (målt pids.max={current_pids_max()}, krav ≤ {TEST_PIDS_MAX}) "
                    "— cgroup-beskyttelsen mangler. Nægter at køre."
                )
        return False
    if os.environ.get(NS_ENV) == "1":
        raise RuntimeError(
            "test-isolation: JARVIS_TEST_NS=1 men produktionsdatabasen er stadig "
            f"synlig ({synlig[0] / 'jarvis.db'}) — mount-maskeringen virkede ikke. "
            "Nægter at køre."
        )
    if not shutil.which("bwrap"):
        raise RuntimeError(
            "test-isolation: en produktionsdatabase findes, men bwrap er ikke installeret "
            "— kan ikke håndhæve OS-isolation. Installér bubblewrap eller kør på en maskine "
            "uden produktionsdatabase."
        )
    if not scope_prefix():
        raise RuntimeError(
            "test-isolation: en produktionsdatabase findes, men systemd-run er ikke "
            "installeret — kan ikke etablere den samlede PID-grænse for testtræet "
            "(cgroup TasksMax). Nægter at køre uden cgroup-beskyttelse."
        )
    argv = build_bwrap_argv(
        python_exe or sys.executable,
        _cache_args() + list(pytest_args),
        cwd=str(Path.cwd()),
    )
    try:
        sys.stdout.flush()
    except Exception:  # capture-objektet kan være lukket
        pass
    try:
        sys.stderr.flush()
    except Exception:  # capture-objektet kan være lukket
        pass
    _restore_original_fds()
    os.execvpe(argv[0], argv, _scope_env())
    return True  # pragma: no cover — exec vender ikke tilbage


def build_acceptance_argv(
    python_exe: str,
    pytest_args: list[str],
    *,
    prod_dirs: list[Path] | None = None,
    cwd: str | None = None,
    pids_limit: int = TEST_PIDS_MAX,
) -> list[str]:
    """Sikkerhedsvejen: cgroup FØRST, så mount-maskering — UDEN pid-namespace.

    `systemd-run --user --scope` (cgroup) yderst, derefter `unshare --user
    --map-root-user --mount` hvor hver produktions-state-mappe dækkes af en tom,
    read-only tmpfs, og pytest kører derinde. Uden pid-namespace kan
    `systemd-run --user --scope` inde i testen forbinde til bruger-manageren og
    oprette den individuelle agent-scope (målt 17/12-2026: sd-bus svarer «No
    data available» i et pid-namespace), og nested bwrap virker (målt: rc=0).
    """
    import shlex

    dirs = [d for d in (prod_dirs if prod_dirs is not None else prod_state_dirs()) if d.exists()]
    dele: list[str] = []
    for d in dirs:
        q = shlex.quote(str(d))
        dele.append(f"mount -t tmpfs -o ro tmpfs {q}")
    indre = "; ".join(dele + [
        f"cd {shlex.quote(str(cwd or REPO_ROOT))}",
        "exec " + shlex.join([python_exe, "-m", "pytest", *pytest_args]),
    ])
    return [
        *scope_prefix(pids_limit),
        "unshare", "--user", "--map-root-user", "--mount", "--propagation", "private",
        "/bin/bash", "-c", indre,
    ]


def main_acceptance(argv: list[str] | None = None) -> int:
    """Indgang for `scripts/run_pids_acceptance.sh`: sikkerhedsaccepttest af den
    individuelle cgroup-grænse. Kræver systemd-run og unshare."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not shutil.which("systemd-run") or not shutil.which("unshare"):
        print("test-isolation: sikkerhedsvejen kræver systemd-run og unshare", file=sys.stderr)
        return 2
    env = _scope_env()
    env[NS_ENV] = "1"
    argv_a = build_acceptance_argv(
        sys.executable, _cache_args() + args, prod_dirs=prod_state_dirs(), cwd=str(Path.cwd())
    )
    os.execvpe(argv_a[0], argv_a, env)
    return 0  # pragma: no cover


def main(argv: list[str] | None = None) -> int:
    """Indgang for `scripts/run_tests_isolated.sh`: kør pytest under bwrap eksplicit."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "acceptance":
        return main_acceptance(args[1:])
    if not shutil.which("bwrap"):
        print("test-isolation: bwrap mangler — kan ikke håndhæve OS-isolation", file=sys.stderr)
        return 2
    argv_b = build_bwrap_argv(
        sys.executable, _cache_args() + args, prod_dirs=prod_state_dirs(), cwd=str(Path.cwd())
    )
    os.execvpe(argv_b[0], argv_b, _scope_env())
    return 0  # pragma: no cover


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
