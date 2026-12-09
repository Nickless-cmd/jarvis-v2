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
    )
    if result.get("status") == "error":
        raise HTTPException(status_code=400, detail=result.get("error") or "Ugyldig reaktion")
    # Keep the existing public shape stable; revision lineage is consumed only
    # through the scoped internal review API until its governed consumer ships.
    return {"status": "ok", "reaction": result.get("reaction", "")}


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
