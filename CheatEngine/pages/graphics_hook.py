"""
Graphics Hook Page - Direct3D Hook and Visual Overlays.
"""

import tkinter as tk
from tkinter import filedialog
import threading
import time
import ctypes
from ctypes import wintypes
from ui.base_page import BasePage
from ui.widgets import (
    ModernButton,
    ModernEntry,
    ModernLabel,
    ModernCheckbox,
    SectionHeader,
    ModernCard
)
from pages.process_attachment import get_pid_process
import utils.injector as injector
import os

class GraphicsHookPage(BasePage):
    """
    Page for Graphics Hooks: Crosshair, Overlay, Wallhack.
    Uses Direct3D 11 hooking via d3dhook.dll.
    """
    
    def _monitor_process(self):
        """Monitors process vitality and hook status."""
        colors = self.get_theme_colors()
        pid = get_pid_process()
        
        # 1. Check Process Existence
        is_running = False
        if pid:
            try:
                # Robust Windows check
                PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
                STILL_ACTIVE = 259
                
                hProc = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
                if hProc:
                    exit_code = ctypes.c_ulong()
                    if ctypes.windll.kernel32.GetExitCodeProcess(hProc, ctypes.byref(exit_code)):
                        if exit_code.value == STILL_ACTIVE:
                            is_running = True
                    ctypes.windll.kernel32.CloseHandle(hProc)
            except (ctypes.ArgumentError, OSError, AttributeError):
                is_running = False
        
        if not is_running and self.hook_injected:
            # Process died or detached
            self.hook_injected = False
            self.hook_btn.configure(text="Inject D3D Hook", state="normal", accent=True)
            self.status_indicator.delete("all")
            self.status_indicator.create_oval(2, 2, 10, 10, fill=colors["error"], outline="")
            self.status_text.config(text="Process Detached", fg=colors["error"])
            self.dx_version_label.config(text="DX: ???", fg=colors["text_muted_alt"])
            if self.pipe_handle:
                try: 
                    self.pipe_handle.close() 
                except (OSError, AttributeError): pass
                self.pipe_handle = None

        if self.hook_injected and pid:
            try:
                # Get Game Directory
                log_path = "pyngine_log.txt" # Fallback
                
                PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
                hProcess = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
                if hProcess:
                    buf = ctypes.create_unicode_buffer(1024)
                    size = ctypes.c_uint(1024)
                    if ctypes.windll.kernel32.QueryFullProcessImageNameW(hProcess, 0, buf, ctypes.byref(size)):
                        exe_path = buf.value
                        exe_dir = os.path.dirname(exe_path)
                        log_path = os.path.join(exe_dir, "pyngine_log.txt")
                    ctypes.windll.kernel32.CloseHandle(hProcess)

                if os.path.exists(log_path):
                    with open(log_path, "r") as f:
                        content = f.read()
                        if "D3D12 Hook Success" in content:
                            self.dx_version_label.config(text="DirectX 12", fg="#9b59b6")
                        elif "D3D11 Hook Success" in content:
                            self.dx_version_label.config(text="DirectX 11", fg="#3498db")
            except Exception:
                pass

        self.after(2000, self._monitor_process)
    
    def build_ui(self):
        colors = self.get_theme_colors()
        bg = self.bg_color
        card_bg = colors["card_bg"]
        
        # State
        self.hook_injected = False
        self.pipe_handle = None
        
        # Main container
        main_container = tk.Frame(self, bg=bg)
        main_container.pack(fill="both", expand=True, padx=40, pady=30)
        
        # Header
        header_frame = tk.Frame(main_container, bg=bg)
        header_frame.pack(fill="x", pady=(0, 20))
        
        ModernLabel(header_frame, text="Lua Engine Injector", variant="title").pack(anchor="w")
        ModernLabel(header_frame, text="Inject Lua 5.4 Environment, Render Visuals, and Hack Memory.", 
                   variant="subtitle").pack(anchor="w", pady=(4, 0))
        
        # Status Card
        status_card = tk.Frame(main_container, bg=card_bg, padx=20, pady=20)
        status_card.pack(fill="x", pady=(0, 20))
        self._add_border(status_card, card_bg)
        
        SectionHeader(status_card, title="Direct3D Hook Status").pack(anchor="w", pady=(0, 10))
        
        self.status_indicator = tk.Canvas(status_card, width=12, height=12, bg=card_bg, highlightthickness=0)
        self.status_indicator.pack(side="left", padx=(0, 10))
        self.status_indicator.create_oval(2, 2, 10, 10, fill=colors["error"], outline="") # Red initially
        
        self.status_text = ModernLabel(status_card, text="Hook not active", variant="muted")
        self.status_text.pack(side="left")
        
        # Spacer
        tk.Label(status_card, text="", bg=card_bg, width=2).pack(side="left")
        
        # DX Version
        self.dx_version_label = ModernLabel(status_card, text="DX: ???", variant="muted")
        self.dx_version_label.pack(side="left")
        
        # Start Process Monitor
        self.after(2000, self._monitor_process)
        
        # Controls Container
        controls_frame = tk.Frame(main_container, bg=bg)
        controls_frame.pack(fill="both", expand=True)
        
        # Left Column - Visuals
        left_col = tk.Frame(controls_frame, bg=bg)
        left_col.pack(side="left", fill="both", expand=True, padx=(0, 10))
        
        # Visual Elements Card
        visuals_card = tk.Frame(left_col, bg=card_bg, padx=20, pady=20)
        visuals_card.pack(fill="x", anchor="n")
        self._add_border(visuals_card, card_bg)
        
        SectionHeader(visuals_card, title="Visual Elements").pack(anchor="w", pady=(0, 15))
        
        # Enable Hook Button
        self.hook_btn = ModernButton(visuals_card, text="Inject D3D Hook", accent=True, width=150, 
                                     command=self._toggle_hook)
        self.hook_btn.pack(anchor="w", pady=(0, 20))
        
        # Crosshair Toggle
        self.crosshair_var = tk.BooleanVar(value=False)
        self.chk_crosshair = ModernCheckbox(visuals_card, text="Show Crosshair (Center)", 
                                            variable=self.crosshair_var, command=self._update_settings)
        self.chk_crosshair.pack(anchor="w", pady=(0, 10))
        
        # Overlay Text Toggle (Future)
        self.overlay_var = tk.BooleanVar(value=False)
        self.chk_overlay = ModernCheckbox(visuals_card, text="Show Text Overlay (Disabled in v1)", 
                                          variable=self.overlay_var, command=self._update_settings)
        self.chk_overlay.pack(anchor="w", pady=(0, 5))
        self.chk_overlay.pack(anchor="w", pady=(0, 5))
        self.chk_overlay.configure(state="disabled") # Disabled for now

        # Proxy DLL Generator Card - Modern Design
        proxy_card = tk.Frame(left_col, bg=card_bg, padx=20, pady=20)
        proxy_card.pack(fill="x", anchor="n", pady=(20, 0))
        self._add_border(proxy_card, card_bg)

        # Header with icon
        header_row = tk.Frame(proxy_card, bg=card_bg)
        header_row.pack(fill="x", pady=(0, 10))
        
        # Icon circle
        icon_canvas = tk.Canvas(header_row, width=40, height=40, bg=card_bg, highlightthickness=0)
        icon_canvas.pack(side="left", padx=(0, 12))
        icon_canvas.create_oval(2, 2, 38, 38, fill="#8b5cf6", outline="")
        icon_canvas.create_text(20, 20, text="⚡", font=("Segoe UI Emoji", 16), fill="white")
        
        title_frame = tk.Frame(header_row, bg=card_bg)
        title_frame.pack(side="left", fill="x", expand=True)
        
        ModernLabel(title_frame, text="Proxy DLL Loader", variant="title").pack(anchor="w")
        ModernLabel(title_frame, text="No injection required - works with anti-cheat!", variant="muted").pack(anchor="w")

        # Info box with gradient feel
        info_frame = tk.Frame(proxy_card, bg="#1e1e2e", padx=15, pady=12)
        info_frame.pack(fill="x", pady=(10, 15))
        info_frame.configure(highlightbackground="#3b3b54", highlightthickness=1)
        
        info_text = tk.Label(info_frame,
                            text="📦 Creates dinput8.dll + d3dhook.dll\n🎮 Place in game folder, launch game normally\n✨ Hook loads automatically at startup",
                            bg="#1e1e2e", fg=colors["text_muted"], font=("Segoe UI", 10), justify="left")
        info_text.pack(anchor="w")

        # Big beautiful button
        self.proxy_btn = tk.Button(proxy_card, 
                                   text="🚀  Generate Proxy DLL",
                                   font=("Segoe UI Semibold", 12),
                                   bg="#8b5cf6", fg="white",
                                   activebackground="#7c3aed", activeforeground="white",
                                   relief="flat", cursor="hand2",
                                   padx=20, pady=12,
                                   command=self._build_proxy)
        self.proxy_btn.pack(fill="x", pady=(5, 0))
        
        # Hover effects
        def on_enter(e):
            self.proxy_btn.config(bg="#7c3aed")
        def on_leave(e):
            self.proxy_btn.config(bg="#8b5cf6")
        self.proxy_btn.bind("<Enter>", on_enter)
        self.proxy_btn.bind("<Leave>", on_leave)

        
        # Right Column - Advanced
        right_col = tk.Frame(controls_frame, bg=bg)
        right_col.pack(side="left", fill="both", expand=True, padx=(10, 0))
        
        # Advanced Hooks Card
        advanced_card = tk.Frame(right_col, bg=card_bg, padx=20, pady=20)
        advanced_card.pack(fill="x", anchor="n")
        self._add_border(advanced_card, card_bg)
        
        SectionHeader(advanced_card, title="Advanced Hooks").pack(anchor="w", pady=(0, 15))
        

        
        # Lua Integration
        SectionHeader(advanced_card, title="Lua Integration").pack(anchor="w", pady=(10, 10))

        # Reload Button
        btn_row = tk.Frame(advanced_card, bg=card_bg)
        btn_row.pack(fill="x", pady=(0, 10))
        
        ModernButton(btn_row, text="Reload Scripts (F9)", command=self._reload_scripts).pack(side="left", fill="x", expand=True, padx=(0, 5))
        ModernButton(btn_row, text="Open Scripts Folder", command=self._open_scripts_folder).pack(side="left", fill="x", expand=True)

        # Execute Code (Removed)
        # Quick Actions (Removed)

        # Dynamic UI Card (Removed)



    def _reload_scripts(self):
        self._send_command("RELOAD")

    def _open_scripts_folder(self):
        # Dynamic path based on attached process
        pid = get_pid_process()
        if not pid:
            print("No process attached!")
            return

        try:
            hProcess = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid) # PROCESS_QUERY_LIMITED_INFORMATION
            if hProcess:
                buf = ctypes.create_unicode_buffer(1024)
                size = ctypes.c_uint(1024)
                # QueryFullProcessImageNameW
                if ctypes.windll.kernel32.QueryFullProcessImageNameW(hProcess, 0, buf, ctypes.byref(size)):
                    exe_path = buf.value
                    exe_dir = os.path.dirname(exe_path)
                    scripts_path = os.path.join(exe_dir, "Game", "scripts")
                    
                    # Fallback check if "Game" subdir doesn't exist (some games are flat)
                    if not os.path.exists(scripts_path):
                        scripts_path = os.path.join(exe_dir, "scripts")
                    
                    if os.path.exists(scripts_path):
                        print(f"Opening scripts folder: {scripts_path}")
                        os.startfile(scripts_path)
                    else:
                        print(f"Scripts folder not found at: {scripts_path}")
                        # Try creating it? No, just warn.
                ctypes.windll.kernel32.CloseHandle(hProcess)
        except Exception as e:
            print(f"Error getting process path: {e}")



    def _clear_ui(self):
        """Clears all dynamic elements from the hook."""
        self._send_command("CLEAR")

    def _build_proxy(self):
        """Generates a dinput8.dll proxy that auto-loads the hook DLL."""
        from tkinter import filedialog
        
        # Ask user where to save the proxy DLL
        output_dir = filedialog.askdirectory(title="Select Game Folder (where to put dinput8.dll)")
        
        if not output_dir:
            return
            
        from core.proxy_dll_generator import ProxyDLLGenerator
        
        success, msg = ProxyDLLGenerator.build(output_dir)
        colors = self.get_theme_colors()

        if success:
            self.status_text.config(text="Proxy DLL Created!", fg=colors["success"])
            print(msg)
            # Open file dialog to show result
            import tkinter.messagebox as msgbox
            msgbox.showinfo("Proxy DLL Created", msg)
        else:
            self.status_text.config(text="Proxy build failed!", fg=colors["error"])
            print(msg)

    def _add_border(self, frame, bg_color):
        colors = self.get_theme_colors()
        frame.configure(highlightbackground=colors["border_subtle"], highlightthickness=1, bg=bg_color)

    def _toggle_hook(self):
        """Injects or detaches the DLL."""
        colors = self.get_theme_colors()
        pid = get_pid_process()
        if not pid:
            self.status_text.config(text="No process attached!", fg=colors["error"])
            return

        if not self.hook_injected:
            # Inject
            try:

                dll_path = os.path.abspath(os.path.join("hook", "builds", "d3dhook.dll"))
                if not os.path.exists(dll_path):
                    self.status_text.config(text="DLL not found!", fg=colors["error"])
                    return

                if injector.inject_dll(pid, dll_path):
                    self.hook_injected = True
                    self.status_indicator.delete("all")
                    self.status_indicator.create_oval(2, 2, 10, 10, fill=colors["success"], outline="")
                    self.status_text.config(text=f"Injected into PID {pid}", fg=colors["success"])
                    self.hook_btn.configure(text="Hook Active", state="disabled", accent=False)

                    # Wait then connect
                    self.after(1000, self._connect_pipe)
                else:
                    self.status_text.config(text="Injection Failed!", fg=colors["error"])
            except Exception as e:
                self.status_text.config(text=f"Error: {str(e)}", fg=colors["error"])
                print(e)
        else:
            # Detach not implemented fully yet (requires DLL unload support)
            pass

    def _connect_pipe(self):
        """Connects to the named pipe exposed by the DLL."""
        colors = self.get_theme_colors()
        try:
            filename = r'\\.\pipe\pyngine_hook'
            # Use 'wb' as the pipe is PIPE_ACCESS_INBOUND (client writes only)
            self.pipe_handle = open(filename, 'wb', buffering=0)
            self.status_text.config(text="Hook Connected (Pipe Active)", fg=colors["success"])
            self._update_settings()
        except Exception as e:
             # #f1c40f kept inline: distinct "in-progress" amber, not a global warning state
             self.status_text.config(text=f"Connecting Pipe... ({int(time.time())%100})", fg="#f1c40f")
             self.after(1000, self._connect_pipe)

    def _send_command(self, cmd):
        if self.pipe_handle:
            try:
                # Add newline to support line-based parsing in the DLL
                msg = (cmd + "\n").encode('ascii')
                self.pipe_handle.write(msg)
                self.pipe_handle.flush()
            except Exception as e:
                print(f"[GUI -> Hook] Pipe Error: {e}")
                # #e67e22 kept inline: distinct "connection lost" orange state indicator
                self.status_text.config(text="Pipe Connection Lost!", fg="#e67e22")
                self.pipe_handle = None
                self.after(2000, self._connect_pipe)
        else:
            print(f"[GUI -> Hook] Ignored (No Pipe): {cmd}")


    def _update_settings(self, *args):
        
        # Crosshair
        ch_val = "1" if self.crosshair_var.get() else "0"
        self._send_command(f"CH:{ch_val}")
