"""Autoritativ kapabilitetsklassifikation for MCP-fladen (A2/A3).

HVORFOR DENNE FIL FINDES
------------------------
Målt 2/12-2026 (`tests/test_mcp_real_transport_a1.py`, commit 89fa5d414): et
`guest`-token udførte `jarvis_central_command` — det værktøj hvis docstring
siger «Owner-only». Middleware'en afviste kun kald UDEN et gyldigt token; den
læste `role` fra tokenet og brugte den til intet. Der fandtes ingen
per-værktøjs-autorisation noget sted i kaldestien.

Klassifikationen her er målt på værktøjernes FAKTISKE adfærd (AST-gennemgang af
`apps/api/jarvis_api/mcp_server.py`), ikke på ord i deres beskrivelser. Den
gamle test `test_vaerktoejerne_er_18_og_kun_tre_skriver` klassificerede efter
beskrivelses-ord og missede `jarvis_central_resolve`, som skriver til
incident-tabellen via `resolve_central_incidents`.

KONTRAKTEN
----------
1. Et værktøj eller en resource der IKKE står i registret er **afvist**. Ny
   funktionalitet er utilgængelig indtil dens autorisationskontrakt er
   deklareret her. Ingen implicit adgang.
2. `mutation=True` betyder at kaldet ændrer tilstand (fil, DB, run). Roller
   uden `*` får dem aldrig.
3. Ukendt eller manglende principal er fail-closed.
4. `owner` har `*` — det bevarer Claude- og Codex-mandaterne uændret, fordi de
   arbejder gennem owner-autoriseret infrastruktur. Gaten lukker member/guest,
   ikke ejeren.

REDIGER HER, IKKE I MIDDLEWARE'EN
---------------------------------
Gaten læser kun denne fil. Skal et nyt værktøj have adgang, deklareres det her
med en eksplicit kapabilitet — ellers er det dødt ved ankomst.
"""
from __future__ import annotations

from typing import Final

