#!/usr/bin/env bash
# Sikkerhedsaccepttest: agentens INDIVIDUELLE cgroup-graense (TasksMax).
#
# cgroup etableres FOER pid-namespace: `systemd-run --user --scope -p TasksMax=N`
# yderst, derefter `unshare --user --map-root-user --mount` hvor hver
# produktions-state-mappe daekkes af en tom, read-only tmpfs. Uden pid-namespace
# kan agentens EGEN `systemd-run --scope` forbinde til bruger-manageren og
# oprette den individuelle scope; prod-DB er samtidig utilgaengelig.
#
# Den almindelige isolerede testvej (bwrap med --unshare-pid) kan ikke oprette
# den individuelle scope (sd-bus: No data available), saa den test springes over
# der — de funktionelle parking-tests bruger RLIMIT_NPROC-fallbacket i det
# verificerede isolerede testmiljoe.
#
# scripts/run_pids_acceptance.sh -q
set -euo pipefail
cd "$(dirname "$0")/.."
exec python -m core.services.test_isolation acceptance tests/test_agent_sandbox_pids_acceptance.py -q "$@"
