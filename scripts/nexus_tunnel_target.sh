#!/bin/bash
# nexus-tunnel-target — switch what the private OpenAI tunnel forwards to, with a one-command rollback.
#
#   nexus-tunnel-target status     what the tunnel points at now, and whether it is healthy
#   nexus-tunnel-target house      point the tunnel at the NARROW Nexus surface (http://127.0.0.1:8080/nexus/)
#   nexus-tunnel-target sandbox    ROLLBACK: point it back at the isolated sandbox (the original, untouched target)
#
# WHAT `house` DOES AND DOES NOT DO
# It adds ONE systemd drop-in (/etc/systemd/system/tunnel-client.service.d/10-nexus-surface.conf). The original unit, the
# sandbox installation in /opt/nexus-sandbox and the control-plane key are not modified. The tunnel then injects
# `Authorization: Bearer <token>` (from the root-owned credential file) into every request it forwards, so the principal is the
# one the owner issued the token for. The surface itself refuses everything that is not an external Nexus principal.
# It is NOT the house MCP surface (/mcp) and it never carries an owner token.
#
# SAFETY: after switching, the script waits for the unit to be active and its health listener to answer. If that does not
# happen it rolls back to the sandbox by itself and exits non-zero. Run as root (sudo).
set -euo pipefail

UNIT=tunnel-client
DROPIN_DIR=/etc/systemd/system/${UNIT}.service.d
DROPIN=${DROPIN_DIR}/10-nexus-surface.conf
HEADER=/etc/tunnel-client/nexus-principal.header
HEALTH=http://127.0.0.1:8099
SURFACE=http://127.0.0.1:8080/nexus/

need_root() { [ "$(id -u)" = 0 ] || { echo "run as root (sudo)"; exit 2; }; }

healthy() {
  systemctl is-active --quiet "$UNIT" || return 1
  curl -fsS -m 3 "${HEALTH}/readyz" >/dev/null 2>&1 || curl -fsS -m 3 "${HEALTH}/healthz" >/dev/null 2>&1
}

wait_healthy() {
  for _ in $(seq 1 30); do healthy && return 0; sleep 1; done
  return 1
}

target() { [ -f "$DROPIN" ] && echo "house (narrow Nexus surface ${SURFACE})" || echo "sandbox (isolated stdio sandbox)"; }

cmd_status() {
  echo "target : $(target)"
  echo "unit   : $(systemctl is-active "$UNIT" || true)"
  if healthy; then echo "health : ok"; else echo "health : NOT ok"; fi
  if [ -f "$HEADER" ]; then echo "token  : present ($(stat -c '%U:%G %a' "$HEADER"))"; else echo "token  : absent"; fi
}

cmd_sandbox() {
  need_root
  rm -f "$DROPIN"
  rmdir --ignore-fail-on-non-empty "$DROPIN_DIR" 2>/dev/null || true
  systemctl daemon-reload
  systemctl restart "$UNIT"
  if wait_healthy; then echo "rolled back: tunnel points at the sandbox and is healthy"; else echo "rolled back, but the unit is NOT healthy:"; systemctl status "$UNIT" --no-pager | head -12; exit 1; fi
}

cmd_house() {
  need_root
  [ -f "$HEADER" ] || { echo "no principal token at $HEADER — issue one first (see docs/NEXUS_CLIENT_CONNECTION.md)"; exit 3; }
  [ "$(stat -c '%U:%G %a' "$HEADER")" = "root:root 600" ] || { echo "$HEADER must be root:root 0600"; exit 3; }
  # Preflight: the surface must accept this very token BEFORE the tunnel is moved, so a bad token never reaches a live switch.
  code=$(curl -s -m 5 -o /dev/null -w '%{http_code}' -X POST "$SURFACE" -H "Authorization: $(cat "$HEADER")" \
         -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
         -d '{"jsonrpc":"2.0","id":1,"method":"server/discover","params":{}}' || true)
  [ "$code" = 200 ] || { echo "preflight failed: the surface answered HTTP $code to the principal token; the tunnel was NOT changed"; exit 4; }
  mkdir -p "$DROPIN_DIR"
  cat > "$DROPIN" <<EOF
# Managed by nexus-tunnel-target. Remove with: nexus-tunnel-target sandbox
[Service]
LoadCredential=nexus-principal:${HEADER}
ExecStart=
ExecStart=/opt/nexus-sandbox/bin/tunnel-client run \\
    --control-plane.tunnel-id \${CONTROL_PLANE_TUNNEL_ID} \\
    --control-plane.api-key file:%d/control-plane-api-key \\
    --mcp.server-url ${SURFACE} \\
    --mcp.extra-headers "Authorization: file:%d/nexus-principal" \\
    --mcp.oauth-discovery disabled \\
    --health.listen-addr 127.0.0.1:8099 \\
    --health.url-file /run/tunnel-client/health.url
EOF
  chmod 644 "$DROPIN"
  systemctl daemon-reload
  systemctl restart "$UNIT"
  if wait_healthy; then
    echo "switched: tunnel now forwards to the narrow Nexus surface and is healthy"
  else
    echo "UNHEALTHY after the switch — rolling back to the sandbox"; journalctl -u "$UNIT" --no-pager -n 12 | cut -c1-200 || true
    cmd_sandbox || true
    exit 5
  fi
}

case "${1:-status}" in
  status) cmd_status ;;
  house) cmd_house ;;
  sandbox|rollback) cmd_sandbox ;;
  *) echo "usage: nexus-tunnel-target status|house|sandbox"; exit 1 ;;
esac
