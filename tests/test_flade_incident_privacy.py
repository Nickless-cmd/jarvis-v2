"""Historic surface incidents must not expose their untrusted diagnostics."""


def test_guard_incident_reads_redact_history_and_dedup_without_changing_db(isolated_runtime):
    from core.runtime.db_central_incidents import list_central_incidents, record_central_incident
    from core.runtime.db_core import connect
    from core.services.flade_guard_incidents import _registrér

    secret = 'private-guard-incident'  # noqa: literal-credential  # pragma: allowlist secret
    guard_id = record_central_incident(cluster='runtime', nerve='chat_surface_normalised',
                                       kind='jarvis_ui_repaired', message=secret,
                                       run_id=secret, session_id=secret)
    other_id = record_central_incident(cluster='other', nerve='chat_surface_normalised',
                                       kind='error', message=secret, run_id=secret)
    other_nerve_id = record_central_incident(cluster='runtime', nerve='other',
                                             kind='error', message=secret)
    def stored():
        with connect() as conn:
            return tuple(conn.execute('SELECT message, run_id, session_id FROM central_incidents WHERE id = ?',
                                      (guard_id,)).fetchone())

    before = stored()
    row = next(r for r in list_central_incidents() if r['id'] == guard_id)
    assert secret not in str(row)
    assert stored() == before
    _registrér(['new diagnostic'], run_id='new-run')
    after_bump = stored()
    assert secret in after_bump[0]
    rows = {r['id']: r for r in list_central_incidents(unresolved_only=True)}
    assert secret not in str(rows[guard_id])
    assert rows[other_id]['message'] == secret
    assert rows[other_id]['run_id'] == secret
    assert rows[other_nerve_id]['message'] == secret
    assert stored() == after_bump
