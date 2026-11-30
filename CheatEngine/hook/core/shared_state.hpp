#pragma once
#include <vector>
#include <string>
#include <mutex>
#include <windows.h> // Added for HWND

enum class UIElementType {
    RECT,
    FILLED_RECT,
    CIRCLE,
    FILLED_CIRCLE,
    TEXT
};

struct UIElement {
    UIElementType type;
    float x1, y1, x2, y2; // RECT/CIRCLE: center/coords, text: pos
    float r, g, b, a;
    std::string text;
};

namespace SharedState {
    extern std::vector<UIElement> g_uiElements;
    extern std::vector<UIElement> g_luaElements;
    extern std::mutex g_uiMutex;
    extern HWND g_GameWindow; // Added g_GameWindow extern

    inline void ClearElements() {
        std::lock_guard<std::mutex> lock(g_uiMutex);
        g_uiElements.clear();
    }

    inline void AddRect(float x1, float y1, float x2, float y2, float r, float g, float b, float a) {
        std::lock_guard<std::mutex> lock(g_uiMutex);
        g_uiElements.push_back({ UIElementType::RECT, x1, y1, x2, y2, r, g, b, a, "" });
    }

    inline void AddFilledRect(float x1, float y1, float x2, float y2, float r, float g, float b, float a) {
        std::lock_guard<std::mutex> lock(g_uiMutex);
        g_uiElements.push_back({ UIElementType::FILLED_RECT, x1, y1, x2, y2, r, g, b, a, "" });
    }

    inline void AddCircle(float x, float y, float radius, float r, float g, float b, float a) {
        std::lock_guard<std::mutex> lock(g_uiMutex);
        g_uiElements.push_back({ UIElementType::CIRCLE, x, y, radius, 0, r, g, b, a, "" });
    }

    inline void AddFilledCircle(float x, float y, float radius, float r, float g, float b, float a) {
        std::lock_guard<std::mutex> lock(g_uiMutex);
        g_uiElements.push_back({ UIElementType::FILLED_CIRCLE, x, y, radius, 0, r, g, b, a, "" });
    }

    inline void AddText(float x, float y, float size, const std::string& text, float r, float g, float b, float a) {
        std::lock_guard<std::mutex> lock(g_uiMutex);
        g_uiElements.push_back({ UIElementType::TEXT, x, y, size, 0, r, g, b, a, text });
    }

    inline void ClearLuaElements() {
        std::lock_guard<std::mutex> lock(g_uiMutex);
        g_luaElements.clear();
    }

    inline void AddLuaRect(float x1, float y1, float x2, float y2, float r, float g, float b, float a, bool filled) {
        std::lock_guard<std::mutex> lock(g_uiMutex);
        g_luaElements.push_back({ filled ? UIElementType::FILLED_RECT : UIElementType::RECT, x1, y1, x2, y2, r, g, b, a, "" });
    }

    inline void AddLuaText(float x, float y, float size, const std::string& text, float r, float g, float b, float a) {
        std::lock_guard<std::mutex> lock(g_uiMutex);
        g_luaElements.push_back({ UIElementType::TEXT, x, y, size, 0, r, g, b, a, text });
    }
}
