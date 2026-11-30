// overlay_d3d12.cpp -- D3D12 overlay backend for hook_new.
//
// Hooks IDXGISwapChain3::Present (vtable slot 8) and ID3D12CommandQueue::
// ExecuteCommandLists (vtable slot 10). The ECL hook is used purely to
// capture the application's direct command queue (it isn't reachable from
// the swap chain). The Present hook lazily allocates rendering resources
// the first time it fires, then submits a tiny command list that draws
// our overlay primitives (filled / outlined rectangles + crosshair lines)
// on top of the back buffer before delegating to the original Present.
//
// Text rendering is intentionally stubbed (logged TODO) -- the D3D12 +
// D2D interop path is significant work that isn't yet justified.
//
// Strict scope: this file is the only thing the agent owns.

#include "overlay.hpp"
#include "../core/logger.hpp"
#include "../core/simple_detour.hpp"

#include <windows.h>
// <windows.h> with UNICODE defined turns `DrawText` into a macro for `DrawTextW`,
// which would silently rename our Overlay::Backend::DrawText override and break
// the vtable. Drop the macro -- we don't use the Win32 DrawText API here anyway.
#ifdef DrawText
#  undef DrawText
#endif
#include <d3d12.h>
#include <dxgi1_4.h>
#include <d3dcompiler.h>

#include <mutex>
#include <vector>
#include <atomic>
#include <cstring>
#include <cstdint>

#pragma comment(lib, "d3d12.lib")
#pragma comment(lib, "dxgi.lib")
#pragma comment(lib, "d3dcompiler.lib")

namespace {

// ---------------------------------------------------------------------------
// Function pointer typedefs for the vtable slots we hook.
// ---------------------------------------------------------------------------
using PresentFn = HRESULT (STDMETHODCALLTYPE*)(IDXGISwapChain3*, UINT, UINT);
using ExecuteCommandListsFn = void (STDMETHODCALLTYPE*)(ID3D12CommandQueue*, UINT, ID3D12CommandList* const*);

// ---------------------------------------------------------------------------
// Single shared instance pointer so the C-style hook trampolines can route
// back into the class. There is only ever one overlay backend per process
// (CreateForMode hands out exactly one), so a single static is safe.
// ---------------------------------------------------------------------------
class D3D12Backend;
static D3D12Backend* g_instance = nullptr;

// The trampolines installed by the detour code call these original pointers.
static PresentFn g_orig_present = nullptr;
static ExecuteCommandListsFn g_orig_execute_cmd_lists = nullptr;

// Constants the rendering loop uses.
constexpr UINT kMaxFramesInFlight = 4;     // matches old-hook upper bound
constexpr UINT kVertexCapacity = 8192;     // per-frame vertex budget

// Minimal vertex format: NDC position (float2) + RGBA (float4).
struct OverlayVertex {
    float x, y;
    float r, g, b, a;
};

// A very small HLSL shader pair compiled at PSO creation time. Position is
// already in NDC space so the vertex shader is a passthrough.
static const char kShaderSource[] =
    "struct VSIn  { float2 pos : POSITION; float4 col : COLOR; };\n"
    "struct VSOut { float4 pos : SV_POSITION; float4 col : COLOR; };\n"
    "VSOut VS_Main(VSIn i) {\n"
    "    VSOut o; o.pos = float4(i.pos, 0.0f, 1.0f); o.col = i.col; return o;\n"
    "}\n"
    "float4 PS_Main(VSOut i) : SV_TARGET { return i.col; }\n";

// ---------------------------------------------------------------------------
// Persisted draw commands. The application thread accumulates these via
// DrawCrosshair/DrawRect; the render thread converts them to vertices each
// frame.
// ---------------------------------------------------------------------------
enum class CmdKind : uint8_t { Crosshair, Rect };

struct DrawCmd {
    CmdKind kind;
    bool    filled;       // rect only
    int     x, y;         // top-left (rect) or center (crosshair)
    int     w, h;         // size (rect) or size/0 (crosshair)
    Overlay::Color color;
};

// ---------------------------------------------------------------------------
// The backend itself.
// ---------------------------------------------------------------------------
class D3D12Backend : public Overlay::Backend {
public:
    D3D12Backend() = default;
    ~D3D12Backend() override { Shutdown(); }

    bool        Initialize() override;
    void        Shutdown() override;
    bool        IsReady() const override { return ready_.load(); }
    const char* Name() const override { return "D3D12"; }

    void DrawCrosshair(int cx, int cy, int size, Overlay::Color color) override;
    void DrawText(int x, int y, const char* text, Overlay::Color color) override;
    void DrawRect(int x, int y, int w, int h, Overlay::Color color, bool filled) override;
    void ClearAll() override;

    // Called from the static trampolines.
    HRESULT OnPresent(IDXGISwapChain3* sc, UINT sync, UINT flags);
    void    OnExecuteCommandLists(ID3D12CommandQueue* q, UINT n, ID3D12CommandList* const* lists);

private:
    bool InstallHooks();
    void EnsureRenderResources(IDXGISwapChain3* sc);
    void ReleaseRenderResources();
    void RenderFrame(IDXGISwapChain3* sc);

