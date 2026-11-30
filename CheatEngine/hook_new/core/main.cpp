// hook_new DLL entry point.
//
// Boot sequence (mirrors the old hook/core/main.cpp, but mode-agnostic):
//   1. TLS callback fires before DllMain (early enough to predate most
//      process-init paths) and spawns DelayedInit.
//   2. DelayedInit waits ~100ms for the process to settle, then spawns
//      MainThread and brings up the IPC pipe server.
//   3. MainThread:
//        - Initializes the logger.
//        - Detects the target mode (D3D11/D3D12/Windowed_GUI/Console).
//        - Constructs the appropriate overlay backend.
//        - Initializes Lua and registers IPC command handlers.
//        - Sends INJECT_OK back to whoever is connected.
//        - Idles forever (Sleep loop).
//
// Global router/overlay pointers are used intentionally: this is a DLL
// loaded once per process, not a reusable library.

#include <windows.h>

#include <atomic>
#include <string>
#include <thread>

#include "logger.hpp"
#include "mode.hpp"

#include "../overlay/overlay.hpp"
#include "../ipc/pipe_server.hpp"
#include "../ipc/command_router.hpp"
#include "../scripting/lua_engine.hpp"

// ---------------------------------------------------------------------------
// Globals
// ---------------------------------------------------------------------------
namespace {
    HMODULE              g_hModule        = nullptr;
    std::atomic<bool>    g_tls_triggered { false };
    std::atomic<bool>    g_init_started  { false };

    IPC::CommandRouter   g_router;
    Overlay::Backend*    g_overlay        = nullptr;
    Mode::TargetMode     g_mode           = Mode::TargetMode::Unknown;

    // Tracked crosshair (so "CH:0" can undo the last "CH:1").
    bool g_crosshair_on = false;
}

// ---------------------------------------------------------------------------
// Forward declarations
// ---------------------------------------------------------------------------
static DWORD WINAPI MainThread(LPVOID);
static DWORD WINAPI DelayedInit(LPVOID);

// ---------------------------------------------------------------------------
// TLS callback - runs before DllMain
// ---------------------------------------------------------------------------
static void NTAPI TlsCallback(PVOID DllHandle, DWORD Reason, PVOID /*Reserved*/) {
    if (Reason == DLL_PROCESS_ATTACH) {
        bool expected = false;
        if (g_tls_triggered.compare_exchange_strong(expected, true)) {
            g_hModule = reinterpret_cast<HMODULE>(DllHandle);
            CreateThread(nullptr, 0,
                         reinterpret_cast<LPTHREAD_START_ROUTINE>(DelayedInit),
                         nullptr, 0, nullptr);
        }
    }
}

#ifdef _MSC_VER
#pragma comment(linker, "/INCLUDE:_tls_used")
#pragma comment(linker, "/INCLUDE:tls_callback_func")
#pragma const_seg(".CRT$XLB")
EXTERN_C const PIMAGE_TLS_CALLBACK tls_callback_func = TlsCallback;
#pragma const_seg()
#else
__attribute__((section(".CRT$XLB"))) PIMAGE_TLS_CALLBACK tls_callback_func = TlsCallback;
#endif

// ---------------------------------------------------------------------------
// Command handlers
// ---------------------------------------------------------------------------
static void HandleCH(const std::string& args) {
    if (!g_overlay) return;
    if (args == "1") {
        g_crosshair_on = true;
        // Approximate target center; real placement is up to the backend
        // once it learns the swapchain/window size.
        g_overlay->DrawCrosshair(0, 0, 12, 0xFFFFFFFFu);
        Log::Info("CH: ON");
    } else if (args == "0") {
        g_crosshair_on = false;
        g_overlay->ClearAll();
        Log::Info("CH: OFF");
    } else {
        Log::Warn("CH: unknown arg '%s' (expected 0|1)", args.c_str());
    }
}

static void HandleReload(const std::string& /*args*/) {
    int n = Scripting::ReloadAll();
    Log::Info("RELOAD: %d script(s) loaded", n);
    IPC::SendBack("RELOAD_OK:" + std::to_string(n));
}

static void HandleLua(const std::string& args) {
    bool ok = Scripting::ExecuteString(args);
    IPC::SendBack(ok ? "LUA_OK" : "LUA_ERR");
}

static void HandleQuery(const std::string& args) {
    if (args == "MODE") {
        IPC::SendBack(std::string("MODE:") + Mode::Name(g_mode));
    } else if (args == "OVERLAY") {
        IPC::SendBack(std::string("OVERLAY:") +
                      (g_overlay ? g_overlay->Name() : "none"));
    } else {
        Log::Warn("QUERY: unknown sub-command '%s'", args.c_str());
    }
}

static void HandleClear(const std::string& /*args*/) {
    if (g_overlay) {
        g_overlay->ClearAll();
        g_crosshair_on = false;
    }
}

// ---------------------------------------------------------------------------
// MainThread
// ---------------------------------------------------------------------------
static DWORD WINAPI MainThread(LPVOID) {
    Log::Init("pyngine_log.txt");
    Log::Info("MainThread: started");

    Sleep(100);

    g_mode = Mode::Detect();
    Log::Info("Detected mode: %s", Mode::Name(g_mode));

    g_overlay = Overlay::CreateForMode(static_cast<int>(g_mode));
    bool ok = g_overlay->Initialize();
    Log::Info("Overlay '%s' init: %s",
              g_overlay->Name(), ok ? "ok" : "failed");

    if (!Scripting::Initialize()) {
        Log::Warn("Scripting::Initialize returned false");
    }

    g_router.Register("CH",     HandleCH);
    g_router.Register("RELOAD", HandleReload);
    g_router.Register("LUA",    HandleLua);
    g_router.Register("QUERY",  HandleQuery);
    g_router.Register("CLEAR",  HandleClear);

    IPC::Start("pyngine_hook", [](const std::string& line) {
        g_router.Dispatch(line);
    });

    // Give the client a moment to connect, then announce ourselves.
    Sleep(50);
    IPC::SendBack(std::string("INJECT_OK:") + Mode::Name(g_mode));

    for (;;) {
        Sleep(100);
    }
    return 0;
}

// ---------------------------------------------------------------------------
// DelayedInit
// ---------------------------------------------------------------------------
static DWORD WINAPI DelayedInit(LPVOID) {
    Sleep(100);

    bool expected = false;
    if (!g_init_started.compare_exchange_strong(expected, true)) {
        return 0;
    }

    CreateThread(nullptr, 0,
                 reinterpret_cast<LPTHREAD_START_ROUTINE>(MainThread),
                 nullptr, 0, nullptr);
    return 0;
}

// ---------------------------------------------------------------------------
// DllMain
// ---------------------------------------------------------------------------
BOOL APIENTRY DllMain(HMODULE hModule, DWORD reason, LPVOID /*reserved*/) {
    switch (reason) {
    case DLL_PROCESS_ATTACH:
        if (!g_hModule) g_hModule = hModule;
        DisableThreadLibraryCalls(hModule);
        Log::Info("DllMain: ATTACH (TLS already ran=%d)",
                  g_tls_triggered.load() ? 1 : 0);
        break;
    case DLL_PROCESS_DETACH:
        Log::Info("DllMain: DETACH");
        break;
    default:
        break;
    }
    return TRUE;
}
