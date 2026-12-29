@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    set "PYTHON=py"
    goto :run
)

where python >nul 2>nul
if %errorlevel%==0 (
    set "PYTHON=python"
    goto :run
)

echo Python 3.10 or newer is required. Install it from python.org, then run this file again.
pause
exit /b 1

:run
if not exist "%~dp0bot.py" (
    echo Missing bot.py in "%~dp0"
    echo Copy bot.py into the Daisy folder next to run.bat, then try again.
    pause
    exit /b 1
)

if not exist .env (
    echo Missing .env file. Add your Yapin bot token as YAPIN_BOT_TOKEN in .env.
    pause
    exit /b 1
)

%PYTHON% -c "import yapin" >nul 2>nul
if errorlevel 1 (
    echo Installing Daisy's required package...
    %PYTHON% -m pip install -r requirements.txt
    if errorlevel 1 (
        echo Package installation failed.
        pause
        exit /b 1
    )
)

%PYTHON% "%~dp0bot.py"
pause
