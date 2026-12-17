"""Runtime must install reboot evidence handlers in the main startup thread."""
import asyncio
import threading

import pytest


@pytest.mark.parametrize("runtime_enabled", [True, False])
def test_runtime_installs_reboot_signal_handler_during_lifespan(monkeypatch, runtime_enabled):
    import apps.api.jarvis_api.app as app_module
    import core.runtime.process_lifecycle as lifecycle
    import core.services.reboot_awareness_daemon as reboot

    calls = []
    class StartupStopped(Exception):
        pass

    monkeypatch.setattr(app_module, "_runtime_services_enabled", lambda: runtime_enabled)
    monkeypatch.setattr(lifecycle, "installer_signalvagt", lambda: None)
    monkeypatch.setattr(reboot, "_install_signal_handlers", lambda: calls.append(threading.current_thread()))
    monkeypatch.setattr(app_module, "wire_root_logging", lambda: (_ for _ in ()).throw(StartupStopped()))

    async def start():
        async with app_module.app.router.lifespan_context(app_module.app):
            pass

    with pytest.raises(StartupStopped):
        asyncio.run(start())
    assert calls == ([threading.main_thread()] if runtime_enabled else [])


def test_installed_handler_records_shutdown_and_preserves_previous_handler(monkeypatch):
    import signal
    import core.services.reboot_awareness_daemon as reboot

    seen = []
    previous_term = signal.getsignal(signal.SIGTERM)
    previous_int = signal.getsignal(signal.SIGINT)
    monkeypatch.setattr(reboot, "_graceful_shutdown_marker", lambda: seen.append("marker"))
    monkeypatch.setattr(reboot, "_HANDLER_STATUS", {})
    signal.signal(signal.SIGTERM, lambda *_: seen.append("previous"))
    try:
        result = reboot._install_signal_handlers()
        assert result["installed"]
        signal.raise_signal(signal.SIGTERM)
        assert seen == ["marker", "previous"]
    finally:
        signal.signal(signal.SIGTERM, previous_term)
        signal.signal(signal.SIGINT, previous_int)
