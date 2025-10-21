#!/bin/bash

# Development server startup script

set -e

# Activate virtual environment
source .venv/bin/activate

# Check if .env file exists
if [ ! -f ".env" ]; then
    echo "Warning: .env file not found. Creating from .env.example..."
    cp .env.example .env
    echo "Please edit .env file with your configuration before running again."
    exit 1
fi

# Start development server
echo "Starting development server..."
uvicorn src.app.main:app --reload --host ${HOST:-0.0.0.0} --port ${PORT:-8000}