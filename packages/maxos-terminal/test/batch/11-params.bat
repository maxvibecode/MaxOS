@echo off
echo %~n0 %~x0
echo %0 | find /i "11-params" >nul && echo own name
set P=%~dp0
if exist "%P%11-params.bat" echo folder works
if "%1"=="" echo no words
for %%a in ("%~f0") do echo %%~nxa
pushd "%~dp0"
popd
set X=1
setlocal
set X=2
echo in %X%
endlocal
echo out %X%
set X=
if not defined X echo empty
echo %X%.
