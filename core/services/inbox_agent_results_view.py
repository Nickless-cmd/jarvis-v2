"""Read-only projection of scoped agent results into the canonical inbox collector."""
from __future__ import annotations


def read_agent_results(scope):
    from core.services import agent_result_inbox_adapter as adapter
    from core.services.inbox_view_scope import SourceCoverage, _SourceReadResult, _failed_source
    try:
        result = adapter.pending_agent_results(scope, with_followups=True)
    except Exception:  # kilden kan ikke læses → fejlet kilde 'source_error', aldrig et gæt (stille fejl, ikke tom succes)
        return _failed_source('agent_results', 'source_error')
    if result.get('status') != 'ok':
        return _failed_source('agent_results', 'source_unavailable')
    authorized = []
    for item in [*result.get('items', ()), *result.get('followups', ())]:
        auth = item['authority']
        # The source adapter has already checked current principal, exact home,
        # immutable assignment lineage, outbox sender and acknowledgement.
        if auth.scope != scope:
            continue
        instruction = ("Kvittér med inbox_ack(id)." if auth.active
                       else "Kvitteret. Afventer bevis fra kilden. inbox_done kan ikke afslutte et agentresultat.")
        row = {
            'id': auth.source_id, 'kilde_id': auth.source_id,
            'bruger_id': scope.owner_id, 'session_id': scope.session_id,
            'kildetype': 'agent_result', 'status': 'aaben',
            'verificeret_ejer': 'jarvis', 'kraever_handling': auth.active, 'bloker': auth.active,
            'created_at': item.get('terminal_at', ''),
            'beskrivelse': f"Agentresultat ({item['status']}). {instruction} {item['goal']}",
            'importance': 'high' if auth.active else 'normal',
        }
        authorized.append((row, auth))
    unresolved = bool(result.get('parked'))
    count = len(authorized)
    return _SourceReadResult(
        authorized=authorized,
        coverage=SourceCoverage(
            source='agent_results', status='partial' if unresolved else 'complete',
            complete=not unresolved, exhaustive=not unresolved,
            count_exact=not unresolved, authorized_count=count,
            known_total=None if unresolved else count, has_unresolved=unresolved,
            reason='unbound_results' if unresolved else '',
        ),
    )
