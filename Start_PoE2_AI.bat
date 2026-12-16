@echo off
cd /d "%~dp0"
echo Starting PoE2 AI Workbench...
uv --directory "%~dp0pob-mcp" run python "%~dp0poe2_web.py"
pause
