#pragma once
#include <string>

namespace Scripting {
    bool Initialize();
    void Shutdown();

    // Load and execute a Lua file. Errors logged via Log.
    bool LoadFile(const std::string& path);

    // Execute a single Lua chunk (a line or multiline string).
    bool ExecuteString(const std::string& code);

    // Reload all scripts under the configured scripts directory.
    // Returns number of files successfully loaded.
    int ReloadAll();

    // Set the scripts directory (default: <exe_dir>/scripts).
    void SetScriptsDir(const std::string& dir);
}
