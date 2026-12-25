#!/bin/bash
# Kører den hermetiske adgangstest (N1–N5 + positive kontroller) inde i et
# bwrap-namespace med samme eksplicitte filprojektion som hermetic_run.sh:
# /repo indeholder kun runtime-koden. Testfilen kopieres til /data, så den
# ikke selv ligger i den projicerede rod.
set -u
DATA=${1:-/tmp/hermetic-test}
WT=/home/bs/ctx-resolution-wt
PY=/home/bs/miniconda3/envs/ai/bin/python3

mkdir -p "$DATA/home/.jarvis-v2"
cp -r /tmp/ab-eval/home/.jarvis-v2/config "$DATA/home/.jarvis-v2/config" 2>/dev/null || true
cp "$WT/scripts/hermetic_adgangstest.py" "$DATA/adgangstest.py"

exec bwrap \
  --unshare-all --share-net \
  --ro-bind /usr /usr \
  --ro-bind /lib /lib \
  --ro-bind /lib64 /lib64 \
  --ro-bind /bin /bin \
  --ro-bind /sbin /sbin \
  --ro-bind /etc /etc \
  --ro-bind /home/bs/miniconda3 /home/bs/miniconda3 \
  --tmpfs /repo \
  --ro-bind "$WT/core" /repo/core \
  --ro-bind "$WT/apps" /repo/apps \
  --ro-bind "$WT/packages" /repo/packages \
  --ro-bind "$WT/infra" /repo/infra \
  --ro-bind "$WT/workspace" /repo/workspace \
  --ro-bind "$WT/pyproject.toml" /repo/pyproject.toml \
  --ro-bind "$WT/requirements.txt" /repo/requirements.txt \
  --dir /repo/scripts \
  --ro-bind "$WT/scripts/run_isolated_api.py" /repo/scripts/run_isolated_api.py \
  --proc /proc --dev /dev \
  --tmpfs /tmp \
  --bind "$DATA" /data \
  --chdir /repo \
  --setenv HOME /data/home \
  --setenv JARVIS_ISOLATED_DB /data/jarvis.db \
  --setenv JARVIS_EVAL_MODE hermetic \
  --setenv JARVIS_SIMULATED_NOW_FILE /data/simulated_now.txt \
  --setenv PYTHONDONTWRITEBYTECODE 1 \
  "$PY" -c '
import sys, pathlib, runpy
sys.path.insert(0, "/repo")
from core.runtime import db_core
db_core.DB_PATH = pathlib.Path("/data/jarvis.db")
from core.runtime.db import init_db
init_db()
runpy.run_path("/data/adgangstest.py", run_name="__main__")
'
