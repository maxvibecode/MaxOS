@echo off
set /a A=1+2*3
echo %A%
set /a B=(1+2)*3, C=B-1
echo %B% %C%
set /a D=17/5, E=17%%5, F=-17/5, G=-17%%5
echo %D% %E% %F% %G%
set /a H=0x1F+010
echo %H%
set /a I=1^<^<4, J=255^&15, K=8^|3, L=6^^3
echo %I% %J% %K% %L%
set /a A+=10
echo %A%
set /a M=!0, N=~5, O=-A
echo %M% %N% %O%
set /a P=2147483647+1
echo %P%
