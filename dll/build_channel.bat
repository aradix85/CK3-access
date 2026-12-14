@echo off
call "%~dp0vcvars.bat" || exit /b 1
cd /d "%~dp0"
rem /W4 /WX and /analyze: every warning, the code analysis included, stops the build. Every source here goes in.
cl /nologo /W4 /WX /analyze /O2 /LD /EHsc *.cpp user32.lib /link /OUT:channel.dll
