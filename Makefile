PYTHON ?= python3
CONFIG ?= config.toml

export PYTHONPATH := src

.PHONY: run show-config test demo demo-order demo-d2 demo-reverse images compare
.PHONY: demo-errors clean

run:
	$(PYTHON) -m depviz --config $(CONFIG)

show-config:
	$(PYTHON) -m depviz --config $(CONFIG) --show-config

test:
	$(PYTHON) -m unittest discover -s tests -v

demo:
	@for f in examples/test_cases/*/config.toml; do \
		echo "== $$f"; \
		$(PYTHON) -m depviz --config $$f; \
	done; true

demo-order:
	@for f in examples/test_cases/*/order.toml; do \
		echo "== $$f"; \
		$(PYTHON) -m depviz --config $$f; \
	done; true

demo-d2:
	@for f in examples/test_cases/*/d2.toml; do \
		echo "== $$f"; \
		$(PYTHON) -m depviz --config $$f; \
	done; true

demo-reverse:
	@for f in examples/test_cases/*/reverse.toml; do \
		echo "== $$f"; \
		$(PYTHON) -m depviz --config $$f; \
	done; true

images:
	@for f in examples/image/*.toml; do \
		echo "== $$f"; \
		$(PYTHON) -m depviz --config $$f || exit 1; \
	done

compare:
	$(PYTHON) -m depviz --config $(CONFIG)

demo-errors:
	@for f in examples/invalid/*.toml; do \
		echo "== $$f"; \
		$(PYTHON) -m depviz --config $$f --show-config; \
		echo "код завершения: $$?"; \
	done; true

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
