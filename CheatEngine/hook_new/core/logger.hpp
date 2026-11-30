#pragma once
namespace Log {
    void Init(const char* filepath);   // call once at DLL load
    void Info(const char* fmt, ...);
    void Warn(const char* fmt, ...);
    void Error(const char* fmt, ...);
}