# ── værktøj → (kapabilitet, mutation) ────────────────────────────────────
# Rækkefølgen følger mcp_server.py. `mutation=True` er målt ved at læse
# funktionskroppen: hvilke kald der faktisk skriver.
TOOL_CAPABILITIES: Final[dict[str, tuple[str, bool]]] = {
    "jarvis_memory_read": ("memory.read", False),
    "jarvis_memory_write": ("memory.write", True),  # write_text
    "jarvis_chat_sessions": ("chat.read", False),
    "jarvis_chat_history": ("chat.read", False),
    "jarvis_identity": ("identity.read", False),
    "jarvis_cognitive_state": ("state.read", False),
    "jarvis_retained_memories": ("memory.read", False),
    "jarvis_events": ("events.read", False),
    "jarvis_chat": ("chat.run", True),  # starter visible run + session
    "jarvis_central_status": ("central.read", False),
    "jarvis_central_diagnostics": ("central.read", False),
    "jarvis_central_timeseries": ("central.read", False),
    "jarvis_central_nerve": ("central.read", False),
    "jarvis_central_resolve": ("central.write", True),  # resolve_central_incidents
    "jarvis_memory_search": ("memory.read", False),
    "jarvis_central_command": ("central.command", True),  # run_command
    "jarvis_central_shadow": ("central.read", False),
    "jarvis_chat_search": ("chat.read", False),
    # ── Nexus — den afgrænsede samarbejdsflade (2/12-2026) ───────────────
    # Default-deny gælder også her: hvert værktøj er dødt indtil det står
    # her. `proposal.submit` er den ENESTE skrivning en ekstern principal kan
    # foretage, og den skriver kun til forslagslageret — aldrig til runtime,
    # Central, hukommelse eller opgaver. Overdragelsen til `side_tasks` sker
    # i `nexus_hand_over`, som kræver `collaboration.approve` (owner-only).
    "nexus_proposals": ("collaboration.read", False),
    "nexus_proposal_read": ("collaboration.read", False),
    "nexus_proposal_submit": ("proposal.submit", True),  # skriver forslagslager
    "nexus_proposal_edit": ("proposal.edit_own", True),  # skriver eget forslag
    "nexus_hand_over": ("collaboration.approve", True),  # opretter side task
    # Læser status/resultat/evidens for den opgave et EGET forslag blev til.
    # `collaboration.read` er den samme kapabilitet som de øvrige læse-flader;
    # objekt-afgrænsningen (kun egne forslag) ligger i servicefunktionen, fordi
    # kapabiliteten ikke kan svare på HVILKEN opgave der må læses.
    "nexus_task_status": ("collaboration.read", False),
    # ChatGPT -> Jarvis' inbox (2/12-2026). `message.propose` was declared in the mandate from the start but had no
    # tool; this is it. It writes ONE row into the existing inbox plus a file of its own, never runtime, Central,
    # memory or tasks. The sender is the verified principal, never an argument. `nexus_inbox_status` reads only the
    # caller's own messages; the object boundary lives in the service because a capability cannot name an object.
    "nexus_inbox_post": ("message.propose", True),
    "nexus_inbox_status": ("collaboration.read", False),
    # Nexus -> Central gateway. Namespaced capabilities are deliberate: the old
    # `central.read` is held by household roles and must never authorize this surface.
    "central_discover": ("nexus.central.read", False),
    "central_read": ("nexus.central.read", False),
    "central_message": ("nexus.central.message", True),
    # ── Nexus Events, OWNER-ONLY (3/12-2026). No external mandate can hold these (the closed `EXTERNAL_CAPABILITIES` does not contain
    # them) and NO other role does either: only the owner role (`*`) reaches them. The names are `nexus.events.*` on purpose.
    # The first version reused `events.read`, which `member` and `partner` ALREADY hold for the house event stream, so a household
    # member could have read the Nexus subscription and outbox metadata; a test over every role caught it.
    # `nexus_events_emit_probe` is the first event PRODUCER: a harmless transport probe, so the transport can be proven
    # independently of Jarvis' autonomous systems. `nexus_events_status` follows one correlation id across the chain.
    "nexus_events_emit_probe": ("nexus.events.emit", True),
    "nexus_events_status": ("nexus.events.read", False),
    # Redelivery and the delivery pause are producer-side controls of the same family: the emit capability, write.
    "nexus_events_redeliver": ("nexus.events.emit", True),
    "nexus_events_control": ("nexus.events.emit", True),
    # Full Nexus observability projection (3/12-2026 addendum): read-only, OWNER-ONLY. Own capability name so no other
    # role (`member`/`partner`/`guest`/`external_peer`) can inherit it.
    "nexus_observability": ("nexus.observability.read", False),
    # ── Nexus gateway tools (3/12-2026 consolidated contract §1) ─────────
    # `nexus_read` is NOT a key to every read surface: it carries its own
    # capability to reach the gateway at all, and each operation behind it
    # carries its own in OPERATION_CAPABILITIES below. Two gates, both required.
    "nexus_discover": ("nexus.discover", False),
    "nexus_self": ("nexus.self", False),
    "nexus_read": ("nexus.read", False),
    "nexus_act": ("nexus.mutate", True),
}

# ── operation → (kapabilitet, mutation) ──────────────────────────────────
# The SECOND layer. A principal holding `nexus.read` still reaches only the
# operations whose capability it also holds. This table is the single
# authorisation source for the operation registry; the registry itself
# (`nexus_operations.OPERATIONS`) carries the contract (schema, service,
# handler). `tests/test_nexus_operations.py` binds the two sets exactly: an
# operation without an entry here, or an entry without an operation, fails.
#
# Measured 3/12-2026: the first `events.read` reuse let a household member read
# Nexus subscription metadata. Every name below is namespaced `nexus.*` or is a
# pre-existing Nexus capability, and none of them is held by a house role.
_CENTRAL_OPERATION_AREAS: Final[tuple[str, ...]] = (
    "realtime", "diagnostics", "timeseries", "providers", "cost", "agents",
    "agent-work", "runs", "council", "cheap-lane", "cheap-lane-history", "mind",
    "tool-infrastructure", "memory", "infrastructure", "inner", "relations",
    "self-dream", "daemons", "central-cognition", "profiles", "healers",
    "autonomy", "connections", "docs-drift", "proactivity", "agent-smith",
    "moltbook", "excess", "decentralization", "keys", "budget-awareness",
)

