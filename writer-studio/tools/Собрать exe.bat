@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo Собираю «Писательская студия.exe». Нужен интернет, это займёт 1-3 минуты.
echo.
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto fail
echo.
python tools\build_exe.py
if errorlevel 1 goto fail
echo.
echo Готово. «Писательская студия.exe» лежит в этой папке, окно можно закрыть.
pause
exit /b 0

:fail
echo.
echo Не получилось собрать. Пришлите скриншот этого окна.
pause
exit /b 1
