# Crucible: one-command pipeline. Every target maps 1:1 to `python -m crucible.cli <cmd>`.
# REPLAY=1 (judges): every LLM call is served from cache/llm; no API key or Claude login needed.
SHELL := /bin/bash
PY ?= .venv/bin/python
ifeq ($(OS),Windows_NT)
  PY = .venv/Scripts/python
endif
REPLAY ?= 0
PARALLEL ?= 2
export REPLAY
export PYTHONUTF8 := 1
ifeq ($(REPLAY),1)
  export CRUCIBLE_LLM_BACKEND := none
endif

.PHONY: setup baseline map plan generate gauntlet validate calibrate report all test clean-runs

setup:            ## venv + Harbor 0.25 + clones of pallets/click (base tag) and upstream main
	python3 -m venv .venv || python -m venv .venv
	$(PY) -m pip install -q --upgrade pip
	$(PY) -m pip install -q -r requirements.txt
	$(PY) -c "from crucible.baseline import ensure_clones; ensure_clones()"
	$(PY) -m harbor --version 2>/dev/null || .venv/bin/harbor --version || .venv/Scripts/harbor --version
	docker info > /dev/null && echo "docker ok"

baseline:         ## build pinned image, prove suite green, record pass_to_pass
	$(PY) -m crucible.cli baseline

map:              ## AST repo map -> output/repo_map.json
	$(PY) -m crucible.cli map

plan:             ## one novel seed per axis
	$(PY) -m crucible.cli plan

generate:         ## spec -> solution -> tests -> Docker verification -> Harbor packages in output/tasks
	$(PY) -m crucible.cli generate --parallel $(PARALLEL)

gauntlet:         ## static, novelty, traceability, spec-check, mutation, decoys, repair, harbor matrix x3, diversity
	$(PY) -m crucible.cli gauntlet --parallel $(PARALLEL)

validate:         ## ONLY the official matrix: harbor run -a nop (0.0) and -a oracle (1.0) on every task
	$(PY) -m crucible.cli validate

calibrate:        ## blind-solver difficulty calibration
	$(PY) -m crucible.cli calibrate --parallel $(PARALLEL)

report:           ## reports/summary.md + reports/summary.html
	$(PY) -m crucible.cli report

all: baseline map generate gauntlet calibrate report

test:             ## unit tests of the pipeline itself
	$(PY) -m pytest tests -q

clean-runs:
	rm -rf output/runs/*/harbor jobs
