#!/usr/bin/env bash
# Usage: ./run_cli.sh [input.csv] [extra flags: --validate | --no-llm]
cd "$(dirname "$0")"
. .venv/bin/activate
IN="${1:-input/support_messages_200.csv}"; shift || true
python pipeline.py "$IN" --out out/results.csv "$@"
echo "Results: out/results.csv   Token log: out/results.usage.json"
