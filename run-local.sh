#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

if [[ ! -f .env.local ]]; then
    echo "Missing .env.local file." >&2
    exit 1
fi

if [[ ! -x .venv/bin/python ]]; then
    echo "Missing virtual environment." >&2
    exit 1
fi

unset RCCC_TIMER_REQUIRE_PASSCODE \
      RCCC_TIMER_CONTROL_CIDR \
      RCCC_TIMER_CONTROL_PASSCODE \
      RCCC_TIMER_CONTROL_URL

set -a
source .env.local
set +a

exec .venv/bin/python -m uvicorn app:create_app --factory \
    --host 127.0.0.1 \
    --port 5006 \
    --workers 1 \
    --no-proxy-headers