@echo off
cd /d "%~dp0"
echo ==========================================
echo             FESTCLEAN STARTUP
echo ==========================================
if not exist venv\Scripts\python.exe (
  echo Creating Python virtual environment...
  py -3.11 -m venv venv
  if errorlevel 1 (
    echo Could not create environment. Install Python 3.11 and try again.
    pause
    exit /b 1
  )
)
echo Installing/checking required packages. This may take several minutes...
venv\Scripts\python.exe -m pip install --upgrade pip
venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
  echo Package installation failed. Check internet access and Python version.
  pause
  exit /b 1
)
echo.
echo Starting FestClean. Keep this window open.
echo Open http://127.0.0.1:5000 in your browser.
echo First AI detection downloads the models and may take time.
echo.
venv\Scripts\python.exe app.py
pause
