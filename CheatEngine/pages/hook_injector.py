"""
Hook Injector page — works on any exe via the new hook_new.dll
- Auto-detects target mode (D3D11/D3D12/Windowed GUI/Console)
- Mode-aware controls (overlay disabled on Console)
- Built-in Lua REPL
"""

import os
import threading
import tkinter as tk
from tkinter import filedialog

from ui.base_page import BasePage
from ui.widgets import (
    ModernButton,
    ModernCheckbox,
    ModernLabel,
    SectionHeader,
)
from pages.process_attachment import get_pid_process
import utils.injector as injector


# Modes reported by the DLL via INJECT_OK:<mode> / MODE:<mode>
_OVERLAY_MODES = {"D3D11_Game", "D3D12_Game", "Windowed_GUI"}

# Per-mode visual config: (badge_text, badge_color_key, blurb)
_MODE_DESCRIPTORS = {
    "D3D11_Game":   ("D3D11 GAME",   "success", "Game detected - full overlay available."),
    "D3D12_Game":   ("D3D12 GAME",   "success", "Game detected - full overlay available."),
    "Windowed_GUI": ("WINDOWED GUI", "accent",  "GUI app - external transparent overlay."),
    "Console":      ("CONSOLE",      "warning", "Console process - no overlay, but Lua + memory commands still work."),
    "Unknown":      ("UNKNOWN",      "text_muted", "Mode not yet reported."),
}

_PIPE_NAME = "pyngine_hook"


