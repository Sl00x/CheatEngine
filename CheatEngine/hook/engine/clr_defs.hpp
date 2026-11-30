#pragma once
#include <windows.h>
#include <unknwn.h>

// GUIDs
static const GUID CLSID_CLRMetaHost = {0x9280188d, 0x0e8e, 0x4867, {0xb3, 0x0c, 0x7f, 0xa8, 0x38, 0x84, 0xe8, 0xde}};
static const GUID IID_ICLRMetaHost  = {0xD332DB9E, 0xB9B3, 0x4125, {0x82, 0x07, 0xA1, 0x48, 0x84, 0xF5, 0x32, 0x16}};
static const GUID IID_ICLRRuntimeInfo = {0xBD39D1D2, 0xBA2F, 0x486a, {0x89, 0xB0, 0xB4, 0xB0, 0xCB, 0x46, 0x68, 0x91}};
static const GUID CLSID_CLRRuntimeHost = {0x90F1A06E, 0x7712, 0x4294, {0x8C, 0xA2, 0x2C, 0x81, 0x57, 0xA8, 0x56, 0xE0}};
static const GUID IID_ICLRRuntimeHost  = {0x90F1A06C, 0x7712, 0x4294, {0x8C, 0xA2, 0x2C, 0x81, 0x57, 0xA8, 0x56, 0xE0}};

// Interfaces

interface ICLRRuntimeHost : public IUnknown {
    virtual HRESULT __stdcall Start() = 0;
    virtual HRESULT __stdcall Stop() = 0;
    virtual HRESULT __stdcall SetHostControl(IUnknown* pHostControl) = 0;
    virtual HRESULT __stdcall GetCLRControl(IUnknown** pCLRControl) = 0;
    virtual HRESULT __stdcall UnloadAppDomain(DWORD dwAppDomainId, BOOL fWaitUntilDone) = 0;
    virtual HRESULT __stdcall ExecuteInAppDomain(DWORD dwAppDomainId, void* pCallback, void* cookie) = 0;
    virtual HRESULT __stdcall GetCurrentAppDomainId(DWORD* pdwAppDomainId) = 0;
    virtual HRESULT __stdcall ExecuteApplication(LPCWSTR pwzAppFullName, DWORD dwManifestPaths, LPCWSTR* ppwzManifestPaths, DWORD dwActivationData, LPCWSTR* ppwzActivationData, int* pReturnValue) = 0;
    virtual HRESULT __stdcall ExecuteInDefaultAppDomain(LPCWSTR pwzAssemblyPath, LPCWSTR pwzTypeName, LPCWSTR pwzMethodName, LPCWSTR pwzArgument, DWORD* pReturnValue) = 0;
};

interface ICLRRuntimeInfo : public IUnknown {
    virtual HRESULT __stdcall GetVersionString(LPWSTR pwzBuffer, DWORD* pcchBuffer) = 0;
    virtual HRESULT __stdcall GetRuntimeDirectory(LPWSTR pwzBuffer, DWORD* pcchBuffer) = 0;
    virtual HRESULT __stdcall IsLoaded(HANDLE hProcess, BOOL* pbLoaded) = 0;
    virtual HRESULT __stdcall LoadErrorString(HRESULT iResourceID, LPWSTR pwzBuffer, DWORD* pcchBuffer, LONG iLocaleID) = 0;
    virtual HRESULT __stdcall LoadLibrary(LPCWSTR pwzDllName, HMODULE* phModule) = 0;
    virtual HRESULT __stdcall GetProcAddress(LPCSTR pszProcName, LPVOID* ppProc) = 0;
    virtual HRESULT __stdcall GetInterface(REFCLSID rclsid, REFIID riid, LPVOID* ppUnk) = 0;
    virtual HRESULT __stdcall IsLoadable(BOOL* pbLoadable) = 0;
    virtual HRESULT __stdcall SetDefaultStartupFlags(DWORD dwStartupFlags, LPCWSTR pwzHostConfigFile) = 0;
    virtual HRESULT __stdcall GetDefaultStartupFlags(DWORD* pdwStartupFlags, LPWSTR pwzHostConfigFile, DWORD* pcchHostConfigFile) = 0;
    virtual HRESULT __stdcall BindAsLegacyV2Runtime() = 0;
    virtual HRESULT __stdcall IsStarted(BOOL* pbStarted, DWORD* pdwStartupFlags) = 0;
};

interface ICLRMetaHost : public IUnknown {
    virtual HRESULT __stdcall GetRuntime(LPCWSTR pwzVersion, REFIID riid, LPVOID* ppRuntime) = 0;
    virtual HRESULT __stdcall GetVersionFromFile(LPCWSTR pwzFilePath, LPWSTR pwzBuffer, DWORD* pcchBuffer) = 0;
    virtual HRESULT __stdcall EnumerateInstalledRuntimes(IUnknown** ppEnumerator) = 0;
    virtual HRESULT __stdcall EnumerateLoadedRuntimes(HANDLE hProcess, IUnknown** ppEnumerator) = 0;
    virtual HRESULT __stdcall RequestRuntimeLoadedNotification(void* pCallbackFunction) = 0;
    virtual HRESULT __stdcall QueryLegacyV2RuntimeBinding(REFIID riid, LPVOID* ppUnk) = 0;
    virtual HRESULT __stdcall ExitProcess(INT32 iExitCode) = 0;
};
