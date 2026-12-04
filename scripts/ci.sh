#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

case "${1:-all}" in
    all)
        if [[ $# -le 1 ]]; then
            for package in game server web; do
                echo "==> $package"
                bash "$package/scripts/ci.sh" all
            done
            exit 0
        fi
        ;;
    game|server|web)
        if [[ $# -le 2 ]]; then
            exec bash "$1/scripts/ci.sh" "${2:-all}"
        fi
        ;;
esac

echo "Usage: $0 [all|game|server|web [check]]" >&2
exit 2
