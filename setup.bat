@echo off
REM One-time setup for the command-line pipeline (Windows). The HTML app needs no setup.
cd /d "%~dp0"
python -m venv .venv
call .venv\Scripts\activate.bat
pip install -r requirements.txt
echo Setup done. Next: set ANTHROPIC_API_KEY=sk-ant-...  then run_cli.bat
