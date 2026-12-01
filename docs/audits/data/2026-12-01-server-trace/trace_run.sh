#!/bin/bash
# Kører preflight + det ene modelkald i en bwrap hvor HELE filsystemet er skrivebeskyttet undtagen sandboxen (og en tom /tmp).
# brug: trace_run.sh <repo> <sandbox-mappe> <ud-mappe>
set -e
REPO=$1; SB=$2; OUT=$3
BW=(bwrap --ro-bind / / --tmpfs /tmp --bind "$SB" "$SB" --ro-bind "$REPO" "$SB/repo" --chdir "$SB/repo" --bind "$OUT" "$OUT" --dev-bind /dev /dev --proc /proc --setenv HOME "$SB/home" --setenv PYTHONPATH "$SB/repo" --setenv PYTHONDONTWRITEBYTECODE 1)
"${BW[@]}" /opt/conda/envs/ai/bin/python docs/audits/data/2026-12-01-server-trace/trace_preflight.py
"${BW[@]}" /opt/conda/envs/ai/bin/python docs/audits/data/2026-12-01-server-trace/${TRACE_SCRIPT:-trace_driver.py} "$OUT"
