.PHONY: help install dev test lint fmt clean

# Default target
help:
	@echo "Available commands:"
	@echo "  install    Install dependencies"
	@echo "  dev        Start development server"
	@echo "  test       Run tests"
	@echo "  lint       Run linting (ruff)"
	@echo "  fmt        Format code (black and ruff)"
	@echo "  clean      Clean cache files"

# Install dependencies
install:
	@echo "Installing dependencies..."
	python -m venv .venv
	. .venv/bin/activate && pip install --upgrade pip
	. .venv/bin/activate && pip install -r requirements.txt

# Start development server
dev:
	@echo "Starting development server..."
	./scripts/dev.sh

# Run tests
test:
	@echo "Running tests..."
	source .venv/bin/activate && pytest

# Run linting
lint:
	@echo "Running linting..."
	source .venv/bin/activate && ruff check .

# Format code
fmt:
	@echo "Formatting code..."
	source .venv/bin/activate && black .
	source .venv/bin/activate && ruff format .

# Check formatting without fixing
fmt-check:
	@echo "Checking code formatting..."
	source .venv/bin/activate && black --check .
	source .venv/bin/activate && ruff format --check .

# Clean cache files
clean:
	@echo "Cleaning cache files..."
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache
	rm -rf .ruff_cache
	rm -rf build
	rm -rf dist