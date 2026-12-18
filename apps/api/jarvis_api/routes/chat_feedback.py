"""Authenticated message feedback routes; target identity comes from stored messages."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from apps.api.jarvis_api.routes.chat_session_view import kraev_adgang

router = APIRouter()

class MessageFeedbackRequest(BaseModel):
    # "" fortryder. Se message_feedback for hvorfor det SLETTER frem for at
    # gemme en tom streng.
    vote: str = ""
    session_id: str = ""


class MessageReactionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reaction: str = Field(default="", max_length=32)
    expected_revision: int | None = Field(default=None, ge=0)
    session_id: str = Field(default="", max_length=200)


@router.post("/messages/{message_id}/feedback")
def chat_message_feedback(message_id: str, req: MessageFeedbackRequest) -> dict:
    """Tommel op/ned på ét svar.

    Knappen har hidtil været ren pynt — `MessageBubble` sagde det selv: «der er
    ingen feedback-kanal til serveren endnu». Det her er kanalen. Hvad der sker
    med stemmerne bagefter står i `message_feedback`.
    """
    from core.identity.workspace_context import current_user_id
    from core.services.message_feedback import sæt_stemme
    from core.runtime.db import connect
    user_id = current_user_id() or ""
    if not user_id:
        raise HTTPException(status_code=401, detail="Login kræves")
    with connect() as conn:
        target = conn.execute(
            "SELECT session_id, role FROM chat_messages WHERE message_id = ?",
            (message_id,),
        ).fetchone()
    if target is None:
        raise HTTPException(status_code=404, detail="Beskeden findes ikke")
    session_id = str(target["session_id"])
    kraev_adgang(session_id)
    if str(target["role"]) != "assistant":
        raise HTTPException(status_code=400, detail="Feedback kræver et assistentsvar")
    if req.session_id and req.session_id != session_id:
        raise HTTPException(status_code=400, detail="Beskeden tilhører en anden samtale")
    ud = sæt_stemme(
        message_id=message_id,
        session_id=session_id,
        user_id=user_id,
        vote=req.vote or "",
    )
    if ud.get("status") == "error":
        raise HTTPException(status_code=400, detail=ud.get("error") or "ugyldig stemme")
    return ud


class SurfaceFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    surface_id: str = Field(min_length=1, max_length=200)
    vote: str = ""
    revision: int = Field(default=0, ge=0)
    session_id: str = Field(default="", max_length=200)
    surface_type: str = Field(default="", max_length=64)


@router.post("/messages/{message_id}/surface-feedback")
def chat_surface_feedback(message_id: str, req: SurfaceFeedbackRequest) -> dict:
    """Tommel op/ned på ÉN flade i et svar — scopet til besked, flade og bruger."""
    from core.identity.workspace_context import current_user_id
    from core.services.message_feedback import sæt_flade_stemme
    from core.runtime.db import connect
    user_id = current_user_id() or ""
    if not user_id:
        raise HTTPException(status_code=401, detail="Login kræves")
    with connect() as conn:
        target = conn.execute(
            "SELECT session_id, role FROM chat_messages WHERE message_id = ?",
            (message_id,),
        ).fetchone()
    if target is None:
        raise HTTPException(status_code=404, detail="Beskeden findes ikke")
    session_id = str(target["session_id"])
    kraev_adgang(session_id)
    if str(target["role"]) != "assistant":
        raise HTTPException(status_code=400, detail="Feedback kræver et assistentsvar")
    if req.session_id and req.session_id != session_id:
        raise HTTPException(status_code=400, detail="Beskeden tilhører en anden samtale")
    ud = sæt_flade_stemme(
        message_id=message_id, session_id=session_id, surface_id=req.surface_id,
        user_id=user_id, vote=req.vote or "", revision=req.revision,
        surface_type=req.surface_type,
    )
    if ud.get("status") == "error":
        raise HTTPException(status_code=400, detail=ud.get("error") or "ugyldig stemme")
    return ud


@router.get("/sessions/{session_id}/surface-feedback")
def chat_session_surface_feedback(session_id: str) -> dict:
    """Brugerens egne flade-stemmer i en samtale."""
    kraev_adgang(session_id)
    from core.identity.workspace_context import current_user_id
    from core.services.message_feedback import flade_stemmer_for_session
    user_id = current_user_id() or ""
    if not user_id:
        raise HTTPException(status_code=401, detail="Login kræves")
    return {"votes": flade_stemmer_for_session(session_id=session_id, user_id=user_id)}


@router.get("/surface-preferences")
def chat_surface_preferences() -> dict:
    """Brugerens egne afledte flade-præferencer fra ``surface_feedback``."""
    from core.identity.workspace_context import current_user_id
    from core.services.message_feedback import flade_praeferencer_for_bruger
    user_id = current_user_id() or ""
    if not user_id:
        raise HTTPException(status_code=401, detail="Login kræves")
    return flade_praeferencer_for_bruger(user_id=user_id)


@router.get("/sessions/{session_id}/feedback")
def chat_session_feedback(session_id: str) -> dict:
    """Brugerens eksisterende stemmer i en samtale, så reload viser serverens tilstand."""
    kraev_adgang(session_id)
    from core.identity.workspace_context import current_user_id
    from core.services.message_feedback import stemmer_for_session
    votes = stemmer_for_session(
        session_id=session_id,
        user_id=current_user_id() or "",
    )
    return {"votes": votes}


@router.post("/messages/{message_id}/reaction")
def chat_message_reaction(message_id: str, req: MessageReactionRequest) -> dict:
    """Set, replace or remove the current user's emoji reaction to a reply."""
    from core.identity.workspace_context import current_user_id
    from core.services.message_feedback import sæt_reaktion
    from core.runtime.db import connect
    user_id = current_user_id() or ""
    if not user_id:
        raise HTTPException(status_code=401, detail="Login kræves")
    with connect() as conn:
        target = conn.execute(
            "SELECT session_id, role FROM chat_messages WHERE message_id = ?",
            (message_id,),
        ).fetchone()
    if target is None:
        raise HTTPException(status_code=404, detail="Beskeden findes ikke")
    session_id = str(target["session_id"])
    kraev_adgang(session_id)
    if str(target["role"]) != "assistant":
        raise HTTPException(status_code=400, detail="Reaktion kræver et assistentsvar")
    if req.session_id and req.session_id != session_id:
        raise HTTPException(status_code=400, detail="Beskeden tilhører en anden samtale")
    result = sæt_reaktion(
        message_id=message_id,
        session_id=session_id,
        user_id=user_id,
        reaction=req.reaction,
        expected_revision=req.expected_revision,
    )
    if result.get("status") == "error":
        raise HTTPException(status_code=400, detail=result.get("error") or "Ugyldig reaktion")
    if result.get("status") == "conflict":
        raise HTTPException(status_code=409, detail=result)
    return {"status": "ok", "reaction": result.get("reaction", ""), "revision": result["revision"]}


