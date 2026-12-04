#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD_DIR="${ROOT_DIR}/build/clangd"

cd "${ROOT_DIR}"

# Install development dependencies without building the project.
uv sync --locked --dev --no-install-project

PYTHON_EXECUTABLE="$(
    uv run --no-sync python -c 'import sys; print(sys.executable)'
)"

PYBIND11_DIR="$(
    uv run --no-sync python -m pybind11 --cmakedir
)"

uv run --no-sync cmake \
    --preset clangd \
    -DPython_EXECUTABLE="${PYTHON_EXECUTABLE}" \
    -Dpybind11_DIR="${PYBIND11_DIR}"

echo "Generated: ${BUILD_DIR}/compile_commands.json"
