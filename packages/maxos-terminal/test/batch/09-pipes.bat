@echo off
(echo banana& echo apple& echo Cherry) > list.txt
sort < list.txt
type list.txt | sort /r
type list.txt | find "an"
type list.txt | find /v "an"
type list.txt | find /c "a"
type list.txt | find /n /i "c"
find "app" list.txt
findstr /i "CHERRY apple" list.txt
findstr /r "^b.*a$" list.txt
findstr /n /c:"an" list.txt
findstr /v "a" list.txt
echo %errorlevel%
find "zzz" list.txt >nul
echo %errorlevel%
echo ok && echo yes || echo no
find "zzz" list.txt >nul && echo yes || echo no
echo to stderr 1>&2
(
  echo in block
  echo second
) >> list.txt
find /c "" < list.txt
del list.txt
