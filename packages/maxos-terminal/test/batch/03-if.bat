@echo off
set A=5
if "%A%"=="5" echo equal
if not "%A%"=="6" echo not six
if %A%==5 (echo block yes) else (echo block no)
if %A%==6 (
  echo no
) else (
  echo else branch
)
if %A% GTR 10 (echo big) else if %A% GTR 3 (echo middle) else (echo small)
if %A% LEQ 5 echo leq
if /i "ABC"=="abc" echo same letters
if defined A echo defined
if not defined ZZZ echo not defined
if exist nofile.txt (echo there) else echo not there
if abc LSS abd echo text less
if 10 LSS 9 (echo wrong) else (echo numbers right)
if "10" LSS "9" echo quoted as text
cmd /c exit 3
if errorlevel 3 echo level three or more
if errorlevel 4 echo never
echo %errorlevel%
if exist "%~f0" echo i exist
if "a b"=="a b" (if 1==1 (echo nested))
