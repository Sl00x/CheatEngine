#include "lua_engine.hpp"
#include "../core/shared_state.hpp"
#include <filesystem>
#include <iostream>
#include <windows.h> // For VirtualProtect, IsBadReadPtr
#include <type_traits>

#pragma comment(lib, "XInput.lib")

lua_State* LuaEngine::L = nullptr;
std::recursive_mutex LuaEngine::g_LuaMutex;
XINPUT_STATE LuaEngine::g_LastControllerState = {};
bool LuaEngine::g_ControllerConnected = false;

void LuaEngine::ExecuteString(const char* code) {
    if (!L) return;
    std::lock_guard<std::recursive_mutex> lock(g_LuaMutex);
    
    // Switch to scripts directory context if needed? 
    // Actually dostring runs in current context. 
    // Just run it.
    
    if (luaL_dostring(L, code) != LUA_OK) {
        const char* error = lua_tostring(L, -1);
        printf("[Pyngine] Lua Error (in dynamic code): %s\n", error);
        lua_pop(L, 1);
    } else {
        printf("[Pyngine] Dynamic Lua code executed.\n");
    }
}

void LuaEngine::ExecuteFile(const char* filepath) {
    if (!L) return;
    std::lock_guard<std::recursive_mutex> lock(g_LuaMutex);
    
    if (luaL_dofile(L, filepath) != LUA_OK) {
        const char* err = lua_tostring(L, -1);
        printf("[Pyngine] Lua Error (file): %s\n", err);
        lua_pop(L, 1);
    } else {
        printf("[Pyngine] Lua File Executed: %s\n", filepath);
    }
}

// -- Bindings --

// pyngine.draw_text(x, y, text, r, g, b, a, size)
int LuaEngine::l_DrawText(lua_State* L) {
    float x = (float)luaL_checknumber(L, 1);
    float y = (float)luaL_checknumber(L, 2);
    const char* text = luaL_checkstring(L, 3);
    float r = (float)luaL_optnumber(L, 4, 1.0);
    float g = (float)luaL_optnumber(L, 5, 1.0);
    float b = (float)luaL_optnumber(L, 6, 1.0);
    float a = (float)luaL_optnumber(L, 7, 1.0);
    float size = (float)luaL_optnumber(L, 8, 20.0);

    // Use SharedState helper
    // printf("[Pyngine] Lua DrawText: %s\n", text);
    SharedState::AddLuaText(x, y, size, text, r, g, b, a);
    return 0;
}

// pyngine.draw_rect(x1, y1, x2, y2, r, g, b, a, filled)
int LuaEngine::l_DrawRect(lua_State* L) {
    float x1 = (float)luaL_checknumber(L, 1);
    float y1 = (float)luaL_checknumber(L, 2);
    float x2 = (float)luaL_checknumber(L, 3);
    float y2 = (float)luaL_checknumber(L, 4);
    float r = (float)luaL_optnumber(L, 5, 1.0);
    float g = (float)luaL_optnumber(L, 6, 1.0);
    float b = (float)luaL_optnumber(L, 7, 1.0);
    float a = (float)luaL_optnumber(L, 8, 1.0);
    bool filled = lua_toboolean(L, 9);

    // Use SharedState helper
    // printf("[Pyngine] Lua DrawRect: %f %f\n", x1, y1);
    SharedState::AddLuaRect(x1, y1, x2, y2, r, g, b, a, filled);
    return 0;
}

// pyngine.read_byte(addr)
int LuaEngine::l_ReadByte(lua_State* L) {
    uintptr_t addr = (uintptr_t)luaL_checkinteger(L, 1);
    if (!IsBadReadPtr((void*)addr, 1)) {
        unsigned char val = *(unsigned char*)addr;
        lua_pushinteger(L, val);
        return 1;
    }
    lua_pushnil(L);
    return 1;
}

// pyngine.write_byte(addr, val)
int LuaEngine::l_WriteByte(lua_State* L) {
    uintptr_t addr = (uintptr_t)luaL_checkinteger(L, 1);
    unsigned char val = (unsigned char)luaL_checkinteger(L, 2);
    
    DWORD old;
    if (VirtualProtect((void*)addr, 1, PAGE_EXECUTE_READWRITE, &old)) {
        *(unsigned char*)addr = val;
        VirtualProtect((void*)addr, 1, old, &old);
        lua_pushboolean(L, true);
    } else {
        lua_pushboolean(L, false);
    }
    return 1;
}

