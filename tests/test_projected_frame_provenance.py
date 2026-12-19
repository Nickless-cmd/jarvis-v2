"""One-use, process-local evidence for translator-created frames."""
from core.services.flade_surface_provenance import stream_capability
from core.services.projected_frame_provenance import remember_frame, verify_frame

RUN = "visible-" + "a" * 32


def _capability():
    token = stream_capability.set(object())
    return token


def test_remember_requires_capability_and_valid_run_id():
    frame = "data: {}"
    assert remember_frame(frame, run_id=RUN) == frame  # uden capability
    token = _capability()
    try:
        assert remember_frame(frame, run_id="bad-run") == frame
        assert remember_frame("", run_id=RUN) == ""
    finally:
        stream_capability.reset(token)


def test_verify_is_one_use_and_bound_to_capability_and_run():
    token = _capability()
    try:
        capability = stream_capability.get()
        proven = remember_frame("data: {}", run_id=RUN)
        assert verify_frame(proven, run_id=RUN, capability=capability) is True
        assert verify_frame(proven, run_id=RUN, capability=capability) is False
        proven2 = remember_frame("data: {}", run_id=RUN)
        assert verify_frame(proven2, run_id="visible-" + "b" * 32, capability=capability) is False
        proven3 = remember_frame("data: {}", run_id=RUN)
        assert verify_frame(proven3, run_id=RUN, capability=object()) is False
        assert verify_frame("data: {}", run_id=RUN, capability=capability) is False
    finally:
        stream_capability.reset(token)
