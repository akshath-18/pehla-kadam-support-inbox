#!/usr/bin/env bash
# One-time setup for the command-line pipeline (macOS / Linux). The HTML app needs no setup.
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
echo "Setup done. Next: export ANTHROPIC_API_KEY=sk-ant-...  then ./run_cli.sh"