// Template helper for Reading
template <typename T>
static int LuaRead(lua_State* L) {
    uintptr_t addr = (uintptr_t)luaL_checkinteger(L, 1);
    if (!IsBadReadPtr((void*)addr, sizeof(T))) {
        T val = *(T*)addr;
        if constexpr (std::is_same_v<T, float> || std::is_same_v<T, double>)
            lua_pushnumber(L, (lua_Number)val);
        else if constexpr (std::is_same_v<T, bool>)
            lua_pushboolean(L, val);
        else
            lua_pushinteger(L, (lua_Integer)val);
        return 1;
    }
    lua_pushnil(L);
    return 1;
}

// Template helper for Writing
template <typename T>
static int LuaWrite(lua_State* L) {
    uintptr_t addr = (uintptr_t)luaL_checkinteger(L, 1);
    T val;
    if constexpr (std::is_same_v<T, float> || std::is_same_v<T, double>)
        val = (T)luaL_checknumber(L, 2);
    else if constexpr (std::is_same_v<T, bool>)
        val = (bool)lua_toboolean(L, 2);
    else
        val = (T)luaL_checkinteger(L, 2);

    DWORD old;
    if (VirtualProtect((void*)addr, sizeof(T), PAGE_EXECUTE_READWRITE, &old)) {
        *(T*)addr = val;
        VirtualProtect((void*)addr, sizeof(T), old, &old);
        lua_pushboolean(L, true);
    } else {
        lua_pushboolean(L, false);
    }
    return 1;
}

// Specializations / Wrappers
int LuaEngine::l_ReadInt(lua_State* L) { return LuaRead<int>(L); }
int LuaEngine::l_WriteInt(lua_State* L) { return LuaWrite<int>(L); }

int LuaEngine::l_ReadFloat(lua_State* L) { return LuaRead<float>(L); }
int LuaEngine::l_WriteFloat(lua_State* L) { return LuaWrite<float>(L); }

int LuaEngine::l_ReadDouble(lua_State* L) { return LuaRead<double>(L); }
int LuaEngine::l_WriteDouble(lua_State* L) { return LuaWrite<double>(L); }

int LuaEngine::l_ReadBool(lua_State* L) { return LuaRead<bool>(L); }
int LuaEngine::l_WriteBool(lua_State* L) { return LuaWrite<bool>(L); }

// String
int LuaEngine::l_ReadString(lua_State* L) {
    uintptr_t addr = (uintptr_t)luaL_checkinteger(L, 1);
    int max_len = (int)luaL_optinteger(L, 2, 256); // Optional max length
    if (!IsBadReadPtr((void*)addr, 1)) {
        char* buf = new char[max_len + 1];
        // Safe copy
        int i = 0;
        for (; i < max_len; ++i) {
            if (IsBadReadPtr((void*)(addr + i), 1)) break;
            char c = *(char*)(addr + i);
            buf[i] = c;
            if (c == '\0') break;
        }
        buf[i] = '\0';
        lua_pushstring(L, buf);
        delete[] buf;
        return 1;
    }
    lua_pushnil(L);
    return 1;
}

int LuaEngine::l_WriteString(lua_State* L) {
    uintptr_t addr = (uintptr_t)luaL_checkinteger(L, 1);
    const char* str = luaL_checkstring(L, 2);
    size_t len = strlen(str) + 1; // Include null terminator
    
    DWORD old;
    if (VirtualProtect((void*)addr, len, PAGE_EXECUTE_READWRITE, &old)) {
        memcpy((void*)addr, str, len);
        VirtualProtect((void*)addr, len, old, &old);
        lua_pushboolean(L, true);
    } else {
        lua_pushboolean(L, false);
    }
    return 1;
}

// Byte Array
int LuaEngine::l_ReadBytes(lua_State* L) {
    uintptr_t addr = (uintptr_t)luaL_checkinteger(L, 1);
    int len = (int)luaL_checkinteger(L, 2);
    
    if (!IsBadReadPtr((void*)addr, len)) {
        lua_newtable(L);
        for(int i=0; i<len; ++i) {
            lua_pushinteger(L, *(unsigned char*)(addr + i));
            lua_rawseti(L, -2, i+1); // 1-based index
        }
        return 1;
    }
    lua_pushnil(L);
    return 1;
}

