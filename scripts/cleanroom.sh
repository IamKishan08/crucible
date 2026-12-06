#!/usr/bin/env bash
# Clean-room reproduction: fresh clone, no Claude login, no API key, REPLAY=1.
# Regenerates every task from the replay cache, re-runs the gauntlet + calibration + report,
# checks the regenerated packages are byte-identical to the committed ones, then runs the
# official nop/oracle matrix. Usage: scripts/cleanroom.sh <repo-url> <dir> <log-dir>
set -uo pipefail
URL=${1:-https://github.com/IamKishan08/crucible}
DIR=${2:-/tmp/crucible-cleanroom}
LOGS=${3:-$DIR/cleanroom-logs}
rm -rf "$DIR" && git clone -q "$URL" "$DIR" && cd "$DIR" || exit 1
mkdir -p "$LOGS"
PY=python3; command -v python3 >/dev/null || PY=python
$PY -m venv .venv
VPY=.venv/bin/python; [ -x "$VPY" ] || VPY=.venv/Scripts/python
$VPY -m pip install -q --upgrade pip && $VPY -m pip install -q -r requirements.txt
export REPLAY=1 CRUCIBLE_LLM_BACKEND=none CRUCIBLE_CLAUDE_BIN=/nonexistent/claude PYTHONUTF8=1
unset ANTHROPIC_API_KEY
start=$(date +%s); before=$(wc -l < reports/llm_calls.jsonl 2>/dev/null || echo 0)
for step in baseline map generate gauntlet calibrate report; do
  echo "=== $step $(date +%T)" | tee -a "$LOGS/cleanroom.log"
  $VPY -m crucible.cli $step 2>&1 | tee "$LOGS/$step.log" | tail -n 15 | tee -a "$LOGS/cleanroom.log"
  rc=${PIPESTATUS[0]}; echo "exit=$rc" | tee -a "$LOGS/cleanroom.log"
  [ $rc -eq 0 ] || { echo "FAILED at $step"; exit $rc; }
done
echo "=== reproducibility: diff of regenerated task packages vs committed" | tee -a "$LOGS/cleanroom.log"
git status --porcelain output/tasks | tee "$LOGS/task_diff.txt" | tee -a "$LOGS/cleanroom.log"
[ -s "$LOGS/task_diff.txt" ] && echo "TASKS DIFFER" | tee -a "$LOGS/cleanroom.log" || echo "IDENTICAL: 0 files changed" | tee -a "$LOGS/cleanroom.log"
tail -n +$((before+1)) reports/llm_calls.jsonl | grep -c "\"cache\": \"miss\"" > "$LOGS/live_llm_calls_during_replay.txt"
echo "=== validate $(date +%T)" | tee -a "$LOGS/cleanroom.log"
$VPY -m crucible.cli validate 2>&1 | tee "$LOGS/validate.log" | tail -n 30 | tee -a "$LOGS/cleanroom.log"
echo "total_seconds=$(( $(date +%s) - start ))" | tee -a "$LOGS/cleanroom.log"
