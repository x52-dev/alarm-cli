#!/usr/bin/env bash

# Exit immediately if a command exits with a non-zero status
set -euo pipefail

# --- Configuration ---
VENV_DIR=".venv"
REQ_FILE="requirements.txt"
PYTHON_SCRIPT="alarm.py"

# --- Argument Validation ---
if [ $# -eq 0 ]; then
    echo -e "\033[1;31mERROR: Mandatory time parameter is missing.\033[0m"
    echo "Usage: ./alarm.sh <time> [-voice <voice>] [-r <reminder>] [-recu <num> <duration_sec> <text>]"
    echo "Basic Example: ./alarm.sh 11:15am (Plays system sound, no popup)"
    echo "Advanced Example: ./alarm.sh 14:30 -voice piano -r 'Meeting starts' -recu 3 60 'Join call'"
    exit 1
fi

TARGET_TIME=$1
shift # Shift arguments so remaining flags can be passed to Python

# --- Environment Provisioning ---
if [ ! -d "$VENV_DIR" ]; then
    echo "[System] Creating Python virtual environment in $VENV_DIR..."
    python3 -m venv "$VENV_DIR"
fi

echo "[System] Sourcing environment..."
source "$VENV_DIR/bin/activate"

# Ensure requirements file exists
if [ ! -f "$REQ_FILE" ]; then
    echo "pygame==2.5.2" > "$REQ_FILE"
fi

echo "[System] Verifying dependencies..."
pip install -r "$REQ_FILE" --quiet

# --- Execution ---
echo "[System] Initializing Alarm Clock..."
# "$@" passes whatever optional flags you provided exactly as they were typed
python "$PYTHON_SCRIPT" "$TARGET_TIME" "$@"

# --- Cleanup ---
deactivate