#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

setup() {
    pnpm install --frozen-lockfile
}

format() {
    pnpm format
}

lint() {
    pnpm lint
    pnpm exec biome check --formatter-enabled=false --linter-enabled=false .
}

typecheck() {
    pnpm typecheck
}

build() {
    pnpm build
}

case "${1:-all}" in
    all) setup; format; lint; typecheck; build ;;
    setup|format|lint|typecheck|build) "$1" ;;
    *) echo "Usage: $0 [all|setup|format|lint|typecheck|build]" >&2; exit 2 ;;
esac
