#!/bin/bash
# Start den isolerede A/B-runtime: throwaway-DB, kopieret config, port 8099.
set -u
BASE=/tmp/ab-eval
PY=/home/bs/miniconda3/envs/ai/bin/python3
rm -rf "$BASE"
mkdir -p "$BASE/home/.jarvis-v2"
cp -r "$HOME/.jarvis-v2/config" "$BASE/home/.jarvis-v2/config"
export HOME="$BASE/home"
cd /home/bs/ctx-resolution-wt || exit 1
JARVIS_ISOLATED_DB="$BASE/jarvis.db" nohup "$PY" scripts/run_isolated_api.py --port 8099 \
  > "$BASE/server.log" 2>&1 &
echo $! > "$BASE/pid"
for i in $(seq 1 90); do
  if curl -s -o /dev/null "http://127.0.0.1:8099/health"; then
    echo "health ok efter ${i}s"
    break
  fi
  sleep 1
done
echo "=== server.log ==="
tail -20 "$BASE/server.log"
echo "=== health ==="
curl -s "http://127.0.0.1:8099/health"
echo
