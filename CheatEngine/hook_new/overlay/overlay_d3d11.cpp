// overlay_d3d11.cpp -- D3D11 backend for the Cheat Engine overlay.
//
// Hooks IDXGISwapChain::Present via VTable swap (the "dummy device" trick),
// captures the game's D3D11 device / context / swap chain on the first frame,
// builds a Direct2D render target on top of the swap chain's DXGI surface,
// and renders an internal list of overlay primitives (crosshair / rect / text)
// every frame.
//
// Threading: drawing primitives are appended from the IPC thread; the Present
// hook fires on the game's render thread. A std::mutex guards the command list.
// We copy the list to a local under-lock and render unlocked, so the hook never
// blocks the IPC thread for any longer than a vector copy.
//
// Defensive: any D3D failure during Initialize or first Present is logged via
// Log::Error and the hook silently falls through to the original Present.

#include <windows.h>
// <windows.h> with UNICODE defined turns `DrawText` into a macro for `DrawTextW`,
// which collides with our virtual `Overlay::Backend::DrawText(...)`. Kill the
// macro before pulling in our interface header. We call ID2D1RenderTarget's
// text routine via its actual mangled name `DrawTextW` directly, so we don't
// need the macro alias anywhere in this file.
#ifdef DrawText
#  undef DrawText
#endif

#include "overlay.hpp"
#include "../core/logger.hpp"
#include "../core/simple_detour.hpp"

#include <d3d11.h>
#include <dxgi.h>
#include <d2d1.h>
#include <dwrite.h>

#include <atomic>
#include <mutex>
#include <string>
#include <vector>
#include <cstdint>
#include <cstring>

#pragma comment(lib, "d3d11.lib")
#pragma comment(lib, "dxgi.lib")
#pragma comment(lib, "d2d1.lib")
#pragma comment(lib, "dwrite.lib")

namespace {

// ----------------------------------------------------------------------------
// Function pointer typedefs / vtable indices.
// ----------------------------------------------------------------------------
using PresentFn = HRESULT(__stdcall*)(IDXGISwapChain*, UINT, UINT);
constexpr unsigned kSwapChainPresentIndex = 8; // IDXGISwapChain vtable slot for Present.

// ----------------------------------------------------------------------------
// Overlay command record.
// ----------------------------------------------------------------------------
enum class CmdKind : uint8_t { Crosshair, Text, Rect };

struct Cmd {
    CmdKind     kind;
    int         a, b, c, d;     // crosshair: (cx,cy,size,_); rect: (x,y,w,h); text: (x,y,_,_)
    uint32_t    color;          // 0xAARRGGBB
    bool        filled;         // rect only
    std::string text;           // text only
};

// ----------------------------------------------------------------------------
// Forward decl so the static trampoline below can reach the active instance.
// ----------------------------------------------------------------------------
class D3D11Backend;
std::atomic<D3D11Backend*> g_active_backend{nullptr};

// ----------------------------------------------------------------------------
// The backend class.
// ----------------------------------------------------------------------------
class D3D11Backend : public Overlay::Backend {
public:
    D3D11Backend() = default;
    ~D3D11Backend() override { Shutdown(); }

    bool Initialize() override;
    void Shutdown() override;
    bool IsReady() const override { return ready_.load(std::memory_order_acquire); }
    const char* Name() const override { return "D3D11"; }

    void DrawCrosshair(int cx, int cy, int size, Overlay::Color color) override;
    void DrawText(int x, int y, const char* text, Overlay::Color color) override;
    void DrawRect(int x, int y, int w, int h, Overlay::Color color, bool filled) override;
    void ClearAll() override;

    // Called from the C-style Present trampoline.
    HRESULT OnPresent(IDXGISwapChain* swap, UINT sync, UINT flags);

private:
    bool LocateAndHookPresent();
    void EnsureFrameResources(IDXGISwapChain* swap);
    void ReleaseFrameResources();
    void RenderFrame(IDXGISwapChain* swap);

    // ------------------------------------------------------------------ state
    std::atomic<bool>     ready_{false};
    std::atomic<bool>     initialized_{false};

    PresentFn             original_present_{nullptr}; // trampoline back to game Present
    void*                 hooked_target_{nullptr};    // address of IDXGISwapChain::Present
    uint8_t               saved_bytes_[14]{};         // original prologue, for unhook
    bool                  saved_bytes_valid_{false};
    void*                 jump_back_alloc_{nullptr};  // owned VirtualAlloc backing original_present_

    // Cached on first Present.
    ID3D11Device*         device_{nullptr};
    ID3D11DeviceContext*  context_{nullptr};

