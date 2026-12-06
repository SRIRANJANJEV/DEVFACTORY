# DEVFACTORY - convenience targets. On Windows run from Git Bash (make via `choco install make` or use the CLI directly).
PY      ?= .venv/Scripts/python
DF      ?= .venv/Scripts/devfactory
ifeq ($(OS),)
PY      := .venv/bin/python
DF      := .venv/bin/devfactory
endif

.PHONY: install doctor golden replay live verify test lint ui serve

install:
	uv venv --python 3.12 .venv
	uv pip install -e ".[harbor]" --group dev
	cd frontend && npm install

doctor:
	$(DF) doctor

golden:
	$(DF) golden --target 1

replay:
	$(DF) replay

live:
	$(DF) live

verify:
	$(DF) verify

test:
	$(PY) -m pytest backend/tests -q
	cd frontend && npx tsc -b

lint:
	$(PY) -m ruff check backend
	cd frontend && npx tsc -b

ui:
	cd frontend && npm run build

serve: ui
	$(DF) serve
