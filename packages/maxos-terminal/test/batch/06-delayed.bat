@echo off
setlocal enabledelayedexpansion
set COUNT=0
for %%i in (a b c) do (
  set /a COUNT+=1
  echo %%i !COUNT! %COUNT%
)
set X=abcdef
echo !X:~1,2!
for /l %%n in (0,1,2) do echo !X:~%%n,1!
set LIST=
for %%i in (x y z) do set LIST=!LIST!%%i,
echo !LIST!
endlocal
echo after [%COUNT%] !COUNT!
