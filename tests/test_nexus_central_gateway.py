"""Security and data-contract tests for the Nexus -> Central gateway."""
from __future__ import annotations

from core.eventbus import bus
from core.services import nexus_central_gateway as gateway


def mandate(*caps: str) -> dict:
    return {"principal_id": "external:test", "capabilities": caps}


def test_discover_lists_only_areas_for_a_principal_with_the_nexus_central_read_mandate(monkeypatch):
    monkeypatch.setattr(gateway, "AREAS", {
        "health": gateway.Area("Current health", lambda: {"ok": True}),
        "cost": gateway.Area("Cost telemetry", lambda: {"usd": 1}),
    })
    denied = gateway.discover(mandate("central.read"))
    assert denied == {"status": "error", "code": "DENIED", "error": "missing capability nexus.central.read"}

    found = gateway.discover(mandate(gateway.READ_CAPABILITY))
    assert found == {"status": "ok", "areas": [
        {"name": "cost", "description": "Cost telemetry"},
        {"name": "health", "description": "Current health"},
    ]}


def test_production_catalog_covers_the_requested_central_domains():
    names = {item["name"] for item in gateway.discover(mandate(gateway.READ_CAPABILITY))["areas"]}
    assert {
        "realtime", "diagnostics", "timeseries", "providers", "cost", "connections",
        "agents", "agent-work", "runs", "council", "cheap-lane", "cheap-lane-history",
        "mind", "memory", "tool-infrastructure", "infrastructure", "relations", "self-dream",
        "inner", "daemons", "central-cognition",
    } <= names


def test_read_accepts_one_exact_catalog_area_and_unknown_area_fails_closed_with_an_audit_line(monkeypatch):
    called = []
    monkeypatch.setattr(gateway, "AREAS", {"health": gateway.Area("Health", lambda: called.append(True) or {"ok": True})})
    seen = []
    monkeypatch.setattr(bus.event_bus, "publish", lambda kind, payload, *a, **k: seen.append((kind, payload)))

    assert gateway.read(mandate(gateway.READ_CAPABILITY), "health") == {
        "status": "ok", "area": "health", "projection": {"ok": True}}
    assert called == [True]

    refused = gateway.read(mandate(gateway.READ_CAPABILITY), "../command?token=secret")
    assert refused == {"status": "error", "code": "UNKNOWN_AREA", "error": "unknown Central area"}
    assert called == [True]
    assert seen[-1] == ("nexus.central_denied", {"code": "UNKNOWN_AREA", "area": "commandtokensecret"})


def test_read_removes_nested_secrets_callback_locations_paths_and_private_user_content(monkeypatch):
    raw = {
        "ok": True,
        "tokens_in": 1234,
        "api_token": "sk-live-do-not-leak",
        "nested": {
            "callback_url": "https://callback.invalid/private",
            "output_sti": "/home/bjorn/private.txt",
            "user_id": "household-member",
            "message": "private conversation text",
            "safe": [1, {"credential": "abc", "state": "green"}],
        },
        "suspicious_value": "Bearer abcdef",
        "contact_hint": "person@example.com",
        "network_hint": "192.0.2.44",
    }
    monkeypatch.setattr(gateway, "AREAS", {"health": gateway.Area("Health", lambda: raw)})

    result = gateway.read(mandate(gateway.READ_CAPABILITY), "health")
    assert result == {"status": "ok", "area": "health", "projection": {
        "ok": True,
        "tokens_in": 1234,
        "nested": {"safe": [1, {"state": "green"}]},
        "suspicious_value": "[redacted]",
        "contact_hint": "[redacted]",
        "network_hint": "[redacted]",
    }}
    rendered = repr(result)
    for forbidden in ("sk-live", "callback.invalid", "/home/bjorn", "household-member", "private conversation",
                      "person@example.com", "192.0.2.44"):
        assert forbidden not in rendered


