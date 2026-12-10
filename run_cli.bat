@echo off
REM Usage: run_cli.bat [input.csv] [--validate | --no-llm]
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set IN=%1
if "%IN%"=="" set IN=input\support_messages_200.csv
python pipeline.py %IN% --out out\results.csv %2 %3
echo Results: out\results.csv   Token log: out\results.usage.json
