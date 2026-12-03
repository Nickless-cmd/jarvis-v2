"""Koordination af samtidige aendringer i hovedrepoet.

WHY THIS FILE EXISTS

Maalt 3/12-2026, tre gange paa én dag, i /media/projects/jarvis-v2:

1. Kl. 18:10 rullede en Codex-session en fil jeg netop havde rettet tilbage til
   HEAD — 39 sekunder efter min skrivning, uden commit og uden spor i reflog.
   Min rettelse var vaek; jeg havde den kun fordi jeg havde kopieret den til /tmp.
2. Samme formiddag committerede den samme session mit stagede trae ind i sit eget
   commit. Arbejdet var ikke tabt, men det stod i en commit jeg ikke havde lavet.
3. Kl. 19:05 blev en agent-gren integreret mod en HEAD der var flyttet 42 filer
   siden dens base. Resultatet var ``MERGE_CONFLICT`` i 20 filer — hvoraf 18 var
   regenererbare docs. Ingen af dem var en aegte modstrid; grenen var bare bagud.

Ingen af de tre var en fejl i nogen enkelt komponent. De var fravaeret af ét svar
paa ét spoergsmaal: *hvem skriver i det her arbejdstraee lige nu, og er min base
stadig den gaeldende?*

HVAD DENNE FIL KAN, OG HVAD DEN IKKE KAN

Det er vigtigt at vaere praecis, for ellers bliver den teater:

* Den koordinerer de aktorer der SELV tager leasen: mine egne sessioner og de
  agenter runtime starter. De serialiseres mod hinanden og faar en synlig afvisning
  i stedet for en tavs overskrivning.
* Den kan IKKE tilbageholde en ekstern CLI som Codex, der ikke kender den. Den
  laaser ikke deres filer og blokerer ikke deres git.

For de fremmede aktorer goer den det eneste aerlige: den MAALER at traeet aendrede
sig uden om os, og siger hvad den saa. Det er forskellen mellem «jeg tror ingen
rørte noget» og «HEAD var X, nu er den Y, og disse filer er aendret». Et vaern der
paastaar at kunne holde noget ude som det ikke kan holde ude, er vaerre end intet
vaern — det fjerner grunden til at kigge efter.

Base-drift er den anden halvdel, og den er ikke en laas: den er et spoergsmaal
stillet FOER man merger, i stedet for en konflikt opdaget EFTER.
"""
from __future__ import annotations

import logging
import os
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from core.runtime import state_store

logger = logging.getLogger(__name__)

#: Leasens levetid. Lang nok til en commit eller en merge, kort nok til at en
#: glemt lease ikke blokerer arbejdet i en hel arbejdsdag.
DEFAULT_TTL_S = 600.0

#: Et lease-id der er aeldre end dette uden fornyelse behandles som efterladt,
#: ogsaa hvis holderen ikke kan aflæses (fx en anden container).
MAX_LEASE_AGE_S = 3600.0

_LEASE_FILE = "repo_change_lease"


class RepoBusy(RuntimeError):
    """En anden aktor holder skriveretten til arbejdstraeet."""

    def __init__(self, holder: dict[str, Any]) -> None:
        self.holder = holder
        super().__init__(
            f"arbejdstraeet holdes af {holder.get('actor', '?')} "
            f"(pid {holder.get('pid', '?')}) siden {holder.get('acquired_at', '?')} "
            f"med hensigt «{holder.get('intent', '?')}»"
        )


class StaleBase(RuntimeError):
    """Grenen er baseret paa en HEAD der ikke laengere er den gaeldende."""

    def __init__(self, *, base_commit: str, head: str, ahead: int, files_changed: int) -> None:
        self.base_commit = base_commit
        self.head = head
        self.ahead = ahead
        self.files_changed = files_changed
        super().__init__(
            f"basen {base_commit[:9]} er {ahead} commit bagud for HEAD {head[:9]}; "
            f"{files_changed} fil(er) er aendret i mellemtiden — rebase foer integration"
        )


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _pid_alive(pid: Any) -> bool:
    """Lever processen? En doed holders lease skal kunne overtages, ellers blokerer
    en dræbt proces for alt arbejde indtil TTL'en udloeber — og ved en genstart af
    hele containeren ville det vaere hver gang."""
    try:
        n = int(pid)
    except (TypeError, ValueError):  # ingen pid i leasen = ingen levende holder
        return False
    if n <= 0:
        return False
    try:
        os.kill(n, 0)
    except ProcessLookupError:  # ESRCH: processen findes ikke — leasen er efterladt
        return False
    except PermissionError:  # EPERM: processen findes, men ejes af en anden bruger — den lever
        return True
    except OSError:  # fx EINVAL ved en pid uden for intervallet — behandles som død
        return False
    return True