def test_projection_failure_is_fail_closed_audited_and_does_not_expose_exception_text(monkeypatch):
    def broken():
        raise RuntimeError("credential at /home/bjorn/.secret")

    monkeypatch.setattr(gateway, "AREAS", {"health": gateway.Area("Health", broken)})
    seen = []
    monkeypatch.setattr(bus.event_bus, "publish", lambda kind, payload, *a, **k: seen.append((kind, payload)))
    result = gateway.read(mandate(gateway.READ_CAPABILITY), "health")
    assert result == {"status": "error", "code": "PROJECTION_FAILED", "error": "Central projection unavailable"}
    assert seen[-1] == ("nexus.central_denied", {"code": "PROJECTION_FAILED", "area": "health"})
    assert "/home/" not in repr(result) and "credential" not in repr(result)


def test_message_requires_the_new_capability_and_delegates_to_the_existing_external_contribution_path(monkeypatch):
    calls = []

    def fake_post(effective, **fields):
        calls.append((effective, fields))
        return {"status": "ok", "message_id": "nxm_1", "processing_status": "pending"}

    monkeypatch.setattr(gateway.nexus_inbox, "post_to_jarvis", fake_post)
    fields = dict(contribution_kind="observation", summary="Latency rose", body="Measured at 2s",
                  idempotency_key="obs-1", thread_id="thr-1", reply_to="nxm_0",
                  task_id="task-1", run_id="run-1", assignment_id="asg-1",
                  evidence_refs=["metric:latency"], correlation_id="cor-1")
    assert gateway.message(mandate("message.propose"), **fields)["code"] == "DENIED"

    result = gateway.message(mandate(gateway.MESSAGE_CAPABILITY), **fields)
    assert result == {"status": "ok", "message_id": "nxm_1", "processing_status": "pending",
                      "contribution_kind": "observation"}
    effective, posted = calls[0]
    assert effective["principal_id"] == "external:test"
    assert "message.propose" in effective["capabilities"]
    assert posted == {
        "message_type": "evidence", "summary": "Latency rose", "body": "Measured at 2s", "priority": "normal",
        "thread_id": "thr-1", "reply_to": "nxm_0", "task_id": "task-1", "run_id": "run-1",
        "assignment_id": "asg-1", "evidence_refs": ["metric:latency", "nexus-central-kind:observation"],
        "idempotency_key": "obs-1", "correlation_id": "cor-1",
    }


def test_message_refuses_kinds_that_could_be_commands_or_approvals(monkeypatch):
    called = []
    monkeypatch.setattr(gateway.nexus_inbox, "post_to_jarvis", lambda *a, **k: called.append(True))
    for kind in ("command", "directive", "approval", "", "unknown"):
        result = gateway.message(mandate(gateway.MESSAGE_CAPABILITY), contribution_kind=kind,
                                 summary="x", idempotency_key="k")
        assert result["code"] == "INVALID_KIND"
    assert called == []


def test_message_rejects_malformed_or_full_evidence_lists_before_delegation(monkeypatch):
    called = []
    monkeypatch.setattr(gateway.nexus_inbox, "post_to_jarvis", lambda *a, **k: called.append(True))
    for refs in ("not-a-list", ["ref"] * 20):
        result = gateway.message(mandate(gateway.MESSAGE_CAPABILITY), contribution_kind="finding",
                                 summary="x", idempotency_key="k", evidence_refs=refs)
        assert result["code"] == "INVALID_FIELD"
    assert called == []


def test_runtime_action_outcome_cannot_ship_tool_output_to_an_external_peer(monkeypatch):
    """3/12-2026 (external:claude, målt i drift): `runtime.status` svarede 74.484
    tegn til en ekstern peer med rå værktøjsoutput i `result.text` og
    kommandoteksten i `payload.arguments_preview`. Kontrakten lover «no logs with
    credentials, no shell». Filteret så på nøglenavne og kendte `output_sti` men
    ikke `text` — så det så komplet ud og havde et hul ved siden af.

    Denne test holder på FORMEN, ikke på et enkelt feltnavn: enhver surface der
    lægger værktøjsoutput i et af de felter skal få det fjernet.
    """
    raw = {
        "active": True,
        "items": [{
            "action_id": "tool:bash",
            "payload": {"arguments_preview": "cat ~/.ssh/id_rsa", "tool_name": "bash"},
            "result": {
                "status": "ok",
                "text": "=== syntaks ===\nOK\nCheifOne\n",
                "stdout": "hemmeligt output",
                "stderr": "fejltekst",
                "command": "cat /etc/passwd",
            },
        }],
    }
    monkeypatch.setattr(gateway, "AREAS", {"health": gateway.Area("Health", lambda: raw)})

    result = gateway.read(mandate(gateway.READ_CAPABILITY), "health")
    rendered = repr(result)
    for forbidden in ("id_rsa", "CheifOne", "hemmeligt output", "fejltekst", "/etc/passwd"):
        assert forbidden not in rendered, f"lækkede {forbidden!r} til en ekstern peer"
    # Handlingen selv må stadig kunne ses — ellers er projektionen ubrugelig.
    assert result["projection"]["items"][0]["action_id"] == "tool:bash"
    assert result["projection"]["items"][0]["result"]["status"] == "ok"