class HookInjectorPage(BasePage):
    """
    Page for the universal hook injector (hook_new.dll).
    Mode-aware UI plus a Lua REPL and proxy-DLL helper.
    """

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------
    def build_ui(self):
        colors = self.get_theme_colors()
        bg = self.bg_color
        card_bg = colors["card_bg"]

        # ---------- State ----------
        self.injected = False
        self.detected_mode = None         # str | None
        self.pipe = None                  # injector.HookPipe | None
        self.pipe_reader_thread = None    # threading.Thread | None
        self._stop_reader = threading.Event()

        # ---------- Main layout ----------
        main = tk.Frame(self, bg=bg)
        main.pack(fill="both", expand=True, padx=40, pady=30)

        # Header
        header = tk.Frame(main, bg=bg)
        header.pack(fill="x", pady=(0, 18))
        ModernLabel(header, text="Hook Injector", variant="title").pack(anchor="w")
        ModernLabel(
            header,
            text="Universal injector - games, GUI apps, even consoles. Detects mode automatically.",
            variant="subtitle",
        ).pack(anchor="w", pady=(4, 0))

        # Two-column body
        body = tk.Frame(main, bg=bg)
        body.pack(fill="both", expand=True)

        left = tk.Frame(body, bg=bg)
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))

        right = tk.Frame(body, bg=bg)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))

        # Build cards
        self._build_inject_card(left, card_bg)
        self._build_overlay_card(left, card_bg)
        self._build_proxy_card(left, card_bg)

        self._build_lua_card(right, card_bg)

        # Initial UI state for mode
        self._update_mode_ui(None)

    # ------------------------------------------------------------------
    # Card builders
    # ------------------------------------------------------------------
    def _build_inject_card(self, parent, card_bg):
        colors = self.get_theme_colors()

        card = tk.Frame(parent, bg=card_bg, padx=20, pady=20)
        card.pack(fill="x")
        self._add_border(card, card_bg)

        SectionHeader(card, title="Injection").pack(anchor="w", pady=(0, 10))

        # Status row
        status_row = tk.Frame(card, bg=card_bg)
        status_row.pack(fill="x", pady=(0, 12))

        self.status_indicator = tk.Canvas(
            status_row, width=14, height=14, bg=card_bg, highlightthickness=0
        )
        self.status_indicator.pack(side="left", padx=(0, 10))
        self._draw_status_indicator(colors["error"])

        self.status_text = ModernLabel(
            status_row, text="Not injected", variant="body", bg=card_bg
        )
        self.status_text.pack(side="left")

        # Mode badge (hidden until injection)
        badge_row = tk.Frame(card, bg=card_bg)
        badge_row.pack(fill="x", pady=(0, 12))

        ModernLabel(badge_row, text="Mode:", variant="muted", bg=card_bg).pack(
            side="left", padx=(0, 8)
        )

        self.mode_badge = tk.Label(
            badge_row,
            text="  -  ",
            bg=colors["card_bg_alt"],
            fg=colors["text_muted"],
            font=("Segoe UI Semibold", 9),
            padx=10,
            pady=3,
        )
        self.mode_badge.pack(side="left")

        self.mode_blurb = ModernLabel(
            card, text="", variant="muted", bg=card_bg
        )
        self.mode_blurb.pack(anchor="w", pady=(0, 12))

        # Action buttons
        btn_row = tk.Frame(card, bg=card_bg)
        btn_row.pack(fill="x")

        self.inject_btn = ModernButton(
            btn_row, text="Inject Hook", accent=True, width=160,
            command=self._toggle_inject,
        )
        self.inject_btn.pack(side="left")

        self.detach_btn = ModernButton(
            btn_row, text="Detach", width=120,
            command=self._detach,
        )
        self.detach_btn.pack(side="left", padx=(10, 0))
        self.detach_btn.configure(state="disabled")

    def _build_overlay_card(self, parent, card_bg):
        colors = self.get_theme_colors()

        card = tk.Frame(parent, bg=card_bg, padx=20, pady=20)
        card.pack(fill="x", pady=(15, 0))
        self._add_border(card, card_bg)

        SectionHeader(card, title="Overlay").pack(anchor="w", pady=(0, 12))

        # Crosshair toggle
        self.crosshair_var = tk.BooleanVar(value=False)
        self.chk_crosshair = ModernCheckbox(
            card,
            text="Show Crosshair (center)",
            variable=self.crosshair_var,
            command=self._toggle_crosshair,
        )
        self.chk_crosshair.pack(anchor="w", pady=(0, 10))
        self.chk_crosshair.configure(state="disabled")

        # Clear overlay button
        self.clear_btn = ModernButton(
            card, text="Clear Overlay", width=160, command=self._clear_overlay
        )
        self.clear_btn.pack(anchor="w", pady=(0, 10))
        self.clear_btn.configure(state="disabled")

        # Mode-disabled banner
        self.overlay_banner = tk.Label(
            card,
            text="Overlay unavailable for this target.",
            bg=colors["bg"],
            fg=colors["warning"],
            font=("Segoe UI", 9, "italic"),
            padx=10,
            pady=6,
            anchor="w",
            justify="left",
            wraplength=380,
        )
        # Packed/unpacked dynamically in _update_mode_ui

    def _build_lua_card(self, parent, card_bg):
        colors = self.get_theme_colors()

        card = tk.Frame(parent, bg=card_bg, padx=20, pady=20)
        card.pack(fill="both", expand=True)
        self._add_border(card, card_bg)

        SectionHeader(card, title="Lua Console").pack(anchor="w", pady=(0, 10))

        ModernLabel(
            card,
            text="Type Lua and press Execute. Replies and print() output appear below.",
            variant="muted",
            bg=card_bg,
        ).pack(anchor="w", pady=(0, 8))

        # Input
        self.lua_input = tk.Text(
            card,
            height=4,
            bg=colors["input_bg"],
            fg=colors["text_code"],
            insertbackground=colors["text"],
            relief="flat",
            font=("Consolas", 10),
            wrap="word",
        )
        self.lua_input.pack(fill="x", pady=(0, 8))
        self.lua_input.insert("1.0", "print('hello from python')")

        # Buttons
        btn_row = tk.Frame(card, bg=card_bg)
        btn_row.pack(fill="x", pady=(0, 10))

        self.exec_btn = ModernButton(
            btn_row, text="Execute", width=120, accent=True,
            command=self._execute_lua,
        )
        self.exec_btn.pack(side="left", padx=(0, 6))

        self.reload_btn = ModernButton(
            btn_row, text="Reload Scripts", width=140,
            command=self._reload_scripts,
        )
        self.reload_btn.pack(side="left", padx=(0, 6))

        self.scripts_btn = ModernButton(
            btn_row, text="Open Scripts Folder", width=160,
            command=self._open_scripts_folder,
        )
        self.scripts_btn.pack(side="left")

        # Output
        ModernLabel(card, text="Output", variant="muted", bg=card_bg).pack(
            anchor="w", pady=(4, 4)
        )
        self.lua_output = tk.Text(
            card,
            height=14,
            bg=colors["deep_bg"],
            fg=colors["text_code"],
            relief="flat",
            font=("Consolas", 9),
            wrap="word",
            state="disabled",
        )
        self.lua_output.pack(fill="both", expand=True)

    def _build_proxy_card(self, parent, card_bg):
        """Port of the proxy DLL card from graphics_hook.py."""
        colors = self.get_theme_colors()

        card = tk.Frame(parent, bg=card_bg, padx=20, pady=20)
        card.pack(fill="x", pady=(15, 0))
        self._add_border(card, card_bg)

        header_row = tk.Frame(card, bg=card_bg)
        header_row.pack(fill="x", pady=(0, 10))

        icon_canvas = tk.Canvas(
            header_row, width=40, height=40, bg=card_bg, highlightthickness=0
        )
        icon_canvas.pack(side="left", padx=(0, 12))
        icon_canvas.create_oval(2, 2, 38, 38, fill=colors["accent_dark"], outline="")
        icon_canvas.create_text(
            20, 20, text="P", font=("Segoe UI Semibold", 14), fill="white"
        )

        title_frame = tk.Frame(header_row, bg=card_bg)
        title_frame.pack(side="left", fill="x", expand=True)
        ModernLabel(title_frame, text="Proxy DLL Loader", variant="header").pack(anchor="w")
        ModernLabel(
            title_frame,
            text="No injection required - works with anti-cheat",
            variant="muted",
        ).pack(anchor="w")

        info_frame = tk.Frame(card, bg=colors["panel_bg"], padx=15, pady=12)
        info_frame.pack(fill="x", pady=(10, 15))
        info_frame.configure(
            highlightbackground=colors["border_subtle"], highlightthickness=1
        )

        tk.Label(
            info_frame,
            text=(
                "Creates dinput8.dll + the hook DLL\n"
                "Place in game folder, launch game normally\n"
                "Hook loads automatically at startup"
            ),
            bg=colors["panel_bg"],
            fg=colors["text_muted"],
            font=("Segoe UI", 10),
            justify="left",
        ).pack(anchor="w")

        self.proxy_btn = ModernButton(
            card,
            text="Generate Proxy DLL",
            accent=True,
            width=200,
            command=self._build_proxy,
        )
        self.proxy_btn.pack(anchor="w", pady=(5, 0))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _add_border(self, frame, bg_color):
        colors = self.get_theme_colors()
        frame.configure(
            highlightbackground=colors["border_subtle"],
            highlightthickness=1,
            bg=bg_color,
        )

    def _draw_status_indicator(self, color):
        self.status_indicator.delete("all")
        self.status_indicator.create_oval(2, 2, 12, 12, fill=color, outline=color)

    def _set_status(self, text, color_key="text"):
        colors = self.get_theme_colors()
        fg = colors.get(color_key, colors["text"])
        self.status_text.config(text=text, fg=fg)

    def _append_output(self, line):
        self.lua_output.configure(state="normal")
        self.lua_output.insert("end", line + "\n")
        self.lua_output.see("end")
        self.lua_output.configure(state="disabled")

    # ------------------------------------------------------------------
    # Injection flow
    # ------------------------------------------------------------------
    def _toggle_inject(self):
        if self.injected:
            # The single inject button doesn't double as detach; detach has its own
            # button. This is here just in case (no-op).
            return

        colors = self.get_theme_colors()
        pid = get_pid_process()
        if not pid:
            self._set_status("No process attached!", "error")
            return

        dll_path = os.path.abspath(os.path.join("hook_new", "builds", "hook_new.dll"))
        if not os.path.exists(dll_path):
            self._set_status(f"DLL not found: {dll_path}", "error")
            return

        # Yellow = injecting / waiting
        self._draw_status_indicator(colors["warning"])
        self._set_status(f"Injecting into PID {pid}...", "warning")
        self.inject_btn.configure(state="disabled")

        t = threading.Thread(
            target=self._do_inject_thread, args=(pid, dll_path), daemon=True
        )
        t.start()

    def _do_inject_thread(self, pid, dll_path):
        """Runs on a background thread. UI updates marshaled via after(0, ...)."""
        ok = False
        try:
            ok = injector.inject_dll(pid, dll_path)
        except (OSError, ctypes_error_types()) as e:
            self.after(0, lambda: self._set_status(f"Inject error: {e}", "error"))
            self.after(0, lambda: self.inject_btn.configure(state="normal"))
            return

        if not ok:
            self.after(0, lambda: self._set_status("Injection failed", "error"))
            self.after(0, lambda: self._draw_status_indicator(self.get_theme_colors()["error"]))
            self.after(0, lambda: self.inject_btn.configure(state="normal"))
            return

        # Connect to the pipe (also blocking, kept on this thread)
        pipe = injector.open_pipe(_PIPE_NAME, timeout_s=8.0)
        if pipe is None:
            self.after(0, lambda: self._set_status(
                "Injected, but pipe never opened", "warning"))
            self.after(0, lambda: self.inject_btn.configure(state="normal"))
            return

        self.pipe = pipe
        self.injected = True
        self._stop_reader.clear()

        # Spawn the reader before flipping UI so the reader is ready for the
        # very first INJECT_OK message the DLL emits.
        self.pipe_reader_thread = threading.Thread(
            target=self._pipe_reader_loop, daemon=True
        )
        self.pipe_reader_thread.start()

        def _on_connected():
            colors = self.get_theme_colors()
            self._draw_status_indicator(colors["success"])
            self._set_status(f"Injected into PID {pid} - awaiting mode", "success")
            self.inject_btn.configure(text="Injected", state="disabled")
            self.detach_btn.configure(state="normal")

        self.after(0, _on_connected)

        # If the DLL was injected before we connected, ask it for its mode.
        injector_pipe = self.pipe
        if injector_pipe is not None:
            injector_pipe.write_line("QUERY:MODE")

    def _pipe_reader_loop(self):
        """Background loop: read lines from the pipe and dispatch to UI."""
        pipe = self.pipe
        while pipe is not None and not self._stop_reader.is_set():
            line = pipe.read_line()
            if line is None:
                # Pipe closed by remote / error
                self.after(0, self._on_pipe_closed)
                return
            if not line:
                continue
            # Marshal back to UI thread
            self.after(0, lambda l=line: self._on_pipe_message(l))

    def _on_pipe_closed(self):
        if not self.injected:
            return
        colors = self.get_theme_colors()
        self._set_status("Pipe closed by target", "error")
        self._draw_status_indicator(colors["error"])
        # Don't auto-detach the rest of the UI; user can click Detach to reset.

    def _on_pipe_message(self, line):
        """Handle a single line from the DLL. Runs on the UI thread."""
        if line.startswith("INJECT_OK:"):
            mode = line.split(":", 1)[1].strip()
            self.detected_mode = mode
            self._update_mode_ui(mode)
            self._set_status(f"Injected - {mode}", "success")
            self._append_output(f"[hook] mode = {mode}")
            return

        if line.startswith("MODE:"):
            mode = line.split(":", 1)[1].strip()
            self.detected_mode = mode
            self._update_mode_ui(mode)
            self._append_output(f"[hook] mode = {mode}")
            return

        # Anything else: route to console output
        self._append_output(line)

    # ------------------------------------------------------------------
    # Mode UI gating
    # ------------------------------------------------------------------
    def _update_mode_ui(self, mode_str):
        colors = self.get_theme_colors()

        desc = _MODE_DESCRIPTORS.get(mode_str) if mode_str else None
        if desc is None:
            badge_text = "  -  "
            badge_color = colors["text_muted"]
            blurb = "Awaiting injection."
            overlay_ok = False
        else:
            badge_text, color_key, blurb = desc
            badge_color = colors.get(color_key, colors["text_muted"])
            overlay_ok = mode_str in _OVERLAY_MODES

        # Badge: colored pill with dark text for contrast on bright colors
        self.mode_badge.configure(
            text=f"  {badge_text}  ",
            bg=badge_color,
            fg="#000000" if mode_str in _OVERLAY_MODES or mode_str == "Console" else "#ffffff",
        )
        self.mode_blurb.configure(text=blurb)

        # Gate overlay controls
        new_state = "normal" if overlay_ok else "disabled"
        self.chk_crosshair.configure(state=new_state)
        self.clear_btn.configure(state=new_state)

        # Show/hide explanatory banner
        if overlay_ok or mode_str is None:
            try:
                self.overlay_banner.pack_forget()
            except tk.TclError:
                pass
        else:
            if mode_str == "Console":
                text = "Console process - no overlay, but Lua + memory commands still work."
            else:
                text = "Overlay unavailable for this target."
            self.overlay_banner.configure(text=text)
            self.overlay_banner.pack(fill="x", pady=(4, 0))

    # ------------------------------------------------------------------
    # Pipe command helpers
    # ------------------------------------------------------------------
    def _send_command(self, cmd):
        if not self.injected or self.pipe is None:
            self._append_output(f"[ignored - no pipe] {cmd}")
            return False
        ok = self.pipe.write_line(cmd)
        if not ok:
            self._set_status("Pipe write failed", "error")
        return ok

    def _execute_lua(self):
        code = self.lua_input.get("1.0", "end").strip()
        if not code:
            return

        # The IPC protocol is line-delimited, so multi-line Lua must be flattened
        # onto a single line. We wrap the user code in `do ... end` and replace
        # newlines with `; ` so statement boundaries are preserved without
        # breaking chunks like `if x then\n  ...\nend`. Trailing/embedded `;`
        # are harmless in Lua.
        flat = code.replace("\r\n", "\n").replace("\r", "\n")
        one_line = "; ".join(seg.strip() for seg in flat.split("\n") if seg.strip())
        payload = f"do {one_line} end"

        self._append_output(f"> {code}")
        self._send_command(f"LUA:{payload}")

    def _reload_scripts(self):
        self._send_command("RELOAD")
        self._append_output("[gui] RELOAD sent")

    def _toggle_crosshair(self, *_args):
        val = "1" if self.crosshair_var.get() else "0"
        self._send_command(f"CH:{val}")

    def _clear_overlay(self):
        self._send_command("CLEAR")

    def _open_scripts_folder(self):
        """Best-effort: open the scripts folder next to the target exe."""
        import ctypes  # local import - only used here

        pid = get_pid_process()
        if not pid:
            self._append_output("[gui] No process attached - cannot open scripts folder.")
            return

        try:
            hProcess = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
            if not hProcess:
                self._append_output("[gui] OpenProcess failed.")
                return
            try:
                buf = ctypes.create_unicode_buffer(1024)
                size = ctypes.c_uint(1024)
                if ctypes.windll.kernel32.QueryFullProcessImageNameW(
                    hProcess, 0, buf, ctypes.byref(size)
                ):
                    exe_dir = os.path.dirname(buf.value)
                    candidate = os.path.join(exe_dir, "scripts")
                    if not os.path.exists(candidate):
                        candidate = os.path.join(exe_dir, "Game", "scripts")
                    if os.path.exists(candidate):
                        os.startfile(candidate)  # noqa: S606 - Windows shell
                        self._append_output(f"[gui] Opened {candidate}")
                    else:
                        self._append_output(f"[gui] scripts folder not found near {exe_dir}")
            finally:
                ctypes.windll.kernel32.CloseHandle(hProcess)
        except OSError as e:
            self._append_output(f"[gui] open_scripts_folder error: {e}")

    # ------------------------------------------------------------------
    # Detach
    # ------------------------------------------------------------------
    def _detach(self):
        """Tear down our side of the pipe. DLL stays loaded in target."""
        colors = self.get_theme_colors()

        # Best-effort: tell the DLL we're going away. STOP isn't in the
        # documented protocol, so we send it but don't depend on a reply.
        # TODO(hook): add a real shutdown command in the DLL protocol.
        if self.pipe is not None:
            self.pipe.write_line("STOP")

        # Stop the reader thread first so it doesn't try to read from a closed
        # handle. read_line() will unblock with None as soon as we close().
        self._stop_reader.set()
        if self.pipe is not None:
            self.pipe.close()
        self.pipe = None

        # Join the reader (briefly) - it should exit as soon as read_line
        # returns None after the close above.
        if self.pipe_reader_thread is not None:
            self.pipe_reader_thread.join(timeout=0.5)
        self.pipe_reader_thread = None

        self.injected = False
        self.detected_mode = None

        self._draw_status_indicator(colors["error"])
        self._set_status("Not injected", "text")
        self.inject_btn.configure(text="Inject Hook", state="normal", accent=True)
        self.detach_btn.configure(state="disabled")
        self._update_mode_ui(None)

    # ------------------------------------------------------------------
    # Proxy DLL (ported from graphics_hook.py)
    # ------------------------------------------------------------------
    def _build_proxy(self):
        output_dir = filedialog.askdirectory(
            title="Select Game Folder (where to put dinput8.dll)"
        )
        if not output_dir:
            return

        try:
            from core.proxy_dll_generator import ProxyDLLGenerator
        except ImportError as e:
            self._set_status(f"Proxy generator unavailable: {e}", "error")
            return

        success, msg = ProxyDLLGenerator.build(output_dir)
        if success:
            self._set_status("Proxy DLL Created!", "success")
            self._append_output(f"[proxy] {msg}")
            try:
                import tkinter.messagebox as msgbox
                msgbox.showinfo("Proxy DLL Created", msg)
            except tk.TclError:
                pass
        else:
            self._set_status("Proxy build failed!", "error")
            self._append_output(f"[proxy] {msg}")


def ctypes_error_types():
    """Tuple of ctypes exception types we want to swallow during injection."""
    import ctypes
    return (ctypes.ArgumentError,)
