@echo off
rem Pulse -> dist\Pulse\Pulse.exe
.venv\Scripts\pyinstaller --noconfirm --windowed --uac-admin --name Pulse --icon pulse.ico ^
  --add-data "lhm;lhm" --add-binary "PresentMon-2.6.1-x64.exe;." ^
  --collect-all pythonnet --collect-all clr_loader --hidden-import clr app.py