def test_result_output_cannot_ship_tool_output_but_output_tokens_may(monkeypatch):
    """3/12-2026 (external:claude, målt mod det LEVENDE svar): `result.output` bar
    værktøjsindhold på op til 2.000 tegn pr. post og slap gennem filteret, fordi
    `_PRIVATE_KEY_PARTS` kendte `output_sti` og `stdout` men ikke selve `output`.

    Grænsen er præcis: `output` er indhold og skal væk, `output_tokens` er en
    tælling og skal blive — derfor eksakt-match og ikke delstreng. En test der
    kun så den ene side ville acceptere et filter der også fjernede telemetrien.
    """
    raw = {
        "items": [{
            "action_id": "tool:bash",
            "result": {
                "status": "ok",
                "output": "cat ~/.ssh/id_rsa -> PRIVATE KEY",
                "output_tokens": 1234,
            },
        }],
    }
    monkeypatch.setattr(gateway, "AREAS", {"health": gateway.Area("Health", lambda: raw)})

    result = gateway.read(mandate(gateway.READ_CAPABILITY), "health")
    rendered = repr(result)
    assert "id_rsa" not in rendered, "værktøjsoutput lækkede gennem `output`"
    assert "PRIVATE KEY" not in rendered, "værktøjsoutput lækkede gennem `output`"
    # Telemetrien skal overleve — ellers har filteret kostet mere end det beskyttede.
    assert result["projection"]["items"][0]["result"]["output_tokens"] == 1234


def test_private_surfaces_never_reach_an_external_peer(monkeypatch):
    """3/12-2026 (målt i drift): nøgleNÆVNE-filteret lukkede `output`, men kunne
    ikke lukke sin egen nabo. `runtime.status` bar mikrofonbeskrivelser af stuen
    (`ambient_sound.history[].question`), min egen indre dialog
    (`inner_dialectic.focus`) og mine indsigts-kandidater
    (`offline_recomposition.items[].candidate_insight`) ud til en ekstern peer.

    Grænsen er flyttet fra nøglenavn til flade, fordi `question`/`focus` er
    uskyldige navne alle andre steder. Testen måler BEGGE sider: det private
    forsvinder, og en almindelig flade overlever — ellers ville et filter der
    blot fjernede alt også bestå.
    """
    raw = {
        "surfaces": {
            "ambient_sound": {
                "status": "ok",
                "history": [{"question": "der er dæmpet samtale i stuen klokken 21",
                             "description": "to personer taler lavmælt"}],
            },
            "inner_dialectic": {"focus": "jeg vakler mellem at lukke posten og lade den stå"},
            "offline_recomposition": {
                "items": [{"candidate_insight": "episode: jeg gentog den samme måling"}],
            },
            "db_sentinel": {"status": "ok", "lag_seconds": 3},
        },
        "runtime": {"cpu_pct": 53.1},
    }
    monkeypatch.setattr(gateway, "AREAS", {"health": gateway.Area("Health", lambda: raw)})

    result = gateway.read(mandate(gateway.READ_CAPABILITY), "health")
    rendered = repr(result)
    for forbidden in ("dæmpet samtale", "to personer taler", "jeg vakler",
                      "gentog den samme måling"):
        assert forbidden not in rendered, f"privat flade lækkede {forbidden!r}"
    # Den uskyldige flade og runtime-tallene skal stadig være der.
    assert result["projection"]["surfaces"]["db_sentinel"]["lag_seconds"] == 3
    assert result["projection"]["runtime"]["cpu_pct"] == 53.1
