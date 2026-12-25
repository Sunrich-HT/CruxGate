PYTHON ?= python3
export PYTHONPATH := $(CURDIR)/src

.PHONY: test eval bench pilot clean

test:
	$(PYTHON) -m unittest discover -s tests -v
	$(PYTHON) -m crux_supervisor eval evals/policy_cases.jsonl
	$(PYTHON) -m crux_supervisor eval evals/cruxbench_adversarial.jsonl
	$(PYTHON) scripts/validate_behavioral_evals.py
	$(PYTHON) scripts/verify_product_pilot.py

eval:
	$(PYTHON) -m crux_supervisor eval evals/policy_cases.jsonl
	$(PYTHON) -m crux_supervisor eval evals/cruxbench_adversarial.jsonl

clean:
	rm -rf build dist src/*.egg-info
