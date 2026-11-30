#include <windows.h>
#include "clr_defs.hpp"
#include <comdef.h>

namespace CSharpEngine {
    void Initialize();
    void Shutdown();
    void OnFrame();
    
    void ExecuteString(const char* code);
    void ExecuteFile(const char* path);

    bool CompileCSharp(const char* inputFile, const char* outputFile);
    HRESULT ExecuteInDefaultAppDomain(const wchar_t* dllPath, const wchar_t* typeName, const wchar_t* methodName, const wchar_t* argument, DWORD* pReturnValue);
}
