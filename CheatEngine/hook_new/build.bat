@echo off
setlocal
set "PATH=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer;%PATH%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 1
pushd "%~dp0"
if not exist build mkdir build
cd build
cmake -G "Ninja" -DCMAKE_BUILD_TYPE=Release ..
if errorlevel 1 ( popd & exit /b 1 )
cmake --build . --config Release
set EC=%ERRORLEVEL%
popd
exit /b %EC%
