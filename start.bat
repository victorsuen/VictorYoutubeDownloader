@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist "VictorYoutubeDownloader.exe" (
    start "" "VictorYoutubeDownloader.exe"
    exit /b 0
)

where python >nul 2>nul
if errorlevel 1 (
    echo 找不到 Python，請先安裝 Python 3 並勾選 Add to PATH。
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo 正在建立虛擬環境...
    python -m venv .venv
    if errorlevel 1 (
        echo 建立虛擬環境失敗。
        pause
        exit /b 1
    )
)

echo 正在確認相依套件...
".venv\Scripts\python.exe" -m pip install -q --upgrade pip
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
if errorlevel 1 (
    echo 安裝套件失敗，請檢查網路連線。
    pause
    exit /b 1
)

".venv\Scripts\python.exe" app.py
if errorlevel 1 pause
