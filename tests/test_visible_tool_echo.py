"""The extracted filter preserves ordinary token streaming and echo removal."""
from core.services.visible_tool_echo import ToolEchoFilter


def test_split_tool_echo_and_following_prose():
    echo = ToolEchoFilter(["bash"])
    assert echo.feed("[ba") == ""
    assert echo.feed("sh]: secret output") == ""
    assert echo.feed("\nAn answer.") == "An answer."
    assert echo.flush() == ""


def test_ordinary_text_has_no_buffering():
    echo = ToolEchoFilter([])
    assert echo.feed("Natural ") == "Natural "
    assert echo.feed("streaming") == "streaming"