    // Convert the persisted DrawCmd vector into an NDC vertex stream. Returns
    // (line_vertex_count, triangle_vertex_count). Triangles come first in the
    // buffer, then lines.
    void BuildVertices(float fb_w, float fb_h,
                       std::vector<OverlayVertex>& tris,
                       std::vector<OverlayVertex>& lines);

private:
    // Hook plumbing.
    Detour::HookContext present_hook_ctx_{};
    Detour::HookContext ecl_hook_ctx_{};
    bool                hooks_installed_ = false;

    // Lifecycle flags.
    std::atomic<bool> ready_{false};
    std::atomic<bool> render_loop_warned_{false};
    std::atomic<bool> text_warned_{false};

    // D3D12 objects captured at runtime.
    std::mutex               gpu_mu_;   // guards everything below
    ID3D12CommandQueue*      cmd_queue_ = nullptr;     // captured via ECL hook
    ID3D12Device*            device_ = nullptr;
    ID3D12RootSignature*     root_sig_ = nullptr;
    ID3D12PipelineState*     pso_tri_ = nullptr;       // triangle list
    ID3D12PipelineState*     pso_line_ = nullptr;      // line list
    ID3D12DescriptorHeap*    rtv_heap_ = nullptr;
    UINT                     rtv_inc_ = 0;
    UINT                     buffer_count_ = 0;
    ID3D12CommandAllocator*  cmd_allocs_[kMaxFramesInFlight] = {};
    ID3D12GraphicsCommandList* cmd_list_ = nullptr;
    ID3D12Resource*          vbuf_ = nullptr;
    D3D12_VERTEX_BUFFER_VIEW vbuf_view_ = {};
    ID3D12Fence*             fence_ = nullptr;
    UINT64                   fence_value_ = 0;
    HANDLE                   fence_event_ = nullptr;
    DXGI_FORMAT              rtv_format_ = DXGI_FORMAT_R8G8B8A8_UNORM;
    bool                     gpu_ready_ = false;       // resources allocated
    bool                     resource_init_failed_ = false;