OPERATION_CAPABILITIES: Final[dict[str, tuple[str, bool]]] = {
    "events.list": ("events.subscribe", False),
    "events.subscribe": ("events.subscribe", True),
    "events.unsubscribe": ("events.subscribe", True),
    **{f"central.{area}": ("nexus.central.read", False) for area in _CENTRAL_OPERATION_AREAS},
    "inbox.status": ("collaboration.read", False),
    # External Agent Pool fase 1 — `nexus_ops_agent_pool`. Læsning og skrivning har hver sin
    # kapabilitet, så «må se puljen» kan gives uden «må bruge den».
    "pool.roles": ("nexus.pool.read", False),
    "pool.capacity": ("nexus.pool.read", False),
    "pool.runs": ("nexus.pool.read", False),
    "pool.run": ("nexus.pool.read", False),
    "pool.lineage": ("nexus.pool.read", False),
    "pool.ref": ("nexus.pool.read", False),
    "pool.delegate": ("nexus.pool.delegate", True),
    "pool.cancel": ("nexus.pool.delegate", True),
    "proposal.list": ("collaboration.read", False),
    "proposal.read": ("collaboration.read", False),
    "proposal.submit": ("proposal.submit", True),
    "observability.trace": ("nexus.observability.read", False),
    # Declared-but-not-built operations. They are registered here so the gate
    # answers DENIED (not "unknown") the moment a handler lands, and so the
    # capability split is reviewable before any code exists.
    "inbox.list": ("nexus.inbox.read", False),
    "inbox.changes": ("nexus.inbox.read", False),
    "inbox.read": ("nexus.inbox.read", False),
    "inbox.ack": ("nexus.inbox.ack", True),
    "outbox.list": ("nexus.inbox.read", False),
    "outbox.read": ("nexus.inbox.read", False),
    "thread.list": ("nexus.thread.read", False),
    "thread.read": ("nexus.thread.read", False),
    "tasks.search": ("nexus.task.read", False),
    "task.read": ("nexus.task.read", False),
    "task.history": ("nexus.task.read", False),
    "task.relations": ("nexus.task.read", False),
    # The shared queue: open tasks that are not hidden from the chat card,
    # metadata only. Same read capability — same object type, seen through the
    # house's own visibility rule rather than through ownership.
    "tasks.list": ("nexus.task.read", False),
    # A comment carries its OWN capability so "may comment" can be granted
    # without granting anything else. It writes only the comment store.
    "task.comment": ("nexus.task.comment", True),
    # Reading the thread is a task READ on the same visibility boundary as the
    # write above — it grants the discussion, never the task's mandate.
    "task.comments": ("nexus.task.read", False),
    "workforce.list": ("nexus.workforce.read", False),
    "workforce.read": ("nexus.workforce.read", False),
    "assignment.list": ("nexus.workforce.read", False),
    "assignment.read": ("nexus.workforce.read", False),
    "decisions.read": ("decisions.read", False),
    "repo.tree": ("nexus.repo.read", False),
    "repo.search": ("nexus.repo.read", False),
    "repo.read": ("nexus.repo.read", False),
    "git.log": ("nexus.repo.read", False),
    "git.diff": ("nexus.repo.read", False),
    "runtime.status": ("nexus.runtime.read", False),
    "runtime.cost": ("nexus.runtime.read", False),
    "runtime.providers": ("nexus.runtime.read", False),
    "session.list": ("nexus.session.read", False),
    "run.list": ("nexus.session.read", False),
    "artifact.list": ("nexus.artifact.read", False),
    "evidence.list": ("nexus.evidence.read", False),
    "evidence.read": ("nexus.evidence.read", False),
    "evidence.submit": ("nexus.evidence.submit", True),
    "review.list": ("nexus.review.read", False),
    "review.read": ("nexus.review.read", False),
    "review.submit": ("nexus.review.submit", True),
    "context.read": ("nexus.context.read", False),
    "changes.since": ("nexus.context.read", False),
    # §13 Test Execution. `test.run` and `test.cancel` start and kill process
    # groups on this host — mutations by measurement, not by label.
    "test.list": ("nexus.test.read", False),
    "test.run": ("nexus.test.run", True),
    "test.status": ("nexus.test.read", False),
    "test.output": ("nexus.test.read", False),
    "test.artifact": ("nexus.test.read", False),
    "test.history": ("nexus.test.read", False),
    "test.cancel": ("nexus.test.cancel", True),
    # §14 Isolated Workspace. One capability per object boundary: read and
    # write are separate grants, so a principal that may inspect its own
    # workspace cannot also modify it. `run` is its own capability because it
    # starts a process even though the runner allowlist is closed.
    "workspace.create": ("nexus.workspace.write", True),
    "workspace.list": ("nexus.workspace.read", False),
    "workspace.read": ("nexus.workspace.read", False),
    "workspace.write": ("nexus.workspace.write", True),
    "workspace.delete": ("nexus.workspace.write", True),
    "workspace.remove": ("nexus.workspace.write", True),
    "workspace.report": ("nexus.workspace.write", True),
    "workspace.patch_proposal": ("nexus.workspace.write", True),
    "workspace.run": ("nexus.workspace.run", True),
    "workspace.snapshot": ("nexus.workspace.snapshot", True),
    # Direct principal-to-principal communication & shared rooms (Phase 1).
    # Read, send, explicit read-receipt and room-creation are separate grants,
    # and none of them is held by any household role.
    # Nexus inspect-worker (fase 1): read-only inspect mod snapshot på nexus.
    "inspect.status": ("nexus.inspect.read", False),
    "exec.run": ("nexus.exec.run", True),
    "exec.patch_proposal": ("nexus.exec.patch_proposal", True),
    "exec.patch_read": ("nexus.exec.read", False),
    "exec.start": ("nexus.exec.start", True),
    "exec.status": ("nexus.exec.read", False),
    "exec.output": ("nexus.exec.read", False),
    "exec.cancel": ("nexus.exec.cancel", True),
    "exec.list": ("nexus.exec.read", False),
    "inspect.read": ("nexus.inspect.read", False),
    "inspect.log": ("nexus.inspect.read", False),
    "inspect.diff": ("nexus.inspect.read", False),
    # Owner-approved audit grant (2026-12-28): six read-only operations behind
    # one dedicated capability so the grant can name exactly what it gives.
    "runtime.inspect": ("nexus.audit.read", False),
    "workspace.inventory": ("nexus.audit.read", False),
    "workspace.excerpt": ("nexus.audit.read", False),
    "brain.trace": ("nexus.audit.read", False),
    "db.view": ("nexus.audit.read", False),
    "tools.audit": ("nexus.audit.read", False),
    # Owner-approved visible-conversation audit v2 (2026-12-28): five read-only
    # operations, same dedicated capability so the same grant can name them.
    "visible.audit.runs": ("nexus.audit.read", False),
    "visible.audit.rounds": ("nexus.audit.read", False),
    "visible.audit.calls": ("nexus.audit.read", False),
    "visible.audit.script": ("nexus.audit.read", False),
    "visible.audit.summary": ("nexus.audit.read", False),
    "peer.discover": ("nexus.peer.read", False),
    "peer.send": ("nexus.peer.send", True),
    "peer.status": ("nexus.peer.read", False),
    "peer.mark_read": ("nexus.peer.ack", True),
    "room.create": ("nexus.room.manage", True),
    "room.list": ("nexus.peer.read", False),
    "room.read": ("nexus.peer.read", False),
    "room.post": ("nexus.peer.send", True),
    # Nexus Shared Workspace & Share Links (side-018223b90f).
    # Six separate capabilities: read, write, restore, share_private, share_public, revoke.
    # None are held by household roles (member/partner/guest).
    "shared.workspace.create": ("nexus.shared.write", True),
    "shared.workspace.list": ("nexus.shared.read", False),
    "shared.workspace.members": ("nexus.shared.write", True),
    "shared.file.list": ("nexus.shared.read", False),
    "shared.file.read": ("nexus.shared.read", False),
    "shared.file.write": ("nexus.shared.write", True),
    "shared.file.move": ("nexus.shared.write", True),
    "shared.file.delete": ("nexus.shared.write", True),
    "shared.file.history": ("nexus.shared.read", False),
    "shared.file.version": ("nexus.shared.read", False),
    "shared.file.restore": ("nexus.shared.restore", True),
    "shared.file.ref": ("nexus.shared.read", False),
    "shared.file.stage_input": ("nexus.shared.read", True),
    "shared.upload.init": ("nexus.shared.write", True),
    "shared.upload.chunk": ("nexus.shared.write", True),
    "shared.upload.commit": ("nexus.shared.write", True),
    "shared.link.create_private": ("nexus.shared.share_private", True),
    "shared.link.create_public": ("nexus.shared.share_public", True),
    "shared.link.list": ("nexus.shared.read", False),
    "shared.link.revoke": ("nexus.shared.revoke", True),
    # Read-only Jarvis Brain & canonical runtime identity (side-18033ef0d1, Phase B).
    # Namespaced `nexus.brain.read` / `nexus.identity.read` — deliberately distinct
    # from legacy `identity.read` (held by partner/READ_ONLY) so no household role
    # inherits access through `nexus_read`. Hard-locked server-side to public_safe.
    "brain.search": ("nexus.brain.read", False),
    "brain.read": ("nexus.brain.read", False),
    "identity.read": ("nexus.identity.read", False),
    # Versioned Nexus delegated authority grants (2026-12-08 specs).
    # Namespaced `nexus.grant.*` so no household role inherits access.
    "grant.list": ("nexus.grant.read", False),
    "grant.read": ("nexus.grant.read", False),
    "grant.verify": ("nexus.grant.read", False),
    "grant.delegate": ("nexus.grant.delegate", True),
    "grant.revoke": ("nexus.grant.revoke", True),
}

