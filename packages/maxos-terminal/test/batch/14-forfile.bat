@echo off
(
echo # comment
echo name=Max
echo color=blue;dark
echo.
echo size = 10
)> conf.ini
for /f "eol=# tokens=1,2 delims==" %%a in (conf.ini) do echo [%%a] [%%b]
for /f "usebackq skip=1 tokens=*" %%l in ("conf.ini") do echo %%l
for /f "tokens=2 delims=;=" %%a in ('findstr color conf.ini') do echo %%a
for /f "tokens=1-3 delims=:." %%a in ("12:34.56") do echo %%a h %%b m %%c s
set N=0
for /f %%a in ('type conf.ini ^| find /c "="') do set N=%%a
echo %N% lines
del conf.ini
for %%e in (one.txt two.log) do (
  if "%%~xe"==".txt" (
    echo text %%~ne
  ) else (
    echo other %%~ne
  )
)
