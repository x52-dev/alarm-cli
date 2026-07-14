#!/usr/bin/env bash
set -euo pipefail

VENV_DIR=".venv"
REQ_FILE="requirements.txt"
PYTHON_SCRIPT="alarm.py"

if [[ $# -eq 0 ]]; then
    # No arguments provided, trigger the python help menu directly
    python3 "$PYTHON_SCRIPT" -h
    exit 1
fi

if [ ! -d "$VENV_DIR" ]; then
    echo "[System] Creating Python virtual environment..."
    python3 -m venv "$VENV_DIR"
fi

source "$VENV_DIR/bin/activate"

if [ ! -f "$REQ_FILE" ]; then
    echo "pygame==2.5.2" > "$REQ_FILE"
fi

pip install -r "$REQ_FILE" --quiet

# Pass all bash arguments exactly as typed to Python
python "$PYTHON_SCRIPT" "$@"

deactivate