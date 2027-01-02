"""Speech is a channel, independent of Chat/Code permissions and the tool runner."""
from __future__ import annotations

import logging
import re
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from threading import Lock
from uuid import uuid4

from core.identity import workspace_context as wc

logger = logging.getLogger(__name__)
_SESSION = ContextVar("spoken_session", default="")
_REPLY = ContextVar("spoken_reply", default=None)
_MODE = """[SAMTALEMODE]
Du er Jarvis i en igangværende talesamtale. Tal naturligt, direkte og i korte,
mundtlige bidder. Bevar din egen stemme, tråden, fagligheden og alle sikkerhedsregler.
Ved længere opslag kan du kort fortælle, hvad du undersøger. Brug dine normale
værktøjer. Brugeren kan tale videre, mens du arbejder i baggrunden. Fortsæt arbejdet
til det er afgjort og meld det verificerede resultat klart, også efter værktøjskald."""
_ASIDE = """Den oprindelige opgave kører separat i baggrunden. Svar kun på det, brugeren
siger nu. Denne taletur har ingen værktøjer. Gæt ikke på status eller resultater.
Gentag ikke opgaven. En ny handling, ændring, afbrydelse eller godkendelse kan ikke
udføres her. Sig det tydeligt, hvis det er nødvendigt. Lov ikke, at noget er sat i kø."""


def is_reply() -> bool:
    """A conversational follow-up never owns the tool loop."""
    return _REPLY.get() is not None


def spoken_prompt(assembly, session_id):
    """Use a fresh system block before the volatile tail. Never mutate cached input."""
    if not session_id or _SESSION.get() != session_id:
        return assembly
    from core.services.prompt_contract import DYNAMIC_TAIL_SENTINEL

    base, marker, tail = assembly.text.partition(DYNAMIC_TAIL_SENTINEL)
    previous = _REPLY.get()
    transcript = assembly.transcript_messages
    note = _MODE
    if previous is not None:
        note += "\n" + _ASIDE
        transcript = [*(transcript or []), *previous]
    return replace(assembly, text=base.rstrip() + "\n\n" + note + "\n\n" + marker + tail,
                   transcript_messages=transcript)


def begin(session_id: str, enabled: bool):
    """The detached producer copies the request's context before returning."""
    return _SESSION.set(session_id if enabled else "")


def end(token):
    _SESSION.reset(token)


def identity():
    return (wc.current_user_id(), wc.current_workspace_name(), wc.current_role(), wc.current_token_enhed())


@dataclass
class Conversation:
    """Only acknowledged spoken runs have this state. No global session cache."""
    session: str
    provider: str
    model: str
    thinking: str
    scope: str
    owner: tuple = field(default_factory=identity)
    _gate: Lock = field(default_factory=Lock)
    _lock: Lock = field(default_factory=Lock)
    _done: bool = False
    _turns: list = field(default_factory=list)

    def permitted(self) -> bool:
        from core.identity.session_access import maa_tilgaa_session
        from core.identity.kode_adgang import kode_tilladt

        return bool(self.owner[0] and self.owner == identity() and maa_tilgaa_session(self.session)
                    and (self.scope == "chat" or kode_tilladt(self.session)))

    def finish(self):
        """Write interleaved speech after tool synthesis so it cannot change the active task."""
        with self._lock:
            self._done = True
            turns, self._turns = self._turns, []
        self._persist(turns)

    def _persist(self, turns):
        if not turns:
            return
        from core.services.chat_sessions import append_chat_message

        try:
            if not self.permitted():
                return
            for turn in turns:
                append_chat_message(session_id=self.session, **turn,
                                    user_id=self.owner[0] if turn["role"] == "user" else None,
                                    workspace_name=self.owner[1])
        except Exception:
            logger.warning("Voice transcript write failed")

    def reply(self, text: str) -> str:
        """Serialize only the short replies, never wait on a background tool."""
        from core.services import identity_guard, visible_model
        from core.tools.tool_scoping import tool_scope

        if not self.permitted():
            raise PermissionError
        if not self._gate.acquire(blocking=False):
            raise BlockingIOError
        try:
            with self._lock:
                if self._done:
                    raise BlockingIOError
                previous = self._turns[-80:]
            guard = identity_guard.guard_incoming(text, session_id=self.session, user_id=self.owner[0])
            if guard is not None:
                return str(guard.get("reply") or "Tjek samtalen.")
            session_token = begin(self.session, True)
            reply_token = _REPLY.set(previous)
            try:
                with tool_scope(self.scope):
                    result = visible_model.execute_visible_model(
                        message=text, session_id=self.session, provider=self.provider,
                        model=self.model, thinking_mode=self.thinking,
                    )
            finally:
                _REPLY.reset(reply_token)
                end(session_token)
            self._record_cost(result)
            answer = re.sub(r"<(think|thinking|reasoning)>.*?(?:</\1>|$)", "", result.text,
                            flags=re.I | re.S).strip()
            if not answer or not self.permitted():
                raise ValueError("unavailable")
            pair = [{"role": "user", "content": text}, {"role": "assistant", "content": answer}]
            with self._lock:
                if not self._done:
                    self._turns.extend(pair)
                    return answer
            # The tool can finish while the speaker is mid-sentence.
            self._persist(pair)
            return answer
        finally:
            self._gate.release()

    def _record_cost(self, result):
        from core.costing.ledger import record_cost

        try:
            record_cost(lane="visible", provider=self.provider, model=self.model,
                        input_tokens=result.input_tokens, output_tokens=result.output_tokens,
                        cost_usd=result.cost_usd, cache_hit_tokens=result.cache_hit_tokens,
                        run_id="voice-" + uuid4().hex, producer="voice_conversation", purpose="user_turn")
        except Exception:
            logger.warning("Voice cost registration failed")