int LuaEngine::l_WriteBytes(lua_State* L) {
    uintptr_t addr = (uintptr_t)luaL_checkinteger(L, 1);
    luaL_checktype(L, 2, LUA_TTABLE);
    
    size_t len = lua_rawlen(L, 2);
    DWORD old;
    if (VirtualProtect((void*)addr, len, PAGE_EXECUTE_READWRITE, &old)) {
        for(size_t i=0; i<len; ++i) {
            lua_rawgeti(L, 2, i+1);
            unsigned char val = (unsigned char)lua_tointeger(L, -1);
            *(unsigned char*)(addr + i) = val;
            lua_pop(L, 1);
        }
        VirtualProtect((void*)addr, len, old, &old);
        lua_pushboolean(L, true);
    } else {
        lua_pushboolean(L, false);
    }
    return 1;
}

// AOB Scan
// Helper: Parse pattern like "AA BB ?? DD" -> {0xAA, 0xBB, -1, 0xDD}
static std::vector<int> ParsePattern(const char* pattern) {
    std::vector<int> bytes;
    const char* start = pattern;
    const char* end = pattern + strlen(pattern);

    for (const char* current = start; current < end; ++current) {
        if (*current == '?') {
            bytes.push_back(-1);
            if (*(current + 1) == '?') current++;
        } else if (isxdigit(*current)) { // Requires <cctype>
             char* endptr;
             long val = strtol(current, &endptr, 16);
             bytes.push_back((int)val);
             current = endptr - 1;
        }
    }
    return bytes;
}

int LuaEngine::l_GetAOBPointer(lua_State* L) {
    const char* pattern_str = luaL_checkstring(L, 1);
    std::vector<int> pattern = ParsePattern(pattern_str);
    
    if (pattern.empty()) {
        lua_pushnil(L);
        return 1;
    }

    // Scan memory regions
    SYSTEM_INFO sysInfo;
    GetSystemInfo(&sysInfo);
    
    uintptr_t currentAddr = (uintptr_t)sysInfo.lpMinimumApplicationAddress;
    uintptr_t maxAddr = (uintptr_t)sysInfo.lpMaximumApplicationAddress;
    
    while (currentAddr < maxAddr) {
        MEMORY_BASIC_INFORMATION mbi;
        if (VirtualQuery((void*)currentAddr, &mbi, sizeof(mbi)) == 0) break;
        
        if (mbi.State == MEM_COMMIT && 
           (mbi.Protect == PAGE_EXECUTE_READ || 
            mbi.Protect == PAGE_EXECUTE_READWRITE || 
            mbi.Protect == PAGE_READWRITE || 
            mbi.Protect == PAGE_READONLY ||
            mbi.Protect == PAGE_EXECUTE_WRITECOPY ||
            mbi.Protect == PAGE_WRITECOPY)) 
        {
            unsigned char* pStart = (unsigned char*)mbi.BaseAddress;
            size_t size = mbi.RegionSize;
            
            // Naive scan (could be optimized with BMS or SIMD, but sufficient for now)
            // Safety check: Ensure we don't scan if size < pattern
            if (size >= pattern.size()) {
                 // Optimization: Use memchr for the first byte if it's not a wildcard
                 int firstByte = pattern[0];
                 unsigned char* pCurrent = pStart;
                 size_t remainingSize = size;

                 while (remainingSize >= pattern.size()) {
                     if (firstByte != -1) {
                         unsigned char* pFound = (unsigned char*)memchr(pCurrent, firstByte, remainingSize - pattern.size() + 1);
                         if (!pFound) break;
                         
                         size_t offset = pFound - pStart;
                         pCurrent = pFound;
                         remainingSize = size - offset;
                     }

                     // Verify remaining bytes
                     bool match = true;
                     for (size_t j = 0; j < pattern.size(); ++j) {
                         if (pattern[j] != -1 && pattern[j] != pCurrent[j]) {
                             match = false;
                             break;
                         }
                     }

                     if (match) {
                         // printf("[Pyngine] AOB Found at: %p\n", pCurrent);
                         lua_pushinteger(L, (lua_Integer)pCurrent);
                         return 1;
                     }

                     pCurrent++;
                     remainingSize--;
                 }
            }
        }
        currentAddr += mbi.RegionSize;
    }
    
    lua_pushnil(L);
    return 1;
}



