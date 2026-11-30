#pragma once
#include <windows.h>
#include <stdio.h>
#include <math.h>
#include <vector>
#include <cstdint>

namespace DirectX {

    struct Vertex {
        float x, y, z, w;
        float u, v; // UV coordinates
        float r, g, b, a;
    };

    void Log(const char* fmt, ...);

    // Shared Shader Source
    extern const char* shaderCode;

    // Helper functions
    void CreateConsole();
    void HookVTable(void** ppVTable, int index, void* pDetour, void** ppOriginal);
    void UnhookVTable(void** ppVTable, int index, void* pOriginal);
    void CreateFontAtlas(std::vector<uint8_t>& pixels, int width, int height);

    int AddCircle(Vertex* v, float x, float y, float radius, float ratio, float r, float g, float b, float a);
    int AddFilledCircle(Vertex* v, float x, float y, float radius, float ratio, float r, float g, float b, float a);
    int AddChar(Vertex* v, char c, float x, float y, float size, float ratio, float r, float g, float b, float a);
    int BuildUIMesh(Vertex* v, int maxVerts, float width, float height, bool show_crosshair, int& outTriangleCount);
}
