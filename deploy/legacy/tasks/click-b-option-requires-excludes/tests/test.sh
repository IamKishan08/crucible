#!/bin/bash
# Crucible verifier entry point (Harbor runs this after the agent finishes).
mkdir -p /logs/verifier
cd /app
python /tests/run_tests.py
# run_tests.py always writes /logs/verifier/reward.txt; make sure it exists.
[ -s /logs/verifier/reward.txt ] || echo 0 > /logs/verifier/reward.txt
exit 0
