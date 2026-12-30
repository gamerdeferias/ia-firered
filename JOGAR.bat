@echo off
chcp 65001 >nul
title IA-firered
cd /d "%~dp0"
if exist instalar.py goto python
echo Este arquivo está sozinho. Se você abriu o .zip, feche, clique nele com o botão direito e escolha "Extrair tudo".
echo Depois clique no JOGAR.bat que está dentro da pasta extraída.
echo.
pause
exit /b 1
:python
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "" >nul 2>nul && %PY% instalar.py --jogar
%PY% -c "" >nul 2>nul || echo Falta o Python. Vou abrir a página dele: instale e clique de novo no JOGAR.bat.
%PY% -c "" >nul 2>nul || start "" https://www.python.org/downloads/
echo.
pause
