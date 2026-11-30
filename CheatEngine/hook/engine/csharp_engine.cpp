#include "csharp_engine.hpp"
#include <stdio.h>
#include <iostream>
#include <filesystem>
#include <vector>
#include <string>

// Import necessary COM interfaces if they aren't fully available
// MinGW sometimes misses these, but usually metahost.h covers it.

namespace CSharpEngine {
    ICLRMetaHost* pMetaHost = nullptr;
    ICLRRuntimeInfo* pRuntimeInfo = nullptr;
    ICLRRuntimeHost* pClrRuntimeHost = nullptr;
    bool g_bInitialized = false;

    void Initialize() {
        if (g_bInitialized) return;
        
        printf("[Pyngine] Initializing C# CLR...\n");

        HRESULT hr;

        // 1. Load CLRCreateInstance
        // We link -lole32 so this should work? No, CLRCreateInstance is in mscoree.dll
        // We might need to LoadLibrary it dynamically if MinGW doesn't link it correctly.
        
        // HMODULE hMscoree = LoadLibraryA("mscoree.dll");
        // if (!hMscoree) { printf("[Pyngine] Failed to load mscoree.dll\n"); return; }
        // typedef HRESULT (STDAPICALLTYPE *FnCLRCreateInstance)(REFCLSID, REFIID, LPVOID*);
        // FnCLRCreateInstance pCLRCreateInstance = (FnCLRCreateInstance)GetProcAddress(hMscoree, "CLRCreateInstance");

        // Actually, let's try calling it directly assuming proper linking or define it if failed.
        // For safety, let's use the dynamic load approach to avoid linker errors if mscoree.lib is missing.
        
        HMODULE hMscoree = LoadLibraryA("mscoree.dll");
        if (!hMscoree) {
            printf("[Pyngine] Failed to load mscoree.dll\n");
            return;
        }
        
        typedef HRESULT (__stdcall *CLRCreateInstanceFn)(REFCLSID, REFIID, LPVOID*);
        CLRCreateInstanceFn fnCLRCreateInstance = (CLRCreateInstanceFn)GetProcAddress(hMscoree, "CLRCreateInstance");

        if (!fnCLRCreateInstance) {
             printf("[Pyngine] Failed to GetProcAddress CLRCreateInstance\n");
             return;
        }

        // 2. Get ICLRMetaHost
        hr = fnCLRCreateInstance(CLSID_CLRMetaHost, IID_ICLRMetaHost, (LPVOID*)&pMetaHost);
        if (FAILED(hr)) {
            printf("[Pyngine] CLRCreateInstance failed: 0x%lx\n", hr);
            return;
        }

        // 3. Get Runtime (v4.0)
        hr = pMetaHost->GetRuntime(L"v4.0.30319", IID_ICLRRuntimeInfo, (LPVOID*)&pRuntimeInfo);
        if (FAILED(hr)) {
            printf("[Pyngine] GetRuntime v4.0.30319 failed: 0x%lx\n", hr);
            return;
        }

        // check if loadable
        BOOL loadable;
        hr = pRuntimeInfo->IsLoadable(&loadable);
        if (FAILED(hr) || !loadable) {
            printf("[Pyngine] Runtime not loadable.\n");
            return;
        }

        // 4. Get ICLRRuntimeHost
        hr = pRuntimeInfo->GetInterface(CLSID_CLRRuntimeHost, IID_ICLRRuntimeHost, (LPVOID*)&pClrRuntimeHost);
        if (FAILED(hr)) {
            printf("[Pyngine] GetInterface ICLRRuntimeHost failed.\n");
            return;
        }

        // 5. Start
        hr = pClrRuntimeHost->Start();
        if (FAILED(hr)) {
             printf("[Pyngine] CLR Start failed.\n");
             return;
        }

        g_bInitialized = true;
        printf("[Pyngine] C# Configured & Started Success!\n");
    }

    void Shutdown() {
        if (pClrRuntimeHost) {
            pClrRuntimeHost->Stop();
            pClrRuntimeHost->Release();
        }
        if (pRuntimeInfo) pRuntimeInfo->Release();
        if (pMetaHost) pMetaHost->Release();
    }

