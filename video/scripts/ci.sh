#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

setup() {
    pnpm install --frozen-lockfile
}

bundle() {
    pnpm run bundle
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

case "${1:-all}" in
    all) setup; bundle; build; format; lint; typecheck ;;
    setup|bundle|build|format|lint|typecheck) "$1" ;;
    *) echo "Usage: $0 [all|setup|bundle|build|format|lint|typecheck]" >&2; exit 2 ;;
esac
