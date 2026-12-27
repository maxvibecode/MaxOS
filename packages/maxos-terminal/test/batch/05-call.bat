@echo off
call :sub one "two words" three
echo back %errorlevel%
call :level
echo level %errorlevel%
set V=NAME
set NAME=value
call echo %%%V%%%
goto skip
echo never
:skip
echo skipped
call :rec 3
goto :end
:sub
echo args: %1 %2 %3
echo plain: %~2
echo all: %*
shift
echo shifted: %1
exit /b 7
:level
exit /b 42
:rec
if %1==0 goto :eof
echo rec %1
set /a N=%1-1
call :rec %N%
goto :eof
:end
echo the end
exit /b 5
