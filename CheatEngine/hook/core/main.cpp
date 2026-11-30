#include <windows.h>
#include <iostream>
#include <stdio.h>
#include "../graphics/d3d11_hook.hpp"
#include "../graphics/d3d12_hook.hpp"
#include "../input/input_hook.hpp"
#include "../ipc/ipc_server.hpp"
#include "../engine/lua_engine.hpp"
#include "../engine/library_load.hpp"
#include "../engine/csharp_engine.hpp"
#include "shared_state.hpp"

namespace SharedState {
    std::vector<UIElement> g_uiElements;
    std::vector<UIElement> g_luaElements;
    std::mutex g_uiMutex;
    HWND g_GameWindow = nullptr;
}

HMODULE g_hModule = NULL;
volatile bool g_bInitialized = false;
volatile bool g_bTlsTriggered = false;

// Debug helper - must be defined before use
// Debug helper
void DebugLog(const char* fmt, ...) {
    static std::mutex logMutex;
    std::lock_guard<std::mutex> lock(logMutex);
    
    FILE* f;
    if (fopen_s(&f, "pyngine_log.txt", "a") == 0) {
        va_list args;
        va_start(args, fmt);
        vfprintf(f, fmt, args);
        fprintf(f, "\n");
        va_end(args);
        fclose(f);
    }
}

void ClearLog() {
    FILE* f;
    if (fopen_s(&f, "pyngine_log.txt", "w") == 0) {
        fclose(f);
    }
}

// Forward declarations
DWORD WINAPI MainThread(LPVOID lpParam);
DWORD WINAPI DelayedInit(LPVOID lpParam);

// TLS Callback - runs BEFORE DllMain
void NTAPI TlsCallback(PVOID DllHandle, DWORD Reason, PVOID Reserved) {
    if (Reason == DLL_PROCESS_ATTACH && !g_bTlsTriggered) {
        g_bTlsTriggered = true;
        g_hModule = (HMODULE)DllHandle;
        
        // Clear log from previous runs
        ClearLog();
        
        // Write debug log to confirm TLS runs
        DebugLog("TLS Callback: TRIGGERED!");
        
        // Create delayed init thread from TLS callback
        CreateThread(nullptr, 0, (LPTHREAD_START_ROUTINE)DelayedInit, nullptr, 0, nullptr);
    }
}

// TLS Directory setup - this tells the loader about our TLS callback
#ifdef _MSC_VER
#pragma comment(linker, "/INCLUDE:_tls_used")
#pragma comment(linker, "/INCLUDE:tls_callback_func")
#pragma const_seg(".CRT$XLB")
EXTERN_C const PIMAGE_TLS_CALLBACK tls_callback_func = TlsCallback;
#pragma const_seg()
#else
// For MinGW/GCC
__attribute__((section(".CRT$XLB"))) PIMAGE_TLS_CALLBACK tls_callback_func = TlsCallback;
#endif



DWORD WINAPI MainThread(LPVOID lpParam) {
    DebugLog("MainThread: Started!");
    Sleep(100);
    
    D3D11Hook::CreateConsole();
    
    // Initialize Engine Components
    LibraryLoad::LoadLibraries();
    LuaEngine::Initialize();
    CSharpEngine::Initialize();
    
    Sleep(100);

    // --- Hook Initialization Strategy: Module Detection ---
    HMODULE hD3D12 = GetModuleHandleA("d3d12.dll");
    HMODULE hD3D11 = GetModuleHandleA("d3d11.dll");

    DebugLog("[Pyngine] Module Detection: D3D12=%p, D3D11=%p", hD3D12, hD3D11);

    bool hooked = false;

    // 1. Try D3D12 FIRST
    if (hD3D12) {
        DebugLog("[Pyngine] D3D12.dll found. Attempting D3D12 Hook...");
        if (D3D12Hook::Initialize()) {
            DebugLog("[Pyngine] D3D12 Hook Success.");
            hooked = true;
        } else {
            DebugLog("[Pyngine] D3D12 Init Failed.");
        }
    }

    // 2. Try D3D11 if D3D12 not hooked
    if (!hooked && hD3D11) {
        DebugLog("[Pyngine] D3D11.dll found. Attempting D3D11 Hook...");
        if (D3D11Hook::Initialize()) {
            DebugLog("[Pyngine] D3D11 Hook Success.");
            hooked = true;
        } else {
            DebugLog("[Pyngine] D3D11 Init Failed.");
        }
    }

    if (!hooked) {
        DebugLog("[Pyngine] FATAL: Could not hook any Graphics API.");
    }


    while (true) {
        Sleep(100);
    }
    return 0;
}

// Delayed initialization - called from a separate thread
DWORD WINAPI DelayedInit(LPVOID lpParam) {
    DebugLog("DelayedInit: Started, waiting 100ms...");
    Sleep(100);
    DebugLog("DelayedInit: Done waiting, creating threads...");
    
    if (!g_bInitialized) {
        g_bInitialized = true;
        CreateThread(nullptr, 0, (LPTHREAD_START_ROUTINE)MainThread, nullptr, 0, nullptr);
        CreateThread(nullptr, 0, (LPTHREAD_START_ROUTINE)IPCServer::Thread, nullptr, 0, nullptr);
        DebugLog("DelayedInit: Threads created.");
    }
    return 0;
}

BOOL APIENTRY DllMain(HMODULE hModule, DWORD ul_reason_for_call, LPVOID lpReserved) {
    switch (ul_reason_for_call) {
    case DLL_PROCESS_ATTACH: {
        // TLS callback already handles initialization
        // Just set the module handle if not set by TLS
        if (!g_hModule) {
            g_hModule = hModule;
        }
        DisableThreadLibraryCalls(hModule);
        DebugLog("DllMain: ATTACH (TLS should have triggered already)");
        break;
    }
    case DLL_PROCESS_DETACH:
        DebugLog("DllMain: DETACH");
        break;
    }
    return TRUE;
}

