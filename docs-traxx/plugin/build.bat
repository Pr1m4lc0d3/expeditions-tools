@echo off
rem Needs Visual Studio (any edition) with the C++ tools; vswhere finds it.
set VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe
for /f "usebackq delims=" %%i in (`"%VSWHERE%" -latest -prerelease -products * -property installationPath`) do set VSDIR=%%i
if not defined VSDIR (echo Visual Studio with C++ tools not found & exit /b 1)
call "%VSDIR%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
cd /d "%~dp0"
if not exist build mkdir build

ml64 /nologo /c /Fobuild\hidstubs.obj hidstubs.asm || exit /b 1
ml64 /nologo /c /Fobuild\flot_tramp.obj flot_tramp.asm || exit /b 1
cl /nologo /O2 /MT /W3 /c /Fobuild\track_plugin.obj track_plugin.c || exit /b 1
link /nologo /DLL /DEF:track_plugin.def /OUT:build\hid.dll build\track_plugin.obj build\hidstubs.obj build\flot_tramp.obj user32.lib kernel32.lib || exit /b 1
echo BUILD_OK
