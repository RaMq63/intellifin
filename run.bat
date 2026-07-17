@echo off
REM IntelliFin - Windows launcher (double-click, or run: run.bat)
cd /d "%~dp0backend"

if not exist ".venv" (
  echo Creating virtual environment...
  python -m venv .venv
)
call .venv\Scripts\activate.bat

echo Installing dependencies...
pip install -q -r requirements.txt

echo.
echo   IntelliFin running -^>  http://localhost:8000
echo   (Optional real LLM: set GROQ_API_KEY=...  or  set ANTHROPIC_API_KEY=...)
echo.
uvicorn main:app --host 0.0.0.0 --port 8000