    // D2D/DWrite for actual rendering.
    ID2D1Factory*         d2d_factory_{nullptr};
    IDWriteFactory*       dwrite_factory_{nullptr};
    IDWriteTextFormat*    text_format_{nullptr};
    ID2D1RenderTarget*    d2d_rt_{nullptr};
    UINT                  rt_width_{0};
    UINT                  rt_height_{0};

    bool                  text_supported_{false};
    bool                  first_present_attempted_{false};

    // Command list shared between IPC and render threads.
    std::mutex            cmds_mutex_;
    std::vector<Cmd>      cmds_;
};

// ----------------------------------------------------------------------------
// The C-style detour the swap chain vtable now jumps to. Forwards to the
// installed backend, or falls back to a plain Present if (somehow) none.
// ----------------------------------------------------------------------------
HRESULT __stdcall HookedPresent(IDXGISwapChain* swap, UINT sync, UINT flags) {
    D3D11Backend* backend = g_active_backend.load(std::memory_order_acquire);
    if (backend) {
        return backend->OnPresent(swap, sync, flags);
    }
    return swap ? swap->Present(sync, flags) : E_POINTER;
}

// ============================================================================
// Initialize: dummy-device trick + Present hook install.
// ============================================================================
bool D3D11Backend::Initialize() {
    if (initialized_.load(std::memory_order_acquire)) {
        return true;
    }

    if (!LocateAndHookPresent()) {
        Log::Error("D3D11: failed to locate / hook IDXGISwapChain::Present");
        return false;
    }

    g_active_backend.store(this, std::memory_order_release);
    initialized_.store(true, std::memory_order_release);
    ready_.store(true, std::memory_order_release);
    Log::Info("D3D11: backend initialized, Present hooked");
    return true;
}

bool D3D11Backend::LocateAndHookPresent() {
    // Register a tiny WNDCLASS so we can get an HWND for the dummy swap chain.
    // The build defines UNICODE, so the bare WNDCLASSEX/RegisterClassEx macros
    // expand to the W variants -- we use the A variants explicitly to keep the
    // strings narrow and avoid silent conversion bugs.
    WNDCLASSEXA wc = {};
    wc.cbSize        = sizeof(wc);
    wc.lpfnWndProc   = DefWindowProcA;
    wc.hInstance     = GetModuleHandleA(nullptr);
    wc.lpszClassName = "CheatEngineD3D11Dummy";
    RegisterClassExA(&wc); // ignore ERROR_CLASS_ALREADY_EXISTS

    HWND hwnd = CreateWindowExA(0, wc.lpszClassName, "dummy",
                                WS_OVERLAPPEDWINDOW, 0, 0, 100, 100,
                                nullptr, nullptr, wc.hInstance, nullptr);
    if (!hwnd) {
        Log::Error("D3D11: CreateWindowExA failed (err=%lu)", GetLastError());
        UnregisterClassA(wc.lpszClassName, wc.hInstance);
        return false;
    }

    DXGI_SWAP_CHAIN_DESC scd = {};
    scd.BufferCount       = 1;
    scd.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    scd.BufferUsage       = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    scd.OutputWindow      = hwnd;
    scd.SampleDesc.Count  = 1;
    scd.Windowed          = TRUE;
    scd.SwapEffect        = DXGI_SWAP_EFFECT_DISCARD;

    const D3D_FEATURE_LEVEL feature_levels[] = {
        D3D_FEATURE_LEVEL_11_0, D3D_FEATURE_LEVEL_10_1
    };
    D3D_FEATURE_LEVEL got_level;

    IDXGISwapChain*      dummy_swap    = nullptr;
    ID3D11Device*        dummy_device  = nullptr;
    ID3D11DeviceContext* dummy_context = nullptr;

    HRESULT hr = D3D11CreateDeviceAndSwapChain(
        nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0,
        feature_levels, ARRAYSIZE(feature_levels), D3D11_SDK_VERSION,
        &scd, &dummy_swap, &dummy_device, &got_level, &dummy_context);

    if (FAILED(hr)) {
        Log::Error("D3D11: D3D11CreateDeviceAndSwapChain failed hr=0x%08lX", (long)hr);
        DestroyWindow(hwnd);
        UnregisterClassA(wc.lpszClassName, wc.hInstance);
        return false;
    }

    // Pull the swap chain vtable and pluck Present out of slot 8.
    void** swap_vtable = *reinterpret_cast<void***>(dummy_swap);
    void* present_addr = swap_vtable[kSwapChainPresentIndex];

    Detour::HookContext ctx = Detour::Create(present_addr, (void*)&HookedPresent);
    if (!ctx.jump_back) {
        Log::Error("D3D11: VirtualAlloc for trampoline failed");
        dummy_context->Release();
        dummy_device->Release();
        dummy_swap->Release();
        DestroyWindow(hwnd);
        UnregisterClassA(wc.lpszClassName, wc.hInstance);
        return false;
    }

    // ctx.jump_back is [original 14 prologue bytes][jmp back to target+14],
    // i.e. a synthesized "call the real Present" thunk. Stash it as our
    // forward path.
    original_present_ = reinterpret_cast<PresentFn>(ctx.jump_back);
    jump_back_alloc_  = ctx.jump_back;
    hooked_target_    = present_addr;
    std::memcpy(saved_bytes_, ctx.originalBytes, sizeof(saved_bytes_));
    saved_bytes_valid_ = true;

    Detour::Apply(ctx);

    // Clean up the dummy objects -- the patched function memory lives on.
    dummy_context->Release();
    dummy_device->Release();
    dummy_swap->Release();
    DestroyWindow(hwnd);
    UnregisterClassA(wc.lpszClassName, wc.hInstance);
    return true;
}

// ============================================================================
// Shutdown.
// ============================================================================
void D3D11Backend::Shutdown() {
    if (!initialized_.exchange(false)) {
        return;
    }
    ready_.store(false, std::memory_order_release);
    g_active_backend.store(nullptr, std::memory_order_release);

    // Restore the original 14 bytes of Present so we stop receiving calls.
    if (hooked_target_ && saved_bytes_valid_) {
        DWORD old_prot = 0;
        if (VirtualProtect(hooked_target_, sizeof(saved_bytes_), PAGE_EXECUTE_READWRITE, &old_prot)) {
            std::memcpy(hooked_target_, saved_bytes_, sizeof(saved_bytes_));
            VirtualProtect(hooked_target_, sizeof(saved_bytes_), old_prot, &old_prot);
        }
    }
    hooked_target_     = nullptr;
    saved_bytes_valid_ = false;
    original_present_  = nullptr;

    // NOTE: we intentionally do NOT VirtualFree(jump_back_alloc_) immediately --
    // a different thread could still be executing inside it. Leak ~1 KiB.
    jump_back_alloc_   = nullptr;

    ReleaseFrameResources();

    if (dwrite_factory_) { dwrite_factory_->Release(); dwrite_factory_ = nullptr; }
    if (d2d_factory_)    { d2d_factory_->Release();    d2d_factory_    = nullptr; }

    {
        std::lock_guard<std::mutex> lock(cmds_mutex_);
        cmds_.clear();
    }
    Log::Info("D3D11: backend shut down");
}

void D3D11Backend::ReleaseFrameResources() {
    if (text_format_) { text_format_->Release(); text_format_ = nullptr; }
    if (d2d_rt_)      { d2d_rt_->Release();      d2d_rt_      = nullptr; }
    if (context_)     { context_->Release();     context_     = nullptr; }
    if (device_)      { device_->Release();      device_      = nullptr; }
    rt_width_ = rt_height_ = 0;
    text_supported_ = false;
}

// ============================================================================
// Drawing API -- IPC thread side. Append to vector under lock.
// ============================================================================
void D3D11Backend::DrawCrosshair(int cx, int cy, int size, Overlay::Color color) {
    if (!IsReady()) return;
    Cmd c{};
    c.kind = CmdKind::Crosshair;
    c.a = cx; c.b = cy; c.c = size; c.d = 0;
    c.color = color;
    std::lock_guard<std::mutex> lock(cmds_mutex_);
    cmds_.push_back(std::move(c));
}

void D3D11Backend::DrawText(int x, int y, const char* text, Overlay::Color color) {
    if (!IsReady()) return;
    if (!text) text = "";
    Cmd c{};
    c.kind = CmdKind::Text;
    c.a = x; c.b = y; c.c = 0; c.d = 0;
    c.color = color;
    c.text  = text;
    std::lock_guard<std::mutex> lock(cmds_mutex_);
    cmds_.push_back(std::move(c));
}

void D3D11Backend::DrawRect(int x, int y, int w, int h, Overlay::Color color, bool filled) {
    if (!IsReady()) return;
    Cmd c{};
    c.kind = CmdKind::Rect;
    c.a = x; c.b = y; c.c = w; c.d = h;
    c.color = color;
    c.filled = filled;
    std::lock_guard<std::mutex> lock(cmds_mutex_);
    cmds_.push_back(std::move(c));
}

void D3D11Backend::ClearAll() {
    std::lock_guard<std::mutex> lock(cmds_mutex_);
    cmds_.clear();
}

// ============================================================================
// Frame resources -- created on first Present, recreated on resize / loss.
// ============================================================================
void D3D11Backend::EnsureFrameResources(IDXGISwapChain* swap) {
    if (!swap) return;

    DXGI_SWAP_CHAIN_DESC desc = {};
    if (FAILED(swap->GetDesc(&desc))) return;

    // Capture device/context on first call.
    if (!device_) {
        HRESULT hr = swap->GetDevice(__uuidof(ID3D11Device), reinterpret_cast<void**>(&device_));
        if (FAILED(hr) || !device_) {
            if (!first_present_attempted_) {
                Log::Error("D3D11: swap->GetDevice(ID3D11Device) failed hr=0x%08lX -- not a D3D11 swap chain?", (long)hr);
                first_present_attempted_ = true;
            }
            return;
        }
        device_->GetImmediateContext(&context_);
        Log::Info("D3D11: captured device=%p context=%p on first Present", device_, context_);
    }

    // Create D2D / DWrite factories once.
    if (!d2d_factory_) {
        HRESULT hr = D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED,
                                       __uuidof(ID2D1Factory),
                                       reinterpret_cast<void**>(&d2d_factory_));
        if (FAILED(hr) || !d2d_factory_) {
            if (!first_present_attempted_) {
                Log::Error("D3D11: D2D1CreateFactory failed hr=0x%08lX", (long)hr);
                first_present_attempted_ = true;
            }
            return;
        }
    }
    if (!dwrite_factory_) {
        HRESULT hr = DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED,
                                         __uuidof(IDWriteFactory),
                                         reinterpret_cast<IUnknown**>(&dwrite_factory_));
        if (FAILED(hr)) {
            Log::Warn("D3D11: DWriteCreateFactory failed hr=0x%08lX -- text disabled", (long)hr);
            dwrite_factory_ = nullptr;
        }
    }
    if (dwrite_factory_ && !text_format_) {
        HRESULT hr = dwrite_factory_->CreateTextFormat(
            L"Consolas", nullptr,
            DWRITE_FONT_WEIGHT_NORMAL, DWRITE_FONT_STYLE_NORMAL, DWRITE_FONT_STRETCH_NORMAL,
            14.0f, L"en-us", &text_format_);
        if (FAILED(hr)) {
            Log::Warn("D3D11: CreateTextFormat(Consolas) failed hr=0x%08lX -- text disabled", (long)hr);
            text_format_ = nullptr;
        }
        text_supported_ = (text_format_ != nullptr);
    }

    // (Re)create the render target if size changed or we don't have one.
    if (!d2d_rt_ || rt_width_ != desc.BufferDesc.Width || rt_height_ != desc.BufferDesc.Height) {
        if (d2d_rt_) { d2d_rt_->Release(); d2d_rt_ = nullptr; }

        IDXGISurface* dxgi_surface = nullptr;
        HRESULT hr = swap->GetBuffer(0, __uuidof(IDXGISurface), reinterpret_cast<void**>(&dxgi_surface));
        if (FAILED(hr) || !dxgi_surface) {
            if (!first_present_attempted_) {
                Log::Error("D3D11: swap->GetBuffer(IDXGISurface) failed hr=0x%08lX", (long)hr);
                first_present_attempted_ = true;
            }
            return;
        }

        D2D1_RENDER_TARGET_PROPERTIES props = D2D1::RenderTargetProperties(
            D2D1_RENDER_TARGET_TYPE_DEFAULT,
            D2D1::PixelFormat(DXGI_FORMAT_UNKNOWN, D2D1_ALPHA_MODE_PREMULTIPLIED),
            0.0f, 0.0f);

        hr = d2d_factory_->CreateDxgiSurfaceRenderTarget(dxgi_surface, &props, &d2d_rt_);
        dxgi_surface->Release();

        if (FAILED(hr) || !d2d_rt_) {
            if (!first_present_attempted_) {
                Log::Error("D3D11: CreateDxgiSurfaceRenderTarget failed hr=0x%08lX "
                           "(swap chain may lack BGRA / D2D compatibility)", (long)hr);
                first_present_attempted_ = true;
            }
            d2d_rt_ = nullptr;
            return;
        }
        rt_width_  = desc.BufferDesc.Width;
        rt_height_ = desc.BufferDesc.Height;
        Log::Info("D3D11: created D2D render target %ux%u", rt_width_, rt_height_);
    }
    first_present_attempted_ = true;
}

