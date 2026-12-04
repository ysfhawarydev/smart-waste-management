#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

fail() { printf 'WasteFlow: %s\n' "$1" >&2; exit 1; }

(( BASH_VERSINFO[0] > 4 || (BASH_VERSINFO[0] == 4 && BASH_VERSINFO[1] >= 3) )) || fail 'Use Bash 4.3 or later.'
[[ -x .venv/bin/python ]] || fail 'Create and install the Python .venv using README.md.'
command -v node >/dev/null && command -v npm >/dev/null || fail 'Install Node.js and npm using README.md.'
node -e 'const [major, minor] = process.versions.node.split(".").map(Number); process.exit(major >= 23 || (major === 22 && minor >= 12) || (major === 20 && minor >= 19) ? 0 : 1)' \
  || fail 'Use Node 20.19+ on the 20 series, or Node 22.12 and later.'
[[ -f frontend/node_modules/vite/bin/vite.js ]] || fail 'Run npm ci --prefix frontend first.'

export WASTEFLOW_API_PORT=${WASTEFLOW_API_PORT:-8000}
ui_port=${WASTEFLOW_UI_PORT:-4173}
if ! .venv/bin/python - "$WASTEFLOW_API_PORT" "$ui_port" <<'PY'
from contextlib import ExitStack
import socket
import sys

if sys.version_info[:2] != (3, 12):
    sys.exit("Use CPython 3.12 to create the project's .venv.")

import uvicorn
from wasteflow.service import WasteFlowService

health = WasteFlowService.from_env().health()
for component in (health.dataset, health.ann):
    if not component.ready:
        sys.exit(component.message)
if not health.gis.ready:
    print(f"Real-road routing unavailable ({health.gis.code}). The synthetic demo is available.")

with ExitStack() as sockets:
    for value in sys.argv[1:]:
        if not (value.isascii() and value.isdecimal() and 1 <= int(value) <= 65535):
            sys.exit("API and dashboard ports must be integers from 1 to 65535.")
        try:
            listener = sockets.enter_context(socket.socket())
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(("127.0.0.1", int(value)))
            listener.listen()
        except OSError as error:
            sys.exit(f"Loopback port {value} is unavailable: {error}")
PY
then
  fail 'Preflight failed. See the error above and the installation or port instructions in README.md.'
fi

npm run build --prefix frontend

api_pid= ui_pid=
cleanup() {
  trap - EXIT INT TERM
  if [[ -n "$api_pid" ]]; then kill "$api_pid" 2>/dev/null || true; fi
  if [[ -n "$ui_pid" ]]; then kill "$ui_pid" 2>/dev/null || true; fi
  wait || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

.venv/bin/python -m uvicorn wasteflow.api:create_app --factory --host 127.0.0.1 --port "$WASTEFLOW_API_PORT" &
api_pid=$!
(cd frontend && exec node node_modules/vite/bin/vite.js preview --port "$ui_port") &
ui_pid=$!
printf 'Dashboard: http://127.0.0.1:%s/\nOpenAPI:   http://127.0.0.1:%s/docs\nPress Ctrl+C to stop both servers.\n' "$ui_port" "$WASTEFLOW_API_PORT"
wait -n || fail 'A server stopped with an error. See its log above.'
