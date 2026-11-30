"""
Proxy DLL Generator - dinput8.dll
Creates a proxy DLL that the game loads automatically.
The proxy forwards all calls to the real dinput8.dll while loading our hook DLL.
"""

import os
import subprocess
import shutil

# Find g++ compiler
GPP_SEARCH_PATHS = [
    r"C:\msys64\mingw64\bin\g++.exe",
    r"C:\mingw64\bin\g++.exe",
    r"C:\Users\alexu\AppData\Local\Microsoft\WinGet\Packages\BrechtSanders.WinLibs.MCF.UCRT_Microsoft.Winget.Source_8wekyb3d8bbwe\mingw64\bin\g++.exe"
]

GPP_PATH = "g++"
for p in GPP_SEARCH_PATHS:
    if os.path.exists(p):
        GPP_PATH = p
        break


class ProxyDLLGenerator:
    """Generates a dinput8.dll proxy that loads our hook DLL."""
    
    @staticmethod
    def build(output_dir: str) -> tuple[bool, str]:
        """
        Builds the dinput8.dll proxy.
        
        Args:
            output_dir: Directory to output the proxy DLL
            
        Returns:
            (success, message)
        """
        
        # C++ Source for dinput8.dll proxy
        cpp_code = """
#include <windows.h>

// Original dinput8.dll handle
HMODULE g_hOriginalDinput8 = NULL;

// Forward declarations for DirectInput8Create
typedef HRESULT (WINAPI *DirectInput8Create_t)(HINSTANCE, DWORD, REFIID, LPVOID*, LPUNKNOWN);
typedef HRESULT (WINAPI *DllCanUnloadNow_t)(void);
typedef HRESULT (WINAPI *DllGetClassObject_t)(REFCLSID, REFIID, LPVOID*);
typedef HRESULT (WINAPI *DllRegisterServer_t)(void);
typedef HRESULT (WINAPI *DllUnregisterServer_t)(void);

DirectInput8Create_t g_pDirectInput8Create = NULL;
DllCanUnloadNow_t g_pDllCanUnloadNow = NULL;
DllGetClassObject_t g_pDllGetClassObject = NULL;
DllRegisterServer_t g_pDllRegisterServer = NULL;
DllUnregisterServer_t g_pDllUnregisterServer = NULL;

void LoadOriginalDinput8() {
    if (g_hOriginalDinput8) return;
    
    // Get path to real dinput8.dll in System32
    char systemPath[MAX_PATH];
    GetSystemDirectoryA(systemPath, MAX_PATH);
    strcat(systemPath, "\\\\dinput8.dll");
    
    g_hOriginalDinput8 = LoadLibraryA(systemPath);
    
    if (g_hOriginalDinput8) {
        g_pDirectInput8Create = (DirectInput8Create_t)GetProcAddress(g_hOriginalDinput8, "DirectInput8Create");
        g_pDllCanUnloadNow = (DllCanUnloadNow_t)GetProcAddress(g_hOriginalDinput8, "DllCanUnloadNow");
        g_pDllGetClassObject = (DllGetClassObject_t)GetProcAddress(g_hOriginalDinput8, "DllGetClassObject");
        g_pDllRegisterServer = (DllRegisterServer_t)GetProcAddress(g_hOriginalDinput8, "DllRegisterServer");
        g_pDllUnregisterServer = (DllUnregisterServer_t)GetProcAddress(g_hOriginalDinput8, "DllUnregisterServer");
    }
}

void LoadHookDLL() {
    // Load our hook DLL from the same directory
    char path[MAX_PATH];
    GetModuleFileNameA(NULL, path, MAX_PATH);
    
    // Get directory
    char* lastSlash = strrchr(path, '\\\\');
    if (lastSlash) {
        *(lastSlash + 1) = '\\0';
        strcat(path, "d3dhook.dll");
        LoadLibraryA(path);
    }
}

// Exported functions - these forward to the real dinput8.dll

extern "C" __declspec(dllexport) HRESULT WINAPI DirectInput8Create(
    HINSTANCE hinst, DWORD dwVersion, REFIID riidltf, LPVOID* ppvOut, LPUNKNOWN punkOuter)
{
    LoadOriginalDinput8();
    if (g_pDirectInput8Create) {
        return g_pDirectInput8Create(hinst, dwVersion, riidltf, ppvOut, punkOuter);
    }
    return E_FAIL;
}

extern "C" __declspec(dllexport) HRESULT WINAPI DllCanUnloadNow(void) {
    LoadOriginalDinput8();
    if (g_pDllCanUnloadNow) {
        return g_pDllCanUnloadNow();
    }
    return S_FALSE;
}

extern "C" __declspec(dllexport) HRESULT WINAPI DllGetClassObject(REFCLSID rclsid, REFIID riid, LPVOID* ppv) {
    LoadOriginalDinput8();
    if (g_pDllGetClassObject) {
        return g_pDllGetClassObject(rclsid, riid, ppv);
    }
    return E_FAIL;
}

extern "C" __declspec(dllexport) HRESULT WINAPI DllRegisterServer(void) {
    LoadOriginalDinput8();
    if (g_pDllRegisterServer) {
        return g_pDllRegisterServer();
    }
    return E_FAIL;
}

extern "C" __declspec(dllexport) HRESULT WINAPI DllUnregisterServer(void) {
    LoadOriginalDinput8();
    if (g_pDllUnregisterServer) {
        return g_pDllUnregisterServer();
    }
    return E_FAIL;
}

BOOL APIENTRY DllMain(HMODULE hModule, DWORD ul_reason_for_call, LPVOID lpReserved) {
    switch (ul_reason_for_call) {
    case DLL_PROCESS_ATTACH:
        DisableThreadLibraryCalls(hModule);
        // Load original dinput8.dll
        LoadOriginalDinput8();
        // Load our hook DLL
        LoadHookDLL();
        break;
    case DLL_PROCESS_DETACH:
        if (g_hOriginalDinput8) {
            FreeLibrary(g_hOriginalDinput8);
        }
        break;
    }
    return TRUE;
}
"""
        
        cwd = os.getcwd()
        temp_cpp = os.path.join(cwd, "temp_proxy.cpp")
        
        try:
            with open(temp_cpp, "w") as f:
                f.write(cpp_code)
            
            # Ensure output directory exists
            if not os.path.exists(output_dir):
                os.makedirs(output_dir)
            
            output_dll = os.path.join(output_dir, "dinput8.dll")
            
            # Compile as 64-bit DLL
            gpp_path = GPP_PATH
            if not os.path.exists(gpp_path) and gpp_path != "g++":
                return False, f"Compiler not found: {gpp_path}"
            
            print(f"Compiling proxy DLL with: {gpp_path}")
            
            cmd = f'"{gpp_path}" "{temp_cpp}" -shared -o "{output_dll}" -static -m64 -lole32'
            
            subprocess.check_call(cmd, shell=True)
            
            # Copy d3dhook.dll to the same directory
            dll_src = os.path.join(cwd, "hook", "d3dhook.dll")
            dll_dst = os.path.join(output_dir, "d3dhook.dll")
            
            if os.path.exists(dll_src):
                shutil.copy2(dll_src, dll_dst)
            else:
                return False, f"d3dhook.dll not found at: {dll_src}"
            
            # Cleanup
            if os.path.exists(temp_cpp):
                os.remove(temp_cpp)
            
            return True, f"Proxy DLL created at:\n{output_dll}\n\nAlso copied d3dhook.dll to the same folder.\n\nCopy both files to your game folder!"
            
        except subprocess.CalledProcessError as e:
            return False, f"Compilation failed: {e}"
        except Exception as e:
            return False, f"Error: {e}"
        finally:
            if os.path.exists(temp_cpp):
                os.remove(temp_cpp)


if __name__ == "__main__":
    # Test build
    success, msg = ProxyDLLGenerator.build("./output")
    print(msg)
