// GDI external overlay backend.
//
// This backend does NOT hook a renderer. Instead, it creates a transparent,
// click-through, topmost layered window over the target process's main HWND
// and paints on it with plain GDI. The layered-window approach used here is
// the COLORKEY variant: any pixel painted in RGB(0,0,0) becomes fully
// transparent. We background-fill with black, then draw primitives in their
// requested colors (clamped to non-black so they remain visible).
//
// Rendering API: plain GDI (HDC + BeginPaint / Rectangle / LineTo / TextOutA).
// Plain gdi32 is already linked by the project CMakeLists.txt -- no extra
// libraries required. (If we ever upgrade to GDI+, the build agent would need
// to link `gdiplus.lib`. Not required for this implementation.)
//
// Threading model: Initialize() spawns ONE worker thread. That thread:
//   1) Registers the window class and creates the layered overlay window
//      (Win32 enforces "creator thread owns the message pump").
//   2) Runs PeekMessage / DispatchMessage in a loop.
//   3) Uses two WM_TIMER ticks:
//        - TIMER_REPAINT  (~16ms, ~60 FPS) -> InvalidateRect
//        - TIMER_RESYNC   (~100ms)        -> match target window rect /
//                                            hide if minimized / re-find if gone
//   4) Exits when stop_ becomes true; main thread joins.
//
// Drawing commands are queued under a std::mutex. WM_PAINT copies the list
// under the lock, releases it, and renders the copy. Public Draw* methods are
// callable from any thread.

#include "overlay.hpp"
#include "../core/logger.hpp"

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

// <windows.h> defines DrawText as a macro that expands to DrawTextA/DrawTextW.
// That would silently rename our Overlay::Backend::DrawText override and break
// the vtable. Drop the macro -- we don't use the Win32 DrawText API anyway
// (we use TextOutA directly).
#ifdef DrawText
#  undef DrawText
#endif

#include <atomic>
#include <cstring>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace {

constexpr UINT_PTR TIMER_REPAINT = 1;
constexpr UINT_PTR TIMER_RESYNC  = 2;
constexpr UINT     REPAINT_MS    = 16;   // ~60 FPS
constexpr UINT     RESYNC_MS     = 100;  // window-rect follow / liveness check
constexpr COLORREF TRANSPARENT_KEY = RGB(0, 0, 0);

const wchar_t* kWndClassName = L"HookNew_GDIOverlay_Class";
const wchar_t* kWndTitle     = L"HookNew_GDIOverlay";

enum class CmdType : uint8_t {
    Crosshair,
    Text,
    Rect,
};

struct DrawCmd {
    CmdType type;
    int     x = 0, y = 0;       // crosshair: cx,cy ; rect: x,y ; text: x,y
    int     w = 0, h = 0;       // rect only
    int     size = 0;           // crosshair only
    bool    filled = false;     // rect only
    uint32_t color = 0;         // 0xAARRGGBB
    std::string text;           // text only
};

// EnumWindows callback context: pick the visible top-level HWND owned by this
// process. Prefer the foreground one if among ours; otherwise first match.
struct FindCtx {
    DWORD pid = 0;
    HWND  found = nullptr;
    HWND  foreground = nullptr;
};

BOOL CALLBACK FindMainWindowProc(HWND hWnd, LPARAM lparam) {
    auto* ctx = reinterpret_cast<FindCtx*>(lparam);
    DWORD wpid = 0;
    GetWindowThreadProcessId(hWnd, &wpid);
    if (wpid != ctx->pid) return TRUE;
    if (!IsWindowVisible(hWnd)) return TRUE;
    if (GetWindow(hWnd, GW_OWNER) != nullptr) return TRUE;
    // Skip zero-sized windows (e.g. some message-only-ish helpers).
    RECT r{};
    if (!GetWindowRect(hWnd, &r)) return TRUE;
    if ((r.right - r.left) <= 0 || (r.bottom - r.top) <= 0) return TRUE;

    if (hWnd == ctx->foreground) {
        ctx->found = hWnd;
        return FALSE; // stop -- best candidate
    }
    if (!ctx->found) ctx->found = hWnd;
    return TRUE;
}