// ============================================================================
// Render: copy command list under lock, then draw with D2D.
// ============================================================================
static inline D2D1_COLOR_F ColorFromARGB(uint32_t argb) {
    float a = ((argb >> 24) & 0xFF) / 255.0f;
    float r = ((argb >> 16) & 0xFF) / 255.0f;
    float g = ((argb >> 8)  & 0xFF) / 255.0f;
    float b = ( argb        & 0xFF) / 255.0f;
    return D2D1::ColorF(r, g, b, a);
}

void D3D11Backend::RenderFrame(IDXGISwapChain* swap) {
    EnsureFrameResources(swap);
    if (!d2d_rt_) return;

    // Snapshot the command list under lock so we don't hold it during drawing.
    std::vector<Cmd> local;
    {
        std::lock_guard<std::mutex> lock(cmds_mutex_);
        local = cmds_;
    }
    if (local.empty()) return;

    d2d_rt_->BeginDraw();

    ID2D1SolidColorBrush* brush = nullptr;
    HRESULT hr = d2d_rt_->CreateSolidColorBrush(D2D1::ColorF(D2D1::ColorF::White), &brush);
    if (FAILED(hr) || !brush) {
        d2d_rt_->EndDraw();
        return;
    }

    for (const auto& cmd : local) {
        brush->SetColor(ColorFromARGB(cmd.color));
        switch (cmd.kind) {
            case CmdKind::Crosshair: {
                float cx = (float)cmd.a, cy = (float)cmd.b, sz = (float)cmd.c;
                d2d_rt_->DrawLine(D2D1::Point2F(cx - sz, cy),
                                  D2D1::Point2F(cx + sz, cy), brush, 1.5f);
                d2d_rt_->DrawLine(D2D1::Point2F(cx, cy - sz),
                                  D2D1::Point2F(cx, cy + sz), brush, 1.5f);
                break;
            }
            case CmdKind::Rect: {
                D2D1_RECT_F r = D2D1::RectF(
                    (float)cmd.a, (float)cmd.b,
                    (float)(cmd.a + cmd.c), (float)(cmd.b + cmd.d));
                if (cmd.filled) {
                    d2d_rt_->FillRectangle(&r, brush);
                } else {
                    d2d_rt_->DrawRectangle(&r, brush, 1.5f);
                }
                break;
            }
            case CmdKind::Text: {
                if (!text_supported_ || !text_format_) break;
                int needed = MultiByteToWideChar(CP_UTF8, 0,
                                                 cmd.text.c_str(), (int)cmd.text.size(),
                                                 nullptr, 0);
                if (needed <= 0) break;
                std::wstring wide;
                wide.resize((size_t)needed);
                MultiByteToWideChar(CP_UTF8, 0,
                                    cmd.text.c_str(), (int)cmd.text.size(),
                                    &wide[0], needed);

                D2D1_RECT_F layout = D2D1::RectF(
                    (float)cmd.a, (float)cmd.b,
                    (float)cmd.a + 4096.0f, (float)cmd.b + 64.0f);
                // ID2D1RenderTarget::DrawText -- because we #undef'd the
                // Windows DrawText macro at the top of this file, this is the
                // actual member name (not the macro-mangled DrawTextW).
                d2d_rt_->DrawText(wide.c_str(), (UINT32)wide.size(),
                                  text_format_, &layout, brush,
                                  D2D1_DRAW_TEXT_OPTIONS_NONE,
                                  DWRITE_MEASURING_MODE_NATURAL);
                break;
            }
        }
    }

    brush->Release();

    HRESULT end_hr = d2d_rt_->EndDraw();
    if (end_hr == D2DERR_RECREATE_TARGET) {
        // Device-lost equivalent: drop and rebuild on the next frame.
        d2d_rt_->Release();
        d2d_rt_ = nullptr;
        rt_width_ = rt_height_ = 0;
    } else if (FAILED(end_hr)) {
        static bool logged_once = false;
        if (!logged_once) {
            Log::Warn("D3D11: ID2D1RenderTarget::EndDraw failed hr=0x%08lX", (long)end_hr);
            logged_once = true;
        }
    }
}

// ============================================================================
// Present hook entry. Must never throw; always forwards to the original.
// ============================================================================
HRESULT D3D11Backend::OnPresent(IDXGISwapChain* swap, UINT sync, UINT flags) {
    if (ready_.load(std::memory_order_acquire) && swap) {
        RenderFrame(swap);
    }
    PresentFn op = original_present_;
    if (op) return op(swap, sync, flags);
    return swap ? swap->Present(sync, flags) : E_POINTER;
}

} // anonymous namespace

namespace Overlay {

Backend* CreateD3D11() {
    return new D3D11Backend();
}

} // namespace Overlay
