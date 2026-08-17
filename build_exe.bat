@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
)
".venv\Scripts\python.exe" -m pip install -q --upgrade pip
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
if errorlevel 1 goto build_failed

set "DIST=C:\tmp\victor_yt_dist"
set "WORK=C:\tmp\victor_yt_build"
if not exist "C:\tmp" mkdir "C:\tmp"

".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --noconsole --name "VictorYoutubeDownloader" --collect-all yt_dlp --hidden-import PySide6.QtCore --hidden-import PySide6.QtGui --hidden-import PySide6.QtWidgets --distpath "%DIST%" --workpath "%WORK%" app.py
if errorlevel 1 goto build_failed

where ffmpeg >nul 2>nul
if not errorlevel 1 (
    for /f "delims=" %%I in ('where ffmpeg') do (
        copy /Y "%%I" "%DIST%\VictorYoutubeDownloader\ffmpeg.exe" >nul
        if exist "%DIST%\VictorYoutubeDownloader\_internal\" copy /Y "%%I" "%DIST%\VictorYoutubeDownloader\_internal\ffmpeg.exe" >nul
        goto ffmpeg_copied
    )
)
:ffmpeg_copied

where ffprobe >nul 2>nul
if not errorlevel 1 (
    for /f "delims=" %%I in ('where ffprobe') do (
        copy /Y "%%I" "%DIST%\VictorYoutubeDownloader\ffprobe.exe" >nul
        if exist "%DIST%\VictorYoutubeDownloader\_internal\" copy /Y "%%I" "%DIST%\VictorYoutubeDownloader\_internal\ffprobe.exe" >nul
        goto ffprobe_copied
    )
)
:ffprobe_copied

copy /Y "app.py" "%DIST%\VictorYoutubeDownloader\app.py" >nul
copy /Y "requirements.txt" "%DIST%\VictorYoutubeDownloader\requirements.txt" >nul
copy /Y "start.bat" "%DIST%\VictorYoutubeDownloader\start.bat" >nul
copy /Y "build_exe.bat" "%DIST%\VictorYoutubeDownloader\build_exe.bat" >nul

set "TOOLS_DIR=%USERPROFILE%\Desktop\Cursor Tools"
if not exist "%USERPROFILE%\Desktop" set "TOOLS_DIR=%CD%\desktop-copy"
if not exist "%TOOLS_DIR%" mkdir "%TOOLS_DIR%"
set "DESKTOP_DIR=%TOOLS_DIR%\Victor_Youtube_Downloader"
if exist "%DESKTOP_DIR%" rmdir /S /Q "%DESKTOP_DIR%"
mkdir "%DESKTOP_DIR%"
robocopy "%DIST%\VictorYoutubeDownloader" "%DESKTOP_DIR%" /E >nul
if errorlevel 8 goto copy_failed

echo.
echo EXE output:
echo %DIST%\VictorYoutubeDownloader\VictorYoutubeDownloader.exe
echo.
echo Cursor Tools copy:
echo %DESKTOP_DIR%\VictorYoutubeDownloader.exe
exit /b 0

:build_failed
echo.
echo Build failed.
exit /b 1

:copy_failed
echo.
echo Build succeeded, but desktop copy failed.
exit /b 1
