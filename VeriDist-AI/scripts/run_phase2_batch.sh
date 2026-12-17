#!/usr/bin/env bash
# Phase 2 experiment batch (run from a clean commit). Logs: results/logs/
set -u
cd "$(dirname "$0")/.."
L=results/logs
# run <logname> <command...>
run() { local log=$1; shift; echo "=== $(date -u +%FT%TZ) START $*" | tee -a $L/batch.log; "$@" >> "$L/$log.log" 2>&1; local rc=$?; echo "=== $(date -u +%FT%TZ) END rc=$rc $*" | tee -a $L/batch.log; }
run pilot_random_v2 veridist run pilot_random_v2
run baselines_v2 veridist run baselines_v2
run baselines_cex_v2 veridist run baselines_cex_v2
run enum_rd python3 scripts/enumerate_space.py reliable_delivery dup1_reorder
run enum_me python3 scripts/enumerate_space.py mutual_exclusion dup1_reorder --sample 2000
run bounds python3 scripts/state_space_bounds.py 900
echo "=== $(date -u +%FT%TZ) BATCH DONE" | tee -a $L/batch.log