// Screen API
int LuaEngine::l_GetScreenWidth(lua_State* L) {
    if (SharedState::g_GameWindow) {
        RECT rect;
        if (GetClientRect(SharedState::g_GameWindow, &rect)) {
            lua_pushinteger(L, rect.right - rect.left);
            return 1;
        }
    }
    lua_pushinteger(L, 1920); // Fallback
    return 1;
}

int LuaEngine::l_GetScreenHeight(lua_State* L) {
    if (SharedState::g_GameWindow) {
        RECT rect;
        if (GetClientRect(SharedState::g_GameWindow, &rect)) {
            lua_pushinteger(L, rect.bottom - rect.top);
            return 1;
        }
    }
    lua_pushinteger(L, 1080); // Fallback
    return 1;
}

// pyngine.reload()
int LuaEngine::l_ReloadScripts(lua_State* L) {
    printf("[Pyngine] Reloading Scripts...\n");
    LoadScripts();
    return 0;
}

// -- Core --

void LuaEngine::Initialize() {
    L = luaL_newstate();
    luaL_openlibs(L);

    luaL_dostring(L, "package.path = package.path .. ';./scripts/?.lua;.\\\\scripts\\\\?.lua'");
    luaL_dostring(L, "package.cpath = package.cpath .. ';./scripts/?.dll;.\\\\scripts\\\\?.dll'");

    // Register 'pyngine' table
    lua_newtable(L);
    lua_pushcfunction(L, l_DrawText); lua_setfield(L, -2, "draw_text");
    lua_pushcfunction(L, l_DrawRect); lua_setfield(L, -2, "draw_rect");
    lua_pushcfunction(L, l_ReadByte); lua_setfield(L, -2, "read_byte");
    lua_pushcfunction(L, l_WriteByte); lua_setfield(L, -2, "write_byte");
    lua_pushcfunction(L, l_ReloadScripts); lua_setfield(L, -2, "reload");

    lua_pushcfunction(L, l_ReadInt); lua_setfield(L, -2, "read_int");
    lua_pushcfunction(L, l_WriteInt); lua_setfield(L, -2, "write_int");
    lua_pushcfunction(L, l_ReadFloat); lua_setfield(L, -2, "read_float");
    lua_pushcfunction(L, l_WriteFloat); lua_setfield(L, -2, "write_float");
    lua_pushcfunction(L, l_ReadDouble); lua_setfield(L, -2, "read_double");
    lua_pushcfunction(L, l_WriteDouble); lua_setfield(L, -2, "write_double");
    lua_pushcfunction(L, l_ReadBool); lua_setfield(L, -2, "read_bool");
    lua_pushcfunction(L, l_WriteBool); lua_setfield(L, -2, "write_bool");
    lua_pushcfunction(L, l_ReadString); lua_setfield(L, -2, "read_string");
    lua_pushcfunction(L, l_WriteString); lua_setfield(L, -2, "write_string");
    lua_pushcfunction(L, l_ReadBytes); lua_setfield(L, -2, "read_bytes");
    lua_pushcfunction(L, l_WriteBytes); lua_setfield(L, -2, "write_bytes");
    lua_pushcfunction(L, l_GetAOBPointer); lua_setfield(L, -2, "get_aob_pointer");
    lua_pushcfunction(L, l_GetScreenWidth); lua_setfield(L, -2, "get_screen_width");
    lua_pushcfunction(L, l_GetScreenHeight); lua_setfield(L, -2, "get_screen_height");

    lua_setglobal(L, "pyngine");

    // Also register globally for ease of use
    lua_register(L, "draw_text", l_DrawText);
    lua_register(L, "draw_rect", l_DrawRect);
    lua_register(L, "read_byte", l_ReadByte);
    lua_register(L, "write_byte", l_WriteByte);
    lua_register(L, "reload_scripts", l_ReloadScripts);
    lua_register(L, "read_int", l_ReadInt);
    lua_register(L, "write_int", l_WriteInt);
    lua_register(L, "read_float", l_ReadFloat);
    lua_register(L, "write_float", l_WriteFloat);
    lua_register(L, "read_double", l_ReadDouble);
    lua_register(L, "write_double", l_WriteDouble);
    lua_register(L, "read_bool", l_ReadBool);
    lua_register(L, "write_bool", l_WriteBool);
    lua_register(L, "read_string", l_ReadString);
    lua_register(L, "write_string", l_WriteString);
    lua_register(L, "read_bytes", l_ReadBytes);
    lua_register(L, "write_bytes", l_WriteBytes);
    lua_register(L, "get_aob_pointer", l_GetAOBPointer);
    lua_register(L, "get_screen_width", l_GetScreenWidth);
    lua_register(L, "get_screen_height", l_GetScreenHeight);

    printf("[Pyngine] Lua Engine Initialized.\n");
    
    char buf[MAX_PATH];
    GetCurrentDirectoryA(MAX_PATH, buf);
    printf("[Pyngine] CWD: %s\n", buf);
    
    LoadScripts();
}

