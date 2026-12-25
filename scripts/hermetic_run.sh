#!/bin/bash
# Hermetisk evalueringsmiljø — starter den isolerede API inde i et bwrap-namespace
# med en EKSPLICIT TILLADT FILPROJEKTION og en AFGRÆNSET CREDENTIAL-BINDING.
#
# /repo er en tom tmpfs hvor KUN de stier runtime-koden behøver er monteret.
# Alt andet — tests, docs, .ab-eval, eval-scripts, corpus — findes ikke i
# namespacet. Der er intet at maskere: fravær er reglen, ikke en undtagelse.
#
# Credential-bindingen: sandboxens config er MINIMAL og bygges her — kun
# deepseek-provideren i routeren og en pladsholder-credential. Den rigtige nøgle
# ligger hos proxyen på værten (scripts/eval_provider_proxy.py), som kun taler
# med api.deepseek.com. Ingen kopi af produktions-HOME, -config eller -state.
#
# Attempt-bindingen skrives til $DATA/attempt.json og sendes til workeren som
# JARVIS_ATTEMPT_ID, så preflight kan binde launcher, namespace, worker, port,
# proxy og data-dir sammen.
#
# Brug: hermetic_run.sh <arm> <port> <flag 0|1> <data-dir> [proxy-port]
set -u
ARM=${1:?arm}
PORT=${2:?port}
FLAG=${3:?flag}
DATA=${4:?data-dir}
PROXY_PORT=${5:-$((PORT + 1000))}
WT=/home/bs/ctx-resolution-wt
PY=/home/bs/miniconda3/envs/ai/bin/python3

mkdir -p "$DATA/home/.jarvis-v2/config" \
         "$DATA/home/.jarvis-v2/auth/profiles/default/providers/deepseek"

ATTEMPT="att-$(date -u +%Y%m%dT%H%M%SZ)-$(openssl rand -hex 4)"

"$PY" - "$DATA" "$ATTEMPT" "$ARM" "$PORT" "$FLAG" "$$" "$PROXY_PORT" <<'PYEOF'
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

data = Path(sys.argv[1])
attempt = sys.argv[2]
arm = sys.argv[3]
port = int(sys.argv[4])
flag = sys.argv[5] == "1"
launcher = int(sys.argv[6])
proxy_port = int(sys.argv[7])
proxy_url = f"http://127.0.0.1:{proxy_port}/v1"

config = data / "home" / ".jarvis-v2" / "config"
auth = data / "home" / ".jarvis-v2" / "auth" / "profiles" / "default" / "providers" / "deepseek"

# 1) Minimal provider-router: KUN deepseek-provideren og dens modeller.
src = json.loads(Path("/home/bs/.jarvis-v2/config/provider_router.json").read_text(encoding="utf-8"))
providers = []
for entry in src.get("providers") or []:
    if str(entry.get("provider") or "") == "deepseek":
        kopi = dict(entry)
        kopi["base_url"] = proxy_url
        providers.append(kopi)
models = [m for m in (src.get("models") or []) if str(m.get("provider") or "") == "deepseek"]
(config / "provider_router.json").write_text(
    json.dumps({"providers": providers, "models": models}, ensure_ascii=False), encoding="utf-8"
)

# 2) Pladsholder-credential i den eksisterende auth-profil-struktur.
now = datetime.now(timezone.utc).isoformat()
placeholder = f"eval-proxy-{attempt}"
(auth / "state.json").write_text(
    json.dumps(
        {
            "profile": "default",
            "provider": "deepseek",
            "status": "active",
            "credentials_path": "/data/home/.jarvis-v2/auth/profiles/default/providers/deepseek/credentials.json",
            "created_at": now,
            "updated_at": now,
        },
        ensure_ascii=False,
    ),
    encoding="utf-8",
)
(auth / "credentials.json").write_text(
    json.dumps({"api_key": placeholder, "base_url": proxy_url, "provider": "deepseek"}),
    encoding="utf-8",
)

# 3) Attempt-binding: launcher, namespace, worker, port, proxy, data-dir
(data / "attempt.json").write_text(
    json.dumps(
        {
            "attempt_id": attempt,
            "arm": arm,
            "port": port,
            "flag": flag,
            "launcher_pid": launcher,
            "proxy_port": proxy_port,
            "started_at": now,
        },
        ensure_ascii=False,
    ),
    encoding="utf-8",
)
PYEOF

# 4) Credential-bindingen: proxyen på værten (uden for bwrap) lægger den
#    rigtige nøgle på vej ud. Kun deepseek, kun /v1/chat/completions.
"$PY" "$WT/scripts/eval_provider_proxy.py" --port "$PROXY_PORT" --attempt-id "$ATTEMPT" \
  > "$DATA/proxy.log" 2>&1 &
PROXY_PID=$!
BWRAP_PID=""
cleanup() {
  if [ -n "$BWRAP_PID" ]; then kill "$BWRAP_PID" 2>/dev/null || true; fi
  kill "$PROXY_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

for _ in $(seq 1 60); do
  if curl -s -o /dev/null "http://127.0.0.1:$PROXY_PORT/_proxy/ready"; then break; fi
  sleep 0.25
done

bwrap \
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
  --setenv JARVIS_EVAL_PROVIDER_PROXY "http://127.0.0.1:$PROXY_PORT/v1" \
  --setenv JARVIS_ATTEMPT_ID "$ATTEMPT" \
  --setenv PYTHONDONTWRITEBYTECODE 1 \
  "$PY" scripts/run_isolated_api.py --port "$PORT" &
BWRAP_PID=$!
wait "$BWRAP_PID"
