@echo off
setlocal EnableExtensions EnableDelayedExpansion
set /p ANSWER=Your name: < nul
echo.
if not defined ANSWER set ANSWER=nobody
echo Hello %ANSWER%
set i=0
:loop
set /a i+=1
if %i% lss 4 (
  echo round %i%
  goto loop
)
for /f "tokens=1,2" %%a in ("k v") do set map_%%a=%%b
echo !map_k!
call :func result 5
echo %result%
set "str=one two three"
set n=0
for %%w in (%str%) do set /a n+=1
echo %n% words
if "%str:~0,3%"=="one" echo starts with one
echo %str: =_%
exit /b 0
:func
setlocal
set /a r=%2*%2
endlocal & set %1=%r%
goto :eof
