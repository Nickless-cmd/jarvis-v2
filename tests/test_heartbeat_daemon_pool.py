"""The heartbeat facade and the worker module must share one pool."""

import queue

from core.services import heartbeat_daemon_pool as pool
from core.services import heartbeat_runtime as hb


def test_heartbeat_exports_the_same_pool():
    for name in ("_DAEMON_POOL_IDLE", "_DAEMON_POOL_LOCK", "_DAEMON_POOL_STATS",
                 "_daemon_pool_dispatch", "_daemon_pool_release", "_daemon_pool_worker"):
        assert getattr(hb, name) is getattr(pool, name)


def test_failed_task_does_not_prevent_next_task():
    tasks = queue.Queue()
    seen = []

    def fail(_):
        raise RuntimeError("test worker failure")

    tasks.put((fail, []))
    tasks.put((seen.append, ["next"]))
    tasks.put(None)
    pool._daemon_pool_worker(tasks)
    assert seen == [["next"]]
