@echo off
chcp 65001 >nul
title ASPIRE-Pro
cd /d "%~dp0"
where py >nul 2>nul && (py -3 aspire.py %* & goto :fin)
where python >nul 2>nul && (python aspire.py %* & goto :fin)
echo.
echo Python nest pas installe sur ce PC.
echo Installez-le depuis https://www.python.org/downloads/ (cochez "Add python.exe to PATH"), puis relancez ce fichier.
echo.
:fin
pause
