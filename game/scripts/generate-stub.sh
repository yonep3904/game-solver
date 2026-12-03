#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUTPUT_DIR="${ROOT_DIR}/src/game_solver"
TEMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TEMP_DIR}"' EXIT

cd "${ROOT_DIR}"

# uv sync builds the editable extension before stubgen imports it.
uv sync --locked --dev --reinstall-package game-solver

uv run --no-sync pybind11-stubgen \
    game_solver._core \
    --output-dir "${TEMP_DIR}"

GENERATED_STUB="${TEMP_DIR}/game_solver/_core.pyi"
TARGET_STUB="${OUTPUT_DIR}/_core.pyi"

# Update the stub only when its contents have changed.
if cmp -s "${GENERATED_STUB}" "${TARGET_STUB}"; then
    echo "Unchanged: ${TARGET_STUB}"
else
    mkdir -p "${OUTPUT_DIR}"
    install -m 0644 "${GENERATED_STUB}" "${TARGET_STUB}"
    echo "Generated: ${TARGET_STUB}"
fi
