#pragma once
namespace Mode {
    enum class TargetMode {
        Unknown,
        D3D11_Game,
        D3D12_Game,
        Windowed_GUI,    // Has main window, no D3D swapchain detected
        Console,         // No main window
    };

    // Detect target mode. Called from MainThread after a short delay.
    // Heuristic: check loaded modules + EnumWindows for process's main HWND.
    TargetMode Detect();

    const char* Name(TargetMode m);
}
