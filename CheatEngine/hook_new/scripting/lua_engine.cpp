// hook_new Lua scripting subsystem.
//
// Thin wrapper around Lua 5.4: owns the lua_State, exposes Load/Execute/Reload
// over an std::mutex (Lua is not thread-safe; the IPC thread and the main
// thread can both poke us, so every API call grabs the lock).
//
// The scripts directory defaults to "<exe_dir>/scripts" but can be overridden
// via SetScriptsDir. ReloadAll iterates *.lua at the top level (non-recursive).

#include "lua_engine.hpp"
#include "lua_bindings.hpp"

#include "../core/logger.hpp"

#include <windows.h>

#include <filesystem>
#include <mutex>
#include <string>

extern "C" {
#include "lua.h"
#include "lualib.h"
#include "lauxlib.h"
}

namespace Scripting {

namespace {
    lua_State*  g_L            = nullptr;
    std::string g_scripts_dir;
    std::mutex  g_lua_mutex;

    // Resolve <exe_dir>/scripts using GetModuleFileNameW + std::filesystem.
    // We pass NULL to GetModuleFileNameW to get the host EXE path (NOT this
    // DLL) - the user expects scripts next to whatever they injected into.
    std::string DefaultScriptsDir() {
        wchar_t buf[MAX_PATH];
        DWORD n = GetModuleFileNameW(nullptr, buf, MAX_PATH);
        if (n == 0 || n >= MAX_PATH) {
            return std::string("scripts");
        }
        std::filesystem::path exe_path(buf);
        std::filesystem::path scripts = exe_path.parent_path() / L"scripts";
        return scripts.string();
    }
} // namespace

bool Initialize() {
    std::lock_guard<std::mutex> lock(g_lua_mutex);
    if (g_L) {
        Log::Warn("Scripting::Initialize called twice; ignoring");
        return true;
    }

    g_L = luaL_newstate();
    if (!g_L) {
        Log::Error("Scripting: luaL_newstate failed");
        return false;
    }
    luaL_openlibs(g_L);

    // Install our C++ -> Lua bindings (pyngine.* table).
    RegisterBindings(g_L);

    if (g_scripts_dir.empty()) {
        g_scripts_dir = DefaultScriptsDir();
    }

    Log::Info("Scripting: Lua initialized (scripts dir: %s)",
              g_scripts_dir.c_str());
    return true;
}

void Shutdown() {
    std::lock_guard<std::mutex> lock(g_lua_mutex);
    if (g_L) {
        lua_close(g_L);
        g_L = nullptr;
        Log::Info("Scripting: Lua shut down");
    }
}

bool LoadFile(const std::string& path) {
    std::lock_guard<std::mutex> lock(g_lua_mutex);
    if (!g_L) {
        Log::Error("Scripting::LoadFile called before Initialize");
        return false;
    }
    if (luaL_dofile(g_L, path.c_str()) != LUA_OK) {
        const char* err = lua_tostring(g_L, -1);
        Log::Warn("Lua: %s", err ? err : "(no error message)");
        lua_pop(g_L, 1);
        return false;
    }
    return true;
}

bool ExecuteString(const std::string& code) {
    std::lock_guard<std::mutex> lock(g_lua_mutex);
    if (!g_L) {
        Log::Error("Scripting::ExecuteString called before Initialize");
        return false;
    }
    if (luaL_dostring(g_L, code.c_str()) != LUA_OK) {
        const char* err = lua_tostring(g_L, -1);
        Log::Warn("Lua: %s", err ? err : "(no error message)");
        lua_pop(g_L, 1);
        return false;
    }
    return true;
}

int ReloadAll() {
    // We deliberately don't hold the lock across the FindFirstFileW loop
    // body: LoadFile re-acquires it per file. Snapshot the dir under the
    // lock to keep SetScriptsDir consistent, then release.
    std::string dir;
    {
        std::lock_guard<std::mutex> lock(g_lua_mutex);
        if (!g_L) {
            Log::Error("Scripting::ReloadAll called before Initialize");
            return 0;
        }
        dir = g_scripts_dir;
    }

    if (dir.empty()) {
        Log::Warn("Scripting::ReloadAll: scripts dir not set");
        return 0;
    }

    // Build a wide search pattern: "<dir>\*.lua"
    std::filesystem::path search_path = std::filesystem::path(dir) / L"*.lua";
    std::wstring search_w = search_path.wstring();

    WIN32_FIND_DATAW fd{};
    HANDLE hFind = FindFirstFileW(search_w.c_str(), &fd);
    if (hFind == INVALID_HANDLE_VALUE) {
        Log::Info("Lua: reloaded 0/0 scripts (no .lua files in %s)",
                  dir.c_str());
        return 0;
    }

    int total = 0;
    int ok    = 0;
    do {
        // Skip directories - we only want *.lua files at the top level.
        if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) continue;

        std::filesystem::path full =
            std::filesystem::path(dir) / fd.cFileName;
        std::string full_str = full.string();

        ++total;
        if (LoadFile(full_str)) {
            ++ok;
            Log::Info("Lua: loaded %s", full_str.c_str());
        }
    } while (FindNextFileW(hFind, &fd));
    FindClose(hFind);

    Log::Info("Lua: reloaded %d/%d scripts", ok, total);
    return ok;
}

void SetScriptsDir(const std::string& dir) {
    std::lock_guard<std::mutex> lock(g_lua_mutex);
    g_scripts_dir = dir;
}

} // namespace Scripting