HWND FindOwnMainWindow() {
    FindCtx ctx{};
    ctx.pid = GetCurrentProcessId();
    ctx.foreground = GetForegroundWindow();
    EnumWindows(&FindMainWindowProc, reinterpret_cast<LPARAM>(&ctx));
    return ctx.found;
}

class GDIBackend : public Overlay::Backend {
public:
    GDIBackend() = default;
    ~GDIBackend() override { Shutdown(); }

    bool Initialize() override;
    void Shutdown() override;
    bool IsReady() const override { return ready_.load(std::memory_order_acquire); }
    const char* Name() const override { return "GDI"; }

    void DrawCrosshair(int cx, int cy, int size, Overlay::Color color) override;
    void DrawText(int x, int y, const char* text, Overlay::Color color) override;
    void DrawRect(int x, int y, int w, int h, Overlay::Color color, bool filled) override;
    void ClearAll() override;

private:
    static LRESULT CALLBACK WndProcThunk(HWND hWnd, UINT msg, WPARAM wp, LPARAM lp);
    LRESULT WndProc(HWND hWnd, UINT msg, WPARAM wp, LPARAM lp);

    void ThreadMain();
    bool CreateOverlayWindow();
    void DestroyOverlayWindow();
    void SyncToTarget();
    void Render(HDC hdc, const RECT& clientRc);

    static COLORREF ToCOLORREF(uint32_t argb) {
        // argb is 0xAARRGGBB; GDI uses 0x00BBGGRR. Alpha ignored (colorkey mode).
        BYTE r = static_cast<BYTE>((argb >> 16) & 0xFF);
        BYTE g = static_cast<BYTE>((argb >>  8) & 0xFF);
        BYTE b = static_cast<BYTE>((argb >>  0) & 0xFF);
        // Avoid the transparency colorkey -- nudge pure-black to near-black so
        // the user actually sees the pixel.
        if (r == 0 && g == 0 && b == 0) { r = g = b = 1; }
        return RGB(r, g, b);
    }

    std::atomic<bool>  ready_{false};
    std::atomic<bool>  stop_{false};
    std::atomic<bool>  thread_running_{false};
    std::thread        worker_;

    // All HWND state below is owned by the worker thread.
    HWND   overlay_hwnd_ = nullptr;
    ATOM   wnd_class_atom_ = 0;
    HINSTANCE hinstance_ = nullptr;

    HWND   target_hwnd_ = nullptr;        // worker-thread-only
    RECT   last_target_rect_{};           // worker-thread-only
    DWORD  last_find_attempt_tick_ = 0;   // worker-thread-only
    bool   overlay_visible_ = false;      // worker-thread-only

    // Draw command list shared between callers and worker.
    std::mutex            mtx_;
    std::vector<DrawCmd>  cmds_;
};

// ----- Public API ------------------------------------------------------------

bool GDIBackend::Initialize() {
    if (ready_.load()) return true;

    HWND target = FindOwnMainWindow();
    if (!target) {
        Log::Warn("[overlay/gdi] no visible top-level window in this process; not starting overlay");
        return false;
    }
    Log::Info("[overlay/gdi] target HWND=0x%p pid=%lu", (void*)target, GetCurrentProcessId());

    stop_.store(false);
    // Pass the discovered HWND to the worker via a member; the worker re-finds
    // if it ever disappears so this is just a starting hint.
    target_hwnd_ = target;
    hinstance_ = GetModuleHandleW(nullptr);

    worker_ = std::thread([this] { ThreadMain(); });

    // Spin briefly for the worker to either succeed or fail at window creation.
    for (int i = 0; i < 200; ++i) {
        if (ready_.load() || (!thread_running_.load() && i > 5)) break;
        Sleep(5);
    }

    if (!ready_.load()) {
        // Either creation failed or is taking too long. Either way stop cleanly.
        stop_.store(true);
        if (worker_.joinable()) worker_.join();
        Log::Warn("[overlay/gdi] worker thread did not become ready");
        return false;
    }

    Log::Info("[overlay/gdi] initialized");
    return true;
}

