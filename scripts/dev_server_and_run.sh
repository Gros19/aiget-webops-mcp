#!/usr/bin/env bash
# 데모 사이트를 띄운 채 시나리오 1개를 실행하는 편의 스크립트
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${PORT:-8811}"
python3 demosite/serve.py --port "$PORT" &
SRV=$!
trap 'kill $SRV 2>/dev/null || true' EXIT
sleep 0.6
python3 -m webops run "${1:-recipes/admin_order_lookup.json}" --base-url "http://127.0.0.1:$PORT" --out "${2:-runs/dev}" ${@:3}
