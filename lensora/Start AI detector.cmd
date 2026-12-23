@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe goto setup
if not exist dist\index.html goto setup
if not exist detector.npz (
  echo Missing detector.npz. Restore the trained file from the project.
  pause
  exit /b 1
)
curl.exe -fsS http://127.0.0.1:8080/ -o NUL 2>NUL
if not errorlevel 1 (
  start "" http://127.0.0.1:8080/
  exit /b
)
echo Opening AI detector at http://127.0.0.1:8080/
echo Keep this window open while using the studio. Press Ctrl+C to stop.
start "" /b powershell.exe -NoProfile -Command "for ($i=0; $i -lt 30; $i++) {try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/ -ErrorAction Stop | Out-Null; Start-Process http://127.0.0.1:8080/; break } catch { Start-Sleep -Seconds 1 } }"
.venv\Scripts\python.exe -B -m uvicorn server:app --host 127.0.0.1 --port 8080 --no-access-log --no-proxy-headers
if errorlevel 1 pause
exit /b
:setup
echo Run setup.cmd first to install AI detector.
pause
