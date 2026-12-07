@echo off
rem Atalho para Windows sem "make" instalado: .\make init | configure | doctor | test
setlocal
set "T=%~1"
if "%T%"=="" set "T=help"
shift
if /i "%T%"=="init" goto cfg
if /i "%T%"=="configure" goto cfg
if /i "%T%"=="doctor" goto doc
if /i "%T%"=="test" goto tst
echo Uso: .\make init ^| doctor ^| test   (opcoes do init: --force --tag TAG --arch amd64^|x86)
exit /b 1
:cfg
python "%~dp0scripts\configure.py" %1 %2 %3 %4 %5 %6
if errorlevel 1 exit /b 1
:doc
python "%~dp0supremica.py" doctor
exit /b %errorlevel%
:tst
python -m unittest discover -s "%~dp0tests" -v
exit /b %errorlevel%
