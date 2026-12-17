#!/usr/bin/env bash
# Second part of the phase 2 batch: the two baseline experiments, which the
# first batch could not start (dirty working tree, see research_diary.md).
# Waits for the first batch (PID $1) to finish so the two do not compete for CPU.
set -u
cd "$(dirname "$0")/.."
L=results/logs
while kill -0 "$1" 2>/dev/null; do sleep 30; done
run() { local log=$1; shift; echo "=== $(date -u +%FT%TZ) START $*" | tee -a $L/batch.log; "$@" >> "$L/$log.log" 2>&1; local rc=$?; echo "=== $(date -u +%FT%TZ) END rc=$rc $*" | tee -a $L/batch.log; }
run baselines_v2 veridist run baselines_v2
run baselines_cex_v2 veridist run baselines_cex_v2
echo "=== $(date -u +%FT%TZ) BATCH2 DONE" | tee -a $L/batch.log
