#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

setup() {
    pnpm install --frozen-lockfile
}

build() {
    pnpm run build
}

format() {
    pnpm run format
}

lint() {
    pnpm run lint
}

typecheck() {
    pnpm run typecheck
}

deploy-check() {
    pnpm run deploy:check
}

case "${1:-all}" in
    all) setup; build; format; lint; typecheck; deploy-check ;;
    setup|build|format|lint|typecheck|deploy-check) "$1" ;;
    *) echo "Usage: $0 [all|setup|build|format|lint|typecheck|deploy-check]" >&2; exit 2 ;;
esac
