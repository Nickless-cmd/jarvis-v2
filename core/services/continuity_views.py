"""Continuity-v1 inkrement 2: autoriserede visninger pr. modtager (R4).

En visning udledes af en revision for ÉT publikum (ejer, mode, destination) og tæller KUN
det publikummet må se (spec §7): «A denial must reveal no private counts, titles,
references or timestamps.» Der er ingen cache — en visning bygget for ét publikum genbruges
aldrig for et andet, og en revision bygget under overhalede rettigheder udleveres ikke.

Regler:
- ``shared`` er synligt for alle.
- Privat (``owner:<id>:<mode>``) er kun synligt lokalt, for samme ejer og samme mode: privat
  Code-arbejde ses ikke i Chat, heller ikke af samme ejer.
- En destination ``provider`` får aldrig andet end ``shared``: et lokalt ejer-synligt faktum
  kvalificerer ikke automatisk til en ekstern model.
- Et scope uden ejer eller kendt mode er ineligibelt for alle.
"""
from __future__ import annotations

from typing import Any

from core.services.continuity_records import SHARED, SHARED_PROVIDER, Audience, Revision, parse_scope
from core.services.continuity_store import PRIVACY_ALL, ContinuityStore


def scope_visible(scope: str, audience: Audience) -> bool:
    """Må dette publikum se en post med dette scope?

    - ``shared``: alle LOKALE publikummer, men aldrig en ekstern udbyder: at et faktum er delt internt
      er ikke en tilladelse til at sende det ud (spec §7: «A local owner-only observation does not
      automatically qualify for a remote model»; ChatGPTs fund B).
    - ``shared:provider``: alle, også en udbyder. Tilladelsen er givet pr. KILDE ved tilmeldingen.
    - privat ``owner:<id>@<workspace>:<mode>``: kun lokalt, for samme ejer, i SAMME workspace og samme mode.
    - alt andet, herunder det gamle private format uden workspace: ineligibelt for alle.
    """
    parsed = parse_scope(scope)
    if parsed is None:
        return False  # ineligibelt: manglende ejer/workspace, ukendt mode eller ødelagt række
    owner_key, mode = parsed
    if mode == SHARED_PROVIDER:
        return True
    if mode == SHARED:
        return audience.destination == "local"
    if audience.destination != "local":
        return False  # intet privat forlader maskinen
    if not audience.owner_id or not audience.workspace:
        return False
    return owner_key == f"{audience.owner_id}@{audience.workspace}" and mode == audience.mode


def _visible(items: list[dict[str, Any]], audience: Audience) -> list[dict[str, Any]]:
    return [i for i in items if scope_visible(str(i.get("scope", "")), audience)]


def _empty_view(status: str, revision: int | None = None) -> dict[str, Any]:
    return {
        "status": status, "revision": revision, "effective_at": "", "episodes": [], "unknown_intervals": [],
        "obligations": [], "attention": [], "last_good": {}, "omitted_optional_groups": 0,
        "uncertain_ordering": [], "detail_ref": "",
    }


def authorized_view(rev: Revision, audience: Audience) -> dict[str, Any]:
    """Visningen for ét publikum. Ren funktion: ingen cache, ingen sideeffekt."""
    values = rev.values
    visible_groups = _visible(values.get("optional_groups", []), audience)
    view = _empty_view("ok", rev.revision)
    view.update({
        "effective_at": rev.effective_at,
        "episodes": _visible(values.get("episodes", []), audience),
        "unknown_intervals": _visible(values.get("unknown_intervals", []), audience),
        "obligations": _visible(values.get("obligations", []), audience),
        "attention": _visible(values.get("attention", []), audience),
        "last_good": {
            source: entry for source, entry in values.get("last_good", {}).items()
            if scope_visible(str(entry.get("scope", "")), audience)
        },
        # De valgfri grupper er udeladt af selve visningen; kun antallet af de TILLADTE tælles.
        "omitted_optional_groups": len(visible_groups),
        "uncertain_ordering": _visible(values.get("uncertain_ordering", []), audience),
        "detail_ref": f"view_{rev.partition}_{rev.revision}",
    })
    return view


def authorized_view_current(store: ContinuityStore, partition: str, audience: Audience) -> dict[str, Any]:
    """Visningen af den NUVÆRENDE revision, eller en tom ``refresh_pending`` hvis dens
    rettighedsgeneration er overhalet (tilbagekaldelse). Intet gammelt indhold udleveres."""
    rev = store.current_revision(partition)
    if rev is None:
        return _empty_view("empty")
    if rev.privacy_generation != store.privacy_generation(PRIVACY_ALL):
        return _empty_view("refresh_pending", rev.revision)
    return authorized_view(rev, audience)
