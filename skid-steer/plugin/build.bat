@echo off
rem Needs Visual Studio (any edition) with the C++ tools; vswhere finds it.
set VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe
for /f "usebackq delims=" %%i in (`"%VSWHERE%" -latest -prerelease -products * -property installationPath`) do set VSDIR=%%i
if not defined VSDIR (echo Visual Studio with C++ tools not found & exit /b 1)
call "%VSDIR%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
cd /d "%~dp0"
if not exist build mkdir build
ml64 /nologo /c /Fobuild\tramp.obj tramp.asm || exit /b 1
ml64 /nologo /c /Fobuild\versionstubs.obj versionstubs.asm || exit /b 1
cl /nologo /O2 /MT /W3 /c /Fobuild\sherp_skid.obj sherp_skid.c || exit /b 1
link /nologo /DLL /DEF:sherp_skid.def /OUT:build\version.dll build\sherp_skid.obj build\tramp.obj build\versionstubs.obj user32.lib kernel32.lib || exit /b 1
echo BUILD_OK
