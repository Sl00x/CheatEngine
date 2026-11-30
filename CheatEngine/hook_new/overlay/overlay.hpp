#pragma once
#include <cstdint>

namespace Overlay {
    // Color as 0xAARRGGBB
    using Color = uint32_t;

    class Backend {
    public:
        virtual ~Backend() = default;

        // Set up hooks / external window. Returns true on success.
        // Must be safe to call once. If returns false, IsReady() must stay false
        // and all draw methods must no-op.
        virtual bool Initialize() = 0;

        // Tear down hooks / window. Idempotent.
        virtual void Shutdown() = 0;

        virtual bool IsReady() const = 0;
        virtual const char* Name() const = 0;

        // Drawing primitives. Coordinates are in pixels, origin top-left of target window.
        // These set persistent state -- the overlay re-draws every frame using the current
        // command list. Calling DrawXxx adds an element; ClearAll removes everything.
        virtual void DrawCrosshair(int cx, int cy, int size, Color color) = 0;
        virtual void DrawText(int x, int y, const char* text, Color color) = 0;
        virtual void DrawRect(int x, int y, int w, int h, Color color, bool filled) = 0;
        virtual void ClearAll() = 0;
    };

    // Factories -- defined in each backend's .cpp
    Backend* CreateD3D11();
    Backend* CreateD3D12();
    Backend* CreateGDI();
    Backend* CreateNull();

    // Convenience: build the right backend for a given mode.
    // Returns a heap-allocated Backend; caller owns it. Never returns nullptr (falls back to Null).
    Backend* CreateForMode(int mode_int);  // takes Mode::TargetMode as int to avoid header coupling
}