# ── resource → kapabilitet ───────────────────────────────────────────────
RESOURCE_CAPABILITIES: Final[dict[str, str]] = {
    "jarvis://memory": "memory.read",
    "jarvis://identity": "identity.read",
    "jarvis://chat/{session_id}": "chat.read",
}

# ── rolle → autoriserede kapabiliteter ───────────────────────────────────
# `*` = alt, inklusive mutationer. Kun owner.
READ_ONLY: Final[frozenset[str]] = frozenset(
    {
        "memory.read",
        "chat.read",
        "identity.read",
        "state.read",
        "events.read",
        "central.read",
    }
)

ROLE_CAPABILITIES: Final[dict[str, frozenset[str]]] = {
    "owner": frozenset({"*"}),
    # partner deler Jarvis' sanserum, men er ikke ejer: læser, skriver ikke.
    "partner": READ_ONLY,
    # member er husstanden: læser egen samtale og central-status.
    "member": frozenset({"memory.read", "chat.read", "central.read", "events.read"}),
    # guest er gæst: kun central-status, intet personligt.
    "guest": frozenset({"central.read"}),
    # Den eksterne peer. Rollen er en TYPE-MARKØR, ikke en tildeling.
    #
    # Målt 2/12-2026 (Bjørn, punkt 3 i gennemgangen af `e71bbd8ae`): her stod
    # fire kapabiliteter, så en identitet hvis registerpost blev SLETTET faldt
    # tilbage til rollen og beholdt adgangen — tilbagekaldelse blev i praksis
    # en forfremmelse. Rollen tildeler derfor intet: al adgang kommer fra
    # mandatet i `nexus_collaboration.EXTERNAL_PRINCIPALS`, som gaten læser.
    # En token med denne rolle uden et aktivt mandat får den tomme mængde.
    "external_peer": frozenset(),
}


