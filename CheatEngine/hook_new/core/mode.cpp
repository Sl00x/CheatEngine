#include "mode.hpp"

#include <windows.h>

namespace {
    struct WindowSearch {
        DWORD pid;
        bool  found;
    };

    BOOL CALLBACK EnumWndProc(HWND hwnd, LPARAM lparam) {
        WindowSearch* s = reinterpret_cast<WindowSearch*>(lparam);
        DWORD wnd_pid = 0;
        GetWindowThreadProcessId(hwnd, &wnd_pid);
        if (wnd_pid == s->pid) {
            // We require the window to be visible-ish; some processes spawn hidden
            // helper windows we don't want to treat as a GUI surface.
            if (IsWindowVisible(hwnd) || GetWindow(hwnd, GW_OWNER) == nullptr) {
                s->found = true;
                return FALSE;
            }
        }
        return TRUE;
    }
}

namespace Mode {

// NOTE: A process can load d3d11.dll (or d3d12.dll) without ever creating a
// swapchain (e.g. some Electron apps that only bring in the loader for
// software-rendered fallbacks). We use the simple presence heuristic for now;
// the overlay backend is expected to fail gracefully (CreateForMode falls
// back to the Null backend) if no swapchain is ever produced.
TargetMode Detect() {
    HMODULE hD3D12 = GetModuleHandleW(L"d3d12.dll");
    HMODULE hD3D11 = GetModuleHandleW(L"d3d11.dll");

    if (hD3D12) {
        return TargetMode::D3D12_Game;
    }
    if (hD3D11) {
        return TargetMode::D3D11_Game;
    }

    WindowSearch s = { GetCurrentProcessId(), false };
    EnumWindows(EnumWndProc, reinterpret_cast<LPARAM>(&s));
    if (s.found) {
        return TargetMode::Windowed_GUI;
    }
    return TargetMode::Console;
}

const char* Name(TargetMode m) {
    switch (m) {
        case TargetMode::Unknown:      return "Unknown";
        case TargetMode::D3D11_Game:   return "D3D11_Game";
        case TargetMode::D3D12_Game:   return "D3D12_Game";
        case TargetMode::Windowed_GUI: return "Windowed_GUI";
        case TargetMode::Console:      return "Console";
    }
    return "Unknown";
}

} // namespace Mode
