@echo off
set S=Hello World Example
echo %S:~0,5%
echo %S:~6%
echo %S:~-7%
echo %S:~-7,3%
echo %S:~2,-3%
echo %S:World=There%
echo %S:o=0%
echo %S: =%
echo %S:*World=X%
echo %S:e=%
set T=a;b;c
echo %T:;=,%
echo %S:~50%y