    // Persisted overlay commands.
    std::mutex            cmd_mu_;
    std::vector<DrawCmd>  cmds_;
};

// ---------------------------------------------------------------------------
// Hook trampolines. These run on the application thread; they delegate to
// the singleton.
// ---------------------------------------------------------------------------
static HRESULT STDMETHODCALLTYPE HookedPresent(IDXGISwapChain3* sc, UINT sync, UINT flags) {
    if (g_instance) {
        return g_instance->OnPresent(sc, sync, flags);
    }
    if (g_orig_present) {
        return g_orig_present(sc, sync, flags);
    }
    return E_FAIL;
}

static void STDMETHODCALLTYPE HookedExecuteCommandLists(ID3D12CommandQueue* q,
                                                        UINT n,
                                                        ID3D12CommandList* const* lists) {
    if (g_instance) {
        g_instance->OnExecuteCommandLists(q, n, lists);
        return;
    }
    if (g_orig_execute_cmd_lists) {
        g_orig_execute_cmd_lists(q, n, lists);
    }
}

// ---------------------------------------------------------------------------
// Helpers for unpacking Overlay::Color (0xAARRGGBB).
// ---------------------------------------------------------------------------
static inline void UnpackColor(Overlay::Color c, float& r, float& g, float& b, float& a) {
    a = ((c >> 24) & 0xFF) / 255.0f;
    r = ((c >> 16) & 0xFF) / 255.0f;
    g = ((c >> 8)  & 0xFF) / 255.0f;
    b = ((c >> 0)  & 0xFF) / 255.0f;
    if (a == 0.0f) a = 1.0f; // be friendly: 0x00RRGGBB still shows up
}

// Pixel-space -> NDC ([-1, 1], y flipped).
static inline void PixelToNdc(float px, float py, float fb_w, float fb_h, float& nx, float& ny) {
    nx = (px / fb_w) * 2.0f - 1.0f;
    ny = 1.0f - (py / fb_h) * 2.0f;
}

// ---------------------------------------------------------------------------
// Initialize: create a dummy device + swap chain + queue purely so we can
// snoop the vtables. Install the hooks; leave actual resource creation to
// the first Present call (we need the real swap chain there).
// ---------------------------------------------------------------------------
bool D3D12Backend::Initialize() {
    if (ready_.load()) return true;

    g_instance = this;

    if (!InstallHooks()) {
        Log::Error("D3D12 overlay: hook installation failed");
        g_instance = nullptr;
        return false;
    }

    ready_.store(true);
    Log::Info("D3D12 overlay: initialized (hooks installed)");
    return true;
}

bool D3D12Backend::InstallHooks() {
    if (hooks_installed_) return true;

    // Register a throwaway window class to host the dummy swap chain.
    WNDCLASSEXW wc = {};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = DefWindowProcW;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = L"HookNewD3D12Dummy";
    if (!RegisterClassExW(&wc)) {
        DWORD err = GetLastError();
        if (err != ERROR_CLASS_ALREADY_EXISTS) {
            Log::Error("D3D12 overlay: RegisterClassExW failed (%lu)", err);
            return false;
        }
    }

    HWND hwnd = CreateWindowExW(0, L"HookNewD3D12Dummy", L"hn_d3d12",
                                WS_OVERLAPPEDWINDOW, 0, 0, 10, 10,
                                nullptr, nullptr, wc.hInstance, nullptr);
    if (!hwnd) {
        Log::Error("D3D12 overlay: CreateWindowExW failed (%lu)", GetLastError());
        return false;
    }

    ID3D12Device*       dummy_device = nullptr;
    ID3D12CommandQueue* dummy_queue  = nullptr;
    IDXGIFactory4*      dummy_factory = nullptr;
    IDXGISwapChain*     dummy_sc     = nullptr;
    bool ok = false;

    do {
        HRESULT hr = D3D12CreateDevice(nullptr, D3D_FEATURE_LEVEL_11_0,
                                       IID_PPV_ARGS(&dummy_device));
        if (FAILED(hr)) {
            hr = D3D12CreateDevice(nullptr, D3D_FEATURE_LEVEL_12_0,
                                   IID_PPV_ARGS(&dummy_device));
        }
        if (FAILED(hr) || !dummy_device) {
            Log::Error("D3D12 overlay: D3D12CreateDevice failed (0x%08lX)", hr);
            break;
        }

        D3D12_COMMAND_QUEUE_DESC qd = {};
        qd.Type = D3D12_COMMAND_LIST_TYPE_DIRECT;
        hr = dummy_device->CreateCommandQueue(&qd, IID_PPV_ARGS(&dummy_queue));
        if (FAILED(hr) || !dummy_queue) {
            Log::Error("D3D12 overlay: CreateCommandQueue failed (0x%08lX)", hr);
            break;
        }

        hr = CreateDXGIFactory(IID_PPV_ARGS(&dummy_factory));
        if (FAILED(hr) || !dummy_factory) {
            Log::Error("D3D12 overlay: CreateDXGIFactory failed (0x%08lX)", hr);
            break;
        }

        DXGI_SWAP_CHAIN_DESC scd = {};
        scd.BufferCount = 2;
        scd.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
        scd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
        scd.OutputWindow = hwnd;
        scd.SampleDesc.Count = 1;
        scd.Windowed = TRUE;
        scd.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;

        hr = dummy_factory->CreateSwapChain(dummy_queue, &scd, &dummy_sc);
        if (FAILED(hr) || !dummy_sc) {
            Log::Error("D3D12 overlay: CreateSwapChain failed (0x%08lX)", hr);
            break;
        }

        void** sc_vtbl = *reinterpret_cast<void***>(dummy_sc);
        void** q_vtbl  = *reinterpret_cast<void***>(dummy_queue);

        // IDXGISwapChain::Present is slot 8, ID3D12CommandQueue::
        // ExecuteCommandLists is slot 10 (per the COM vtable layout).
        void* present_target = sc_vtbl[8];
        void* ecl_target     = q_vtbl[10];

        present_hook_ctx_ = Detour::Create(present_target, reinterpret_cast<void*>(&HookedPresent));
        ecl_hook_ctx_     = Detour::Create(ecl_target,     reinterpret_cast<void*>(&HookedExecuteCommandLists));

        if (!present_hook_ctx_.jump_back || !ecl_hook_ctx_.jump_back) {
            Log::Error("D3D12 overlay: trampoline alloc failed");
            break;
        }

        g_orig_present           = reinterpret_cast<PresentFn>(present_hook_ctx_.jump_back);
        g_orig_execute_cmd_lists = reinterpret_cast<ExecuteCommandListsFn>(ecl_hook_ctx_.jump_back);

        Detour::Apply(present_hook_ctx_);
        Detour::Apply(ecl_hook_ctx_);

        hooks_installed_ = true;
        ok = true;
        Log::Info("D3D12 overlay: hooks applied (Present@8, ExecuteCommandLists@10)");
    } while (false);

    if (dummy_sc)      dummy_sc->Release();
    if (dummy_factory) dummy_factory->Release();
    if (dummy_queue)   dummy_queue->Release();
    if (dummy_device)  dummy_device->Release();
    DestroyWindow(hwnd);
    return ok;
}

// ---------------------------------------------------------------------------
// Shutdown: undo the detours, drop GPU resources, clear singleton.
// Note: a more polished implementation would WaitForSingleObject on the
// fence before tearing down, but Shutdown can race with in-flight Present
// hooks. Hosts that need clean unload should pause the process first.
// ---------------------------------------------------------------------------
void D3D12Backend::Shutdown() {
    if (!ready_.exchange(false) && !hooks_installed_) return;

    if (hooks_installed_) {
        Detour::Remove(present_hook_ctx_);
        Detour::Remove(ecl_hook_ctx_);
        hooks_installed_ = false;
        g_orig_present = nullptr;
        g_orig_execute_cmd_lists = nullptr;
    }

    ReleaseRenderResources();

    if (g_instance == this) {
        g_instance = nullptr;
    }
    Log::Info("D3D12 overlay: shutdown complete");
}

void D3D12Backend::ReleaseRenderResources() {
    std::lock_guard<std::mutex> lock(gpu_mu_);

    if (fence_event_) { CloseHandle(fence_event_); fence_event_ = nullptr; }
    if (fence_)        { fence_->Release();   fence_ = nullptr; }
    if (vbuf_)         { vbuf_->Release();    vbuf_ = nullptr; }
    if (cmd_list_)     { cmd_list_->Release(); cmd_list_ = nullptr; }
    for (UINT i = 0; i < kMaxFramesInFlight; ++i) {
        if (cmd_allocs_[i]) { cmd_allocs_[i]->Release(); cmd_allocs_[i] = nullptr; }
    }
    if (rtv_heap_)     { rtv_heap_->Release();  rtv_heap_ = nullptr; }
    if (pso_tri_)      { pso_tri_->Release();   pso_tri_ = nullptr; }
    if (pso_line_)     { pso_line_->Release();  pso_line_ = nullptr; }
    if (root_sig_)     { root_sig_->Release();  root_sig_ = nullptr; }
    if (device_)       { device_->Release();    device_ = nullptr; }
    // cmd_queue_ is NOT owned by us (captured from the app).
    cmd_queue_ = nullptr;
    gpu_ready_ = false;
    buffer_count_ = 0;
}

// ---------------------------------------------------------------------------
// Hook callbacks.
// ---------------------------------------------------------------------------
void D3D12Backend::OnExecuteCommandLists(ID3D12CommandQueue* q,
                                         UINT n,
                                         ID3D12CommandList* const* lists) {
    if (q) {
        D3D12_COMMAND_QUEUE_DESC desc = q->GetDesc();
        if (desc.Type == D3D12_COMMAND_LIST_TYPE_DIRECT) {
            std::lock_guard<std::mutex> lock(gpu_mu_);
            if (!cmd_queue_) {
                cmd_queue_ = q;
                Log::Info("D3D12 overlay: captured direct command queue %p", (void*)q);
            }
        }
    }
    if (g_orig_execute_cmd_lists) {
        g_orig_execute_cmd_lists(q, n, lists);
    }
}

HRESULT D3D12Backend::OnPresent(IDXGISwapChain3* sc, UINT sync, UINT flags) {
    // Best-effort overlay render; never propagate failures back to the app.
    if (sc) {
        EnsureRenderResources(sc);
        RenderFrame(sc);
    }
    if (g_orig_present) {
        return g_orig_present(sc, sync, flags);
    }
    return E_FAIL;
}

// ---------------------------------------------------------------------------
// Lazy resource creation on the first Present we see. Needs the captured
// command queue (set by the ECL hook) -- without it we can't synchronize
// our work with the app's, so we bail and try again next frame.
// ---------------------------------------------------------------------------
void D3D12Backend::EnsureRenderResources(IDXGISwapChain3* sc) {
    std::lock_guard<std::mutex> lock(gpu_mu_);
    if (gpu_ready_ || resource_init_failed_) return;
    if (!cmd_queue_) return; // wait for ExecuteCommandLists to fire

    HRESULT hr = sc->GetDevice(IID_PPV_ARGS(&device_));
    if (FAILED(hr) || !device_) {
        // Likely a D3D11-on-12 swap chain; this is not necessarily fatal but
        // we won't be able to render. Mark failed so we stop retrying.
        Log::Warn("D3D12 overlay: swap chain GetDevice(D3D12) failed (0x%08lX) -- disabling render", hr);
        resource_init_failed_ = true;
        return;
    }

    DXGI_SWAP_CHAIN_DESC scd = {};
    sc->GetDesc(&scd);
    buffer_count_ = scd.BufferCount;
    if (buffer_count_ == 0 || buffer_count_ > kMaxFramesInFlight) {
        Log::Warn("D3D12 overlay: unsupported buffer count %u; capping", buffer_count_);
        if (buffer_count_ > kMaxFramesInFlight) buffer_count_ = kMaxFramesInFlight;
        if (buffer_count_ == 0) buffer_count_ = 2;
    }
    rtv_format_ = scd.BufferDesc.Format ? scd.BufferDesc.Format : DXGI_FORMAT_R8G8B8A8_UNORM;

    // Root signature: no bindings (vertex carries everything), but we still
    // need ALLOW_INPUT_ASSEMBLER_INPUT_LAYOUT.
    D3D12_ROOT_SIGNATURE_DESC rs_desc = {};
    rs_desc.NumParameters = 0;
    rs_desc.pParameters = nullptr;
    rs_desc.NumStaticSamplers = 0;
    rs_desc.pStaticSamplers = nullptr;
    rs_desc.Flags = D3D12_ROOT_SIGNATURE_FLAG_ALLOW_INPUT_ASSEMBLER_INPUT_LAYOUT;

    ID3DBlob* rs_blob = nullptr;
    ID3DBlob* rs_err  = nullptr;
    hr = D3D12SerializeRootSignature(&rs_desc, D3D_ROOT_SIGNATURE_VERSION_1, &rs_blob, &rs_err);
    if (FAILED(hr)) {
        Log::Error("D3D12 overlay: SerializeRootSignature failed (0x%08lX)", hr);
        if (rs_err) rs_err->Release();
        resource_init_failed_ = true;
        return;
    }
    if (rs_err) rs_err->Release();

    hr = device_->CreateRootSignature(0, rs_blob->GetBufferPointer(), rs_blob->GetBufferSize(),
                                      IID_PPV_ARGS(&root_sig_));
    rs_blob->Release();
    if (FAILED(hr)) {
        Log::Error("D3D12 overlay: CreateRootSignature failed (0x%08lX)", hr);
        resource_init_failed_ = true;
        return;
    }

    // Compile shaders.
    ID3DBlob* vs = nullptr; ID3DBlob* ps = nullptr; ID3DBlob* err = nullptr;
    hr = D3DCompile(kShaderSource, sizeof(kShaderSource) - 1, nullptr, nullptr, nullptr,
                    "VS_Main", "vs_5_0", 0, 0, &vs, &err);
    if (FAILED(hr)) {
        Log::Error("D3D12 overlay: VS compile failed: %s",
                   err ? (const char*)err->GetBufferPointer() : "?");
        if (err) err->Release();
        if (vs) vs->Release();
        resource_init_failed_ = true;
        return;
    }
    if (err) { err->Release(); err = nullptr; }

    hr = D3DCompile(kShaderSource, sizeof(kShaderSource) - 1, nullptr, nullptr, nullptr,
                    "PS_Main", "ps_5_0", 0, 0, &ps, &err);
    if (FAILED(hr)) {
        Log::Error("D3D12 overlay: PS compile failed: %s",
                   err ? (const char*)err->GetBufferPointer() : "?");
        if (err) err->Release();
        if (vs) vs->Release();
        if (ps) ps->Release();
        resource_init_failed_ = true;
        return;
    }
    if (err) { err->Release(); err = nullptr; }

    D3D12_INPUT_ELEMENT_DESC layout[] = {
        { "POSITION", 0, DXGI_FORMAT_R32G32_FLOAT,       0, 0,                            D3D12_INPUT_CLASSIFICATION_PER_VERTEX_DATA, 0 },
        { "COLOR",    0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, D3D12_APPEND_ALIGNED_ELEMENT, D3D12_INPUT_CLASSIFICATION_PER_VERTEX_DATA, 0 },
    };

    D3D12_GRAPHICS_PIPELINE_STATE_DESC pso = {};
    pso.InputLayout = { layout, _countof(layout) };
    pso.pRootSignature = root_sig_;
    pso.VS = { vs->GetBufferPointer(), vs->GetBufferSize() };
    pso.PS = { ps->GetBufferPointer(), ps->GetBufferSize() };

    pso.RasterizerState.FillMode = D3D12_FILL_MODE_SOLID;
    pso.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
    pso.RasterizerState.FrontCounterClockwise = FALSE;
    pso.RasterizerState.DepthClipEnable = TRUE;

    pso.BlendState.RenderTarget[0].BlendEnable = TRUE;
    pso.BlendState.RenderTarget[0].SrcBlend = D3D12_BLEND_SRC_ALPHA;
    pso.BlendState.RenderTarget[0].DestBlend = D3D12_BLEND_INV_SRC_ALPHA;
    pso.BlendState.RenderTarget[0].BlendOp = D3D12_BLEND_OP_ADD;
    pso.BlendState.RenderTarget[0].SrcBlendAlpha = D3D12_BLEND_ONE;
    pso.BlendState.RenderTarget[0].DestBlendAlpha = D3D12_BLEND_ZERO;
    pso.BlendState.RenderTarget[0].BlendOpAlpha = D3D12_BLEND_OP_ADD;
    pso.BlendState.RenderTarget[0].RenderTargetWriteMask = D3D12_COLOR_WRITE_ENABLE_ALL;

    pso.DepthStencilState.DepthEnable = FALSE;
    pso.DepthStencilState.StencilEnable = FALSE;
    pso.SampleMask = UINT_MAX;
    pso.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
    pso.NumRenderTargets = 1;
    pso.RTVFormats[0] = rtv_format_;
    pso.SampleDesc.Count = 1;

    hr = device_->CreateGraphicsPipelineState(&pso, IID_PPV_ARGS(&pso_tri_));
    if (FAILED(hr)) {
        Log::Error("D3D12 overlay: CreateGraphicsPipelineState(tri) failed (0x%08lX)", hr);
        vs->Release(); ps->Release();
        resource_init_failed_ = true;
        return;
    }

    pso.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_LINE;
    hr = device_->CreateGraphicsPipelineState(&pso, IID_PPV_ARGS(&pso_line_));
    vs->Release();
    ps->Release();
    if (FAILED(hr)) {
        Log::Error("D3D12 overlay: CreateGraphicsPipelineState(line) failed (0x%08lX)", hr);
        resource_init_failed_ = true;
        return;
    }

    // RTV heap.
    D3D12_DESCRIPTOR_HEAP_DESC heap_desc = {};
    heap_desc.NumDescriptors = buffer_count_;
    heap_desc.Type = D3D12_DESCRIPTOR_HEAP_TYPE_RTV;
    heap_desc.Flags = D3D12_DESCRIPTOR_HEAP_FLAG_NONE;
    hr = device_->CreateDescriptorHeap(&heap_desc, IID_PPV_ARGS(&rtv_heap_));
    if (FAILED(hr)) {
        Log::Error("D3D12 overlay: CreateDescriptorHeap failed (0x%08lX)", hr);
        resource_init_failed_ = true;
        return;
    }
    rtv_inc_ = device_->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_RTV);

