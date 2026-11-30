#include "library_load.hpp"
#include <filesystem>
#include <iostream>

namespace LibraryLoad {
    void LoadLibraries() {
        SetDllDirectory("scripts");
        
        namespace fs = std::filesystem;
        std::string scriptPath = "scripts";
        
        try {
            if (!fs::exists(scriptPath)) fs::create_directory(scriptPath);

            for (const auto& entry : fs::recursive_directory_iterator(scriptPath)) {
                if (entry.path().extension() == ".dll") {
                    std::string pathStr = entry.path().string();
                    std::string stem = entry.path().stem().string();
                    
                    printf("[Pyngine] Found DLL: %s\n", pathStr.c_str());
                    
                    HMODULE hMod = LoadLibraryA(pathStr.c_str());
                    if (hMod) {
                        printf("[Pyngine] Loaded Library: %s\n", stem.c_str());
                    } else {
                        printf("[Pyngine] Failed to load library: %s (Error: %lu)\n", stem.c_str(), GetLastError());
                    }
                }
            }
        } catch (const std::exception& e) {
            printf("[Pyngine] Filesystem error in LibraryLoad: %s\n", e.what());
        }
    }
}
