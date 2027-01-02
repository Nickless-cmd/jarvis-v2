"""Centralen owns raw reads for exactly one prompt assembly.

The memory bundle and the two context resolvers request observations here.
The decision and facts readers can use their respective raw Brain index rows.
They retain their own selection, ranking, association, deadlines and reporting.
No prompt, completed recall, model decision or result from another turn is stored.
"""
from __future__ import annotations

from concurrent.futures import CancelledError, Future, TimeoutError
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
import os
from threading import Lock
import time

_build = ContextVar("central_prompt_recall", default=None)
_read = ContextVar("central_prompt_read", default=None)
_decision = ContextVar("central_decision_index", default=None)


def _query(value):
    return " ".join(str(value or "").split())


def _binding(session):
    from core.identity import workspace_context as wc
    from core.services import prompt_assembly_runtime as runtime, scoped_recall_policy as policy
    from core.services.agentic_checkpoints import _classified_source_restricted
    from core.services.run_autonomy_context import current_run_id, current_round_key, is_autonomous
    from core.services.inference_identity import current_identity
    from core.services.visible_runs_sections.prompt_scope import recall_matches
    from core.tools.tool_scoping import current_local_exec, current_tool_scope

    if (not runtime.visible_prompt_assembly_active() or _classified_source_restricted()
            or not wc.current_user_id() or not wc.current_workspace_name() or not wc.current_role()
            or wc.current_session_id() not in ("", session)):
        return None
    principal = policy.require_private_scope(session)
    epoch = runtime.owner_prompt_cache_epoch(wc.current_user_id())
    latest = runtime.latest_user_msg_id(session)
    if (not principal or epoch is None or not latest
            or not recall_matches(session, principal, latest)):
        return None
    return (latest, principal, epoch, session, wc.current_user_id(), wc.current_workspace_name(),
            wc.current_role(), wc.current_channel(), wc.current_token_enhed(),
            current_tool_scope(), current_run_id(), current_local_exec(), is_autonomous(),
            current_round_key(), current_identity().get("attempt_id"))


def _checked(fn, *args):
    try:
        return fn(*args)
    except Exception:  # The normal lookup still enforces the real access policy.
        return None


class _Assembly:
    def __init__(self, query, session, message):
        self.query = query
        self.vector = None
        self.initial = False
        self.exact_query = None
        self.session = session
        self.message = message
        self.lock = Lock()
        self.closed = False
        self.observations = {}
        self.sequence = 0
        self.workers = None


@contextmanager
def assembly(query, session, latest_message_id, *, initial=False):
    """The executor copies this context. Discard its storage even on cancellation."""
    state = None
    if (session and session != "__prewarm__" and latest_message_id and query
            and os.getenv("JARVIS_CENTRAL_PROMPT_RECALL") != "0"):
        state = _Assembly(_query(query), session, latest_message_id)
        state.initial = initial
        state.exact_query = query if initial else None
    token = _build.set(state)
    try:
        yield
    finally:
        _build.reset(token)
        if state is not None:
            with state.lock:
                state.closed = True
                pending, state.vector = state.vector, None
                state.exact_query = None
                state.observations.clear()
                workers, state.workers = state.workers, None
            if pending:
                pending[1].cancel()
            if workers is not None:
                workers.close()


class _Read:
    def __init__(self, state, binding, limit, number):
        self.state = state
        self.key = (binding, limit)
        self.number = number
        self.pending = {}
        self.hits = set()
        self.reads = set()
        self.done = False
        self.dispatched = False
        self.facts = False
        self.query_vector = None
        self.vector_query = state.query if number is not None else None


def _bound_read(query, session_id, limit, *, index_only=False):
    """Require the current message and access proof before opening a reader."""
    state = _build.get()
    current = None
    if (state and session_id == state.session and _query(query) == state.query
            and os.getenv("JARVIS_CENTRAL_PROMPT_RECALL") != "0"):
        binding = _checked(_binding, session_id)
        if binding and binding[0] == state.message:
            with state.lock:
                if not state.closed:
                    if not index_only:
                        state.sequence += 1
                    current = _Read(state, binding, limit, None if index_only else state.sequence)
        if current is None:
            try:
                from core.services import frame_timing
                frame_timing._emit({"bypass": "binding" if not binding else "changed_or_closed",
                                    "limit": limit}, "prompt-central-recall")
            except Exception:
                pass  # Never log identifiers, queries or source rows.
    return current


