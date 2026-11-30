#include "direct_x.hpp"
#include <stdio.h>
#include <stdarg.h> // For va_list
#include <math.h>
#include <cstdint>
#include <mutex> // Added for lock_guard
#include "../core/shared_state.hpp" // Added for SharedState

namespace DirectX {

    void Log(const char* fmt, ...) {
        FILE* f;
        if (fopen_s(&f, "pyngine_log.txt", "a") == 0) {
            va_list args;
            va_start(args, fmt);
            vfprintf(f, fmt, args);
            // fprintf(f, "\n"); // Caller handles newline
            va_end(args);
            fclose(f);
        }
    }

    const char* shaderCode = R"(
        struct VS_INPUT {
            float4 pos : POSITION;
            float2 uv  : TEXCOORD;
            float4 col : COLOR;
        };
        struct PS_INPUT {
            float4 pos : SV_POSITION;
            float2 uv  : TEXCOORD;
            float4 col : COLOR;
        };
        PS_INPUT VS_Main(VS_INPUT input) {
            PS_INPUT output;
            output.pos = input.pos;
            output.uv = input.uv;
            output.col = input.col;
            return output;
        }
        Texture2D txFont : register(t0);
        SamplerState samFont : register(s0);

        float4 PS_Main(PS_INPUT input) : SV_TARGET {
            if (input.uv.x < 0) return input.col;
            float alpha = txFont.Sample(samFont, input.uv).r;
            return float4(input.col.rgb, input.col.a * alpha);
        }
    )";

    int AddCircle(Vertex* v, float x, float y, float radius, float ratio, float r, float g, float b, float a) {
        int n = 0;
        const int segments = 32;
        for (int i = 0; i < segments; i++) {
            float theta = 2.0f * 3.1415926f * (float)i / (float)segments;
            float next_theta = 2.0f * 3.1415926f * (float)(i + 1) / (float)segments;
            v[n++] = { x + cosf(theta) * radius / ratio, y + sinf(theta) * radius, 0, 1, -1, -1, r, g, b, a };
            v[n++] = { x + cosf(next_theta) * radius / ratio, y + sinf(next_theta) * radius, 0, 1, -1, -1, r, g, b, a };
            v[n++] = { x, y, 0, 1, -1, -1, r, g, b, a };
        }
        return n;
    }

    int AddFilledCircle(Vertex* v, float x, float y, float radius, float ratio, float r, float g, float b, float a) {
        int n = 0;
        const int segments = 32;
        for (int i = 0; i < segments; i++) {
            float theta = 2.0f * 3.1415926f * (float)i / (float)segments;
            float next_theta = 2.0f * 3.1415926f * (float)(i + 1) / (float)segments;
            v[n++] = { x, y, 0, 1, -1, -1, r, g, b, a }; // Center
            v[n++] = { x + cosf(theta) * radius / ratio, y + sinf(theta) * radius, 0, 1, -1, -1, r, g, b, a };
            v[n++] = { x + cosf(next_theta) * radius / ratio, y + sinf(next_theta) * radius, 0, 1, -1, -1, r, g, b, a };
        }
        return n;
    }

    int AddChar(Vertex* v, char c, float x, float y, float size, float ratio, float r, float g, float b, float a) {
        if (c < 32 || c > 126) c = '?';
        float w = size * 0.7f;
        float h = size * ratio;
        
        int idx = (int)c;
        float u0 = (float)((idx % 16) * 32) / 512.0f;
        float v0 = (float)((idx / 16) * 32) / 512.0f;
        float u1 = u0 + (32.0f / 512.0f);
        float v1 = v0 + (32.0f / 512.0f);

        v[0] = { x,     y,     0, 1, u0, v0, r, g, b, a };
        v[1] = { x + w, y,     0, 1, u1, v0, r, g, b, a };
        v[2] = { x,     y - h, 0, 1, u0, v1, r, g, b, a };
        
        v[3] = { x,     y - h, 0, 1, u0, v1, r, g, b, a };
        v[4] = { x + w, y,     0, 1, u1, v0, r, g, b, a };
        v[5] = { x + w, y - h, 0, 1, u1, v1, r, g, b, a };
        
        return 6;
    }

    void CreateConsole() {
        if (GetConsoleWindow() != NULL) return;
        
        if (AttachConsole(ATTACH_PARENT_PROCESS)) {
            FILE* f;
            freopen_s(&f, "CONOUT$", "w", stdout);
            freopen_s(&f, "CONOUT$", "w", stderr);
            freopen_s(&f, "CONIN$", "r", stdin);
        } else {
            AllocConsole();
            FILE* f;
            freopen_s(&f, "CONOUT$", "w", stdout);
            freopen_s(&f, "CONOUT$", "w", stderr);
            freopen_s(&f, "CONIN$", "r", stdin);
        }
    }

    void HookVTable(void** ppVTable, int index, void* pDetour, void** ppOriginal) {
        DWORD old;
        VirtualProtect(&ppVTable[index], sizeof(void*), PAGE_EXECUTE_READWRITE, &old);
        *ppOriginal = ppVTable[index];
        ppVTable[index] = pDetour;
        VirtualProtect(&ppVTable[index], sizeof(void*), old, &old);
    }

    void UnhookVTable(void** ppVTable, int index, void* pOriginal) {
        DWORD old;
        VirtualProtect(&ppVTable[index], sizeof(void*), PAGE_EXECUTE_READWRITE, &old);
        ppVTable[index] = pOriginal;
        VirtualProtect(&ppVTable[index], sizeof(void*), old, &old);
    }

    void CreateFontAtlas(std::vector<uint8_t>& pixels, int width, int height) {
        HDC hdc = CreateCompatibleDC(NULL);
        BITMAPINFO bmi = {};
        bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
        bmi.bmiHeader.biWidth = width;
        bmi.bmiHeader.biHeight = -height;
        bmi.bmiHeader.biPlanes = 1;
        bmi.bmiHeader.biBitCount = 32;
        bmi.bmiHeader.biCompression = BI_RGB;
        
        void* bits = nullptr;
        HBITMAP hbm = CreateDIBSection(hdc, &bmi, DIB_RGB_COLORS, &bits, NULL, 0);
        SelectObject(hdc, hbm);

        RECT r = { 0, 0, width, height };
        FillRect(hdc, &r, (HBRUSH)GetStockObject(BLACK_BRUSH));

        HFONT hFont = CreateFontA(32, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE, ANSI_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY, DEFAULT_PITCH | FF_DONTCARE, "Consolas");
        SelectObject(hdc, hFont);
        SetTextColor(hdc, RGB(255, 255, 255));
        SetBkMode(hdc, TRANSPARENT);

        for (int i = 32; i < 127; i++) {
            char c = (char)i;
            int x = (i % 16) * 32;
            int y = (i / 16) * 32;
            TextOutA(hdc, x, y, &c, 1);
        }

        uint32_t* src = (uint32_t*)bits;
        for (int i = 0; i < width * height; i++) {
            pixels[i] = (uint8_t)(src[i] & 0xFF);
        }

        DeleteObject(hbm);
        DeleteObject(hFont);
        DeleteDC(hdc);
    }

    int BuildUIMesh(Vertex* v, int maxVerts, float width, float height, bool show_crosshair, int& outTriangleCount) {
        int vc = 0;
        float ratio = width / height;

        // --- Pass 1: Filled Shapes & Text (Triangles) ---
        int triangle_start = 0;
        {
             std::lock_guard<std::mutex> lock(SharedState::g_uiMutex);

             // 1. IPC Elements (Filled)
             for (const auto& el : SharedState::g_uiElements) {
                 if (vc + 128 >= maxVerts) break;
                 
                 if (el.type == UIElementType::FILLED_RECT) {
                     float x1 = el.x1, y1 = el.y1, x2 = el.x2, y2 = el.y2;
                     v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                 }
                 else if (el.type == UIElementType::FILLED_CIRCLE) {
                     vc += AddFilledCircle(v + vc, el.x1, el.y1, el.x2, ratio, el.r, el.g, el.b, el.a);
                 }
                 else if (el.type == UIElementType::TEXT) {
                     float tx = el.x1, ty = el.y1, tsize = el.x2;
                     for (char c : el.text) {
                         if (vc + 6 >= maxVerts) break;
                         vc += AddChar(v + vc, c, tx, ty, tsize, ratio, el.r, el.g, el.b, el.a);
                         tx += tsize * 0.5f;
                     }
                 }
             }

             // 2. Lua Elements (Filled) - Needs Normalization (Pixels -> NDC)
             float invW = 2.0f / width;
             float invH = 2.0f / height;

             for (const auto& el : SharedState::g_luaElements) {
                 if (vc + 128 >= maxVerts) break;
                 
                 if (el.type == UIElementType::FILLED_RECT) {
                     float x1 = el.x1 * invW - 1.0f;
                     float y1 = 1.0f - el.y1 * invH;
                     float x2 = el.x2 * invW - 1.0f;
                     float y2 = 1.0f - el.y2 * invH;
                     
                     v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                 }
                 else if (el.type == UIElementType::FILLED_CIRCLE) {
                     float cx = el.x1 * invW - 1.0f;
                     float cy = 1.0f - el.y1 * invH;
                     float rad = el.x2 * invH; 
                     vc += AddFilledCircle(v + vc, cx, cy, rad, ratio, el.r, el.g, el.b, el.a);
                 }
                 else if (el.type == UIElementType::TEXT) {
                     float tx = el.x1 * invW - 1.0f;
                     float ty = 1.0f - el.y1 * invH;
                     float tsize = el.x2 * invH;
                     
                     for (char c : el.text) {
                         if (vc + 6 >= maxVerts) break;
                         vc += AddChar(v + vc, c, tx, ty, tsize, ratio, el.r, el.g, el.b, el.a);
                         tx += tsize * 0.5f;
                     }
                 }
             }
        }
        
        outTriangleCount = vc - triangle_start;

        // --- Pass 2: Outlines (Lines) ---
        if (show_crosshair) {
             float sz = 0.05f; 
             v[vc++] = { -sz, 0, 0, 1, -1, -1, 0, 1, 0, 1 }; 
             v[vc++] = { sz, 0, 0, 1,  -1, -1, 0, 1, 0, 1 };
             v[vc++] = { 0, -sz * ratio, 0, 1, -1, -1, 0, 1, 0, 1 }; 
             v[vc++] = { 0, sz * ratio, 0, 1,  -1, -1, 0, 1, 0, 1 };
        }

        {
             std::lock_guard<std::mutex> lock(SharedState::g_uiMutex);
             
             // 1. IPC Elements (Outlines)
             for (const auto& el : SharedState::g_uiElements) {
                 if (vc + 64 >= maxVerts) break;

                 if (el.type == UIElementType::RECT) {
                     float x1 = el.x1, y1 = el.y1, x2 = el.x2, y2 = el.y2;
                     v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                 }
                 else if (el.type == UIElementType::CIRCLE) {
                     vc += AddCircle(v + vc, el.x1, el.y1, el.x2, ratio, el.r, el.g, el.b, el.a);
                 }
             }
             
             float invW = 2.0f / width;
             float invH = 2.0f / height;

             // 2. Lua Elements (Outlines)
             for (const auto& el : SharedState::g_luaElements) {
                 if (vc + 64 >= maxVerts) break;

                 if (el.type == UIElementType::RECT) {
                     float x1 = el.x1 * invW - 1.0f;
                     float y1 = 1.0f - el.y1 * invH;
                     float x2 = el.x2 * invW - 1.0f;
                     float y2 = 1.0f - el.y2 * invH;
                     
                     v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                     v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                 }
                 else if (el.type == UIElementType::CIRCLE) {
                     float cx = el.x1 * invW - 1.0f;
                     float cy = 1.0f - el.y1 * invH;
                     float rad = el.x2 * invH;
                     vc += AddCircle(v + vc, cx, cy, rad, ratio, el.r, el.g, el.b, el.a);
                 }
             }
        }
        
        return vc;
    }

}
