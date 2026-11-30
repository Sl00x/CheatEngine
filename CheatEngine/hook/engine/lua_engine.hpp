#pragma once
#include <string>
#include <vector>
#include <thread>
#include <mutex>
#include <windows.h>
#include <Xinput.h>

#include "deps/lua.h"
#include "deps/lauxlib.h"
#include "deps/lualib.h"

class LuaEngine {
public:
    static void Initialize();
    static void Shutdown();
    static void OnFrame();
    static void OnKeyPress(int key);
    static void LoadScripts();
    static void ExecuteString(const char* code);
    static void ExecuteFile(const char* filepath);
    
private:
    static lua_State* L;
    static std::recursive_mutex g_LuaMutex;
    
    // Bindings
    static int l_DrawText(lua_State* L);
    static int l_DrawRect(lua_State* L);
    static int l_ReadByte(lua_State* L);
    static int l_WriteByte(lua_State* L);
    static int l_ReloadScripts(lua_State* L);

    // Extended Memory API
    static int l_ReadInt(lua_State* L);
    static int l_WriteInt(lua_State* L);
    static int l_ReadFloat(lua_State* L);
    static int l_WriteFloat(lua_State* L);
    static int l_ReadDouble(lua_State* L);
    static int l_WriteDouble(lua_State* L);
    static int l_ReadBool(lua_State* L);
    static int l_WriteBool(lua_State* L);
    static int l_ReadString(lua_State* L);
    static int l_WriteString(lua_State* L);
    static int l_ReadBytes(lua_State* L);
    static int l_WriteBytes(lua_State* L);
    static int l_GetAOBPointer(lua_State* L);

    // Screen API
    static int l_GetScreenWidth(lua_State* L);
    static int l_GetScreenHeight(lua_State* L);

    // Controller Support
    static void UpdateControllerState();
    static void OnControllerKeyPress(int key);
    static void OnTriggerPress(int index, float value);
    static void OnJoystickMove(int index, float x, float y);


    // Controller State
    static XINPUT_STATE g_LastControllerState;
    static bool g_ControllerConnected;
};

