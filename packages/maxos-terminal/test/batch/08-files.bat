@echo off
md work
cd work
echo line one> a.txt
echo line two>> a.txt
echo other> b.txt
type a.txt
copy a.txt c.txt
copy /b a.txt + b.txt d.txt
type d.txt
if exist c.txt echo copied
ren c.txt e.txt
if not exist c.txt if exist e.txt echo renamed
md sub\deep
move e.txt sub
dir /b
dir /b sub
del b.txt
if not exist b.txt echo deleted
copy *.txt sub
for %%f in (*.txt) do echo file %%f
rd sub 2>nul || echo not empty
rd /s /q sub
if not exist sub echo gone
type missing.txt
copy missing.txt x.txt
del missing.txt
cd nowhere
md sub2
md sub2
ren a.txt *.log
dir /b
cd ..
rd /s /q work