class CapabilityDenied(Exception):
    """Rejst når principalen ikke har kapabiliteten. Fail-closed."""


def _normaliser(role: str | None) -> str | None:
    """Én normalisering for HELE filen.

    Målt 2/12-2026: en rolle der kun var mellemrum slap gennem `if not role`
    (en ikke-tom streng er truthy) og blev derefter afvist som *ukendt* rolle —
    med en besked der påstod at der var en principal. Normaliseringen skal ske
    ét sted, ellers siger afvisningen noget andet end årsagen.
    """
    if role is None:
        return None
    tekst = str(role).strip().lower()
    return tekst or None


def capabilities_for_role(role: str | None) -> frozenset[str]:
    """Kapabiliteter for en rolle. Ukendt eller tom rolle giver INGEN."""
    normaliseret = _normaliser(role)
    if not normaliseret:
        return frozenset()
    return ROLE_CAPABILITIES.get(normaliseret, frozenset())


def required_for_tool(name: str) -> tuple[str, bool] | None:
    """(kapabilitet, mutation) for et værktøj — eller None hvis ukendt."""
    return TOOL_CAPABILITIES.get(str(name or ""))


def required_for_operation(operation_id: str) -> tuple[str, bool] | None:
    """(kapabilitet, mutation) for en gateway-operation — eller None hvis ukendt.

    The second layer behind `nexus_read`/`nexus_act`. Unknown is fail-closed,
    exactly like `required_for_tool`: an operation that is not declared here is
    dead on arrival, so the closed registry in `nexus_operations` cannot be
    widened by adding a handler alone.
    """
    return OPERATION_CAPABILITIES.get(str(operation_id or "").strip())