def start_fact_vector(submit, message, session_id):
    """Overlap just the original query embedding with first-pass assembly.

    Never prefetch memory rows, titles, permissions, ranking or rendered text.
    An unverified or late worker leaves the regular synchronous lookup intact.
    """
    state = _build.get()
    if not state or not state.initial or state.closed or state.vector is not None:
        return
    try:
        from core.runtime.settings import load_settings
        from core.services import brain_embeddings as emb
        from core.services.prompt_sections.jarvis_brain_facts import _is_contentless_greeting

        if (state.exact_query != message or session_id != state.session
                or _is_contentless_greeting(message) or emb._brain_embed_provider() != "openai"
                or not getattr(load_settings(), "jarvis_brain_enabled", True)):
            return
        with emb._BRAIN_EMBED_CACHE_LOCK:
            if message in emb._BRAIN_EMBED_CACHE:
                return
        current = _bound_read(message, session_id, None, index_only=True)
        if current is None:
            return
        proof = current.key[0]

        def compute():
            if (_build.get() is not state or state.closed
                    or os.getenv("JARVIS_CENTRAL_PROMPT_RECALL") == "0"
                    or _checked(_binding, session_id) != proof
                    or not getattr(load_settings(), "jarvis_brain_enabled", True)
                    or emb._brain_embed_provider() != "openai" or state.closed):
                return None
            from core.services.brain_search import recall_timing
            with recall_timing.source("fact_vector"):
                return emb._openai_embed_cached([message])[0]

        state.vector = (proof, submit("fact_vector", compute))
    except Exception:
        return  # Optional scheduling must never stop prompt construction.


def ready_for_memory_reads(session_id, message):
    """Only overlap initial reads after the input, live scope and vector permit it."""
    state = _build.get()
    if (not state or state.closed or not state.initial or state.session != session_id
            or state.exact_query != message or os.getenv("JARVIS_CENTRAL_PROMPT_RECALL") == "0"
            or (state.vector is not None and not state.vector[1].done())):
        return False
    binding = _checked(_binding, session_id)
    return bool(binding and binding[0] == state.message and not state.closed
                and (state.vector is None or state.vector[0] == binding))


def take_fact_vector(text):
    """Only the live facts reader of this exact build may await the operation."""
    state = _build.get()
    pending = state.vector if state is not None else None
    if not pending or state.exact_query != text or not reading_facts():
        return None
    from core.services import brain_embeddings as emb
    from core.services.brain_search import recall_timing
    proof, future = pending
    if verified_read_binding(index=True) != proof:
        return None

    @recall_timing.measured("vector_wait")
    def wait_for_query():
        return future.result()

    vector = wait_for_query()
    if (verified_read_binding(index=True) == proof and emb._brain_embed_provider() == "openai"):
        return vector
    return None


def decision_index(message, session_id, *, query=None):
    """Keep the original decision reader separate from the prompt facts reader."""
    return index_only(message, session_id, decision_query=query)


@contextmanager
def index_only(message, session_id, *, facts=False, decision_query=None):
    """Prove the full assembly input but only expose query-independent index rows.

    The decision consumer strips attachments and truncates its own query. Never
    let it read or populate the full query's candidates or source worker pools.
    """
    current = _bound_read(message, session_id, None, index_only=True)
    if current:
        current.facts = facts
        if not facts and decision_query:
            # Match recall() after attachment stripping and its own 500-char cap.
            # This reader never owns a source pool or the full prompt's vector.
            current.vector_query = _query(decision_query)
    outer = _read.set(None)
    token = _decision.set(current)
    try:
        yield
    finally:
        if current:
            with current.state.lock:
                current.done = True
                current.query_vector = None
        _decision.reset(token)
        _read.reset(outer)


def lookup(query, *, limit, session_id):
    """Collect once per matching input. Each caller still gets an independent recall."""
    from core.services.recall import recall

    current = _bound_read(query, session_id, limit)
    token = _read.set(current)
    result = None
    started = time.monotonic()
    try:
        result = recall(query, limit=limit, session_id=session_id)
        return result
    finally:
        _read.reset(token)
        if current:
            _finish(current, result, started)


def _finish(current, result, started):
    state = current.state
    complete = (isinstance(result, dict) and result.get("delivery_status") == "delivered"
                and not result.get("errors") and result.get("results"))
    if complete and current.pending:
        complete = _checked(_binding, state.session) == current.key[0]
    with state.lock:
        current.done = True
        current.query_vector = None
        if complete and not state.closed:
            state.observations.update(current.pending)
        current.pending.clear()
        hits, reads = sorted(current.hits), sorted(current.reads)
    try:
        from core.services import frame_timing
        frame_timing._emit(dict(
            number=current.number, limit=current.key[1],
            shared=hits, fresh=reads,
            complete=bool(complete), wall_ms=round((time.monotonic() - started) * 1000, 2),
        ), "prompt-central-recall")
    except Exception:
        pass  # Diagnostics must not change a return value or mask a caller's error.


