"""Isolations-preflight, kørt INDE I bwrap med HOME=<sandbox>. Fejler (exit 1) hvis noget peger på den levende runtime."""
import os, sys, sqlite3
sb = os.environ['HOME']
LIVE = '/home/bs/.jarvis-v2'
from core.runtime.config import JARVIS_HOME, STATE_DIR, SETTINGS_FILE
from core.runtime.settings import load_settings
ok = True
def tjek(navn, vaerdi, forventet_sb=True):
    global ok
    i_sb = str(vaerdi).startswith(sb)
    god = i_sb if forventet_sb else (not str(vaerdi).startswith(LIVE))
    ok &= god
    print(f'  {"OK  " if god else "FEJL"} {navn}: {vaerdi}')
tjek('JARVIS_HOME', JARVIS_HOME); tjek('STATE_DIR', STATE_DIR); tjek('runtime.json', SETTINGS_FILE)
s = load_settings()
tjek('database_url', str(getattr(s, 'database_url', '')).replace('sqlite:///', '', 1))
tjek('visible provider/model', f'{s.visible_model_provider}/{s.visible_model_name}', forventet_sb=False)
# skrivning til den levende runtime skal være umulig
try:
    open(f'{LIVE}/_isolationstest', 'w').close(); print('  FEJL skrivning til levende runtime lykkedes'); ok = False
except OSError as e:
    print('  OK   skrivning til levende runtime afvist:', e.strerror)
try:
    sqlite3.connect(f'file:{LIVE}/state/jarvis.db?mode=rw', uri=True).execute('create table _t(x)'); print('  FEJL levende DB skrivbar'); ok = False
except Exception as e:
    print('  OK   levende DB ikke skrivbar:', type(e).__name__)
print('ISOLATION', 'VERIFICERET' if ok else 'IKKE OK'); sys.exit(0 if ok else 1)