def holder_identity(actor: str) -> dict[str, Any]:
    """Hvem er «jeg» i denne lease? Aktørnavn + pid, saa en efterladt lease kan
    afgoeres som doed frem for at skulle vente paa TTL."""
    return {
        "actor": str(actor or "ukendt"),
        "pid": os.getpid(),
        "host": os.uname().nodename if hasattr(os, "uname") else "",
    }


def _read() -> dict[str, Any] | None:
    raw = state_store.load_json(_LEASE_FILE, None)
    return raw if isinstance(raw, dict) and raw.get("lease_id") else None


def _is_stale(lease: dict[str, Any], *, now: datetime | None = None) -> tuple[bool, str]:
    """Er leasen efterladt? Returnerer (stale, grund) saa afvisningen kan begrundes."""
    t = now or _now()
    try:
        expires = datetime.fromisoformat(str(lease.get("expires_at", "")).replace("Z", "+00:00"))
    except ValueError:  # ulaeselig tid kan ikke bevises gyldig — behandles som efterladt
        return True, "ulæselig expires_at"
    if expires <= t:
        return True, "udløbet"
    if not _pid_alive(lease.get("pid")):
        return True, f"holderen (pid {lease.get('pid')}) lever ikke"
    try:
        acquired = datetime.fromisoformat(str(lease.get("acquired_at", "")).replace("Z", "+00:00"))
        if (t - acquired).total_seconds() > MAX_LEASE_AGE_S:
            return True, "ældre end MAX_LEASE_AGE_S uden fornyelse"
    except ValueError:  # acquired_at er kun det TREDJE vaern; udloeb og levende pid afgoer alene
        pass
    return False, ""


def acquire(*, actor: str, intent: str, ttl_s: float = DEFAULT_TTL_S,
            repo: str = "") -> dict[str, Any]:
    """Tag skriveretten til arbejdstraeet.

    Rejser ``RepoBusy`` hvis en LEVENDE aktor holder den. En efterladt lease
    (doed pid eller udloebet) overtages — ellers ville en enkelt dræbt proces
    blokere repoet indtil nogen ryddede op i hånden.
    """
    with state_store.med_laas(_LEASE_FILE):
        current = _read()
        if current is not None:
            stale, grund = _is_stale(current)
            if not stale:
                raise RepoBusy(current)
            if grund:
                logger.warning(
                    "repo_change_coordination: overtager efterladt lease %s fra %s (%s)",
                    current.get("lease_id"), current.get("actor"), grund,
                )
        t = _now()
        lease = {
            **holder_identity(actor),
            "lease_id": f"rcl-{uuid.uuid4().hex[:12]}",
            "intent": str(intent or "")[:200],
            "repo": str(repo or ""),
            "acquired_at": _iso(t),
            "expires_at": _iso(t + timedelta(seconds=max(1.0, float(ttl_s)))),
        }
        state_store.save_json_strict(_LEASE_FILE, lease)
        return lease


def release(lease: dict[str, Any] | None, *, actor: str = "") -> bool:
    """Frigiv KUN hvis det stadig er min lease. En aktor der frigiver en andens
    lease ville aabne doren for praecis den overskrivning leasen findes for."""
    if not lease or not lease.get("lease_id"):
        return False
    with state_store.med_laas(_LEASE_FILE):
        current = _read()
        if current is None:
            return False
        if current.get("lease_id") != lease.get("lease_id"):
            logger.warning(
                "repo_change_coordination: frigivelse afvist — leasen er overtaget "
                "(min %s, nu %s)", lease.get("lease_id"), current.get("lease_id"),
            )
            return False
        if actor and current.get("actor") != actor:
            return False
        state_store.save_json_strict(_LEASE_FILE, {})
        return True


def status() -> dict[str, Any]:
    """Hvem holder skriveretten lige nu — eller hvem der efterlod den."""
    current = _read()
    if current is None:
        return {"held": False, "holder": None}
    stale, grund = _is_stale(current)
    return {
        "held": not stale,
        "stale": stale,
        "stale_reason": grund,
        "holder": current,
    }


# --- base-drift ---------------------------------------------------------------------------

def _git(repo: str, *args: str) -> str:
    from core.services.agent_worktree_git import run_git

    proc = run_git(list(args), cwd=repo, check=False)
    return (proc.stdout or b"").decode("utf-8", "replace").strip()


def head_of(repo: str) -> str:
    """HEAD som sha, eller tom streng naar repoet ikke kan laeses."""
    try:
        return _git(repo, "rev-parse", "HEAD")
    except Exception:  # git utilgaengeligt eller stien er ikke et repo
        logger.warning("repo_change_coordination: kunne ikke laese HEAD i %s", repo, exc_info=True)
        return ""


