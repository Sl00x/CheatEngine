#pragma once
extern "C" {
    struct lua_State;
}

namespace Scripting {
    // Called by lua_engine.cpp once Lua is initialized.
    // Registers all C++ -> Lua functions.
    void RegisterBindings(lua_State* L);
}
