@echo off
md dirs
cd dirs
echo 12345> five.txt
echo 1234567890> ten.log
md inner
echo x> inner\deep.txt
dir /b
dir /b /ad
dir /b /a-d
dir /b /s | find /c "txt"
dir /b *.txt
dir /b /o-n
dir /b /os /a-d
dir nothing.txt
dir | find "File(s)"
dir /a-d | find "five.txt" >nul && echo listed
xcopy inner copied /i
xcopy /s /i . ..\dirs2
tree /a ..\dirs2 | find "inner"
attrib +r five.txt
del five.txt
attrib -r five.txt
del five.txt
if not exist five.txt echo gone
fc ten.log ten.log >nul && echo same
fc ten.log inner\deep.txt >nul || echo different
where /q nothingatall || echo not found
cd ..
rd /s /q dirs dirs2
