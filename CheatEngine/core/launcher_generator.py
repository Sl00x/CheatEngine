
import os
import subprocess
import shutil
from utils.constants import GPP_PATH

class LauncherGenerator:
    """
    Handles the generation and compilation of standalone game launchers.
    """
    
    @staticmethod
    def build(target_exe, launcher_name, output_dir=None):
        """
        Generates C++ code, compiles it using MinGW g++, and bundles the DLL.
        
        Args:
            target_exe (str): The name/path of the game executable to launch (e.g., 'eldenring.exe').
            launcher_name (str): The desired name of the output launcher (e.g., 'Start_Game_Modded.exe').
            output_dir (str, optional): Directory to output files. Defaults to current working directory.
            
        Returns:
            bool: True if successful, False otherwise.
            str: Status message or error details.
        """
        if not output_dir:
            output_dir = os.getcwd()
            
        target_exe_name = os.path.basename(target_exe)
        
        # C++ Source Template - Matching Python injector.py exactly
        cpp_code = f"""
#include <windows.h>
#include <tlhelp32.h>
#include <iostream>
#include <string>

// Find process by name (for when we need to re-find it)
DWORD FindProcessByName(const char* name) {{
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap == INVALID_HANDLE_VALUE) return 0;
    
    PROCESSENTRY32 pe;
    pe.dwSize = sizeof(pe);
    
    if (Process32First(snap, &pe)) {{
        do {{
            if (_stricmp(pe.szExeFile, name) == 0) {{
                CloseHandle(snap);
                return pe.th32ProcessID;
            }}
        }} while (Process32Next(snap, &pe));
    }}
    CloseHandle(snap);
    return 0;
}}

// EAC Bypass - rename start_protected_game.exe and replace with game exe
bool g_eacDisabled = false;
char g_eacOriginalPath[MAX_PATH] = {{0}};
char g_eacBackupPath[MAX_PATH] = {{0}};
char g_gameCopyPath[MAX_PATH] = {{0}};

bool DisableEAC(const char* gameDir, const char* gameExe) {{
    // Check if start_protected_game.exe exists
    char eacPath[MAX_PATH];
    sprintf(eacPath, "%s\\\\start_protected_game.exe", gameDir);
    
    if (GetFileAttributesA(eacPath) == INVALID_FILE_ATTRIBUTES) {{
        // No EAC launcher found, nothing to bypass
        return false;
    }}
    
    // Rename start_protected_game.exe to start_protected_game_unload (without .exe)
    char backupPath[MAX_PATH];
    sprintf(backupPath, "%s\\\\start_protected_game_unload.exe", gameDir);
    
    // Delete old backup if exists
    DeleteFileA(backupPath);
    
    if (!MoveFileA(eacPath, backupPath)) {{
        return false;
    }}
    
    strcpy(g_eacOriginalPath, eacPath);
    strcpy(g_eacBackupPath, backupPath);
    
    // Copy the game executable to start_protected_game.exe
    char gameExePath[MAX_PATH];
    sprintf(gameExePath, "%s\\\\%s", gameDir, gameExe);
    
    if (CopyFileA(gameExePath, eacPath, FALSE)) {{
        strcpy(g_gameCopyPath, eacPath);
        g_eacDisabled = true;
        return true;
    }}
    
    // If copy failed, restore original
    MoveFileA(backupPath, eacPath);
    return false;
}}

void RestoreEAC() {{
    if (g_eacDisabled) {{
        // Delete the copied game exe
        if (g_gameCopyPath[0]) {{
            DeleteFileA(g_gameCopyPath);
        }}
        // Restore original start_protected_game.exe
        if (g_eacBackupPath[0] && g_eacOriginalPath[0]) {{
            MoveFileA(g_eacBackupPath, g_eacOriginalPath);
        }}
        g_eacDisabled = false;
    }}
}}

// Inject DLL using an open process HANDLE
bool InjectDLL(HANDLE hProcess, const char* dllPath) {{
    size_t pathLen = strlen(dllPath) + 1;
    
    // Allocate memory - use MEM_COMMIT | MEM_RESERVE (0x3000)
    void* remoteMem = VirtualAllocEx(hProcess, NULL, pathLen, 0x3000, PAGE_READWRITE);
    if (!remoteMem) {{
        char msg[256];
        sprintf(msg, "VirtualAllocEx failed: %lu", GetLastError());
        MessageBoxA(NULL, msg, "Inject Error", MB_ICONERROR);
        return false;
    }}
    
    // Write DLL path
    SIZE_T written = 0;
    if (!WriteProcessMemory(hProcess, remoteMem, dllPath, pathLen, &written)) {{
        char msg[256];
        sprintf(msg, "WriteProcessMemory failed: %lu", GetLastError());
        MessageBoxA(NULL, msg, "Inject Error", MB_ICONERROR);
        VirtualFreeEx(hProcess, remoteMem, 0, MEM_RELEASE);
        return false;
    }}
    
    // Get LoadLibraryA address
    FARPROC loadLibAddr = GetProcAddress(GetModuleHandleA("kernel32.dll"), "LoadLibraryA");
    if (!loadLibAddr) {{
        MessageBoxA(NULL, "GetProcAddress(LoadLibraryA) failed!", "Inject Error", MB_ICONERROR);
        VirtualFreeEx(hProcess, remoteMem, 0, MEM_RELEASE);
        return false;
    }}
    
    // Create remote thread
    DWORD threadId = 0;
    HANDLE hThread = CreateRemoteThread(hProcess, NULL, 0, 
        (LPTHREAD_START_ROUTINE)loadLibAddr, remoteMem, 0, &threadId);
    
    if (!hThread) {{
        char msg[256];
        sprintf(msg, "CreateRemoteThread failed: %lu", GetLastError());
        MessageBoxA(NULL, msg, "Inject Error", MB_ICONERROR);
        VirtualFreeEx(hProcess, remoteMem, 0, MEM_RELEASE);
        return false;
    }}
    
    // Wait for thread to complete
    WaitForSingleObject(hThread, INFINITE);
    
    // Get return value
    DWORD exitCode = 0;
    GetExitCodeThread(hThread, &exitCode);
    
    // Cleanup
    VirtualFreeEx(hProcess, remoteMem, 0, MEM_RELEASE);
    CloseHandle(hThread);
    
    if (exitCode == 0) {{
        MessageBoxA(NULL, "LoadLibraryA returned NULL!\\nDLL failed to load.", "Inject Error", MB_ICONERROR);
        return false;
    }}
    
    return true;
}}

int main() {{
    const char* exeName = "{target_exe_name}";
    const char* dllName = "d3dhook.dll";

    // Safety check
    char myPath[MAX_PATH];
    if (GetModuleFileNameA(NULL, myPath, MAX_PATH)) {{
        const char* myName = strrchr(myPath, '\\\\');
        myName = myName ? myName + 1 : myPath;
        if (_stricmp(myName, exeName) == 0) {{
             MessageBoxA(NULL, "Self-launch detected! Rename this launcher.", "Error", MB_ICONERROR);
             return 1;
        }}
    }}

    // Get absolute DLL path
    char dllPath[MAX_PATH];
    GetFullPathNameA(dllName, MAX_PATH, dllPath, NULL);
    
    if (GetFileAttributesA(dllPath) == INVALID_FILE_ATTRIBUTES) {{
        char msg[512];
        sprintf(msg, "DLL not found: %s", dllPath);
        MessageBoxA(NULL, msg, "Error", MB_ICONERROR);
        return 1;
    }}

    // Get game directory (same as launcher directory)
    char gameDir[MAX_PATH];
    GetCurrentDirectoryA(MAX_PATH, gameDir);
    
    // Disable EAC before launching (pass game exe name)
    DisableEAC(gameDir, exeName);

    // Start the game NORMALLY
    STARTUPINFOA si = {{sizeof(si)}};
    PROCESS_INFORMATION pi = {{0}};
    
    if (!CreateProcessA(NULL, (LPSTR)exeName, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) {{
        char msg[512];
        sprintf(msg, "Failed to start: %s\\nError: %lu", exeName, GetLastError());
        MessageBoxA(NULL, msg, "Error", MB_ICONERROR);
        RestoreEAC();
        return 1;
    }}
    
    // Close handles - we'll find the real game process later
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    
    // Wait for game to fully initialize
    Sleep(8000);
    
    // Find the game process by name (handles child process spawning)
    DWORD targetPid = FindProcessByName(exeName);
    if (targetPid == 0) {{
        MessageBoxA(NULL, "Could not find game process!\\nThe game may have crashed or not started.", "Error", MB_ICONERROR);
        return 1;
    }}
    
    // Open the found process
    HANDLE hProcess = OpenProcess(PROCESS_ALL_ACCESS, FALSE, targetPid);
    if (!hProcess) {{
        char msg[256];
        sprintf(msg, "OpenProcess failed: %lu\\nPID: %lu\\n\\nTry running as Administrator!", GetLastError(), targetPid);
        MessageBoxA(NULL, msg, "Inject Error", MB_ICONERROR);
        return 1;
    }}
    
    // Inject!
    bool success = InjectDLL(hProcess, dllPath);
    
    // Close process handle
    CloseHandle(hProcess);
    
    if (!success) {{
        return 1;
    }}
    
    return 0;
}}
"""
        cwd = os.getcwd()
        temp_cpp = os.path.join(cwd, "temp_launcher.cpp")
        
        try:
            with open(temp_cpp, "w") as f:
                f.write(cpp_code)
            
            # Determine Output Path
            if os.path.isabs(launcher_name):
                final_exe_path = launcher_name
                output_dir = os.path.dirname(final_exe_path)
            else:
                final_exe_path = os.path.join(output_dir, launcher_name)
                
            # Compile
            gpp_path = GPP_PATH
            if not os.path.exists(gpp_path) and gpp_path != "g++":
                 return False, f"Compiler not found: {gpp_path}"
            
            print(f"Compiling with: {gpp_path}")
            # Ensure output directory exists
            if not os.path.exists(output_dir):
                os.makedirs(output_dir)
                
            cmd = f'"{gpp_path}" "{temp_cpp}" -o "{final_exe_path}" -static -mwindows -m64'
            
            subprocess.check_call(cmd, shell=True)
            
            # Copy DLL to the SAME folder as the launcher
            dll_src = os.path.join(cwd, "hook", "d3dhook.dll")
            dll_dst = os.path.join(output_dir, "d3dhook.dll") 
            
            if os.path.exists(dll_src):
                shutil.copy2(dll_src, dll_dst)
       
            # Cleanup
            if os.path.exists(temp_cpp):
                os.remove(temp_cpp)
                
            return True, f"Built: {os.path.basename(final_exe_path)}"

        except subprocess.CalledProcessError as e:
            return False, f"Compilation failed (Exit Code: {e.returncode})"
        except Exception as e:
            return False, f"Build Error: {str(e)}"
