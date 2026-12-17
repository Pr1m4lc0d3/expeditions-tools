; versionstubs.asm -- generated: each export jumps to the real System32 version.dll (table filled by ver_init in sherp_skid.c).
PUBLIC g_ver
.data
g_ver QWORD 17 DUP(0)
.code
PUBLIC p_GetFileVersionInfoA
p_GetFileVersionInfoA PROC
    jmp qword ptr [g_ver+0]
p_GetFileVersionInfoA ENDP
PUBLIC p_GetFileVersionInfoByHandle
p_GetFileVersionInfoByHandle PROC
    jmp qword ptr [g_ver+8]
p_GetFileVersionInfoByHandle ENDP
PUBLIC p_GetFileVersionInfoExA
p_GetFileVersionInfoExA PROC
    jmp qword ptr [g_ver+16]
p_GetFileVersionInfoExA ENDP
PUBLIC p_GetFileVersionInfoExW
p_GetFileVersionInfoExW PROC
    jmp qword ptr [g_ver+24]
p_GetFileVersionInfoExW ENDP
PUBLIC p_GetFileVersionInfoSizeA
p_GetFileVersionInfoSizeA PROC
    jmp qword ptr [g_ver+32]
p_GetFileVersionInfoSizeA ENDP
PUBLIC p_GetFileVersionInfoSizeExA
p_GetFileVersionInfoSizeExA PROC
    jmp qword ptr [g_ver+40]
p_GetFileVersionInfoSizeExA ENDP
PUBLIC p_GetFileVersionInfoSizeExW
p_GetFileVersionInfoSizeExW PROC
    jmp qword ptr [g_ver+48]
p_GetFileVersionInfoSizeExW ENDP
PUBLIC p_GetFileVersionInfoSizeW
p_GetFileVersionInfoSizeW PROC
    jmp qword ptr [g_ver+56]
p_GetFileVersionInfoSizeW ENDP
PUBLIC p_GetFileVersionInfoW
p_GetFileVersionInfoW PROC
    jmp qword ptr [g_ver+64]
p_GetFileVersionInfoW ENDP
PUBLIC p_VerFindFileA
p_VerFindFileA PROC
    jmp qword ptr [g_ver+72]
p_VerFindFileA ENDP
PUBLIC p_VerFindFileW
p_VerFindFileW PROC
    jmp qword ptr [g_ver+80]
p_VerFindFileW ENDP
PUBLIC p_VerInstallFileA
p_VerInstallFileA PROC
    jmp qword ptr [g_ver+88]
p_VerInstallFileA ENDP
PUBLIC p_VerInstallFileW
p_VerInstallFileW PROC
    jmp qword ptr [g_ver+96]
p_VerInstallFileW ENDP
PUBLIC p_VerLanguageNameA
p_VerLanguageNameA PROC
    jmp qword ptr [g_ver+104]
p_VerLanguageNameA ENDP
PUBLIC p_VerLanguageNameW
p_VerLanguageNameW PROC
    jmp qword ptr [g_ver+112]
p_VerLanguageNameW ENDP
PUBLIC p_VerQueryValueA
p_VerQueryValueA PROC
    jmp qword ptr [g_ver+120]
p_VerQueryValueA ENDP
PUBLIC p_VerQueryValueW
p_VerQueryValueW PROC
    jmp qword ptr [g_ver+128]
p_VerQueryValueW ENDP
END