    // Command allocators + a single command list.
    for (UINT i = 0; i < buffer_count_; ++i) {
        hr = device_->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,
                                             IID_PPV_ARGS(&cmd_allocs_[i]));
        if (FAILED(hr)) {
            Log::Error("D3D12 overlay: CreateCommandAllocator[%u] failed (0x%08lX)", i, hr);
            resource_init_failed_ = true;
            return;
        }
    }

    hr = device_->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, cmd_allocs_[0],
                                    pso_tri_, IID_PPV_ARGS(&cmd_list_));
    if (FAILED(hr)) {
        Log::Error("D3D12 overlay: CreateCommandList failed (0x%08lX)", hr);
        resource_init_failed_ = true;
        return;
    }
    cmd_list_->Close();

    // Upload vertex buffer (cpu-writable, big enough for the worst case).
    D3D12_HEAP_PROPERTIES heap_props = {};
    heap_props.Type = D3D12_HEAP_TYPE_UPLOAD;
    heap_props.CreationNodeMask = 1;
    heap_props.VisibleNodeMask  = 1;

    D3D12_RESOURCE_DESC rdesc = {};
    rdesc.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
    rdesc.Width = kVertexCapacity * sizeof(OverlayVertex);
    rdesc.Height = 1;
    rdesc.DepthOrArraySize = 1;
    rdesc.MipLevels = 1;
    rdesc.SampleDesc.Count = 1;
    rdesc.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;

    hr = device_->CreateCommittedResource(&heap_props, D3D12_HEAP_FLAG_NONE, &rdesc,
                                          D3D12_RESOURCE_STATE_GENERIC_READ, nullptr,
                                          IID_PPV_ARGS(&vbuf_));
    if (FAILED(hr)) {
        Log::Error("D3D12 overlay: vertex buffer alloc failed (0x%08lX)", hr);
        resource_init_failed_ = true;
        return;
    }
    vbuf_view_.BufferLocation = vbuf_->GetGPUVirtualAddress();
    vbuf_view_.StrideInBytes  = sizeof(OverlayVertex);
    vbuf_view_.SizeInBytes    = static_cast<UINT>(kVertexCapacity * sizeof(OverlayVertex));

    // Fence + event for waiting on our submissions.
    hr = device_->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&fence_));
    if (FAILED(hr)) {
        Log::Error("D3D12 overlay: CreateFence failed (0x%08lX)", hr);
        resource_init_failed_ = true;
        return;
    }
    fence_event_ = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    if (!fence_event_) {
        Log::Error("D3D12 overlay: CreateEventW failed (%lu)", GetLastError());
        resource_init_failed_ = true;
        return;
    }

    gpu_ready_ = true;
    Log::Info("D3D12 overlay: render resources ready (buffers=%u, fmt=%d)",
              buffer_count_, (int)rtv_format_);
}

