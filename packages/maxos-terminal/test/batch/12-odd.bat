@echo off
if 1==1 echo a& echo b
if 1==2 echo c& echo d
echo x&&echo y
(echo p) & (echo q)
for %%i in (1 2) do echo r%%i& echo s%%i
set "Q=a&b"
echo "%Q%"
echo %Q:&=and%
echo ^<tag^>
echo a=b,c;d
set E=
echo %E:~0,1%.
echo   
echo off is a word
if not exist x:\nothing\y echo no drive
set _a=1
set _b=2
set _
