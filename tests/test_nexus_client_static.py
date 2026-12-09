"""The public Nexus shell does not expose authenticated operations or source maps."""
import asyncio
from pathlib import Path
import pytest
from starlette.requests import Request
from starlette.exceptions import HTTPException
from apps.api.jarvis_api.ui_static import DeskUiFiles
from apps.api.jarvis_api.middleware.jarvisx_user_routing import _er_offentlig_ui_skal

@pytest.mark.parametrize('path,allowed', [
    ('/nexus-client/', True), ('/nexus-client/index.html', True),
    ('/nexus-client/assets/index-abcdefgh.js', True),
    ('/nexus-client/assets/index-abcdefgh.css', True),
    ('/nexus-client/assets/index-abcdefgh.js.map', False),
    ('/nexus-client/api/tasks', False), ('/nexus/', False), ('/mcp/', False),
    ('/nexus-client/assets/nested/private.js', False),
])
def test_shell_allowlist(path, allowed):
    request = Request({'type':'http','method':'GET','path':path,'headers':[],'query_string':b''})
    assert _er_offentlig_ui_skal(request) is allowed
    post = Request({'type':'http','method':'POST','path':path,'headers':[],'query_string':b''})
    assert not _er_offentlig_ui_skal(post)

def test_separate_static_build_and_traversal(tmp_path):
    desk = tmp_path / 'apps/jarvis-desk/dist-web'
    nexus = tmp_path / 'apps/nexus/dist'
    desk.mkdir(parents=True); nexus.mkdir(parents=True)
    (desk / 'index.html').write_text('Desk')
    (nexus / 'index.html').write_text('Nexus')
    (nexus.parent / 'secret.txt').write_text('must not serve')
    files = DeskUiFiles(directory=desk, html=True)
    scope = {'type':'http','method':'GET','headers':[]}
    result = asyncio.run(files.get_response('nexus-client/', scope))
    assert Path(result.path) == nexus / 'index.html'
    assert result.headers['cache-control'] == 'no-cache'
    with pytest.raises(HTTPException):
        asyncio.run(files.get_response('nexus-client/../secret.txt', scope))
