#!/bin/bash
# Hermetisk evalueringsmiljø — starter den isolerede API inde i et bwrap-namespace
# med en EKSPLICIT TILLADT FILPROJEKTION.
#
# /repo er en tom tmpfs hvor KUN de stier runtime-koden behøver er monteret.
# Alt andet — tests, docs, .ab-eval, eval-scripts, corpus — findes ikke i
# namespacet. Der er intet at maskere: fravær er reglen, ikke en undtagelse.
#
# Brug: hermetic_run.sh <arm> <port> <flag 0|1> <data-dir>
set -u
ARM=${1:?arm}
PORT=${2:?port}
FLAG=${3:?flag}
DATA=${4:?data-dir}
WT=/home/bs/ctx-resolution-wt
PY=/home/bs/miniconda3/envs/ai/bin/python3

mkdir -p "$DATA/home/.jarvis-v2"
cp -r /tmp/ab-eval/home/.jarvis-v2/config "$DATA/home/.jarvis-v2/config"
cp -r /home/bs/.jarvis-v2/auth "$DATA/home/.jarvis-v2/auth" 2>/dev/null || true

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
  "$PY" scripts/run_isolated_api.py --port "$PORT"
