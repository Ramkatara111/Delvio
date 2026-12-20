@echo off
rem Delvio: double-click to start the server and the ngrok tunnel, each in its own window.
rem Builds the website first if it isn't built yet. Skips whatever is already running.
rem To stop: press Ctrl+C in each window (or close them).
setlocal
cd /d "%~dp0"

rem Settings (only change them if you changed the port in settings.toml)
if not defined DELVIO_PORT set "DELVIO_PORT=8000"
if not defined DELVIO_NGROK set "DELVIO_NGROK=%~dp0tools\ngrok\ngrok.exe"
for %%F in ("%DELVIO_NGROK%") do set "NGROK_NAME=%%~nxF"
set "HEALTH=http://127.0.0.1:%DELVIO_PORT%/api/health"

echo Delvio - starting up
echo.

if not exist ".venv\Scripts\python.exe" (
  echo Setup problem: the Python environment .venv is missing. See "Setup" in README.md.
  goto :done
)

rem 1. The website: build it once if frontend\dist is missing.
if not exist "frontend\dist\index.html" (
  echo The website isn't built yet. Building it now ^(about a minute^)...
  pushd frontend
  if not exist "node_modules" call npm ci
  call npm run build
  popd
  if not exist "frontend\dist\index.html" (
    echo The website could not be built. See the messages above.
    goto :done
  )
)

rem 2. The server, unless it already answers.
curl -s -o nul -m 2 "%HEALTH%"
if not errorlevel 1 (
  echo The server is already running on port %DELVIO_PORT%.
) else (
  echo Starting the server in a new window...
  start "Delvio server" cmd /k ""%~dp0agent.cmd" serve"
  echo Waiting for the server to answer...
  call :wait_for_server
  if errorlevel 1 (
    echo The server didn't answer within a minute. Look at the "Delvio server" window for the reason.
    goto :done
  )
  echo The server is up: http://127.0.0.1:%DELVIO_PORT%
)

rem 3. The tunnel, unless ngrok is already running.
if not exist "%DELVIO_NGROK%" (
  echo ngrok isn't installed in tools\ngrok. See "Putting it online" in README.md.
  echo The website still works on this computer: http://127.0.0.1:%DELVIO_PORT%
  goto :done
)
tasklist /fi "imagename eq %NGROK_NAME%" | find /i "%NGROK_NAME%" >nul
if not errorlevel 1 (
  echo The ngrok tunnel is already running.
) else (
  echo Starting the ngrok tunnel in a new window...
  start "Delvio tunnel" cmd /k ""%DELVIO_NGROK%" http %DELVIO_PORT%"
  echo Your public address is on the "Forwarding" line in the "Delvio tunnel" window.
)

:done
echo.
echo This window can be closed. To stop Delvio, press Ctrl+C in the server and tunnel windows.
pause
exit /b

:wait_for_server
for /l %%i in (1,1,30) do (
  curl -s -o nul -m 2 "%HEALTH%" && exit /b 0
  rem wait about 2 seconds (ping works even where "timeout" can't)
  ping -n 3 127.0.0.1 >nul
)
exit /b 1