void GDIBackend::Shutdown() {
    if (!worker_.joinable() && !ready_.load()) return;

    stop_.store(true);
    // Wake the message loop. PostThreadMessage works too; PostMessage to our
    // window is simpler and the WM_TIMER will also tick us through soon.
    if (overlay_hwnd_) {
        PostMessageW(overlay_hwnd_, WM_NULL, 0, 0);
        PostMessageW(overlay_hwnd_, WM_CLOSE, 0, 0);
    }
    if (worker_.joinable()) worker_.join();
    ready_.store(false);
    Log::Info("[overlay/gdi] shutdown");
}

void GDIBackend::DrawCrosshair(int cx, int cy, int size, Overlay::Color color) {
    if (!ready_.load()) return;
    DrawCmd c;
    c.type = CmdType::Crosshair;
    c.x = cx; c.y = cy; c.size = size; c.color = color;
    std::lock_guard<std::mutex> lk(mtx_);
    cmds_.push_back(std::move(c));
}

void GDIBackend::DrawText(int x, int y, const char* text, Overlay::Color color) {
    if (!ready_.load()) return;
    DrawCmd c;
    c.type = CmdType::Text;
    c.x = x; c.y = y; c.color = color;
    if (text) c.text.assign(text);
    std::lock_guard<std::mutex> lk(mtx_);
    cmds_.push_back(std::move(c));
}

void GDIBackend::DrawRect(int x, int y, int w, int h, Overlay::Color color, bool filled) {
    if (!ready_.load()) return;
    DrawCmd c;
    c.type = CmdType::Rect;
    c.x = x; c.y = y; c.w = w; c.h = h; c.color = color; c.filled = filled;
    std::lock_guard<std::mutex> lk(mtx_);
    cmds_.push_back(std::move(c));
}

void GDIBackend::ClearAll() {
    std::lock_guard<std::mutex> lk(mtx_);
    cmds_.clear();
}

// ----- Worker thread ---------------------------------------------------------

void GDIBackend::ThreadMain() {
    thread_running_.store(true);

    if (!CreateOverlayWindow()) {
        thread_running_.store(false);
        return;
    }

    // Initial sync to wherever the target window currently is.
    SyncToTarget();

    SetTimer(overlay_hwnd_, TIMER_REPAINT, REPAINT_MS, nullptr);
    SetTimer(overlay_hwnd_, TIMER_RESYNC,  RESYNC_MS,  nullptr);

    ready_.store(true, std::memory_order_release);

    MSG msg;
    while (!stop_.load()) {
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
            if (msg.message == WM_QUIT) { stop_.store(true); break; }
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        if (stop_.load()) break;
        // Block until next message (timer at minimum) -- keeps CPU low.
        MsgWaitForMultipleObjects(0, nullptr, FALSE, REPAINT_MS, QS_ALLINPUT);
    }

    ready_.store(false);
    DestroyOverlayWindow();
    thread_running_.store(false);
}

