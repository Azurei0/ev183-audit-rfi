#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."

if [ ! -x ".venv/bin/python" ]; then
    echo "Python environment not found. Run ./scripts/setup.sh first." >&2
    exit 1
fi

if [ -f ".env" ]; then
    set -a
    . "./.env"
    set +a
fi

exec .venv/bin/python -m uvicorn app.main:app \
    --host "${APP_HOST:-127.0.0.1}" \
    --port "${APP_PORT:-8000}"
