$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

$GPP = "C:\Users\alexu\AppData\Local\Microsoft\WinGet\Packages\BrechtSanders.WinLibs.MCF.UCRT_Microsoft.Winget.Source_8wekyb3d8bbwe\mingw64\bin\g++.exe"
$LuaSrc = Get-ChildItem "engine\deps\*.c" | Where-Object { $_.Name -ne "lua.c" -and $_.Name -ne "luac.c" } | Select-Object -ExpandProperty FullName
$Args = @(
    "core\main.cpp", "engine\lua_engine.cpp", "engine\library_load.cpp", "engine\csharp_engine.cpp", "ipc\ipc_server.cpp", "graphics\direct_x.cpp",
    "-std=c++17",
    "-shared",
    "-o", "builds\d3dhook.dll",
    "-luser32", "-ld3d11", "-ld3d12", "-ld3dcompiler", "-ldxgi", "-lgdi32", "-lxinput", "-lole32", "-loleaut32", "-luuid",
    "-static-libgcc", "-static-libstdc++",
    "-Wl,--exclude-libs,ALL"
) + $LuaSrc

Write-Host "Compiling with: $GPP $Args"
& $GPP $Args

if ($LASTEXITCODE -eq 0) {
    Write-Host "Compilation Successful!" -ForegroundColor Green
}
else {
    Write-Host "Compilation Failed!" -ForegroundColor Red
    exit 1
}