bool GDIBackend::CreateOverlayWindow() {
    WNDCLASSEXW wc{};
    wc.cbSize        = sizeof(wc);
    wc.style         = CS_HREDRAW | CS_VREDRAW;
    wc.lpfnWndProc   = &GDIBackend::WndProcThunk;
    wc.hInstance     = hinstance_;
    wc.hCursor       = LoadCursor(nullptr, IDC_ARROW);
    wc.hbrBackground = (HBRUSH)GetStockObject(BLACK_BRUSH);
    wc.lpszClassName = kWndClassName;

    wnd_class_atom_ = RegisterClassExW(&wc);
    if (!wnd_class_atom_) {
        DWORD err = GetLastError();
        // ERROR_CLASS_ALREADY_EXISTS is fine -- reuse it (e.g. after a failed prior Init).
        if (err != ERROR_CLASS_ALREADY_EXISTS) {
            Log::Error("[overlay/gdi] RegisterClassExW failed err=%lu", err);
            return false;
        }
    }

    overlay_hwnd_ = CreateWindowExW(
        WS_EX_TOPMOST | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
        kWndClassName,
        kWndTitle,
        WS_POPUP,
        0, 0, 100, 100,
        nullptr, nullptr, hinstance_,
        this);

    if (!overlay_hwnd_) {
        Log::Error("[overlay/gdi] CreateWindowExW failed err=%lu", GetLastError());
        if (wnd_class_atom_) {
            UnregisterClassW(kWndClassName, hinstance_);
            wnd_class_atom_ = 0;
        }
        return false;
    }

    // Colorkey: every pixel exactly RGB(0,0,0) becomes transparent.
    if (!SetLayeredWindowAttributes(overlay_hwnd_, TRANSPARENT_KEY, 0, LWA_COLORKEY)) {
        Log::Warn("[overlay/gdi] SetLayeredWindowAttributes failed err=%lu", GetLastError());
        // Continue anyway -- the window will still appear, just opaque-black.
    }

    return true;
}

void GDIBackend::DestroyOverlayWindow() {
    if (overlay_hwnd_) {
        KillTimer(overlay_hwnd_, TIMER_REPAINT);
        KillTimer(overlay_hwnd_, TIMER_RESYNC);
        DestroyWindow(overlay_hwnd_);
        overlay_hwnd_ = nullptr;
    }
    if (wnd_class_atom_) {
        UnregisterClassW(kWndClassName, hinstance_);
        wnd_class_atom_ = 0;
    }
}

void GDIBackend::SyncToTarget() {
    if (!overlay_hwnd_) return;

    // Re-find the target if it's gone (closed, replaced).
    if (!target_hwnd_ || !IsWindow(target_hwnd_)) {
        DWORD now = GetTickCount();
        // Throttle re-find to ~1Hz.
        if (now - last_find_attempt_tick_ >= 1000) {
            last_find_attempt_tick_ = now;
            target_hwnd_ = FindOwnMainWindow();
            if (target_hwnd_) {
                Log::Info("[overlay/gdi] re-acquired target HWND=0x%p", (void*)target_hwnd_);
            }
        }
        if (!target_hwnd_) {
            if (overlay_visible_) {
                ShowWindow(overlay_hwnd_, SW_HIDE);
                overlay_visible_ = false;
            }
            return;
        }
    }

    // Hide overlay if the target is minimized.
    if (IsIconic(target_hwnd_)) {
        if (overlay_visible_) {
            ShowWindow(overlay_hwnd_, SW_HIDE);
            overlay_visible_ = false;
        }
        return;
    }

    RECT r{};
    if (!GetWindowRect(target_hwnd_, &r)) return;

    bool moved = (r.left   != last_target_rect_.left)   ||
                 (r.top    != last_target_rect_.top)    ||
                 (r.right  != last_target_rect_.right)  ||
                 (r.bottom != last_target_rect_.bottom);

    if (moved || !overlay_visible_) {
        last_target_rect_ = r;
        int w = r.right - r.left;
        int h = r.bottom - r.top;
        if (w <= 0 || h <= 0) return;
        SetWindowPos(overlay_hwnd_, HWND_TOPMOST,
                     r.left, r.top, w, h,
                     SWP_NOACTIVATE | SWP_SHOWWINDOW);
        overlay_visible_ = true;
    }
}

