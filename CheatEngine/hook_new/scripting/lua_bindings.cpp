// hook_new C++ -> Lua bindings.
//
// Registers a single global table `pyngine` with safe memory I/O helpers and
// a logging hook. All memory reads/writes use ReadProcessMemory /
// WriteProcessMemory against the current process so that access violations
// are reported as failures (nil / false) rather than crashing the host.

#include "lua_bindings.hpp"

#include "../core/logger.hpp"

#include <windows.h>

#include <string>
#include <vector>

extern "C" {
#include "lua.h"
#include "lualib.h"
#include "lauxlib.h"
}

namespace {

// ---------------------------------------------------------------------------
// Memory helpers (use RPM/WPM so SEGV becomes a graceful error)
// ---------------------------------------------------------------------------
template <typename T>
bool SafeRead(uintptr_t addr, T& out) {
    SIZE_T got = 0;
    BOOL ok = ReadProcessMemory(GetCurrentProcess(),
                                reinterpret_cast<LPCVOID>(addr),
                                &out, sizeof(T), &got);
    return ok && got == sizeof(T);
}

template <typename T>
bool SafeWrite(uintptr_t addr, const T& value) {
    SIZE_T wrote = 0;
    BOOL ok = WriteProcessMemory(GetCurrentProcess(),
                                 reinterpret_cast<LPVOID>(addr),
                                 &value, sizeof(T), &wrote);
    return ok && wrote == sizeof(T);
}

// ---------------------------------------------------------------------------
// Binding functions
// ---------------------------------------------------------------------------

// pyngine.read_int(addr) -> int32 or nil
int l_read_int(lua_State* L) {
    uintptr_t addr = static_cast<uintptr_t>(luaL_checkinteger(L, 1));
    int32_t value = 0;
    if (SafeRead(addr, value)) {
        lua_pushinteger(L, static_cast<lua_Integer>(value));
    } else {
        lua_pushnil(L);
    }
    return 1;
}

// pyngine.read_float(addr) -> float or nil
int l_read_float(lua_State* L) {
    uintptr_t addr = static_cast<uintptr_t>(luaL_checkinteger(L, 1));
    float value = 0.0f;
    if (SafeRead(addr, value)) {
        lua_pushnumber(L, static_cast<lua_Number>(value));
    } else {
        lua_pushnil(L);
    }
    return 1;
}

// pyngine.read_string(addr, len) -> string or nil
int l_read_string(lua_State* L) {
    uintptr_t addr = static_cast<uintptr_t>(luaL_checkinteger(L, 1));
    lua_Integer len_in = luaL_checkinteger(L, 2);
    if (len_in <= 0) {
        lua_pushliteral(L, "");
        return 1;
    }
    // Cap absurd lengths so a Lua typo doesn't allocate gigabytes.
    constexpr lua_Integer kMaxLen = 1 << 20; // 1 MiB
    if (len_in > kMaxLen) len_in = kMaxLen;

    std::vector<char> buf(static_cast<size_t>(len_in));
    SIZE_T got = 0;
    BOOL ok = ReadProcessMemory(GetCurrentProcess(),
                                reinterpret_cast<LPCVOID>(addr),
                                buf.data(), buf.size(), &got);
    if (!ok || got == 0) {
        lua_pushnil(L);
        return 1;
    }
    // Truncate at first NUL if present (treat as C-string), but no further.
    size_t end = 0;
    while (end < got && buf[end] != '\0') ++end;
    lua_pushlstring(L, buf.data(), end);
    return 1;
}

// pyngine.write_int(addr, value) -> bool
int l_write_int(lua_State* L) {
    uintptr_t addr = static_cast<uintptr_t>(luaL_checkinteger(L, 1));
    int32_t value = static_cast<int32_t>(luaL_checkinteger(L, 2));
    lua_pushboolean(L, SafeWrite(addr, value) ? 1 : 0);
    return 1;
}

// pyngine.write_float(addr, value) -> bool
int l_write_float(lua_State* L) {
    uintptr_t addr = static_cast<uintptr_t>(luaL_checkinteger(L, 1));
    float value = static_cast<float>(luaL_checknumber(L, 2));
    lua_pushboolean(L, SafeWrite(addr, value) ? 1 : 0);
    return 1;
}

// pyngine.module_base(name) -> integer or nil
int l_module_base(lua_State* L) {
    const char* name = luaL_checkstring(L, 1);
    HMODULE h = GetModuleHandleA(name);
    if (!h) {
        lua_pushnil(L);
    } else {
        lua_pushinteger(L,
            static_cast<lua_Integer>(reinterpret_cast<uintptr_t>(h)));
    }
    return 1;
}

// pyngine.log(msg) -> nil
int l_log(lua_State* L) {
    const char* msg = luaL_checkstring(L, 1);
    Log::Info("Lua: %s", msg);
    return 0;
}

// pyngine.overlay_crosshair(cx, cy, size, color) -> nil
// v1 stub: scripting is decoupled from overlay in wave1. We log a TODO so
// scripts can be written against the surface, but they no-op for now.
int l_overlay_crosshair(lua_State* L) {
    int cx        = static_cast<int>(luaL_optinteger(L, 1, 0));
    int cy        = static_cast<int>(luaL_optinteger(L, 2, 0));
    int size      = static_cast<int>(luaL_optinteger(L, 3, 12));
    lua_Integer c = luaL_optinteger(L, 4, 0xFFFFFFFF);
    Log::Info("Lua: overlay_crosshair(%d,%d,%d,0x%08X) TODO (no overlay link in v1)",
              cx, cy, size, static_cast<unsigned>(c));
    return 0;
}

// ---------------------------------------------------------------------------
// Registration table
// ---------------------------------------------------------------------------
const luaL_Reg kPyngineLib[] = {
    { "read_int",          l_read_int          },
    { "read_float",        l_read_float        },
    { "read_string",       l_read_string       },
    { "write_int",         l_write_int         },
    { "write_float",       l_write_float       },
    { "module_base",       l_module_base       },
    { "log",               l_log               },
    { "overlay_crosshair", l_overlay_crosshair },
    { nullptr,             nullptr             },
};

} // namespace

namespace Scripting {

void RegisterBindings(lua_State* L) {
    // Build the pyngine table and set it as a global.
    luaL_newlib(L, kPyngineLib); // pushes a new table with kPyngineLib
    lua_setglobal(L, "pyngine");

    Log::Info("Scripting: registered pyngine.* bindings (%zu funcs)",
              (sizeof(kPyngineLib) / sizeof(kPyngineLib[0])) - 1);
}

} // namespace Scripting
