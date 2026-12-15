#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

setup() {
    bash scripts/configure-dev.sh
}

build() {
    uv sync --locked --reinstall-package game-solver
    uv run --no-sync python -c 'from game_solver import _core'
}

format() {
    uv run --no-sync ruff format --check .
    shopt -s globstar nullglob
    clang-format --dry-run --Werror cpp/**/*.cpp cpp/**/*.hpp
}

lint() {
    uv run --no-sync ruff check .
    clang-tidy -p build/clangd --warnings-as-errors='*' cpp/main.cpp cpp/src/*.cpp
}

typecheck() {
    uv run --no-sync pyright
}

test_suite() {
    local result=0
    uv run --no-sync pytest tests || result=$?
    case "$result" in
        0) ;;
        5) echo "No Python tests collected." ;;
        *) return "$result" ;;
    esac
    make -C cpp test
}

case "${1:-all}" in
    all) setup; build; format; lint; typecheck; test_suite ;;
    setup|build|format|lint|typecheck) "$1" ;;
    test) test_suite ;;
    *) echo "Usage: $0 [all|setup|build|format|lint|typecheck|test]" >&2; exit 2 ;;
esac
