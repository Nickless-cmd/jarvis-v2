"""Nexus MCP Events: signed, durable, principal-scoped webhook wake-ups for external collaborators.

Modules (one responsibility each): ``signing`` (Standard Webhooks), ``callback_guard`` (outbound SSRF safety),
``catalog`` (event types and payload schemas), ``subscriptions`` (durable ``events/subscribe`` state and the
callback handshake), ``outbox`` (at-least-once delivery with retry and de-duplication), ``emit`` (the entry
point Jarvis-side code uses).
"""