void LuaEngine::LoadScripts() {
    std::lock_guard<std::recursive_mutex> lock(g_LuaMutex);
    namespace fs = std::filesystem;
    std::string scriptPath = "scripts";
    try {
        if (!fs::exists(scriptPath)) fs::create_directory(scriptPath);

        // Clear package.loaded (except standard libs) to force reload of required modules
        const char* clean_loaded = 
            "local keep = {string=true, table=true, math=true, io=true, os=true, "
            "debug=true, coroutine=true, package=true, _G=true, utf8=true, bit32=true}; "
            "for k in pairs(package.loaded) do "
            "   if not keep[k] then package.loaded[k] = nil end "
            "end";
        luaL_dostring(L, clean_loaded);

        for (const auto& entry : fs::recursive_directory_iterator(scriptPath)) {
            if (entry.path().extension() == ".lua") {
                std::string pathStr = entry.path().string();
                printf("[Pyngine] Loading script: %s\n", pathStr.c_str());
                if (luaL_dofile(L, pathStr.c_str()) != LUA_OK) {
                    printf("[Pyngine] Lua Error loading %s: %s\n", pathStr.c_str(), lua_tostring(L, -1));
                    lua_pop(L, 1);
                } else {
                    printf("[Pyngine] Loaded script: %s\n", pathStr.c_str());
                }
            }
        }
    } catch (const std::exception& e) {
        printf("[Pyngine] Filesystem error in LoadScripts: %s\n", e.what());
    }
}

void LuaEngine::OnFrame() {
    if (!L) return;
    std::lock_guard<std::recursive_mutex> lock(g_LuaMutex);
    
    // Call global "OnFrame" if exists
    UpdateControllerState();

    lua_getglobal(L, "OnFrame");
    if (lua_isfunction(L, -1)) {
        if (lua_pcall(L, 0, 0, 0) != LUA_OK) {
            printf("[Pyngine] Lua Error in OnFrame: %s\n", lua_tostring(L, -1));
            lua_pop(L, 1);
        }
    } else {
        lua_pop(L, 1);
    }
}

void LuaEngine::OnKeyPress(int key) {
    if (!L) return;
    std::lock_guard<std::recursive_mutex> lock(g_LuaMutex);

    lua_getglobal(L, "OnKeyPress");
    if (lua_isfunction(L, -1)) {
        lua_pushinteger(L, key);
        if (lua_pcall(L, 1, 0, 0) != LUA_OK) {
            printf("[Pyngine] Lua Error in OnKeyPress: %s\n", lua_tostring(L, -1));
            lua_pop(L, 1);
        }
    } else {
        lua_pop(L, 1);
    }
}

void LuaEngine::Shutdown() {
    if (L) lua_close(L);
    L = nullptr;
}

