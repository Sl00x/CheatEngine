# CheatEngine — a Cheat Engine–style memory toolkit (educational)

A from-scratch reimplementation of the core ideas behind the classic
[Cheat Engine](https://www.cheatengine.org/): a Windows **memory scanner**,
**pointer scanner**, **debugger** and **DLL hook engine**, built as a learning
project for reverse engineering and the Win32 API.

The frontend is pure **Python + Tkinter** (no third‑party packages, Windows‑11
themed), driving the Win32 API through `ctypes`. The runtime overlay / scripting
layer is a separate **C++ hook DLL** that can be injected into a target process
and exposes a Lua 5.4 scripting console over a named pipe.

---

## ⚠️ Intended use / responsible use

This is an **educational reverse‑engineering tool**, in the same category as the
original open‑source Cheat Engine. It ships with its own toy test programs
(`TestTargetCpp`, `TestTarget`) so you can practice on software you built and own.

Use it **only** on:

- processes **you own or have written permission to analyze**;
- **single‑player / offline** software, for learning, debugging, modding or speedrun practice.

**Do not** use it to gain an advantage in **online / multiplayer games**, to bypass
anti‑cheat or DRM, or against any software whose terms of service forbid it. Doing
so is very likely a violation of those terms and may be illegal where you live.

The software is provided **as‑is, with no warranty**. You are solely responsible
for how you use it. Injecting DLLs and writing to another process's memory can
crash that process or corrupt data — expect it while learning.

---

## Features

### Python frontend (the GUI)

| Page | What it does |
|------|--------------|
| 🖥️ **Process List** | Enumerate running processes and attach the scanner to one (by PID). |
| 🔍 **Memory Scanner** | Classic CE‑style scanning: *Exact Value*, *Unknown Initial Value*, *Increased / Decreased / Changed / Unchanged*, *Value Between*, *Bigger / Smaller Than*. Types: Byte, 2/4/8 bytes, Float, Double, String. Results feed a **cheat table**. |
| 🔗 **Pointer Scan** | Find stable **static → offset → offset** pointer paths to a dynamic address, with a guided wizard that re‑validates stability across restarts. |
| 🔧 **Debugger** | Attach a debugger to the target (breakpoints / register inspection via the Win32 debug loop). |
| 🏷️ **Variables** | A cheat table / variable manager: name addresses and pointer paths, watch and edit their values live. |
| ⚙️ **Hook Injector** | Inject the C++ hook DLL into a target (classic `CreateRemoteThread` + `LoadLibrary`, or a generated `dinput8.dll` proxy that the target loads itself). |
| 📝 **Script Editor** | Write Lua and push it into the injected DLL over IPC for live execution / overlay drawing. |

### C++ hook DLL (the in‑process runtime)

- **Injection**: classic remote‑thread `LoadLibrary`, or a generated **proxy
  `dinput8.dll`** that forwards every export to the real system DLL while
  side‑loading the hook (DLL‑search‑order side‑loading).
- **Graphics overlay**: Direct3D 11 / 12 present‑hook based overlay for drawing
  crosshair / text / rectangles on top of the target.
- **Lua 5.4 scripting**: a full Lua engine (vendored under `hook/engine/deps/`)
  with C++↔Lua bindings, reloadable at runtime.
- **IPC**: a named‑pipe server with a line‑oriented command router, so the Python
  GUI (or any client) can drive the injected DLL.
- **.NET / CLR bridge** (gen‑1 hook): host the CLR inside the target to reach
  managed (C#) runtimes.

---

## Architecture

```
┌──────────────────────────────┐        attach / scan / write
│   Python + Tkinter GUI        │  ───────────────────────────────►  Target process
│   (ctypes → Win32 API)        │        (ReadProcessMemory /         (any Win32 app)
│                               │         WriteProcessMemory,
│   core/ : memory, pointers,   │         VirtualQueryEx walk)
│           debugger, injector  │
└───────────────┬──────────────┘
                │ inject DLL + named‑pipe IPC ("CMD:args\n")
                ▼
┌──────────────────────────────┐
│   C++ hook DLL (in‑process)   │
│   overlay (D3D11/12/GDI)      │
│   Lua 5.4 engine + bindings   │
│   IPC command router          │
└──────────────────────────────┘
```

Two generations of the hook live side by side:

- **`hook/`** — gen 1. Feature‑rich: D3D11/D3D12 overlay, CLR/C# engine, Lua engine,
  IPC, input hooks.
- **`hook_new/`** — gen 2, a clean **mode‑agnostic** rewrite (see
  [`hook_new/ARCHITECTURE.md`](CheatEngine/hook_new/ARCHITECTURE.md)). It boots on
  *any* process, detects the target mode (`D3D12 > D3D11 > Windowed_GUI > Console`)
  and falls back to a no‑op overlay when no graphics API is present. Pluggable
  overlay backends, named‑pipe IPC + command router, Lua 5.4. Built with CMake/MSVC
  (`/MT`, x64) to `builds/hook_new.dll`.

### IPC wire protocol (hook_new)

Text, newline‑terminated, one command per line (`CMD` or `CMD:args`):

| Command | Effect |
|---------|--------|
| `CH:1` / `CH:0` | Toggle crosshair on / off |
| `RELOAD` | Reload all Lua scripts → replies `RELOAD_OK:<n>` |
| `LUA:<code>` | Execute a Lua chunk → `LUA_OK` / `LUA_ERR` |
| `QUERY:MODE` | → `MODE:<name>` |
| `QUERY:OVERLAY` | → `OVERLAY:<name>` |
| `CLEAR` | Clear all overlay elements |

On successful attach the DLL pushes `INJECT_OK:<mode_name>` back to the client.

---

## Project layout

```
CheatEngine/
├─ CheatEngine.slnx            # Visual Studio solution
├─ CheatEngine/                # Python application
│  ├─ CheatEngine.py           # entry point (builds the GUI, registers pages)
│  ├─ core/                    # memory_manager, pointer_scanner, cheat_table,
│  │                           # debug_manager, injector/proxy/launcher generators
│  ├─ pages/                   # one module per GUI page (scanner, pointer_scan, …)
│  ├─ ui/                      # Windows‑11 theme, borderless window, widgets
│  ├─ utils/                   # winapi ctypes wrappers, injector, constants
│  ├─ hook/                    # gen‑1 C++ hook DLL (+ vendored Lua 5.4 in deps/)
│  └─ hook_new/                # gen‑2 C++ hook DLL (CMake, mode‑agnostic)
├─ TestTargetCpp/              # C++ console test target (pointer‑scan practice)
└─ TestTarget/                 # C#/.NET 8 Windows test target
```

---

## Requirements

- **Windows 10 / 11**, 64‑bit.
- **Python 3.9+** (uses only the standard library, incl. `tkinter` — no `pip install` needed).
- Run as **Administrator** to attach to and read/write most processes.
- To build the C++ hook DLL: **CMake + a C++17 MSVC toolchain** (Visual Studio Build Tools).
- To build the `dinput8.dll` proxy from the GUI: **MinGW‑w64 `g++`** on `PATH`
  (or at one of the paths probed in `core/proxy_dll_generator.py`).

## Running the GUI

```powershell
cd CheatEngine\CheatEngine
python CheatEngine.py        # run an elevated terminal to attach to other processes
```

Then: **Process List** → pick a process → **Memory Scanner** to search for a value,
narrow it with successive scans, and send finds to **Variables** to edit them live.

## Building the C++ hook (gen 2)

```powershell
cd CheatEngine\CheatEngine\hook_new
cmake -S . -B build -A x64
cmake --build build --config Release   # → builds/hook_new.dll
```

Inject `hook_new.dll` from the **Hook Injector** page, then drive it from the
**Script Editor** (sends `LUA:` / `RELOAD` / `CH:` over the named pipe).

## Test targets

Two self‑contained programs to practice on (you own them, so they're fair game):

- **`TestTargetCpp`** — a C++ console app with a `GameState { HP, Money, Speed }`
  reached through a **global pointer** (`g_pState`). The heap address changes every
  launch, but the static base (`exe + fixed offset`) does not — the textbook case for
  learning pointer scanning. It prints its own addresses so you can check your results.
- **`TestTarget`** — a C#/.NET 8 Windows app for exercising the managed/CLR path.

---

## Status & roadmap

- ✅ Python GUI: process attach, value scanner, pointer scan, variables, injector, script editor.
- ✅ `hook/` gen‑1: D3D11/12 overlay, Lua, IPC, CLR bridge.
- 🚧 `hook_new/` gen‑2: core + IPC + Lua working; D3D11/D3D12/GDI overlay backends are
  wave‑2 stubs (Null backend ships and is the fallback).

## Credits

- Inspired by Eric Heijnen's [Cheat Engine](https://www.cheatengine.org/).
- Bundles **[Lua 5.4](https://www.lua.org/)** (MIT) under `CheatEngine/hook/engine/deps/`.

## License

Released under the **MIT License** — see [`LICENSE`](LICENSE). Vendored Lua retains its
own MIT license.
