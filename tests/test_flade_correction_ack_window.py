"""A correction must stay active while its newly released surface is acknowledged."""
import asyncio
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core.services import flade_active_recovery as recovery
from core.services.flade_ack_connections import AckConnections
from core.services.flade_render_ack_state import RunScope


class CorrectionAckWindowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.scope = RunScope('u', 'ws', 's', 'r')
        self.broker = AckConnections()
        self.connection = self.broker.open(self.scope)
        self.run = SimpleNamespace(user_id='u', session_id='s', run_id='r')
        self.turn = SimpleNamespace(render_surface_ids={'failed'})
        for target, value in (
            ('core.services.flade_render_ack_state.enabled', lambda: True),
            ('core.identity.workspace_context.current_workspace_name', lambda: 'ws'),
            ('core.services.flade_ack_connections.connections', self.broker),
        ):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        ticket = self.broker.offer(self.connection, 'failed', 1)
        self.assertEqual(self.broker.record(self.scope, self.connection, ticket, 'render_failed'), 'accepted')

    async def settle(self):
        await recovery.settle_render_correction_outcome(
            self.run, self.turn, round_text='Jeg har rettet fladen.',
            released=self.turn.render_surface_ids,
        )

    async def test_delayed_offer_and_ack_arrive_before_terminal_notice(self):
        # An earlier positive report must not mask confirmation of the correction.
        self.turn.render_surface_ids.add('a-old')
        old = self.broker.offer(self.connection, 'a-old', 1)
        self.assertEqual(self.broker.record(self.scope, self.connection, old, 'rendered'), 'accepted')
        self.assertIsNotNone(recovery.begin_render_correction(self.run, self.turn))
        self.turn.render_surface_ids.add('new')

        async def client():
            await asyncio.sleep(0.05)
            ticket = self.broker.offer(self.connection, 'new', 1)
            await asyncio.sleep(0.1)
            self.assertEqual(self.broker.record(self.scope, self.connection, ticket, 'rendered'), 'accepted')
            return time.monotonic()

        task = asyncio.create_task(client())
        await self.settle()
        terminal = time.monotonic()
        notice = recovery.active_render_notice(self.run, self.turn)
        self.broker.close(self.connection)
        self.assertLess(await task, terminal)
        self.assertEqual(notice, '')
        self.assertTrue(self.turn.render_feedback.handled)

    async def test_missing_ack_remains_unknown_after_bounded_wait(self):
        self.assertIsNotNone(recovery.begin_render_correction(self.run, self.turn))
        self.turn.render_surface_ids.add('new')
        self.broker.offer(self.connection, 'new', 1)
        start = time.monotonic()
        await self.settle()
        self.assertLess(time.monotonic() - start, 3.0)
        self.assertTrue(self.turn.render_feedback.unresolved)
        self.assertEqual(recovery.active_render_notice(self.run, self.turn), recovery.ACTIVE_UNKNOWN)

    async def test_text_alternative_does_not_wait(self):
        self.assertIsNotNone(recovery.begin_render_correction(self.run, self.turn))
        start = time.monotonic()
        await self.settle()
        self.assertLess(time.monotonic() - start, 0.1)
        self.assertTrue(self.turn.render_feedback.handled)
        self.assertEqual(recovery.active_render_notice(self.run, self.turn), '')