void LuaEngine::UpdateControllerState() {
    if (!L) return;
    
    XINPUT_STATE packet;
    ZeroMemory(&packet, sizeof(XINPUT_STATE));
    
    DWORD result = XInputGetState(0, &packet);
    if (result == ERROR_SUCCESS) {
        if (!g_ControllerConnected) {
            g_ControllerConnected = true;
            printf("[Pyngine] Controller 0 Connected.\n");
        }
        
        // Detect key presses (edges)
        if (packet.dwPacketNumber != g_LastControllerState.dwPacketNumber) {
            WORD changes = packet.Gamepad.wButtons ^ g_LastControllerState.Gamepad.wButtons;
            WORD pressed = changes & packet.Gamepad.wButtons;
            
            if (pressed) {
               for (int i = 0; i < 16; ++i) {
                   if (pressed & (1 << i)) {
                       OnControllerKeyPress(1 << i);
                   }
               }
            }
            
            // Triggers (0=Left, 1=Right)
            if (packet.Gamepad.bLeftTrigger != g_LastControllerState.Gamepad.bLeftTrigger) {
                OnTriggerPress(0, packet.Gamepad.bLeftTrigger / 255.0f);
            }
            if (packet.Gamepad.bRightTrigger != g_LastControllerState.Gamepad.bRightTrigger) {
                OnTriggerPress(1, packet.Gamepad.bRightTrigger / 255.0f);
            }

            // Joysticks (0=Left, 1=Right)
            // Deadzone should ideally be applied, but raw is fine for now or apply basic deadzone.
            // XINPUT_GAMEPAD_LEFT_THUMB_DEADZONE is 7849
            
            short lx = packet.Gamepad.sThumbLX;
            short ly = packet.Gamepad.sThumbLY;
            if (lx != g_LastControllerState.Gamepad.sThumbLX || ly != g_LastControllerState.Gamepad.sThumbLY) {
                 float nlx = lx / 32767.0f;
                 float nly = ly / 32767.0f;
                 OnJoystickMove(0, nlx, nly);
            }

            short rx = packet.Gamepad.sThumbRX;
            short ry = packet.Gamepad.sThumbRY;
            if (rx != g_LastControllerState.Gamepad.sThumbRX || ry != g_LastControllerState.Gamepad.sThumbRY) {
                 float nrx = rx / 32767.0f;
                 float nry = ry / 32767.0f;
                 OnJoystickMove(1, nrx, nry);
            }
            
            g_LastControllerState = packet;
        }

        // Detect Triggers (Threshold changes or continuous?)
        // Let's report continuous normalized 0.0-1.0 if not 0, or just on change?
        // User asked "OnTriggerPress", implying discrete, but they are analog.
        // We will call it every frame they are non-zero or just pass the value.
        // Let's track last state to only send updates?
        // g_LastControllerState is updated above after buttons check, so we can compare with it BEFORE updating it for triggers?
        // Ah, I updated g_LastControllerState above. I should move that update to end.

        // Wait, I can just use a local 'changes' check. But I already updated g_LastControllerState.
        // I should fix the order or just check against g_LastControllerState before I overwrite it.
        // Actually, the previous block overwrites it: g_LastControllerState = packet;
        // So I need to use the previous state value. But wait, that block assumes `packet` IS the new state.
        
        // Re-implementing UpdateControllerState to be cleaner and handle all inputs.
    } else {
        if (g_ControllerConnected) {
            g_ControllerConnected = false;
            printf("[Pyngine] Controller 0 Disconnected.\n");
            ZeroMemory(&g_LastControllerState, sizeof(XINPUT_STATE));
        }
    }
}

void LuaEngine::OnTriggerPress(int index, float value) {
    std::lock_guard<std::recursive_mutex> lock(g_LuaMutex);
    lua_getglobal(L, "OnTriggerPress");
    if (lua_isfunction(L, -1)) {
        lua_pushinteger(L, index);
        lua_pushnumber(L, value);
        if (lua_pcall(L, 2, 0, 0) != LUA_OK) {
            printf("[Pyngine] Lua Error in OnTriggerPress: %s\n", lua_tostring(L, -1));
            lua_pop(L, 1);
        }
    } else {
        lua_pop(L, 1);
    }
}

void LuaEngine::OnJoystickMove(int index, float x, float y) {
    std::lock_guard<std::recursive_mutex> lock(g_LuaMutex);
    lua_getglobal(L, "OnJoystickMove");
    if (lua_isfunction(L, -1)) {
        lua_pushinteger(L, index);
        lua_pushnumber(L, x);
        lua_pushnumber(L, y);
        if (lua_pcall(L, 3, 0, 0) != LUA_OK) {
            printf("[Pyngine] Lua Error in OnJoystickMove: %s\n", lua_tostring(L, -1));
            lua_pop(L, 1);
        }
    } else {
        lua_pop(L, 1);
    }
}

void LuaEngine::OnControllerKeyPress(int key) {
    std::lock_guard<std::recursive_mutex> lock(g_LuaMutex);

    lua_getglobal(L, "OnControllerKeyPress");
    if (lua_isfunction(L, -1)) {
        lua_pushinteger(L, key);
        if (lua_pcall(L, 1, 0, 0) != LUA_OK) {
            printf("[Pyngine] Lua Error in OnControllerKeyPress: %s\n", lua_tostring(L, -1));
            lua_pop(L, 1);
        }
    } else {
        lua_pop(L, 1);
    }
}
