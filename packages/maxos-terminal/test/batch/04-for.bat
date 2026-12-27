@echo off
for %%i in (one two "three four" five,six;seven) do echo %%i
for /l %%n in (1,2,9) do echo %%n
for /l %%n in (5,-1,3) do (
  echo down %%n
)
for %%x in (a b) do for %%y in (1 2) do echo %%x%%y
for /f "tokens=1,3 delims=," %%a in ("x,y,z") do echo %%a-%%b
for /f "tokens=1* delims= " %%a in ("first the rest here") do echo %%a/%%b
for /f "tokens=2-4" %%a in ("w1 w2 w3 w4 w5") do echo %%a %%b %%c
for /f "delims=" %%a in ('echo from command') do echo [%%a]
for /f %%a in ('echo 1^& echo 2') do echo c%%a
for %%f in ("C:\some folder\file.name.txt") do echo %%~nf %%~xf %%~nxf %%~pf %%~df %%~f