@router.get("/sessions/{session_id}/reactions")
def chat_session_reactions(session_id: str) -> dict:
    """Read the authenticated user's current reactions for one session."""
    kraev_adgang(session_id)
    from core.identity.workspace_context import current_user_id
    from core.services.message_feedback import reaktioner_for_session
    user_id = current_user_id() or ""
    if not user_id:
        raise HTTPException(status_code=401, detail="Login kræves")
    return {"reactions": reaktioner_for_session(session_id=session_id, user_id=user_id)}



@router.get("/sessions/{session_id}/assistant-reactions")
def chat_session_assistant_reactions(session_id: str) -> dict:
    """Read Jarvis expressions separately from human learning evidence."""
    from core.identity.workspace_context import current_user_id
    from core.services.message_feedback import jarvis_reaktioner_for_session
    user_id = current_user_id() or ""
    if not user_id:
        raise HTTPException(status_code=401, detail="Login kræves")
    kraev_adgang(session_id)
    return {"reactions": jarvis_reaktioner_for_session(session_id=session_id, user_id=user_id)}


@router.get("/sessions/{session_id}/reaction-state")
def chat_session_reaction_state(session_id: str) -> dict:
    """Authenticated tombstones for optimistic concurrency; no message text."""
    from core.identity.workspace_context import current_user_id
    from core.services.message_feedback import reaction_state_for_session
    user_id = current_user_id() or ""
    if not user_id:
        raise HTTPException(status_code=401, detail="Login kræves")
    kraev_adgang(session_id)
    return reaction_state_for_session(session_id=session_id, user_id=user_id)


@router.get("/sessions/{session_id}/reaction-reviews")
def chat_session_reaction_reviews(session_id: str) -> dict:
    """Private tentative review provenance, revalidated against live evidence."""
    from core.identity.workspace_context import current_user_id
    from core.services.reaction_review import read_reviews
    user_id = current_user_id() or ""
    if not user_id:
        raise HTTPException(status_code=401, detail="Login kræves")
    kraev_adgang(session_id)
    return {"reviews": read_reviews(user_id, session_id)}
