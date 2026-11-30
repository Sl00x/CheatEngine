#pragma once
#include "overlay.hpp"

namespace Overlay {
    // Null backend: a no-op implementation used as a safe fallback whenever
    // a real backend cannot be constructed (e.g. console processes, or when
    // a graphics-API hook fails to attach). All draw calls are silently
    // discarded; IsReady() always returns true after Initialize().
    class NullBackend : public Backend {
    public:
        bool Initialize() override;
        void Shutdown() override;
        bool IsReady() const override;
        const char* Name() const override;

        void DrawCrosshair(int cx, int cy, int size, Color color) override;
        void DrawText(int x, int y, const char* text, Color color) override;
        void DrawRect(int x, int y, int w, int h, Color color, bool filled) override;
        void ClearAll() override;

    private:
        bool ready_ = false;
    };
}
