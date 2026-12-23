#!/bin/bash
# Reference solution: installs the emulator at /app/emulator.py.
set -euo pipefail
APP_DIR="${APP_DIR:-/app}"
cp "$(dirname "$0")/emulator.py" "$APP_DIR/emulator.py"
