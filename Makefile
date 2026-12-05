PYTHON ?= python

.DEFAULT_GOAL := help

.PHONY: help install lint format format-check test coverage audit ci

help:
	@echo "AWS AI Log Analyzer - Development Commands"
	@echo "make install       Install development dependencies"
	@echo "make lint          Run Ruff linting"
	@echo "make format        Format Python source code"
	@echo "make format-check  Validate source formatting"
	@echo "make test          Run automated tests"
	@echo "make coverage      Run tests with 90% coverage gate"
	@echo "make audit         Audit installed dependencies"
	@echo "make ci            Run Python quality gates"

install:
	$(PYTHON) -m pip install -r requirements/dev.lock
	$(PYTHON) -m pip install --no-deps -e .

lint:
	$(PYTHON) -m ruff check src tests

format:
	$(PYTHON) -m ruff format src tests

format-check:
	$(PYTHON) -m ruff format --check src tests

test:
	$(PYTHON) -m pytest -q --tb=short

coverage:
	$(PYTHON) -m pytest \
		--cov=ai_log_analyzer \
		--cov-report=term-missing \
		--cov-report=xml \
		--cov-fail-under=90 \
		-q --tb=short

audit:
	$(PYTHON) -m pip_audit

ci: lint format-check coverage