    void OnFrame() {
        // TODO: Call into managed code specific OnFrame hook?
    }

    HRESULT ExecuteInDefaultAppDomain(const wchar_t* dllPath, const wchar_t* typeName, const wchar_t* methodName, const wchar_t* argument, DWORD* pReturnValue) {
        if (!g_bInitialized || !pClrRuntimeHost) return E_FAIL;
        
        // ExecuteInDefaultAppDomain is the simplest way to run a static int method(string)
        return pClrRuntimeHost->ExecuteInDefaultAppDomain(dllPath, typeName, methodName, argument, pReturnValue);
    }

    bool CompileCSharp(const char* inputFile, const char* outputFile) {
        // Invoke csc.exe
        // csc /target:library /out:outputFile inputFile
        
        // Find csc.exe - usually in Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe
        char sysDir[MAX_PATH];
        GetWindowsDirectoryA(sysDir, MAX_PATH);
        std::string cscPath = std::string(sysDir) + "\\Microsoft.NET\\Framework64\\v4.0.30319\\csc.exe";
        
        namespace fs = std::filesystem;
        if (!fs::exists(cscPath)) {
            printf("[Pyngine] csc.exe not found at %s. Trying local v3.5 is unlikely.\n", cscPath.c_str());
            return false;
        }

        std::string cmd = "\"" + cscPath + "\" /target:library /out:\"" + std::string(outputFile) + "\" \"" + std::string(inputFile) + "\" > csc_log.txt";
        
        printf("[Pyngine] Compiling: %s\n", cmd.c_str());
        int ret = system(cmd.c_str());
        
        if (ret != 0) {
            printf("[Pyngine] C# Compilation Failed! See csc_log.txt\n");
            // Dump log
             FILE* f = fopen("csc_log.txt", "r");
             if (f) {
                 char buf[1024];
                 while (fgets(buf, 1024, f)) {
                     printf("%s", buf);
                 }
                 fclose(f);
             }
            return false;
        }
        return true;
    }

    void ExecuteFile(const char* filepath) {
        if (!g_bInitialized) return;
        
        namespace fs = std::filesystem;
        if (!fs::exists(filepath)) {
            printf("[Pyngine] C# File not found: %s\n", filepath);
            return;
        }

        // 1. Compile
        std::string outFile = std::string(filepath) + ".dll";
        if (!CompileCSharp(filepath, outFile.c_str())) return;
        
        // 2. Load
        // To call it, we need to know the Class and Method naming convention.
        // We will assume a convention "Pyngine.Script" class and "Main" static method.
        
        wchar_t wDllPath[MAX_PATH];
        MultiByteToWideChar(CP_ACP, 0, fs::absolute(outFile).string().c_str(), -1, wDllPath, MAX_PATH);
        
        DWORD retVal = 0;
        HRESULT hr = ExecuteInDefaultAppDomain(wDllPath, L"Pyngine.Script", L"Main", L"", &retVal);

        if (FAILED(hr)) {
            printf("[Pyngine] Failed to execute C# script. Ensure class 'Pyngine.Script' has 'public static int Main(string arg)'. HR: 0x%lx\n", hr);
        } else {
            printf("[Pyngine] C# Script executed with result: %lu\n", retVal);
        }
    }

    void ExecuteString(const char* code) {
        if (!g_bInitialized) return;

        // Write to temp file
        std::string tempSrc = "temp_script.cs";
        FILE* f = fopen(tempSrc.c_str(), "w");
        if (f) {
            // Write standard imports and structure if the code is just a snippet? 
            // Better to assume full class for now or wrap it.
            // Let's assume the user provides a full class OR we wrap it.
            // For flexibility, let's assume specific wrapper if it doesn't contain "class".
            
            std::string sCode = code;
            if (sCode.find("class") == std::string::npos) {
                 fprintf(f, "using System; namespace Pyngine { public class Script { public static int Main(string arg) { %s; return 0; } } }", code);
            } else {
                fprintf(f, "%s", code);
            }
            fclose(f);
        }
        
        ExecuteFile(tempSrc.c_str());
    }
}
