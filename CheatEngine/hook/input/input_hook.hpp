#pragma once
#include <windows.h>
#include <iostream>
#include "../engine/lua_engine.hpp"
#include "../core/shared_state.hpp"

namespace InputHook {
    inline WNDPROC oWndProc = nullptr;


    inline LRESULT CALLBACK hkWndProc(HWND hWnd, UINT uMsg, WPARAM wParam, LPARAM lParam) {
        if (uMsg == WM_KEYDOWN) {
            // Global Hotkey: F9 to Reload Scripts
            if (wParam == VK_F9) {
                printf("[Pyngine] F9 Pressed - Reloading Scripts...\n");
                LuaEngine::LoadScripts();
            }

            // Pass key to Lua
            // wParam is the Virtual Key Code
            LuaEngine::OnKeyPress((int)wParam);
        }
        
        return CallWindowProc(oWndProc, hWnd, uMsg, wParam, lParam);
    }

    inline void Initialize(HWND hWnd) {
        if (SharedState::g_GameWindow == hWnd) return; // Already hooked this window
        
        SharedState::g_GameWindow = hWnd;
        if (SharedState::g_GameWindow) {
            printf("[Pyngine] Hooking Window: %p\n", SharedState::g_GameWindow);
            
            // 2. Hook WndProc
            oWndProc = (WNDPROC)SetWindowLongPtr(SharedState::g_GameWindow, GWLP_WNDPROC, (LONG_PTR)hkWndProc);
            if (oWndProc) {
                printf("[Pyngine] Input Hook Installed.\n");
            } else {
                printf("[Pyngine] Failed to hook WndProc: %lu\n", GetLastError());
            }
        } else {
            printf("[Pyngine] Invalid Window Handle passed to Input Hook.\n");
        }
    }
}
