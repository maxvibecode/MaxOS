@echo off
rem Builds the MaxOS ISO on Windows, inside a WSL distribution of its own (Debian 13).
rem
rem   build.cmd                 builds everything into the folder "out"
rem   build.cmd packages        and the other choices of build.sh
rem
rem Nothing else on this computer is changed. To remove the build environment again:
rem   wsl --unregister MaxOS-Build
setlocal
cd /d "%~dp0"
set WSL_UTF8=1
if "%MAXOS_WSL%"=="" set MAXOS_WSL=MaxOS-Build
where wsl.exe >nul 2>&1 || (
	echo The Windows Subsystem for Linux is missing. Open Terminal as administrator, run
	echo     wsl --install --no-distribution
	echo restart the computer and start build.cmd again.
	exit /b 1
)
wsl.exe --list --quiet 2>nul | findstr /x /c:"%MAXOS_WSL%" >nul || (
	echo Setting up the build environment. This happens only once.
	wsl.exe --install Debian --name %MAXOS_WSL% --location "%~dp0.wsl\%MAXOS_WSL%" --no-launch || exit /b 1
)
wsl.exe -d %MAXOS_WSL% -u root --cd "%~dp0." --exec bash ./build.sh %*
