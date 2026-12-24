@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m PyInstaller --noconsole --onedir --name SmartPrice --add-data "assets;assets" --hidden-import sqlalchemy.dialects.postgresql.psycopg2 main.py
if errorlevel 1 exit /b 1
xcopy /I /Y demo dist\SmartPrice\demo
echo @cd /d "%%~dp0" > dist\SmartPrice\Defense.bat
echo @SmartPrice.exe --demo >> dist\SmartPrice\Defense.bat
