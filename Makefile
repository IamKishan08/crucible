# Crucible. Targets run inside the pipeline container (see Dockerfile / dev.sh).
PY ?= python
export PYTHONPATH := $(CURDIR)

.PHONY: setup unit map plan check-llm all validate cleanroom calibrate demo demo-capture report site serve
setup:            ## check git, docker, harbor, python; clone click 8.5.1 into vendor/click (exact SHA)
	$(PY) -m crucible setup
unit:             ## crucible's own unit tests
	$(PY) -m pytest -q unit_tests
map:              ## Step 1: AST repo index (cached by commit)
	$(PY) -m crucible map
plan:             ## Step 2: axes + novelty pre-check against upstream main
	$(PY) -m crucible plan
check-llm:        ## one tiny live call per configured model (needs ANTHROPIC_API_KEY)
	$(PY) -m crucible check-llm
all:              ## the whole factory: every axis built, gauntleted, repaired, with backup-seed fallback
	$(PY) -m crucible all
validate:         ## official harbor matrix on every shipped task (nop 0.0, oracle 1.0)
	$(PY) -m crucible validate
calibrate:        ## blind solvers (Sonnet, Haiku), one attempt each per task, through Harbor's claude-code agent
	$(PY) -m crucible calibrate
cleanroom:        ## fresh clone, no API key, REPLAY=1: regenerate all 5 tasks, byte-compare, rerun the matrix
	$(PY) -m crucible cleanroom
demo:             ## the walkthrough in DEMO_SCRIPT.md: plan, one official matrix run, then the website
	@echo "== 1/3  the plan: 5 axes, novelty-checked against click's upstream main (replayed snapshot)"
	CRUCIBLE_SANDBOX=.work/demo REPLAY=1 $(PY) -m crucible plan
	@echo "== 2/3  the official Harbor matrix on task D: nop must be 0.0, oracle 1.0"
	$(PY) -m crucible validate D --out demo-matrix
	@echo "== 3/3  the website: open http://localhost:8765 (Ctrl+C to stop)"
	$(PY) -m crucible.serve
demo-capture:     ## capture each shipped task's demo commands before/after the patch (Docker, no LLM)
	$(PY) -m crucible demo
report:           ## INDEX.json, summary, guideline checklist, docs/VALIDATION.md, README results table
	$(PY) -m crucible report
site: report      ## build site/ (index.html, assets/, data.js) from the reports; open site/index.html
	$(PY) -m crucible site
serve:            ## live mode: serve site/ and stream real runs into it (on the host: DEV_PORT=8765 ./dev.sh "make serve")
	$(PY) -m crucible.serve
