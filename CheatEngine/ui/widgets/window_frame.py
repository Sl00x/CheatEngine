"""
CustomWindowFrame - Borderless window with Windows 11 style title bar and transparency.
Provides custom minimize, maximize, close buttons and window dragging.
True glassmorphism effect on Windows 10/11.
"""

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional
import sys

# Windows-specific imports
if sys.platform == 'win32':
    import ctypes
    from ctypes import wintypes


# Transparent color key - this EXACT color will be made transparent
TRANSPARENT_COLOR = "#010101"  # Near-black but not pure black


class WindowTitleBar(tk.Frame):
    """
    Custom Windows 11 style title bar.
    Includes icon, title, and window control buttons.
    """
    
    def __init__(self, parent, window,
                 title: str = "Application",
                 icon: str = "",
                 height: int = 32,
                 bg_color: str = "#202020",
                 text_color: str = "#ffffff",
                 button_hover: str = "#3d3d3d",
                 close_hover: str = "#c42b1c",
                 accent_color: str = "#60cdff",
                 **kwargs):
        
        super().__init__(parent, bg=bg_color, height=height, **kwargs)
        
        self.window = window
        self.title_text = title
        self.height_val = height
        
        self.bg_color = bg_color
        self.text_color = text_color
        self.button_hover = button_hover
        self.close_hover = close_hover
        self.accent_color = accent_color
        
        self._drag_start_x = 0
        self._drag_start_y = 0
        self._maximized = False
        self._restore_geometry = None
        
        self.pack_propagate(False)
        self._create_ui(icon)
        
        self.bind('<Button-1>', self._start_drag)
        self.bind('<B1-Motion>', self._on_drag)
        self.bind('<Double-Button-1>', self._toggle_maximize)
    
    def _create_ui(self, icon):
        """Create the title bar UI."""
        left = tk.Frame(self, bg=self.bg_color)
        left.pack(side="left", fill="y", padx=(12, 0))
        
        left.bind('<Button-1>', self._start_drag)
        left.bind('<B1-Motion>', self._on_drag)
        left.bind('<Double-Button-1>', self._toggle_maximize)
        
        if icon:
            icon_lbl = tk.Label(left, text=icon, font=("Segoe UI", 12),
                               fg=self.accent_color, bg=self.bg_color)
            icon_lbl.pack(side="left", padx=(0, 8))
            icon_lbl.bind('<Button-1>', self._start_drag)
            icon_lbl.bind('<B1-Motion>', self._on_drag)
        
        self.title_label = tk.Label(
            left, text=self.title_text,
            font=("Segoe UI", 10),
            fg=self.text_color, bg=self.bg_color
        )
        self.title_label.pack(side="left")
        self.title_label.bind('<Button-1>', self._start_drag)
        self.title_label.bind('<B1-Motion>', self._on_drag)
        self.title_label.bind('<Double-Button-1>', self._toggle_maximize)
        
        controls = tk.Frame(self, bg=self.bg_color)
        controls.pack(side="right", fill="y")
        
        # Minimize
        self.btn_min = tk.Label(
            controls, text="─", font=("Segoe UI", 10),
            fg=self.text_color, bg=self.bg_color, width=4, height=2
        )
        self.btn_min.pack(side="left", fill="y")
        self.btn_min.bind('<Enter>', lambda e: self.btn_min.configure(bg=self.button_hover))
        self.btn_min.bind('<Leave>', lambda e: self.btn_min.configure(bg=self.bg_color))
        self.btn_min.bind('<Button-1>', self._on_minimize)
        
        # Maximize
        self.btn_max = tk.Label(
            controls, text="☐", font=("Segoe UI", 10),
            fg=self.text_color, bg=self.bg_color, width=4, height=2
        )
        self.btn_max.pack(side="left", fill="y")
        self.btn_max.bind('<Enter>', lambda e: self.btn_max.configure(bg=self.button_hover))
        self.btn_max.bind('<Leave>', lambda e: self.btn_max.configure(bg=self.bg_color))
        self.btn_max.bind('<Button-1>', self._on_maximize)
        
        # Close
        self.btn_close = tk.Label(
            controls, text="✕", font=("Segoe UI", 10),
            fg=self.text_color, bg=self.bg_color, width=4, height=2
        )
        self.btn_close.pack(side="left", fill="y")
        self.btn_close.bind('<Enter>', lambda e: self.btn_close.configure(bg=self.close_hover, fg="#ffffff"))
        self.btn_close.bind('<Leave>', lambda e: self.btn_close.configure(bg=self.bg_color, fg=self.text_color))
        self.btn_close.bind('<Button-1>', self._on_close)
    
    def _start_drag(self, event):
        self._drag_start_x = event.x_root - self.window.winfo_x()
        self._drag_start_y = event.y_root - self.window.winfo_y()
    
    def _on_drag(self, event):
        if self._maximized:
            self._restore_window()
            self._drag_start_x = self.winfo_width() // 2
            self._drag_start_y = self.height_val // 2
        
        x = event.x_root - self._drag_start_x
        y = event.y_root - self._drag_start_y
        self.window.geometry(f"+{x}+{y}")
    
    def _toggle_maximize(self, event):
        if self._maximized:
            self._restore_window()
        else:
            self._maximize_window()
    
    def _on_minimize(self, event):
        """Minimize window - works with overrideredirect and shows in taskbar."""
        if sys.platform == 'win32':
            # Must temporarily remove overrideredirect to properly minimize to taskbar
            self.window.overrideredirect(False)
            self.window.iconify()
            # Restore overrideredirect when window is restored
            self.window.bind('<Map>', self._on_restore)
        else:
            self.window.iconify()
    
    def _on_restore(self, event):
        """Restore overrideredirect after minimize."""
        self.window.overrideredirect(True)
        self.window.unbind('<Map>')
    
    def _on_maximize(self, event):
        if self._maximized:
            self._restore_window()
        else:
            self._maximize_window()
    
    def _maximize_window(self):
        self._restore_geometry = self.window.geometry()
        
        if sys.platform == 'win32':
            # Get monitor info for current window
            hwnd = ctypes.windll.user32.GetParent(self.window.winfo_id())
            monitor = ctypes.windll.user32.MonitorFromWindow(hwnd, 2) # MONITOR_DEFAULTTONEAREST
            
            mi = BorderlessWindow.MONITORINFO()
            mi.cbSize = ctypes.sizeof(BorderlessWindow.MONITORINFO)
            ctypes.windll.user32.GetMonitorInfoW(monitor, ctypes.byref(mi))
            
            x = mi.rcWork.left
            y = mi.rcWork.top
            w = mi.rcWork.right - mi.rcWork.left
            h = mi.rcWork.bottom - mi.rcWork.top
            
            self.window.geometry(f"{w}x{h}+{x}+{y}")
        else:
            screen_width = self.window.winfo_screenwidth()
            screen_height = self.window.winfo_screenheight() - 40
            self.window.geometry(f"{screen_width}x{screen_height}+0+0")
            
        self._maximized = True
        self.btn_max.configure(text="❐")
    
    def _restore_window(self):
        if self._restore_geometry:
            self.window.geometry(self._restore_geometry)
        self._maximized = False
        self.btn_max.configure(text="☐")
    
    def _on_close(self, event):
        self.window.destroy()
    
    def set_title(self, title: str):
        self.title_text = title
        self.title_label.configure(text=title)


