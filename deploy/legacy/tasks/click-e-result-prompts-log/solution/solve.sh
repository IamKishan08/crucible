#!/bin/bash
# Oracle: apply the reference implementation patch to the Click checkout.
set -euo pipefail
cd /app
git apply --whitespace=nowarn /solution/solution.patch
