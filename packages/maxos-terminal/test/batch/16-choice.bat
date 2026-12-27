@echo off
echo y| choice /c yn /n /m "Go on? "
echo %errorlevel%
echo n| choice /c yn
echo %errorlevel%
ver >nul
echo %errorlevel%
hostname >nul && echo host ok
whoami >nul && echo who ok
ver | find /i "version" >nul && echo version ok
set PATHEXT | find ".COM" >nul && echo pathext
echo %USERPROFILE% | find /i "C:\Users" >nul && echo profile
nocommand_xyz 2>nul
echo %errorlevel%
nocommand_xyz