def required_for_resource(uri: str) -> str | None:
    """Kapabilitet for en resource-URI, med template-match for parametre."""
    uri = str(uri or "")
    if uri in RESOURCE_CAPABILITIES:
        return RESOURCE_CAPABILITIES[uri]
    # `jarvis://chat/<id>` rammer templaten `jarvis://chat/{session_id}`.
    for skabelon, kap in RESOURCE_CAPABILITIES.items():
        if "{" not in skabelon:
            continue
        prefix = skabelon.split("{", 1)[0]
        if prefix and uri.startswith(prefix):
            return kap
    return None


def allowed(role: str | None, capability: str) -> bool:
    """Har rollen kapabiliteten? Ukendt rolle → False."""
    kap = capabilities_for_role(role)
    if not kap:
        return False
    return "*" in kap or capability in kap


# ── fælles kontrakt: rolle er ikke en principal ──────────────────────────
def principal_er_verificeret(
    rolle: str | None, principal_uid: str | None
) -> tuple[bool, str]:
    """Er der en VERIFICERET principal? Kaldes før nogen kapabilitet evalueres.

    Målt 2/12-2026 (GPT's gennemgang af `e2f521b6e`): `maa_laese_session`
    returnerede `True` på `CHAT_READ_ALL` FØR uid blev tjekket, og
    `authorize_tool` modtog slet ikke uid. En `owner`-rolle uden identitet slap
    dermed gennem den fælles kontrakt.

    En rolle er et krav, ikke en person. Uden en identitet kan gaten ikke afgøre
    hvem der handlede — og så er hverken objekt-afgrænsning eller
    aktørattribution mulig. Derfor afvises den FØR wildcard og kapabiliteter
    evalueres: ellers arver en tom identitet alle de rettigheder rollen bærer.
    """
    rolle_n = _normaliser(rolle)
    if not rolle_n:
        return False, "ingen principal — kaldet bærer ingen verificeret rolle"
    if not str(principal_uid or "").strip():
        return False, (
            f"rolle «{rolle_n}» uden verificeret principal-identitet — "
            "en rolle alene er ikke en principal"
        )
    return True, ""


# ── objekt-afgrænsning: kapabilitet ≠ dataadgang ─────────────────────────
# Målt 2/12-2026: `chat.read` gav ALLE samtaler. `jarvis_chat_history` og
# `resource_chat_session` hentede en vilkårlig session uden at se på hvem der
# kaldte, og `jarvis_chat_sessions` listede dem alle. `jarvis_chat_search`
# søgte i hele `chat_messages` uden filter.
#
# Det er to forskellige spørgsmål, og gaten svarer kun på det første:
#   1. Må principalen kalde værktøjet?      → authorize_tool
#   2. Må principalen se DETTE objekt?      → her
#
# Kontrakten: `chat.read` betyder EGNE samtaler. `chat.read.all` betyder alle,
# og den følger kun med `*` (owner). En session uden ejer (autonom/system,
# `owner_user_id = ''`) er IKKE fælles — dens indhold er Jarvis' egne runs, så
# kun owner må læse den.
CHAT_READ_ALL: Final[str] = "chat.read.all"