void GDIBackend::Render(HDC hdc, const RECT& clientRc) {
    // 1. Wipe to transparent-colorkey background.
    HBRUSH bg = (HBRUSH)GetStockObject(BLACK_BRUSH);
    FillRect(hdc, &clientRc, bg);

    // 2. Snapshot commands under lock then render unlocked.
    std::vector<DrawCmd> local;
    {
        std::lock_guard<std::mutex> lk(mtx_);
        local = cmds_;
    }
    if (local.empty()) return;

    int prevBkMode = SetBkMode(hdc, TRANSPARENT);
    HGDIOBJ prevPen = nullptr;
    HGDIOBJ prevBrush = nullptr;

    for (const auto& c : local) {
        COLORREF col = ToCOLORREF(c.color);

        switch (c.type) {
        case CmdType::Crosshair: {
            HPEN pen = CreatePen(PS_SOLID, 1, col);
            HGDIOBJ op = SelectObject(hdc, pen);
            MoveToEx(hdc, c.x - c.size, c.y, nullptr);
            LineTo  (hdc, c.x + c.size, c.y);
            MoveToEx(hdc, c.x, c.y - c.size, nullptr);
            LineTo  (hdc, c.x, c.y + c.size);
            SelectObject(hdc, op);
            DeleteObject(pen);
            break;
        }
        case CmdType::Rect: {
            if (c.filled) {
                HBRUSH br = CreateSolidBrush(col);
                RECT r{ c.x, c.y, c.x + c.w, c.y + c.h };
                FillRect(hdc, &r, br);
                DeleteObject(br);
            } else {
                HPEN pen = CreatePen(PS_SOLID, 1, col);
                HGDIOBJ op = SelectObject(hdc, pen);
                // Outline only: use a HOLLOW_BRUSH so Rectangle() doesn't fill.
                HGDIOBJ ob = SelectObject(hdc, GetStockObject(HOLLOW_BRUSH));
                Rectangle(hdc, c.x, c.y, c.x + c.w, c.y + c.h);
                SelectObject(hdc, op);
                SelectObject(hdc, ob);
                DeleteObject(pen);
            }
            break;
        }
        case CmdType::Text: {
            if (c.text.empty()) break;
            SetTextColor(hdc, col);
            TextOutA(hdc, c.x, c.y, c.text.c_str(), static_cast<int>(c.text.size()));
            break;
        }
        }
    }

    if (prevPen)   SelectObject(hdc, prevPen);
    if (prevBrush) SelectObject(hdc, prevBrush);
    SetBkMode(hdc, prevBkMode);
}

// ----- WndProc ---------------------------------------------------------------

LRESULT CALLBACK GDIBackend::WndProcThunk(HWND hWnd, UINT msg, WPARAM wp, LPARAM lp) {
    GDIBackend* self = nullptr;
    if (msg == WM_NCCREATE) {
        auto* cs = reinterpret_cast<CREATESTRUCTW*>(lp);
        self = reinterpret_cast<GDIBackend*>(cs->lpCreateParams);
        SetWindowLongPtrW(hWnd, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(self));
    } else {
        self = reinterpret_cast<GDIBackend*>(GetWindowLongPtrW(hWnd, GWLP_USERDATA));
    }
    if (self) return self->WndProc(hWnd, msg, wp, lp);
    return DefWindowProcW(hWnd, msg, wp, lp);
}

LRESULT GDIBackend::WndProc(HWND hWnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_TIMER: {
        if (wp == TIMER_REPAINT) {
            InvalidateRect(hWnd, nullptr, FALSE);
        } else if (wp == TIMER_RESYNC) {
            SyncToTarget();
        }
        return 0;
    }
    case WM_PAINT: {
        PAINTSTRUCT ps{};
        HDC hdc = BeginPaint(hWnd, &ps);
        if (hdc) {
            RECT rc{};
            GetClientRect(hWnd, &rc);
            Render(hdc, rc);
            EndPaint(hWnd, &ps);
        }
        return 0;
    }
    case WM_ERASEBKGND:
        // We handle background fill in WM_PAINT; skip default erase to avoid flicker.
        return 1;
    case WM_NCHITTEST:
        // Click-through (WS_EX_TRANSPARENT also covers this, belt-and-braces).
        return HTTRANSPARENT;
    case WM_CLOSE:
        DestroyWindow(hWnd);
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hWnd, msg, wp, lp);
}

} // anonymous namespace

namespace Overlay {

Backend* CreateGDI() {
    return new GDIBackend();
}

} // namespace Overlay