def commits_ahead(repo: str, *, base_commit: str, head: str) -> int:
    """Hvor mange commits HEAD er foran basen. 0 = basen ER HEAD eller nyere."""
    out = _git(repo, "rev-list", "--count", f"{base_commit}..{head}")
    try:
        return int(out or 0)
    except ValueError:  # git svarede ikke et tal; 0 er det konservative svar (ingen drift paastaaet)
        return 0


def files_changed_between(repo: str, *, base_commit: str, head: str) -> list[str]:
    out = _git(repo, "diff", "--name-only", base_commit, head)
    return [line for line in out.splitlines() if line.strip()]


def check_base_current(repo: str, *, base_commit: str) -> dict[str, Any]:
    """Er grenens base stadig den gaeldende HEAD?

    Det er det spoergsmaal der manglede 3/12-2026: integrationen blev forsoegt
    mod en HEAD der var 42 filer foran grenens base, og svaret var en konflikt i
    20 filer hvoraf 18 var docs der bare skulle regenereres. Et spoergsmaal FOER
    er billigere end en konflikt EFTER.

    Returnerer en rapport; rejser ikke. Kalderen afgoer om det er en blokering —
    en bagud geren er ikke altid en fejl, men den skal altid vaere SET.
    """
    head = head_of(repo)
    if not head:
        return {"ok": False, "reason": "ukendt HEAD", "base_commit": base_commit, "head": ""}
    if not base_commit:
        return {"ok": False, "reason": "ingen base at sammenligne med", "base_commit": "",
                "head": head}
    if base_commit == head:
        return {"ok": True, "reason": "", "base_commit": base_commit, "head": head,
                "ahead": 0, "files_changed": []}
    ahead = commits_ahead(repo, base_commit=base_commit, head=head)
    changed = files_changed_between(repo, base_commit=base_commit, head=head)
    return {
        "ok": ahead == 0,
        "reason": "" if ahead == 0 else "basen er bagud",
        "base_commit": base_commit,
        "head": head,
        "ahead": ahead,
        "files_changed": changed,
    }


def assert_base_current(repo: str, *, base_commit: str) -> dict[str, Any]:
    """Som ``check_base_current``, men rejser ``StaleBase`` naar basen er bagud."""
    report = check_base_current(repo, base_commit=base_commit)
    if not report.get("ok"):
        if report.get("reason") == "basen er bagud":
            raise StaleBase(
                base_commit=base_commit,
                head=report["head"],
                ahead=int(report.get("ahead") or 0),
                files_changed=len(report.get("files_changed") or []),
            )
        raise StaleBase(base_commit=base_commit or "?", head=report.get("head") or "?", ahead=0,
                        files_changed=0)
    return report


# --- fremmed mutation ---------------------------------------------------------------------

def tree_fingerprint(repo: str) -> dict[str, Any]:
    """HEAD + de aendrede filer lige nu. Sammenlign to fingerprints for at se om
    nogen skrev i traeet imens du arbejdede — ogsaa en aktor der ikke tager leasen.

    Maalt 3/12-2026: en Codex-session rullede en fil tilbage 39 sekunder efter min
    skrivning. Uden et fingerprint foer og efter havde jeg kun git status, og den
    viste «uaendret» — praecis det svar der fik det til at se ud som om intet var
    sket.
    """
    head = head_of(repo)
    dirty: list[str] = []
    if head:
        out = _git(repo, "status", "--porcelain")
        dirty = sorted(line[3:].strip() for line in out.splitlines() if line.strip())
    return {"head": head, "dirty": dirty, "at": _iso(_now())}


def detect_foreign_mutation(repo: str, before: dict[str, Any], *,
                            mine: list[str] | None = None) -> dict[str, Any]:
    """Sammenlign to fingerprints og navngiv hvad der aendrede sig uden om ``mine``.

    ``mine`` er de filer kalderen selv skrev. Alt andet der dukkede op er en
    fremmed mutation — ikke en dom, men et bevis kalderen kan handle paa.
    """
    after = tree_fingerprint(repo)
    mine_set = {str(p).strip() for p in (mine or [])}
    before_dirty = {str(p).strip() for p in (before.get("dirty") or [])}
    after_dirty = set(after.get("dirty") or [])
    foreign = sorted((after_dirty - before_dirty) - mine_set)
    vanished = sorted((before_dirty - after_dirty) - mine_set)
    head_moved = bool(before.get("head")) and before.get("head") != after.get("head")
    return {
        "head_moved": head_moved,
        "head_before": before.get("head", ""),
        "head_after": after.get("head", ""),
        "foreign_changes": foreign,
        "vanished_changes": vanished,
        "mutated": bool(head_moved or foreign or vanished),
    }
