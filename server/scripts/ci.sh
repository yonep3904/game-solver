#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

setup() {
    uv sync --locked --reinstall-package game-solver
}

smoke() {
    uv run --no-sync python -c 'import fastapi; import uvicorn; from game_solver import _core'
}

format() {
    uv run --no-sync ruff format --check .
}

lint() {
    uv run --no-sync ruff check .
}

typecheck() {
    uv run --no-sync pyright
}

test_suite() {
    local result=0
    uv run --no-sync pytest || result=$?
    if [[ $result -eq 5 ]]; then
        echo "No Python tests collected."
    else
        return "$result"
    fi
}

case "${1:-all}" in
    all) setup; smoke; format; lint; typecheck; test_suite ;;
    setup|smoke|format|lint|typecheck) "$1" ;;
    test) test_suite ;;
    *) echo "Usage: $0 [all|setup|smoke|format|lint|typecheck|test]" >&2; exit 2 ;;
esac
