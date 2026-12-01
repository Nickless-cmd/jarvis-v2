"""Frisk sandbox-konfiguration til server-trace. Læser KUN deepseek_api_key fra den levende runtime.json (skrivebeskyttet læsning),
skriver en NY runtime.json (mode 600) i sandboxen med egen database_url, og udskriver aldrig nøglen.
Brug: python trace_prepare.py <sandbox-home>"""
import json, os, stat, sys
sb = os.path.abspath(sys.argv[1])
live = os.path.expanduser('~/.jarvis-v2/config/runtime.json')
key = str(json.load(open(live)).get('deepseek_api_key') or '')
assert key, 'deepseek_api_key mangler'
home = os.path.join(sb, '.jarvis-v2')
for d in ('config', 'state', 'logs', 'cache', 'sessions', 'auth/profiles', 'workspaces'):
    os.makedirs(os.path.join(home, d), exist_ok=True)
cfg = {
    'app_name': 'jarvis-trace-sandbox', 'environment': 'dev', 'host': '127.0.0.1', 'port': 0,
    'database_url': f'sqlite:///{home}/state/jarvis.db',
    'visible_model_provider': 'deepseek', 'visible_model_name': 'deepseek-reasoner',
    'deepseek_api_key': key, 'visible_auth_profile': 'default',
}
p = os.path.join(home, 'config', 'runtime.json')
with open(p, 'w') as f:
    json.dump(cfg, f, indent=2)
os.chmod(p, stat.S_IRUSR | stat.S_IWUSR)
# Auth-profil i sandboxen (samme form som den levende `default`-profil), så providerens loginsti ikke rører den levende.
for profil in ('default', 'deepseek'):  # runtime slår op på profilnavnet «deepseek» for visible-lanen
    pd = os.path.join(home, 'auth', 'profiles', profil, 'providers', 'deepseek')
    os.makedirs(pd, exist_ok=True)
    json.dump({'profile': profil}, open(os.path.join(home, 'auth', 'profiles', profil, 'profile.json'), 'w'))
    json.dump({'api_key': key, 'base_url': 'https://api.deepseek.com', 'provider': 'deepseek'}, open(os.path.join(pd, 'credentials.json'), 'w'))
    os.chmod(os.path.join(pd, 'credentials.json'), stat.S_IRUSR | stat.S_IWUSR)
    json.dump({'provider': 'deepseek', 'profile': profil, 'status': 'active', 'credentials_path': os.path.join(pd, 'credentials.json'), 'revoked_at': None},
              open(os.path.join(pd, 'state.json'), 'w'))
print('sandbox-config skrevet:', p, '· nøgler:', sorted(k for k in cfg if 'key' not in k), '+ 1 provider-nøgle (skjult) · database_url ->', cfg['database_url'])