// ---------------------------------------------------------------------------
// Build NDC vertices from the persisted draw commands.
//   - Filled rects -> 6 triangle vertices each
//   - Unfilled rects -> 8 line vertices each (4 edges)
//   - Crosshairs -> 4 line vertices each (horizontal + vertical span)
// ---------------------------------------------------------------------------
void D3D12Backend::BuildVertices(float fb_w, float fb_h,
                                 std::vector<OverlayVertex>& tris,
                                 std::vector<OverlayVertex>& lines) {
    std::vector<DrawCmd> snapshot;
    {
        std::lock_guard<std::mutex> lock(cmd_mu_);
        snapshot = cmds_;
    }
    if (snapshot.empty() || fb_w <= 0.0f || fb_h <= 0.0f) return;

    auto emit_line = [&](float x0, float y0, float x1, float y1,
                         float r, float g, float b, float a) {
        OverlayVertex v0{}, v1{};
        PixelToNdc(x0, y0, fb_w, fb_h, v0.x, v0.y);
        PixelToNdc(x1, y1, fb_w, fb_h, v1.x, v1.y);
        v0.r = v1.r = r; v0.g = v1.g = g; v0.b = v1.b = b; v0.a = v1.a = a;
        lines.push_back(v0);
        lines.push_back(v1);
    };

    auto emit_tri = [&](float x, float y, float r, float g, float b, float a) {
        OverlayVertex v{};
        PixelToNdc(x, y, fb_w, fb_h, v.x, v.y);
        v.r = r; v.g = g; v.b = b; v.a = a;
        tris.push_back(v);
    };

    for (const auto& c : snapshot) {
        float r, g, bl, a;
        UnpackColor(c.color, r, g, bl, a);

        if (c.kind == CmdKind::Crosshair) {
            float half = (float)(c.w > 0 ? c.w : 1);
            float cx = (float)c.x;
            float cy = (float)c.y;
            emit_line(cx - half, cy, cx + half, cy, r, g, bl, a);
            emit_line(cx, cy - half, cx, cy + half, r, g, bl, a);
        } else { // Rect
            float x0 = (float)c.x;
            float y0 = (float)c.y;
            float x1 = (float)(c.x + c.w);
            float y1 = (float)(c.y + c.h);
            if (c.filled) {
                // Two triangles, six vertices.
                emit_tri(x0, y0, r, g, bl, a);
                emit_tri(x1, y0, r, g, bl, a);
                emit_tri(x0, y1, r, g, bl, a);
                emit_tri(x1, y0, r, g, bl, a);
                emit_tri(x1, y1, r, g, bl, a);
                emit_tri(x0, y1, r, g, bl, a);
            } else {
                emit_line(x0, y0, x1, y0, r, g, bl, a);
                emit_line(x1, y0, x1, y1, r, g, bl, a);
                emit_line(x1, y1, x0, y1, r, g, bl, a);
                emit_line(x0, y1, x0, y0, r, g, bl, a);
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Render one frame: build vertices, record commands, submit, wait.
// We wait on a fence so we can safely reuse the single command list and
// upload-heap vertex buffer. The cost is a stall per Present, but that
// keeps the logic simple and correct.
// ---------------------------------------------------------------------------
void D3D12Backend::RenderFrame(IDXGISwapChain3* sc) {
    std::lock_guard<std::mutex> lock(gpu_mu_);
    if (!gpu_ready_ || !cmd_queue_ || !device_ || !cmd_list_) {
        if (!render_loop_warned_.exchange(true)) {
            Log::Warn("D3D12 overlay: render skipped (gpu_ready=%d, queue=%p) -- waiting for ECL hook",
                      (int)gpu_ready_, (void*)cmd_queue_);
        }
        return;
    }

    UINT bb_idx = sc->GetCurrentBackBufferIndex();
    if (bb_idx >= buffer_count_) {
        // The buffer count we recorded is stale; bail this frame.
        return;
    }

    // Build vertex stream up-front so we can short-circuit if nothing to draw.
    std::vector<OverlayVertex> tris;
    std::vector<OverlayVertex> lines;
    tris.reserve(64);
    lines.reserve(64);

    ID3D12Resource* back_buffer = nullptr;
    HRESULT hr = sc->GetBuffer(bb_idx, IID_PPV_ARGS(&back_buffer));
    if (FAILED(hr) || !back_buffer) {
        return;
    }
    D3D12_RESOURCE_DESC bb_desc = back_buffer->GetDesc();
    BuildVertices((float)bb_desc.Width, (float)bb_desc.Height, tris, lines);

    UINT tri_v   = (UINT)tris.size();
    UINT line_v  = (UINT)lines.size();
    UINT total_v = tri_v + line_v;

    if (total_v == 0) {
        back_buffer->Release();
        return;
    }
    if (total_v > kVertexCapacity) {
        // Drop overflow lines first (they're cheaper visually to lose).
        if (tri_v > kVertexCapacity) {
            tri_v = kVertexCapacity;
            line_v = 0;
        } else {
            line_v = kVertexCapacity - tri_v;
        }
        total_v = tri_v + line_v;
    }

    // Upload vertices.
    void* mapped = nullptr;
    D3D12_RANGE read_range = { 0, 0 };
    hr = vbuf_->Map(0, &read_range, &mapped);
    if (FAILED(hr) || !mapped) {
        back_buffer->Release();
        return;
    }
    auto* dst = static_cast<OverlayVertex*>(mapped);
    if (tri_v > 0)  memcpy(dst,           tris.data(),  tri_v  * sizeof(OverlayVertex));
    if (line_v > 0) memcpy(dst + tri_v,   lines.data(), line_v * sizeof(OverlayVertex));
    D3D12_RANGE write_range = { 0, total_v * sizeof(OverlayVertex) };
    vbuf_->Unmap(0, &write_range);

    // Create RTV for this back buffer into our heap slot.
    D3D12_CPU_DESCRIPTOR_HANDLE rtv = rtv_heap_->GetCPUDescriptorHandleForHeapStart();
    rtv.ptr += (SIZE_T)bb_idx * rtv_inc_;
    device_->CreateRenderTargetView(back_buffer, nullptr, rtv);

    ID3D12CommandAllocator* alloc = cmd_allocs_[bb_idx];
    hr = alloc->Reset();
    if (FAILED(hr)) { back_buffer->Release(); return; }
    hr = cmd_list_->Reset(alloc, pso_tri_);
    if (FAILED(hr)) { back_buffer->Release(); return; }

    D3D12_RESOURCE_BARRIER barrier = {};
    barrier.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
    barrier.Transition.pResource = back_buffer;
    barrier.Transition.Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
    barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_PRESENT;
    barrier.Transition.StateAfter  = D3D12_RESOURCE_STATE_RENDER_TARGET;
    cmd_list_->ResourceBarrier(1, &barrier);

    cmd_list_->OMSetRenderTargets(1, &rtv, FALSE, nullptr);
    cmd_list_->SetGraphicsRootSignature(root_sig_);

    D3D12_VIEWPORT vp = { 0, 0, (float)bb_desc.Width, (float)bb_desc.Height, 0.0f, 1.0f };
    D3D12_RECT scissor = { 0, 0, (LONG)bb_desc.Width, (LONG)bb_desc.Height };
    cmd_list_->RSSetViewports(1, &vp);
    cmd_list_->RSSetScissorRects(1, &scissor);

    cmd_list_->IASetVertexBuffers(0, 1, &vbuf_view_);

    if (tri_v > 0) {
        cmd_list_->SetPipelineState(pso_tri_);
        cmd_list_->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        cmd_list_->DrawInstanced(tri_v, 1, 0, 0);
    }
    if (line_v > 0) {
        cmd_list_->SetPipelineState(pso_line_);
        cmd_list_->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_LINELIST);
        cmd_list_->DrawInstanced(line_v, 1, tri_v, 0);
    }

    barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_RENDER_TARGET;
    barrier.Transition.StateAfter  = D3D12_RESOURCE_STATE_PRESENT;
    cmd_list_->ResourceBarrier(1, &barrier);

    hr = cmd_list_->Close();
    if (FAILED(hr)) { back_buffer->Release(); return; }

    ID3D12CommandList* lists[] = { cmd_list_ };
    cmd_queue_->ExecuteCommandLists(1, lists);

    // Wait for our work so the vertex upload buffer and command allocator
    // can be reused next call. This is a simple-but-correct synchronization
    // approach; can be revisited later for performance.
    ++fence_value_;
    if (SUCCEEDED(cmd_queue_->Signal(fence_, fence_value_))) {
        if (fence_->GetCompletedValue() < fence_value_) {
            if (SUCCEEDED(fence_->SetEventOnCompletion(fence_value_, fence_event_))) {
                WaitForSingleObject(fence_event_, 1000); // 1s cap; never block forever
            }
        }
    }

    back_buffer->Release();
}

// ---------------------------------------------------------------------------
// Public draw-state mutators. These just push commands into the queue;
// the render loop consumes them.
// ---------------------------------------------------------------------------
void D3D12Backend::DrawCrosshair(int cx, int cy, int size, Overlay::Color color) {
    if (size <= 0) size = 8;
    DrawCmd c{};
    c.kind = CmdKind::Crosshair;
    c.x = cx; c.y = cy;
    c.w = size; c.h = 0;
    c.color = color;
    std::lock_guard<std::mutex> lock(cmd_mu_);
    cmds_.push_back(c);
}

void D3D12Backend::DrawText(int /*x*/, int /*y*/, const char* /*text*/, Overlay::Color /*color*/) {
    // TODO: D3D12 + D2D interop or atlas-based glyph renderer. Until then,
    // DrawText is a documented no-op. Warn once so callers know.
    if (!text_warned_.exchange(true)) {
        Log::Warn("D3D12 overlay: DrawText is not implemented yet (no-op)");
    }
}

void D3D12Backend::DrawRect(int x, int y, int w, int h, Overlay::Color color, bool filled) {
    if (w <= 0 || h <= 0) return;
    DrawCmd c{};
    c.kind = CmdKind::Rect;
    c.filled = filled;
    c.x = x; c.y = y;
    c.w = w; c.h = h;
    c.color = color;
    std::lock_guard<std::mutex> lock(cmd_mu_);
    cmds_.push_back(c);
}

void D3D12Backend::ClearAll() {
    std::lock_guard<std::mutex> lock(cmd_mu_);
    cmds_.clear();
}

} // anonymous namespace

namespace Overlay {

Backend* CreateD3D12() {
    return new D3D12Backend();
}

} // namespace Overlay
