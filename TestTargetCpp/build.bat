@echo off
setlocal
set "PATH=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer;%PATH%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 1
pushd "%~dp0"
cl /nologo /EHsc /std:c++17 /O2 /MD /Fe:TestTargetCpp.exe TestTargetCpp.cpp
set EC=%ERRORLEVEL%
popd
exit /b %EC%
