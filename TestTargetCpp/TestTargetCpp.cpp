// TestTargetCpp.cpp
//
// Mini test target for the CheatEngine clone's pointer scanner.
//
// This is the "textbook" case for CE-style pointer scanning:
//   - g_pState is a GLOBAL pointer => lives in the .data section
//     of TestTargetCpp.exe at a FIXED offset relative to the module base
//     (e.g. TestTargetCpp.exe + 0x1A340 — this is the GREEN static address).
//   - g_pState's VALUE points to a heap allocation that changes every launch
//     AND every time you press [r] to restart the simulation.
//   - HP, Money, Speed sit at fixed offsets inside the GameState struct.
//
// Expected pointer scan result:
//     TestTargetCpp.exe + 0x???   ->  +0x0   (HP)
//     TestTargetCpp.exe + 0x???   ->  +0x4   (Money)
//     TestTargetCpp.exe + 0x???   ->  +0x8   (Speed)
//
// The "???" stays the same across restarts — that's the static base
// the wizard should find with stability 3/3 after two restarts.

#include <iostream>
#include <iomanip>
#include <sstream>
#include <string>
#include <thread>
#include <chrono>
#include <atomic>
#include <algorithm>
#include <conio.h>
#include <windows.h>

struct GameState {
    int   HP;      // +0
    int   Money;   // +4
    float Speed;   // +8
    int   Pad;     // +12  (keep struct = 16 bytes)
};

// === THE STATIC BASE ===
// Lives in .data of TestTargetCpp.exe.  &g_pState is the address
// CE/your wizard should converge on as the green base.
GameState* g_pState = nullptr;

std::atomic<bool> g_running{true};
std::atomic<bool> g_tickPaused{false};
std::atomic<bool> g_dirty{true};

static void AllocateState() {
    if (g_pState) { delete g_pState; g_pState = nullptr; }
    g_pState = new GameState{ 100, 500, 1.0f, 0 };
    g_dirty = true;
}

static void TickThread() {
    while (g_running) {
        std::this_thread::sleep_for(std::chrono::seconds(1));
        if (g_tickPaused) continue;
        if (g_pState && g_pState->HP > 0) {
            g_pState->HP -= 1;
            g_dirty = true;
        }
    }
}

static void Render() {
    system("cls");
    std::cout << "===== TestTarget C++  (for CheatEngine clone) =====\n\n";

    if (!g_pState) { std::cout << "(no state)\n"; return; }

    std::cout << "  HP    : " << g_pState->HP << "\n";
    std::cout << "  Money : " << g_pState->Money << "\n";
    std::cout << "  Speed : " << std::fixed << std::setprecision(2) << g_pState->Speed << "\n\n";

    auto hex = [](uintptr_t v) {
        std::ostringstream oss;
        oss << "0x" << std::hex << std::uppercase << v;
        return oss.str();
    };

    std::cout << "Dynamic (heap, change each [r] restart):\n";
    std::cout << "  GameState : " << hex((uintptr_t)g_pState)                  << "\n";
    std::cout << "  HP    @   : " << hex((uintptr_t)&g_pState->HP)             << "\n";
    std::cout << "  Money @   : " << hex((uintptr_t)&g_pState->Money)          << "\n";
    std::cout << "  Speed @   : " << hex((uintptr_t)&g_pState->Speed)          << "\n\n";

    std::cout << "STATIC base (this is the GREEN address — fixed offset in exe):\n";
    std::cout << "  &g_pState : " << hex((uintptr_t)&g_pState)                 << "\n";

    HMODULE mod = GetModuleHandleW(NULL);
    uintptr_t modBase = (uintptr_t)mod;
    if (modBase) {
        uintptr_t offset = (uintptr_t)&g_pState - modBase;
        std::cout << "  module    : " << hex(modBase) << "\n";
        std::cout << "  => exe + 0x" << std::hex << std::uppercase << offset << std::dec
                  << "   <-- pointer scan should converge here\n";
    }

    std::cout << "\nAuto-tick: " << (g_tickPaused ? "PAUSED" : "ON (HP -1 / sec)") << "\n\n";
    std::cout << "Commands:\n"
              << "  [1] -HP 10   [2] +Money 100   [3] +Speed 0.5\n"
              << "  [r] Restart simulation    [p] Pause/resume tick    [q] Quit\n";
}

int main() {
    // Disable cmd quick-edit so accidental clicks don't pause the program.
    HANDLE hIn = GetStdHandle(STD_INPUT_HANDLE);
    DWORD mode = 0;
    if (GetConsoleMode(hIn, &mode)) {
        mode &= ~ENABLE_QUICK_EDIT_MODE;
        mode |= ENABLE_EXTENDED_FLAGS;
        SetConsoleMode(hIn, mode);
    }

    SetConsoleTitleW(L"TestTarget C++ - for CheatEngine clone");

    AllocateState();
    std::thread tick(TickThread);

    while (g_running) {
        if (g_dirty.exchange(false)) Render();

        if (_kbhit()) {
            int c = _getch();
            switch (c) {
                case '1': if (g_pState) g_pState->HP = (std::max)(0, g_pState->HP - 10); break;
                case '2': if (g_pState) g_pState->Money += 100; break;
                case '3': if (g_pState) g_pState->Speed += 0.5f; break;
                case 'r': case 'R': AllocateState(); break;
                case 'p': case 'P': g_tickPaused = !g_tickPaused; break;
                case 'q': case 'Q': g_running = false; break;
                default: continue;
            }
            g_dirty = true;
        } else {
            std::this_thread::sleep_for(std::chrono::milliseconds(50));
        }
    }

    tick.join();
    if (g_pState) { delete g_pState; g_pState = nullptr; }
    return 0;
}
