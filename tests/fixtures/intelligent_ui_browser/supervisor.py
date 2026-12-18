import json, os, subprocess, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0,'/repo')
home=Path('/sandbox/home'); cfg=home/'.jarvis-v2/config'; cfg.mkdir(parents=True,exist_ok=True)
(home/'.jarvis-v2/state').mkdir(parents=True,exist_ok=True)
secret=os.urandom(48).hex()
(cfg/'runtime.json').write_text(json.dumps({'jarvisx_auth_required':True,'jarvisx_auth_secret':secret,
                                           'layer_visual_memory_enabled':False}))
(cfg/'users.json').write_text(json.dumps({'users':[{'discord_id':'probe-owner','name':'Probe Owner','role':'owner','workspace':'bjorn','created_at':'2026-12-09T00:00:00Z','app_id':'','totp_seed':''}]}))
from core.runtime.db import init_db
init_db()
# The strict ACK path requires a current canonical account, not merely a
# legacy users.json entry. This synthetic row never touches the host database.
from core.runtime.db_core import connect
with connect() as conn:
    conn.execute("INSERT INTO users (user_id,email_hash,email_enc,name,role,workspace,created_at,updated_at) "
                 "VALUES (?,?,?,?,?,?,?,?)",
                 ('probe-owner', 'synthetic-only', b'', 'Probe Owner', 'owner', 'bjorn',
                  '2026-12-09T00:00:00Z', '2026-12-09T00:00:00Z'))
    account_generation = conn.execute('SELECT id FROM users WHERE user_id=?', ('probe-owner',)).fetchone()[0]
if os.environ.get('FIXTURE_RENDER_ACK') == '1':
    from core.runtime.db_core import set_runtime_state_value
    set_runtime_state_value('flade_render_ack_pilot', True)
if os.environ.get('FIXTURE_PROJECTION') == '1':
    from core.runtime.db_core import set_runtime_state_value
    set_runtime_state_value('tool_client_projection_pilot', True)
if os.environ.get('FIXTURE_REVISION_UNAVAILABLE') == '1':
    from core.runtime.db_core import set_runtime_state_value
    set_runtime_state_value('flade_revision_scope_pilot', True)
if os.environ.get('FIXTURE_REGISTERED_CARD'):
    from core.runtime.db_core import set_runtime_state_value
    from core.services.keyring_store import get_user_key
    set_runtime_state_value('routine_card_pilot', True)
    get_user_key('probe-owner')
    if os.environ['FIXTURE_REGISTERED_CARD'] == 'routines':
        from core.runtime.db_routines import create_routine
        create_routine(owner_user_id='probe-owner', access_scope='user_private', name='Fixture rutine',
            instruction=b'FIXTURE_ROUTINE_SECRET', capability_scope='chat', trigger_kind='manual',
            trigger_config={}, permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={},
            failure_policy={}, workspace_name='bjorn')
if os.environ.get('FIXTURE_PAUSE_APPROVAL') == '1':
    from core.runtime.db_core import set_runtime_state_value
    from core.runtime.db_routines import create_routine
    from core.services import keyring_store, routine_mutation_generation, routine_pause_transaction
    keyring_store.get_user_key('probe-owner')
    routine = create_routine(owner_user_id='probe-owner', access_scope='user_private', name='Fixture pause',
        instruction=b'FIXTURE_ROUTINE_SECRET', capability_scope='chat', trigger_kind='manual',
        trigger_config={}, permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={},
        failure_policy={}, workspace_name='bjorn')
    routine_mutation_generation.install()
    routine_pause_transaction.install()
    Path('/sandbox/routine-id').write_text(routine['routine_id'])
    set_runtime_state_value('routine_pause_approval_pilot', True)
from core.runtime.jarvisx_auth import issue_token
Path('/sandbox/token').write_text(issue_token(user_id='probe-owner',role='owner',ttl_seconds=600,
                                             canonical_generation=account_generation)['token'])
if os.environ.get('FIXTURE_SELECTED_SURFACE') == '1':
    # Raekke 11: en autentificeret, men fremmed bruger til autorisationsafvisning.
    with connect() as conn:
        conn.execute("INSERT INTO users (user_id,email_hash,email_enc,name,role,workspace,created_at,updated_at) "
                     "VALUES (?,?,?,?,?,?,?,?)",
                     ('foreign-owner', 'synthetic-foreign', b'', 'Foreign', 'member', 'foreign',
                      '2026-12-09T00:00:00Z', '2026-12-09T00:00:00Z'))
        foreign_generation = conn.execute('SELECT id FROM users WHERE user_id=?', ('foreign-owner',)).fetchone()[0]
    Path('/sandbox/token-foreign').write_text(issue_token(user_id='foreign-owner',role='member',ttl_seconds=600,
                                                          canonical_generation=foreign_generation)['token'])
logs=[]; processes=[]
def start(args, path):
    log=open(path,'w'); logs.append(log)
    p=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT); processes.append(p); return p
try:
    start([sys.executable,'/fixture/provider.py'],'/sandbox/provider.log')
    api=start([sys.executable,'/fixture/api.py'],'/sandbox/api.log')
    for _ in range(120):
        if api.poll() is not None: raise RuntimeError('API process exited')
        try:
            with urllib.request.urlopen('http://127.0.0.1:18099/health',timeout=.5) as r:
                if r.status==200: break
        except Exception: time.sleep(.5)
    else: raise RuntimeError('API health timeout')
    with open('/sandbox/browser.log','w') as log:
        result=subprocess.run([sys.executable,'/fixture/browser.py'],timeout=160,stdout=log,stderr=subprocess.STDOUT,text=True)
    print(Path('/sandbox/browser.log').read_text()); print('browser exit:',result.returncode)
    if result.returncode: raise SystemExit(result.returncode)
    with connect() as conn:
        owners = conn.execute('SELECT owner_user_id FROM chat_sessions').fetchall()
        if len(owners) < (1 if os.environ.get('FIXTURE_PAUSE_APPROVAL') == '1' or os.environ.get('FIXTURE_SELECTED_SURFACE') == '1' else 2) or any(row[0] != 'probe-owner' for row in owners):
            raise RuntimeError('synthetic chat sessions have unexpected ownership')
        if os.environ.get('FIXTURE_PAUSE_APPROVAL') == '1':
            from core.runtime.db_routines import get_routine
            denied = os.environ.get('FIXTURE_PAUSE_DENY') == '1'
            assert get_routine(routine['routine_id'])['status'] == ('active' if denied else 'paused')
            assert conn.execute('SELECT count(*) FROM routine_pause_intents WHERE state=?',
                                ('denied' if denied else 'delivered',)).fetchone()[0] == 1
            assert conn.execute('SELECT count(*) FROM routine_pause_events').fetchone()[0] == (0 if denied else 1)
            assert conn.execute('SELECT count(*) FROM routine_pause_event_receipts').fetchone()[0] == (0 if denied else 1)
finally:
    for p in reversed(processes): p.terminate()
    for p in reversed(processes):
        try:p.wait(timeout=5)
        except subprocess.TimeoutExpired:p.kill()
    for f in logs:f.close()
    Path('/sandbox/token').unlink(missing_ok=True)
    Path('/sandbox/token-foreign').unlink(missing_ok=True)
    Path('/sandbox/routine-id').unlink(missing_ok=True)
