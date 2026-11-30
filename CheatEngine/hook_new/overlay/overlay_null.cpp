#include "overlay_null.hpp"

namespace Overlay {

bool NullBackend::Initialize() {
    ready_ = true;
    return true;
}

void NullBackend::Shutdown() {
    ready_ = false;
}

bool NullBackend::IsReady() const {
    return ready_;
}

const char* NullBackend::Name() const {
    return "Null";
}

void NullBackend::DrawCrosshair(int, int, int, Color) {
    // intentionally empty
}

void NullBackend::DrawText(int, int, const char*, Color) {
    // intentionally empty
}

void NullBackend::DrawRect(int, int, int, int, Color, bool) {
    // intentionally empty
}

void NullBackend::ClearAll() {
    // intentionally empty
}

Backend* CreateNull() {
    return new NullBackend();
}

// Mirror of Mode::TargetMode used to keep this file free of header coupling.
// Keep these values in lockstep with core/mode.hpp.
//   0 = Unknown
//   1 = D3D11_Game
//   2 = D3D12_Game
//   3 = Windowed_GUI
//   4 = Console
Backend* CreateForMode(int mode_int) {
    Backend* b = nullptr;
    switch (mode_int) {
        case 1: b = CreateD3D11(); break;
        case 2: b = CreateD3D12(); break;
        case 3: b = CreateGDI();   break;
        case 4: b = CreateNull();  break;
        case 0: // Unknown -- fall through to Null
        default: b = CreateNull(); break;
    }
    if (!b) {
        b = CreateNull();
    }
    return b;
}

} // namespace Overlay
