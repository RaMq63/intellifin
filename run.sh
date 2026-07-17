#!/usr/bin/env bash
# IntelliFin — one-command launcher
set -e
cd "$(dirname "$0")/backend"

# Pick a Python >= 3.10 (FastAPI/uvicorn need a modern interpreter).
PY="$(command -v python3.12 || command -v python3.11 || command -v python3.10 || command -v python3)"
if [ ! -d ".venv" ]; then
  echo "→ Creating virtual environment with $PY…"
  "$PY" -m venv .venv
fi
source .venv/bin/activate

echo "→ Installing dependencies…"
pip install -q -r requirements.txt

echo ""
echo "  IntelliFin running →  http://localhost:8000"
echo "  (Optional real LLM: export ANTHROPIC_API_KEY=...  or  export OPENAI_API_KEY=...)"
echo ""
exec uvicorn main:app --host 0.0.0.0 --port 8000
