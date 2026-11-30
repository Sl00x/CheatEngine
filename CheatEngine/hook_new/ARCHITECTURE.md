# hook_new architecture

Mode-agnostic Windows DLL injector. Boots on ANY process; falls back to a
no-op overlay if no graphics API is present.

## Layout
- `core/`       - DLL entry, TLS boot, logger, mode detection, detour helper
- `overlay/`    - Pluggable overlay backends (Null shipped; D3D11/D3D12/GDI are wave2 stubs)
- `ipc/`        - Named-pipe server + line-oriented command router
- `scripting/`  - Lua 5.4 engine wrapper + C++<->Lua bindings
- `CMakeLists.txt` builds `builds/hook_new.dll` (MSVC, /MT, x64)

## Public API (one-liners)
- `Log::Init/Info/Warn/Error`           - thread-safe timestamped file log
- `Mode::Detect() -> TargetMode`        - D3D12 > D3D11 > Windowed_GUI > Console
- `Mode::Name(TargetMode) -> const char*`
- `Overlay::Backend`                    - abstract: Initialize/Shutdown/IsReady/Name + Draw{Crosshair,Text,Rect}/ClearAll
- `Overlay::Create{D3D11,D3D12,GDI,Null}()` - factories; may return nullptr (wave2 stubs do)
- `Overlay::CreateForMode(int)`         - never returns nullptr (falls back to Null)
- `IPC::Start(name, handler)/Stop()/SendBack(msg)` - pipe at `\\.\pipe\<name>`
- `IPC::CommandRouter::{Register,Dispatch}` - "CMD:args" parser
- `Scripting::{Initialize,Shutdown,LoadFile,ExecuteString,ReloadAll,SetScriptsDir}`
- `Scripting::RegisterBindings(lua_State*)` - called from lua_engine.cpp

## IPC wire format
- Text, newline-terminated, one command per line.
- Outbound from client: `CMD` or `CMD:args` (colon is the first separator only; args may contain colons).
- Inbound to client (`SendBack`): convention `TAG[:payload]`.
- Built-in commands (registered in `core/main.cpp`):
  - `CH:1` / `CH:0`     - toggle crosshair
  - `RELOAD`            - reload Lua scripts; replies `RELOAD_OK:<n>`
  - `LUA:<code>`        - execute Lua chunk; replies `LUA_OK` or `LUA_ERR`
  - `QUERY:MODE`        - replies `MODE:<name>`
  - `QUERY:OVERLAY`     - replies `OVERLAY:<name>`
  - `CLEAR`             - clear all overlay elements
- Announce-on-attach: `INJECT_OK:<mode_name>` is pushed once MainThread is up.

## Adding a new IPC command
In `core/main.cpp::MainThread`, after the existing `g_router.Register(...)`
calls, add: `g_router.Register("MYCMD", [](const std::string& args){ ... });`

## Adding a new overlay backend
1. Create `overlay/overlay_<name>.{hpp,cpp}` implementing `Overlay::Backend`.
2. Define a factory `Overlay::Create<Name>()` returning `new <Name>Backend()`.
3. Declare it in `overlay/overlay.hpp` next to the existing factories.
4. Wire it into `Overlay::CreateForMode()` in `overlay/overlay_null.cpp`.
