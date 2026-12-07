@echo off
cd /d "%~dp0.."
python dashboard\dashboard.py --no-mqtt --load logs\room-5200x2400.jsonl
pause
