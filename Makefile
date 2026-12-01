PY ?= python

.PHONY: test lint typecheck check ledger-check trace demo reproduce docker clean-runs

test:
	$(PY) -m pytest

lint:
	$(PY) -m ruff check src tests

typecheck:
	$(PY) -m mypy

ledger-check:
	$(PY) -m m3v.cli.main ledger-check

trace:
	$(PY) -m m3v.cli.main trace-check

check: lint typecheck test ledger-check trace

demo:
	$(PY) -m m3v.cli.main demo --scenario all

# Regenerates the dev and held-out cohorts from their seeds and checks that the saved held-out
# results are reproduced exactly (needs the frozen thresholds in configs/frozen.json).
reproduce:
	$(PY) -m m3v.cli.main simulate --split dev --out runs/dev
	$(PY) -m m3v.cli.main check-run --run-dir runs/dev
	$(PY) -m m3v.cli.main evaluate --run-dir runs/dev
	$(PY) -m m3v.cli.main simulate --split held_out --out runs/held
	$(PY) -m m3v.cli.main digests --run-dir runs/held --compare results/held_out/digests_T.json
	$(PY) -m m3v.cli.main check-run --run-dir runs/held
	$(PY) -m m3v.cli.main evaluate --run-dir runs/held --held-out
	$(PY) scripts/compare_results.py runs/held/results/summary_T.json results/held_out/summary_T.json

docker:
	docker build -t m3v . && docker run --rm m3v

clean-runs:
	rm -rf runs