def maa_laese_session(
    rolle: str | None, principal_uid: str | None, ejer_uid: str | None
) -> tuple[bool, str]:
    """Må principalen læse DENNE samtale? Returnerer (tilladt, grund)."""
    gyldig, grund = principal_er_verificeret(rolle, principal_uid)
    if not gyldig:
        return False, f"{grund} — samtaleadgang kræver en identitet"
    rolle_n = _normaliser(rolle)
    if not allowed(rolle_n, "chat.read"):
        return False, f"rolle «{rolle_n}» må ikke læse samtaler"
    # uid-tjekket står nu FØR wildcard: en owner uden identitet er ikke en
    # principal, og må derfor ikke arve CHAT_READ_ALL gennem sin rolle alene.
    if allowed(rolle_n, CHAT_READ_ALL):
        return True, ""
    ejer = str(ejer_uid or "").strip()
    if not ejer:
        return False, "samtalen har ingen ejer — kun owner må læse den"
    # EJERSKABSKONTRAKTEN ER HUSETS, IKKE GATENS EGEN (målt 2/12-2026, GPT's
    # gennemgang af ab41c2a47598). Her stod rå lighed: `principal_uid != ejer`.
    # Det gjorde MCP-gaten STRENGERE end både `list_chat_sessions` og
    # `maa_tilgaa_session`, som begge afgør ejerskab via `arbejdsrum_for` — så
    # et Discord-id og workspace-navnet «bjorn» er SAMME ejer for dem.
    # Konsekvensen var at en legitim member kunne se sin samtale i listen (og
    # åbne den i web-UI'et), men blev afvist af MCP. Samme objekt, to regler.
    # `ejerstempel_tilhoerer_bruger` er den autoritative kontrakt; den
    # genbruges frem for at opfinde en tredje.
    from core.identity.session_access import ejerstempel_tilhoerer_bruger

    if not principal_uid or not ejerstempel_tilhoerer_bruger(ejer, str(principal_uid)):
        return False, "samtalen tilhører en anden principal"
    return True, ""


def maa_soege_i_samtaler(rolle: str | None) -> bool:
    """Må principalen søge på tværs af samtaler?

    Søgning rammer tekst i ALLE sessioner og kan derfor ikke afgrænses pr.
    objekt bagefter. Den kræver derfor den brede kapabilitet — en principal
    der kun må læse sine egne samtaler må ikke søge i de andres.
    """
    rolle_n = _normaliser(rolle)
    if not rolle_n:
        return False
    return allowed(rolle_n, CHAT_READ_ALL)


def _ekstern_afgoerelse(
    rolle: str, principal_uid: str, kapabilitet: str, maal: str
) -> tuple[bool, str] | None:
    """Er principalen ekstern? Så afgør MANDATET, ikke rollen.

    Målt 2/12-2026 (Bjørn, punkt 3 i gennemgangen af den første Nexus-skive):
    gaten læste udelukkende `ROLE_CAPABILITIES`. Tre konsekvenser, alle reelle:

    1. En token med rolle `external_peer` slap igennem på `proposal.submit`
       alene fordi ROLLEN har den — uden at nogen havde givet identiteten et
       mandat. «Rollen external_peer» var dermed tilstrækkelig.
    2. En ekstern identitet hvis token bar en bredere rolle (fx `owner`) fik
       HELE rolle-sættet gennem gaten og omgik dermed sit eget snævre mandat.
    3. To principaler med samme rolle fik samme adgang, uanset mandat.

    Derfor: findes uid i det eksterne register, er mandatets kapabiliteter den
    ENESTE kilde — uanset hvilken rolle tokenet påstår. En tilbagekaldt eller
    ukendt ekstern principal får den tomme mængde, aldrig et rolle-fallback.

    Returnerer `None` når principalen ikke er ekstern, så den rollebaserede
    kontrakt gælder uændret for husets egne identiteter.
    """
    from core.services.nexus_collaboration import (
        eksterne_kapabiliteter,
        er_ekstern_principal,
    )

    if not er_ekstern_principal(principal_uid):
        if rolle == "external_peer":
            # En rolletildeling uden en register-post er ikke en principal.
            return False, (
                f"rolle «external_peer» uden individuelt mandat — "
                f"«{maal}» kræver en eksplicit, aktiv ekstern identitet"
            )
        return None
    if kapabilitet not in eksterne_kapabiliteter(principal_uid):
        return False, (
            f"eksternt mandat for «{principal_uid}» omfatter ikke {kapabilitet} "
            f"— «{maal}» afvist"
        )
    return True, ""


