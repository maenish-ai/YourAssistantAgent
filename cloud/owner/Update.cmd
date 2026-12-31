@echo off
cd /d "%~dp0"
java -Dfile.encoding=UTF-8 -cp apksig.jar Sign.java update
pause