def _reader(index):
    """Index-only readers never see the source workers or their query results."""
    return _read.get() or (_decision.get() if index else None)


def reading_facts():
    current = _reader(True)
    return current is not None and current.facts and reading(index=True)


def reading(*, index=False):
    """True only in a live, bound request from one of the prompt consumers."""
    current = _reader(index)
    return current is not None and not current.done and not current.state.closed


def verified_read_binding(*, index=False):
    """Prove the current reader again without activating a live tool session."""
    current = _reader(index)
    if (not current or current.state is not _build.get() or not reading(index=index)
            or os.getenv("JARVIS_CENTRAL_PROMPT_RECALL") == "0"):
        return None
    if _checked(_binding, current.state.session) == current.key[0] and reading(index=index):
        return current.key[0]
    return None


def query_vector(text, model, compute):
    """Join a cold OpenAI query only inside a single bound recall fan-out.

    The sources still perform their own searches. No wait under the assembly
    lock, no prefetch for greetings, and no new cache across readers or turns.
    """
    current = _reader(index=True)
    if (not current or not current.vector_query or text != current.vector_query
            or os.getenv("JARVIS_CENTRAL_QUERY_VECTOR") == "0"):
        return compute()

    from core.services import brain_embeddings as emb
    from core.services.brain_search import recall_timing

    def valid():
        return (verified_read_binding(index=True) == current.key[0]
                and emb._brain_embed_model_name() == model
                and os.getenv("JARVIS_CENTRAL_QUERY_VECTOR") != "0")

    if current.done or current.state.closed:
        raise CancelledError()
    if not valid():
        return compute()
    with current.state.lock:
        if current.done or current.state.closed:
            raise CancelledError()
        leader = current.query_vector is None
        if leader:
            current.query_vector = (model, Future())
        pending_model, pending = current.query_vector

    if pending_model != model:
        return compute()
    if leader:
        shared = None
        try:
            vector = compute()
            if vector.any() and valid():
                shared = vector.copy()
            return vector
        finally:
            # A failed provider, zero vector or changed binding must not
            # suppress the independent attempts of the other sources.
            pending.set_result(shared)

    @recall_timing.measured("shared_vector_wait")
    def wait():
        # Leave time for an independent lookup within the 3.5 s recall budget.
        return pending.result(timeout=1.0)

    try:
        vector = wait()
    except TimeoutError:
        vector = None
    if current.done or current.state.closed or not valid():
        raise CancelledError()
    if vector is not None:
        return vector.copy()
    return compute()


def collect(source, stamp, read):
    """Share only a successful raw operation with equal source proofs on both sides.

    There is no waiting for another reader. Never publish from a late worker,
    timeout, partial set, exception or empty result. Copies isolate consumers.
    """
    current = _read.get()
    if not current:
        return read()
    state = current.state
    with state.lock:
        closed = current.done or state.closed
        stored = state.observations.get(source)
    if closed:
        return read()
    before = _checked(stamp)
    key = current.key, before
    if before is not None and stored is not None and stored[0] == key:
        value = _checked(deepcopy, stored[1])
        if (value is not None and _checked(_binding, state.session) == current.key[0]
                and _checked(stamp) == before):
            with state.lock:
                if not state.closed and not current.done:
                    current.hits.add(source)
                    return value
    with state.lock:
        current.reads.add(source)
    value = read()
    if (before is not None and isinstance(value, list) and value
            and all(row is not None and not (isinstance(row, dict) and row.get("error")) for row in value)
            and _checked(stamp) == before):
        copy = _checked(deepcopy, value)
        if copy is not None:
            with state.lock:
                if not current.done and not state.closed:
                    current.pending[source] = key, copy
    return value


def database_source(source, read, *, inputs=()):
    """Authorization and row changes participate in the same source generation."""
    if not _read.get():
        return read()
    from core.services.prompt_sections import central_recall_versions as versions

    def stamp():
        version = versions.stamp(source)
        if version is None:
            return None
        if source == "session_summary":
            from core.runtime import db_fts
            from core.services.scoped_recall_policy import require_private_scope
            owner = require_private_scope()
            return version, inputs, owner, tuple(db_fts._equivalent_principals(None, owner))
        return version

    return collect(source, stamp, read)