def _afgoer(
    role: str | None, principal_uid: str | None, krav: tuple[str, bool],
    maal: str, *, kind: str,
) -> tuple[bool, str]:
    """Den fælles afgørelse for et værktøj OG en gateway-operation.

    Målt 3/12-2026: `authorize_tool` og `authorize_operation` ville være to
    kopier af samme logik. En gate med to kopier er en gate med to sandheder
    om hvem der må hvad — og den fejl er allerede betalt én gang (2/12, hvor
    rollen og mandatet svarede hver sit). Derfor ÉN kerne, to indgange.
    """
    kapabilitet, mutation = krav
    gyldig, grund = principal_er_verificeret(role, principal_uid)
    if not gyldig:
        return False, f"{grund} — «{maal}» kræver {kapabilitet}"
    rolle = _normaliser(role)
    ekstern = _ekstern_afgoerelse(rolle, str(principal_uid or ""), kapabilitet, maal)
    if ekstern is not None:
        return ekstern
    if not allowed(rolle, kapabilitet):
        art = "mutation" if mutation else "læsning"
        return False, (
            f"rolle «{rolle}» må ikke {kind} «{maal}» ({art}, kræver {kapabilitet})"
        )
    return True, ""


def authorize_tool(
    role: str | None, name: str, principal_uid: str | None = None
) -> tuple[bool, str]:
    """Afgør om et værktøjskald må fortsætte. Returnerer (tilladt, grund).

    `principal_uid` er ikke valgfrit i praksis: uden den er der ingen principal,
    og så afvises kaldet før kapabiliteten evalueres (se
    `principal_er_verificeret`). Parameteren har en default alene for at
    kalde-steder kan migreres ét ad gangen.
    """
    krav = required_for_tool(name)
    if krav is None:
        # Default-deny: ny funktionalitet er død indtil den er deklareret.
        return False, f"ukendt værktøj «{name}» — ingen deklareret autorisationskontrakt"
    return _afgoer(role, principal_uid, krav, name, kind="kalde")


def authorize_operation(
    role: str | None, operation_id: str, principal_uid: str | None = None
) -> tuple[bool, str]:
    """Afgør om en gateway-operation må udføres. Returnerer (tilladt, grund).

    Dette er det ANDET lag. `CapabilityGate` har allerede godkendt selve
    værktøjet (`nexus.read`); her afgøres det om principalen også må nå DENNE
    operation. Adgang til `nexus_read` er derfor ikke adgang til alle
    læseflader — og ukendte operationer er døde ved ankomst.
    """
    krav = required_for_operation(operation_id)
    if krav is None:
        return False, f"ukendt operation «{operation_id}» — ingen deklareret autorisationskontrakt"
    return _afgoer(role, principal_uid, krav, operation_id, kind="nå")


def authorize_resource(
    role: str | None, uri: str, principal_uid: str | None = None
) -> tuple[bool, str]:
    """Afgør om en resource-læsning må fortsætte. Returnerer (tilladt, grund)."""
    kapabilitet = required_for_resource(uri)
    if kapabilitet is None:
        return False, f"ukendt resource «{uri}» — ingen deklareret autorisationskontrakt"
    gyldig, grund = principal_er_verificeret(role, principal_uid)
    if not gyldig:
        return False, f"{grund} — «{uri}» kræver {kapabilitet}"
    rolle = _normaliser(role)
    ekstern = _ekstern_afgoerelse(rolle, str(principal_uid or ""), kapabilitet, uri)
    if ekstern is not None:
        return ekstern
    if not allowed(rolle, kapabilitet):
        return False, f"rolle «{rolle}» må ikke læse «{uri}» (kræver {kapabilitet})"
    return True, ""
