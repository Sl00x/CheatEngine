#pragma once
#include <windows.h>
#include <cstdint>

namespace Detour {
    bool Unprotect(void* addr, size_t len) {
        DWORD old;
        return VirtualProtect(addr, len, PAGE_EXECUTE_READWRITE, &old);
    }
    
    struct HookContext {
        void* target;
        void* detour;
        void* jump_back;
        uint8_t originalBytes[14];
        size_t rawLen;
    };

    HookContext Create(void* target, void* detour) {
        HookContext ctx = {0};
        ctx.target = target;
        ctx.detour = detour;
        
        ctx.rawLen = 14; 
        if (Unprotect(target, ctx.rawLen)) {
            memcpy(ctx.originalBytes, target, ctx.rawLen);
        }
        
        ctx.jump_back = VirtualAlloc(nullptr, 1024, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
        
    
        if (ctx.jump_back) {
            uint8_t* pTrampoline = (uint8_t*)ctx.jump_back;
            memcpy(pTrampoline, ctx.originalBytes, ctx.rawLen);
            pTrampoline += ctx.rawLen;
            
            *pTrampoline++ = 0xFF; *pTrampoline++ = 0x25;
            *pTrampoline++ = 0x00; *pTrampoline++ = 0x00; *pTrampoline++ = 0x00; *pTrampoline++ = 0x00;
            *(uintptr_t*)pTrampoline = (uintptr_t)((uint8_t*)target + ctx.rawLen);
        }
        
        return ctx;
    }

    void Apply(HookContext& ctx) {
        if (!ctx.target || !ctx.detour) return;
        
        Unprotect(ctx.target, ctx.rawLen);
        uint8_t* pTarget = (uint8_t*)ctx.target;
        
        pTarget[0] = 0xFF; pTarget[1] = 0x25;
        pTarget[2] = 0x00; pTarget[3] = 0x00; pTarget[4] = 0x00; pTarget[5] = 0x00;
        *(uintptr_t*)(pTarget + 6) = (uintptr_t)ctx.detour;
    }
    
    void Remove(HookContext& ctx) {
        if (!ctx.target) return;
        Unprotect(ctx.target, ctx.rawLen);
        memcpy(ctx.target, ctx.originalBytes, ctx.rawLen);
        if (ctx.jump_back) VirtualFree(ctx.jump_back, 0, MEM_RELEASE);
    }
}
