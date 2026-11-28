ifeq ($(OS),Windows_NT)
PYTHON ?= .venv/Scripts/python.exe
else
PYTHON ?= .venv/bin/python
endif

.PHONY: test demo lint knowledge benchmark

test:
	$(PYTHON) -m pytest -q

demo:
	$(PYTHON) -m occupational_fitness_rag.commands demo

lint:
	$(PYTHON) -m ruff check src tests scripts examples
	$(PYTHON) -m ruff format --check src tests scripts examples

knowledge:
	$(PYTHON) -m occupational_fitness_rag.commands build-knowledge

benchmark:
	$(PYTHON) -m occupational_fitness_rag.commands benchmark
