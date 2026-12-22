@echo off
cd /d "%~dp0"
uv venv --python 3.12 --allow-existing .venv || goto fail
uv pip install --python .venv\Scripts\python.exe -r requirements.txt --torch-backend cpu || goto fail
.venv\Scripts\python.exe download.py || goto fail
call npm.cmd ci || goto fail
call npm.cmd run build || goto fail
echo Setup complete. Open Start Lensora.cmd to launch.
pause
exit /b 0
:fail
echo Setup failed. Check the error above and the requirements in README.md.
pause
exit /b 1
