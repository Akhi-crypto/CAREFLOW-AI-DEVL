@echo off
REM CareFlow AI - Metabase Launcher (Windows Batch)
REM Runs Metabase BI Dashboard without Docker

echo ==============================================
echo CAREFLOW AI - METABASE LAUNCHER (No Docker)
echo ==============================================

REM Check Java
java -version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Java not found!
    echo Please install Java 11+ from:
    echo   https://adoptium.net/
    echo   or https://www.oracle.com/java/technologies/downloads/
    pause
    exit /b 1
)
echo [OK] Java found

REM Set paths
set METABASE_DIR=%~dp0..\metabase
set METABASE_JAR=%METABASE_DIR%\metabase.jar
set METABASE_DATA=%METABASE_DIR%\metabase-data
set CAREFLOW_DB=%~dp0..\sql\careflow.db

REM Create directories
if not exist "%METABASE_DIR%" mkdir "%METABASE_DIR%"
if not exist "%METABASE_DATA%" mkdir "%METABASE_DATA%"

REM Download Metabase JAR if needed
if not exist "%METABASE_JAR%" (
    echo [INFO] Downloading Metabase...
    powershell -Command "Invoke-WebRequest -Uri 'https://downloads.metabase.com/v0.48.6/metabase.jar' -OutFile '%METABASE_JAR%'"
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to download Metabase
        echo Manual download: https://downloads.metabase.com/v0.48.6/metabase.jar
        pause
        exit /b 1
    )
    echo [OK] Metabase downloaded
) else (
    echo [OK] Metabase JAR found
)

REM Check database
if not exist "%CAREFLOW_DB%" (
    echo [ERROR] CareFlow database not found: %CAREFLOW_DB%
    echo Run ETL pipeline first: python scripts\03_transform.py
    pause
    exit /b 1
)
echo [OK] Database found

echo.
echo ==============================================
echo Starting Metabase on http://localhost:3000
echo Database: %CAREFLOW_DB%
echo Press Ctrl+C to stop
echo ==============================================
echo.

REM Run Metabase
cd /d "%METABASE_DIR%"
set MB_DB_TYPE=sqlite
set MB_DB_FILE=%METABASE_DATA%\metabase.db
set JAVA_TIMEZONE=UTC
set MB_JETTY_PORT=3000
set MB_SITE_NAME=CareFlow AI Analytics

java -jar "%METABASE_JAR%"

pause