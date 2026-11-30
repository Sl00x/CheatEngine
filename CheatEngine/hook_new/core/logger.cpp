#include "logger.hpp"

#include <windows.h>
#include <cstdio>
#include <cstdarg>
#include <cstring>
#include <ctime>
#include <mutex>
#include <string>

namespace {
    std::mutex g_log_mutex;
    std::string g_log_path;
    bool g_initialized = false;

    void WriteLine(const char* level, const char* fmt, va_list args) {
        char body[4096];
        _vsnprintf_s(body, sizeof(body), _TRUNCATE, fmt, args);

        SYSTEMTIME st;
        GetLocalTime(&st);

        char line[4200];
        _snprintf_s(line, sizeof(line), _TRUNCATE,
                    "[%02d:%02d:%02d] [%s] %s\n",
                    st.wHour, st.wMinute, st.wSecond,
                    level, body);

        std::lock_guard<std::mutex> lock(g_log_mutex);
        if (!g_initialized || g_log_path.empty()) {
            // Fall back to OutputDebugString so we don't drop the message.
            OutputDebugStringA(line);
            return;
        }

        FILE* f = nullptr;
        if (fopen_s(&f, g_log_path.c_str(), "a") == 0 && f) {
            fputs(line, f);
            fclose(f);
        } else {
            OutputDebugStringA(line);
        }
    }
}

namespace Log {

void Init(const char* filepath) {
    std::lock_guard<std::mutex> lock(g_log_mutex);
    if (filepath && *filepath) {
        g_log_path = filepath;
    } else {
        g_log_path = "pyngine_log.txt";
    }
    g_initialized = true;

    // Truncate the previous log so each run starts clean.
    FILE* f = nullptr;
    if (fopen_s(&f, g_log_path.c_str(), "w") == 0 && f) {
        fclose(f);
    }
}

void Info(const char* fmt, ...) {
    va_list args;
    va_start(args, fmt);
    WriteLine("INFO", fmt, args);
    va_end(args);
}

void Warn(const char* fmt, ...) {
    va_list args;
    va_start(args, fmt);
    WriteLine("WARN", fmt, args);
    va_end(args);
}

void Error(const char* fmt, ...) {
    va_list args;
    va_start(args, fmt);
    WriteLine("ERROR", fmt, args);
    va_end(args);
}

} // namespace Log
