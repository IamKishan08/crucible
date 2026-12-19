#!/bin/bash
# Crucible verifier (runs in a fresh copy of the task environment, network disabled).
#  1. apply the agent's changes (collected from the agent container as one patch)
#  2. restore the pristine existing tests at the base commit (the agent cannot alter them)
#  3. add the feature tests, run the whole suite once
#  4. grade with the reward rule: any regression failure -> 0.0; all feature tests pass -> 1.0;
#     otherwise the share of passing feature tests.
set -uo pipefail
BASE_COMMIT=cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
mkdir -p /logs/verifier
cd /app
# Harbor re-materialises the collected artifact at its original path.
PATCH=/tmp/crucible/agent.patch
[ -f "$PATCH" ] || PATCH=""
echo "agent patch: ${PATCH:-<none>} ($(wc -c < "${PATCH:-/dev/null}") bytes)"
if [ -n "$PATCH" ] && [ -s "$PATCH" ]; then
  git apply --whitespace=nowarn "$PATCH" || echo "WARNING: agent patch did not apply cleanly"
fi
git checkout -q "$BASE_COMMIT" -- tests && git clean -fdq -- tests
cp /tests/feature/test_*.py tests/
CRUCIBLE_OUTCOMES=/logs/verifier/outcomes.json PYTHONPATH=/tests \
  python -m pytest -p crucible_report -p no:cacheprovider --continue-on-collection-errors \
  -q -rfE tests > /logs/verifier/pytest.log 2>&1
echo "pytest exit code: $?"
tail -n 40 /logs/verifier/pytest.log
python /tests/grade.py /logs/verifier/outcomes.json /tests/fail_to_pass.json /tests/pass_to_pass.json /logs/verifier
