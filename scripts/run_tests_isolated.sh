#!/usr/bin/env bash
# Kør pytest i et bwrap-namespace hvor produktions-state er tomme tmpfs.
#
# Den autoritative testvej er dog `pytest` selv: tests/conftest.py kalder
# core.services.test_isolation.ensure_isolated() ved load og re-exec'er under
# bwrap når en produktionsdatabase findes. Dette script er en eksplicit genvej
# til samme argv-bygger — nyttig når man vil tvinge isolationen uden at vente
# på conftest.
#
#   scripts/run_tests_isolated.sh tests/test_conftest_vaern.py -q
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PY:-/home/bs/miniconda3/envs/ai/bin/python3}"

cd "$REPO"
exec "$PY" -m core.services.test_isolation "$@"
