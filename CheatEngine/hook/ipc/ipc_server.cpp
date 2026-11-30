#include "ipc_server.hpp"
#include <stdio.h>
#include <iostream>
#include <vector>
#include <mutex>

#include "../graphics/d3d11_hook.hpp"
#include "../graphics/d3d12_hook.hpp"
#include "../core/shared_state.hpp"
#include "../engine/lua_engine.hpp"

namespace IPCServer {

    DWORD WINAPI Thread(LPVOID lpReserved) {
        HANDLE hPipe;
        char buffer[512];
        DWORD bytesRead;

        hPipe = CreateNamedPipe(
            "\\\\.\\pipe\\pyngine_hook",
            PIPE_ACCESS_INBOUND,
            PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT,
            1,
            512,
            512,
            0,
            NULL
        );

        if (hPipe == INVALID_HANDLE_VALUE) {
            printf("[IPC] Failed to create pipe: %lu\n", GetLastError());
            return 1;
        }

        while (true) {

            printf("[IPC] Waiting for Python connection...\n");
            BOOL connected = ConnectNamedPipe(hPipe, NULL) ? TRUE : (GetLastError() == ERROR_PIPE_CONNECTED);

            if (connected) {
                printf("[IPC] Python connected!\n");
                while (ReadFile(hPipe, buffer, sizeof(buffer) - 1, &bytesRead, NULL) != FALSE) {
                    buffer[bytesRead] = '\0';
                    
                    char* next_ptr = nullptr;
                    char* line = strtok_s(buffer, "\n", &next_ptr);
                    while (line != nullptr) {
                        if (strlen(line) < 3) {
                            line = strtok_s(nullptr, "\n", &next_ptr);
                            continue;
                        }
                        if (strncmp(line, "RECT:", 5) == 0) {
                            float x1, y1, x2, y2, r, g, b, a;
                            if (sscanf(line + 5, "%f:%f:%f:%f:%f:%f:%f:%f", &x1, &y1, &x2, &y2, &r, &g, &b, &a) == 8) {
                                SharedState::AddRect(x1, y1, x2, y2, r, g, b, a);
                            }
                        }
                        else if (strncmp(line, "RECTF:", 6) == 0) {
                            float x1, y1, x2, y2, r, g, b, a;
                            if (sscanf(line + 6, "%f:%f:%f:%f:%f:%f:%f:%f", &x1, &y1, &x2, &y2, &r, &g, &b, &a) == 8) {
                                SharedState::AddFilledRect(x1, y1, x2, y2, r, g, b, a);
                            }
                        }
                        else if (strncmp(line, "CIRCLE:", 7) == 0) {
                            float x, y, radius, r, g, b, a;
                            if (sscanf(line + 7, "%f:%f:%f:%f:%f:%f:%f", &x, &y, &radius, &r, &g, &b, &a) == 7) {
                                SharedState::AddCircle(x, y, radius, r, g, b, a);
                            }
                        }
                        else if (strncmp(line, "CIRCLEF:", 8) == 0) {
                            float x, y, radius, r, g, b, a;
                            if (sscanf(line + 8, "%f:%f:%f:%f:%f:%f:%f", &x, &y, &radius, &r, &g, &b, &a) == 7) {
                                SharedState::AddFilledCircle(x, y, radius, r, g, b, a);
                            }
                        }
                        else if (strncmp(line, "TEXT:", 5) == 0) {
                            float x, y, size, r, g, b, a;
                            if (sscanf(line + 5, "%f:%f:%f:%f:%f:%f:%f:", &x, &y, &size, &r, &g, &b, &a) == 7) {
                                const char* t = line + 5;
                                int colons = 0;
                                while (*t && colons < 7) { if (*t == ':') colons++; t++; }
                                if (*t) {
                                    SharedState::AddText(x, y, size, t, r, g, b, a);
                                }
                            }
                        }
                        else if (strncmp(line, "CLEAR", 5) == 0) {
                            SharedState::ClearElements();
                        }
                        else if (strncmp(line, "RELOAD", 6) == 0) {
                            LuaEngine::LoadScripts();
                        }
                        else if (strncmp(line, "LUA:", 4) == 0) {
                            const char* code = line + 4;
                            LuaEngine::ExecuteString(code);
                        }
                        else if (strncmp(line, "DOFILE:", 7) == 0) {
                            const char* path = line + 7;
                            LuaEngine::ExecuteFile(path);
                        }
                        
                        line = strtok_s(nullptr, "\n", &next_ptr);
                    }
                }
                printf("[IPC] Python disconnected.\n");
            }
            DisconnectNamedPipe(hPipe);
        }
        CloseHandle(hPipe);
        return 0;
    }
}