class ResizeGrip(tk.Label):
    """Small resize grip for bottom-right corner."""
    
    def __init__(self, parent, window, **kwargs):
        super().__init__(parent, text="◢", font=("Segoe UI Symbol", 10), cursor="size_nw_se", **kwargs)
        self.window = window
        self._start_x = 0
        self._start_y = 0
        self._start_w = 0
        self._start_h = 0
        
        self.bind('<Button-1>', self._start_resize)
        self.bind('<B1-Motion>', self._on_resize)
        
    def _start_resize(self, event):
        self._start_x = event.x_root
        self._start_y = event.y_root
        self._start_w = self.window.winfo_width()
        self._start_h = self.window.winfo_height()
        self._start_x_win = self.window.winfo_x()
        self._start_y_win = self.window.winfo_y()

    def _on_resize(self, event):
        dx = event.x_root - self._start_x
        dy = event.y_root - self._start_y
        
        new_w = max(400, self._start_w + dx)
        new_h = max(300, self._start_h + dy)
        
        self.window.geometry(f"{new_w}x{new_h}+{self._start_x_win}+{self._start_y_win}")


class BorderlessWindow:
    """
    Borderless window with Windows 11 style title bar and TRUE transparency.
    
    Usage:
        root = tk.Tk()
        window = BorderlessWindow(root, title="My App", enable_blur=True)
        
        # Add content to window.content
        tk.Label(window.content, text="Hello").pack()
        
        root.mainloop()
    """
    
    # DWM constants
    DWMWA_USE_IMMERSIVE_DARK_MODE = 20
    DWMWA_SYSTEMBACKDROP_TYPE = 38
    DWMSBT_MAINWINDOW = 2    # Mica
    DWMSBT_TRANSIENTWINDOW = 3  # Acrylic
    
    # Monitor Info
    MONITOR_DEFAULTTONEAREST = 0x00000002
    
    class MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]
    
    def __init__(self, root: tk.Tk,
                 title: str = "Application",
                 icon: str = "",
                 bg_color: str = "#202020",
                 accent_color: str = "#60cdff",
                 min_width: int = 800,
                 min_height: int = 600,
                 enable_blur: bool = True):
        
        self.root = root
        self.bg_color = bg_color
        self.enable_blur = enable_blur
        
        # Remove default title bar
        root.overrideredirect(True)
        root.configure(bg=bg_color)
        
        # Store size limits
        self.min_width = min_width
        self.min_height = min_height
        
        # Border frame
        self.border_frame = tk.Frame(root, bg="#3d3d3d")
        self.border_frame.pack(fill="both", expand=True, padx=1, pady=1)
        
        # Inner container
        self.inner_frame = tk.Frame(self.border_frame, bg=bg_color)
        self.inner_frame.pack(fill="both", expand=True)
        
        # Title bar
        self.title_bar = WindowTitleBar(
            self.inner_frame, root,
            title=title,
            icon=icon,
            bg_color=bg_color,
            accent_color=accent_color
        )
        self.title_bar.pack(fill="x")
        
        # Content area
        self.content = tk.Frame(self.inner_frame, bg=bg_color)
        self.content.pack(fill="both", expand=True)
        
        # Resize grips
        self._setup_resize_grips()
        
        # Windows setup - hide window first, apply taskbar fix, then show
        if sys.platform == 'win32':
            root.withdraw()  # Hide window initially
            root.after(10, self._setup_windows_effects)
    
    def _setup_resize_grips(self):
        # Only bottom-right grip for simplicity and stability
        # Use inner_frame as parent so it stays above content (which is a sibling/child structure)
        self.resize = ResizeGrip(self.inner_frame, self.root, bg=self.bg_color, fg="#666666")
        self.resize.place(relx=1.0, rely=1.0, anchor="se")
        self.resize.lift() # Ensure it's on top
    
    def _setup_windows_effects(self):
        """Setup all Windows-specific effects."""
        try:
            # Fix taskbar icon
            self._fix_taskbar()
            
            if self.enable_blur:
                # Wait for window to be fully created
                self.root.after(50, self._enable_blur_effect)
        except Exception as e:
            print(f"[BorderlessWindow] Setup error: {e}")
    
    def _fix_taskbar(self):
        """Make borderless window appear in taskbar."""
        try:
            GWL_EXSTYLE = -20
            WS_EX_APPWINDOW = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            
            # Force window to update
            self.root.update_idletasks()
            
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            
            # Get current style and modify it
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            style = (style | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
            
            # Force Windows to update the taskbar entry
            SWP_FRAMECHANGED = 0x0020
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOZORDER = 0x0004
            ctypes.windll.user32.SetWindowPos(
                hwnd, 0, 0, 0, 0, 0,
                SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER
            )
            
            # Now show the window
            self.root.deiconify()
            
        except Exception as e:
            print(f"[BorderlessWindow] Taskbar error: {e}")
            # Make sure window is visible even if taskbar fix fails
            self.root.deiconify()
    
    def _enable_blur_effect(self):
        """Enable Windows blur/acrylic effect with true transparency."""
        try:
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            
            # Dark mode
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, self.DWMWA_USE_IMMERSIVE_DARK_MODE,
                ctypes.byref(ctypes.c_int(1)), 4
            )
            
            # Enable blur with SetWindowCompositionAttribute (works better for borderless)
            self._enable_acrylic_blur(hwnd)
            
        except Exception as e:
            print(f"[BorderlessWindow] Blur error: {e}")
    
    def _enable_acrylic_blur(self, hwnd):
        """Enable Acrylic blur effect."""
        try:
            class ACCENT_POLICY(ctypes.Structure):
                _fields_ = [
                    ("AccentState", ctypes.c_int),
                    ("AccentFlags", ctypes.c_int),
                    ("GradientColor", ctypes.c_int),
                    ("AnimationId", ctypes.c_int)
                ]
            
            class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
                _fields_ = [
                    ("Attribute", ctypes.c_int),
                    ("Data", ctypes.POINTER(ACCENT_POLICY)),
                    ("SizeOfData", ctypes.c_size_t)
                ]
            
            accent = ACCENT_POLICY()
            # ACCENT_ENABLE_ACRYLICBLURBEHIND = 4 (Windows 10 1803+)
            accent.AccentState = 4
            accent.AccentFlags = 2  # Draw all borders
            # GradientColor: ABGR format - semi-transparent dark
            # Using 0xCC (80% opacity) and dark gray
            accent.GradientColor = 0xCC202020
            
            data = WINDOWCOMPOSITIONATTRIBDATA()
            data.Attribute = 19  # WCA_ACCENT_POLICY
            data.Data = ctypes.pointer(accent)
            data.SizeOfData = ctypes.sizeof(accent)
            
            result = ctypes.windll.user32.SetWindowCompositionAttribute(
                hwnd, ctypes.byref(data)
            )
            
            if result:
                print("[BorderlessWindow] Acrylic blur enabled!")
            else:
                # Fallback to basic blur
                accent.AccentState = 3  # ACCENT_ENABLE_BLURBEHIND
                ctypes.windll.user32.SetWindowCompositionAttribute(
                    hwnd, ctypes.byref(data)
                )
                print("[BorderlessWindow] Basic blur enabled")
                
        except Exception as e:
            print(f"[BorderlessWindow] Acrylic error: {e}")
    
    def set_title(self, title: str):
        self.title_bar.set_title(title)
    
    def get_content_frame(self) -> tk.Frame:
        return self.content
