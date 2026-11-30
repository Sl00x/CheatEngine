"""
Window Effects - Transparency, Blur, and Glassmorphism utilities.
Windows 10/11 specific effects using DWM API.
"""

import tkinter as tk
import sys
import ctypes
from ctypes import wintypes
from typing import Tuple


class WindowEffects:
    """
    Apply Windows 10/11 visual effects to Tkinter windows.
    
    Usage:
        root = tk.Tk()
        effects = WindowEffects(root)
        effects.set_dark_title_bar(True)
        effects.enable_blur()
        # or
        effects.enable_acrylic()
        # or
        effects.enable_mica()  # Windows 11 only
    """
    
    # DWM attribute constants
    DWMWA_USE_IMMERSIVE_DARK_MODE = 20
    DWMWA_WINDOW_CORNER_PREFERENCE = 33
    DWMWA_SYSTEMBACKDROP_TYPE = 38
    
    # Window corner preference
    DWMWCP_DEFAULT = 0
    DWMWCP_DONOTROUND = 1
    DWMWCP_ROUND = 2
    DWMWCP_ROUNDSMALL = 3
    
    # System backdrop type (Windows 11)
    DWMSBT_AUTO = 0
    DWMSBT_NONE = 1
    DWMSBT_MAINWINDOW = 2  # Mica
    DWMSBT_TRANSIENTWINDOW = 3  # Acrylic
    DWMSBT_TABBEDWINDOW = 4  # Tabbed
    
    def __init__(self, root: tk.Tk):
        self.root = root
        self.hwnd = None
        self._effects_available = sys.platform == 'win32'
        
        if self._effects_available:
            self._init_hwnd()
    
    def _init_hwnd(self):
        """Get the window handle after the window is mapped."""
        def get_hwnd():
            try:
                self.hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            except (tk.TclError, OSError, AttributeError):
                self.hwnd = None
        
        # Schedule after window is created
        self.root.after(10, get_hwnd)
    
    def _set_attribute(self, attribute: int, value: int) -> bool:
        """Set a DWM window attribute."""
        if not self._effects_available or not self.hwnd:
            return False
        
        try:
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                self.hwnd,
                attribute,
                ctypes.byref(ctypes.c_int(value)),
                ctypes.sizeof(ctypes.c_int)
            )
            return result == 0
        except Exception as e:
            print(f"[WindowEffects] Error setting attribute: {e}")
            return False
    
    def set_dark_title_bar(self, dark: bool = True) -> bool:
        """Enable/disable dark mode title bar."""
        return self._set_attribute(
            self.DWMWA_USE_IMMERSIVE_DARK_MODE,
            1 if dark else 0
        )
    
    def set_corner_preference(self, rounded: bool = True, small: bool = False) -> bool:
        """Set window corner rounding (Windows 11)."""
        if rounded:
            pref = self.DWMWCP_ROUNDSMALL if small else self.DWMWCP_ROUND
        else:
            pref = self.DWMWCP_DONOTROUND
        
        return self._set_attribute(self.DWMWA_WINDOW_CORNER_PREFERENCE, pref)
    
    def enable_mica(self) -> bool:
        """Enable Mica effect (Windows 11 only)."""
        return self._set_attribute(
            self.DWMWA_SYSTEMBACKDROP_TYPE,
            self.DWMSBT_MAINWINDOW
        )
    
    def enable_acrylic(self, tint_color: Tuple[int, int, int] = (0, 0, 0), 
                       opacity: int = 180) -> bool:
        """
        Enable Acrylic blur effect.
        
        Args:
            tint_color: RGB tuple for tint color
            opacity: 0-255 opacity value
        """
        if not self._effects_available:
            return False
        
        # Try Windows 11 method first
        success = self._set_attribute(
            self.DWMWA_SYSTEMBACKDROP_TYPE,
            self.DWMSBT_TRANSIENTWINDOW
        )
        
        if success:
            return True
        
        # Fallback to SetWindowCompositionAttribute for Windows 10
        return self._enable_blur_win10(tint_color, opacity)
    
    def enable_blur(self) -> bool:
        """Enable basic blur behind window."""
        return self._enable_blur_win10((0, 0, 0), 128)
    
    def _enable_blur_win10(self, tint_color: Tuple[int, int, int], 
                           opacity: int) -> bool:
        """Enable blur using Windows 10 SetWindowCompositionAttribute."""
        if not self._effects_available or not self.hwnd:
            return False
        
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
            
            # Create accent policy
            accent = ACCENT_POLICY()
            accent.AccentState = 3  # ACCENT_ENABLE_BLURBEHIND
            
            # Build gradient color (ABGR format)
            r, g, b = tint_color
            accent.GradientColor = (opacity << 24) | (b << 16) | (g << 8) | r
            
            # Create composition data
            data = WINDOWCOMPOSITIONATTRIBDATA()
            data.Attribute = 19  # WCA_ACCENT_POLICY
            data.Data = ctypes.pointer(accent)
            data.SizeOfData = ctypes.sizeof(accent)
            
            # Apply
            ctypes.windll.user32.SetWindowCompositionAttribute(
                self.hwnd,
                ctypes.byref(data)
            )
            
            return True
            
        except Exception as e:
            print(f"[WindowEffects] Blur error: {e}")
            return False
    
    def disable_effects(self) -> bool:
        """Disable all backdrop effects."""
        return self._set_attribute(
            self.DWMWA_SYSTEMBACKDROP_TYPE,
            self.DWMSBT_NONE
        )
    
    def set_transparent_color(self, color: str = "#000000"):
        """
        Set a color to be treated as transparent.
        
        Note: This makes pixels of this exact color transparent,
        allowing the blur effect to show through.
        
        Args:
            color: Hex color string to make transparent
        """
        self.root.wm_attributes('-transparentcolor', color)
    
    def set_window_opacity(self, opacity: float = 0.95):
        """
        Set overall window opacity.
        
        Args:
            opacity: 0.0 (invisible) to 1.0 (opaque)
        """
        self.root.wm_attributes('-alpha', opacity)


def apply_glassmorphism(root: tk.Tk, bg_color: str = "#1a1a1a") -> WindowEffects:
    """
    Apply complete glassmorphism effect to a window.
    
    This:
    1. Enables dark title bar
    2. Tries Mica (Win11) → Acrylic → Blur
    3. Sets a semi-transparent background
    
    Args:
        root: The Tk root window
        bg_color: Background color for the window
    
    Returns:
        WindowEffects instance for further customization
    """
    root.configure(bg=bg_color)
    
    effects = WindowEffects(root)
    
    # Apply effects after window is shown
    def apply():
        effects.set_dark_title_bar(True)
        
        # Try effects in order of preference
        if not effects.enable_mica():
            if not effects.enable_acrylic():
                effects.enable_blur()
    
    root.after(50, apply)
    
    return effects
