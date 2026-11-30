"""
Windows 11 Theme - Exact replica of Windows 11 Settings UI styling.

This theme provides the exact colors, spacing, and styling used in
Windows 11's Settings app dark mode.
"""

import tkinter as tk
from tkinter import ttk
from dataclasses import dataclass
from typing import Dict, Optional
import ctypes
import sys


@dataclass
class Windows11DarkPalette:
    """
    Exact Windows 11 Dark Mode color palette.
    Extracted from Windows 11 Settings app.
    """
    # Backgrounds
    bg_solid: str = "#202020"         # Main window background
    bg_mica: str = "#2c2c2c"          # Mica effect background
    bg_card: str = "#2d2d2d"          # Card/surface background
    bg_card_alt: str = "#252525"      # Alternate card surface (slightly darker)
    bg_card_hover: str = "#383838"    # Card hover state
    bg_card_pressed: str = "#313131"  # Card pressed state
    bg_panel: str = "#1e1e1e"         # Panel / VS Code style background
    bg_deep: str = "#1a1a1a"          # Deep sunken background (code/listbox)
    bg_input: str = "#1f1f1f"         # Input field background
    bg_input_focus: str = "#2a2a2a"   # Input focus background
    selection_bg: str = "#264f78"     # Text/list selection background
    
    # Accent Colors (Windows default blue)
    accent: str = "#60cdff"           # Light blue accent
    accent_hover: str = "#7fd8ff"     # Lighter on hover
    accent_pressed: str = "#4cc2ff"   # Darker on press
    accent_dark: str = "#0078d4"      # Traditional Windows blue
    accent_darker: str = "#005a9e"    # Even darker
    
    # Text
    text_primary: str = "#ffffff"     # Primary text (white)
    text_secondary: str = "#9d9d9d"   # Secondary text (gray)
    text_disabled: str = "#5d5d5d"    # Disabled text
    text_accent: str = "#60cdff"      # Accent colored text
    
    # Borders
    border_subtle: str = "#3d3d3d"    # Subtle borders
    border_default: str = "#454545"   # Default borders
    border_strong: str = "#5a5a5a"    # Strong borders
    border_accent: str = "#60cdff"    # Accent border (focus)
    
    # Control Colors
    control_default: str = "#3d3d3d"  # Default control background
    control_hover: str = "#4d4d4d"    # Control hover
    control_pressed: str = "#333333"  # Control pressed
    control_disabled: str = "#2d2d2d" # Control disabled
    
    # Toggle specific
    toggle_on: str = "#60cdff"        # Toggle on state
    toggle_off: str = "#767676"       # Toggle off state
    toggle_knob: str = "#ffffff"      # Toggle knob color
    
    # Semantic colors (aligned with values used throughout pages/*.py)
    success: str = "#2ecc71"
    warning: str = "#f39c12"
    error: str = "#e74c3c"
    info: str = "#60cdff"
    
    # Scrollbar
    scrollbar_track: str = "#202020"
    scrollbar_thumb: str = "#5a5a5a"
    scrollbar_thumb_hover: str = "#7a7a7a"

    # Status bar (e.g. VS Code style bottom bar)
    status_bar_bg: str = "#007acc"
    status_bar_fg: str = "#ffffff"

    # Row highlight (e.g. "changed" rows in result tree)
    row_changed_fg: str = "#ff4444"
    row_changed_bg: str = "#3d1515"

    # Syntax highlighting (VS Code-like)
    syntax_keyword: str = "#c586c0"
    syntax_string: str = "#ce9178"
    syntax_comment: str = "#6a9955"
    syntax_number: str = "#b5cea8"
    syntax_builtin: str = "#dcdcaa"
    syntax_function: str = "#4ec9b0"
    syntax_operator: str = "#d4d4d4"
    syntax_address: str = "#569cd6"

    # Editor body text
    text_code: str = "#d4d4d4"        # Primary code text colour
    text_muted_alt: str = "#858585"   # Subdued muted text variant
    text_label: str = "#e1e1e1"       # Soft label / heading text


@dataclass
class Windows11LightPalette:
    """Windows 11 Light Mode palette."""
    bg_solid: str = "#f3f3f3"
    bg_mica: str = "#f9f9f9"
    bg_card: str = "#ffffff"
    bg_card_hover: str = "#f5f5f5"
    bg_input: str = "#ffffff"
    
    accent: str = "#0078d4"
    accent_hover: str = "#1a86d9"
    accent_pressed: str = "#006cbd"
    
    text_primary: str = "#1a1a1a"
    text_secondary: str = "#5c5c5c"
    text_disabled: str = "#a0a0a0"
    
    border_subtle: str = "#e5e5e5"
    border_default: str = "#d1d1d1"
    border_accent: str = "#0078d4"
    
    control_default: str = "#ffffff"
    control_hover: str = "#f5f5f5"
    
    toggle_on: str = "#0078d4"
    toggle_off: str = "#b4b4b4"
    toggle_knob: str = "#ffffff"


class Windows11Theme:
    """
    Complete Windows 11 theme engine.
    
    This theme:
    1. Sets all TTK widget styles to match Windows 11
    2. Applies Windows dark mode to title bar
    3. Attempts to enable Mica/Acrylic effects
    4. Configures custom widget colors
    
    Usage:
        root = tk.Tk()
        theme = Windows11Theme(root)
        theme.apply()
        
        # Access palette for custom widgets
        colors = theme.palette
        button = ModernButton(root, bg_color=colors.bg_card)
    """
    
    def __init__(self, root: tk.Tk, dark_mode: bool = True):
        self.root = root
        self.dark_mode = dark_mode
        self.palette = Windows11DarkPalette() if dark_mode else Windows11LightPalette()
        self.style = ttk.Style(root)
        
    def apply(self):
        """Apply the complete Windows 11 theme."""
        # Set base theme
        try:
            self.style.theme_use('clam')
        except tk.TclError:
            pass
        
        p = self.palette
        
        # Configure root
        self.root.configure(bg=p.bg_solid)
        
        # Apply all widget styles
        self._configure_base()
        self._configure_frames()
        self._configure_labels()
        self._configure_buttons()
        self._configure_entries()
        self._configure_combobox()
        self._configure_checkbutton()
        self._configure_notebook()
        self._configure_scrollbar()
        self._configure_treeview()
        self._configure_progressbar()
        self._configure_separator()
        self._configure_scale()
        
        # Configure menus and popups
        self._configure_menus()
        
        # Apply Windows effects
        if sys.platform == 'win32':
            self._apply_windows_effects()
        
        return self
    
    def _configure_base(self):
        """Configure base/global styles."""
        p = self.palette
        
        self.style.configure(".",
            background=p.bg_solid,
            foreground=p.text_primary,
            borderwidth=0,
            relief="flat",
            font=("Segoe UI", 10),
            focuscolor=p.bg_solid,
            insertcolor=p.text_primary
        )
        
        self.style.map(".",
            foreground=[('disabled', p.text_disabled)],
            background=[('disabled', p.bg_solid)]
        )
    
    def _configure_frames(self):
        """Configure Frame styles."""
        p = self.palette
        
        self.style.configure("TFrame", background=p.bg_solid)
        self.style.configure("Card.TFrame", background=p.bg_card)
        self.style.configure("Sidebar.TFrame", background=p.bg_mica)
    
    def _configure_labels(self):
        """Configure Label styles."""
        p = self.palette
        
        self.style.configure("TLabel",
            background=p.bg_solid,
            foreground=p.text_primary,
            font=("Segoe UI", 10)
        )
        
        self.style.configure("Title.TLabel",
            font=("Segoe UI Semibold", 28),
            foreground=p.text_primary
        )
        
        self.style.configure("Header.TLabel",
            font=("Segoe UI Semibold", 14),
            foreground=p.text_primary
        )
        
        self.style.configure("Subtitle.TLabel",
            font=("Segoe UI", 12),
            foreground=p.text_secondary
        )
        
        self.style.configure("Muted.TLabel",
            foreground=p.text_secondary
        )
        
        self.style.configure("Card.TLabel",
            background=p.bg_card
        )
    
    def _configure_buttons(self):
        """Configure Button styles."""
        p = self.palette
        
        # Clean layout
        self.style.layout("TButton", [
            ('Button.padding', {'sticky': 'nswe', 'children': [
                ('Button.label', {'sticky': 'nswe'})
            ]})
        ])
        
        # Standard button
        self.style.configure("TButton",
            background=p.control_default,
            foreground=p.text_primary,
            padding=(24, 8),
            font=("Segoe UI", 10),
            borderwidth=1,
            relief="flat",
            focuscolor=p.control_default
        )
        
        self.style.map("TButton",
            background=[
                ('pressed', p.control_pressed),
                ('active', p.control_hover),
                ('disabled', p.control_disabled)
            ],
            foreground=[('disabled', p.text_disabled)]
        )
        
        # Accent button
        self.style.configure("Accent.TButton",
            background=p.accent,
            foreground="#000000",
            font=("Segoe UI Semibold", 10)
        )
        
        self.style.map("Accent.TButton",
            background=[
                ('pressed', p.accent_pressed),
                ('active', p.accent_hover)
            ]
        )
    
    def _configure_entries(self):
        """Configure Entry styles."""
        p = self.palette
        
        self.style.configure("TEntry",
            fieldbackground=p.bg_input,
            foreground=p.text_primary,
            insertcolor=p.text_primary,
            padding=(8, 6),
            borderwidth=1,
            font=("Segoe UI", 10),
            lightcolor=p.border_default,
            darkcolor=p.border_default,
            bordercolor=p.border_default
        )
        
        self.style.map("TEntry",
            fieldbackground=[
                ('focus', p.bg_input_focus),
                ('disabled', p.control_disabled)
            ],
            bordercolor=[
                ('focus', p.border_accent)
            ],
            lightcolor=[('focus', p.border_accent)],
            darkcolor=[('focus', p.border_accent)]
        )
    
    def _configure_combobox(self):
        """Configure Combobox styles."""
        p = self.palette
        
        self.style.configure("TCombobox",
            fieldbackground=p.bg_input,
            background=p.control_default,
            foreground=p.text_primary,
            arrowcolor=p.text_secondary,
            padding=6,
            borderwidth=1,
            bordercolor=p.border_default
        )
        
        self.style.map("TCombobox",
            bordercolor=[('focus', p.border_accent)],
            arrowcolor=[('focus', p.accent)]
        )
    
    def _configure_checkbutton(self):
        """Configure Checkbutton styles."""
        p = self.palette
        
        self.style.configure("TCheckbutton",
            background=p.bg_solid,
            foreground=p.text_primary,
            font=("Segoe UI", 10),
            indicatorcolor=p.bg_input,
            indicatorrelief="flat",
            focuscolor=p.bg_solid
        )
        
        self.style.map("TCheckbutton",
            background=[('active', p.bg_solid)],
            indicatorcolor=[
                ('selected', p.accent),
                ('active', p.border_default)
            ]
        )
    
    def _configure_notebook(self):
        """Configure Notebook (tabs) - Windows 11 style."""
        p = self.palette
        
        self.style.configure("TNotebook",
            background=p.bg_mica,
            borderwidth=0,
            tabmargins=[0, 0, 0, 0]
        )
        
        # Flat tab layout
        self.style.layout("TNotebook.Tab", [
            ('Notebook.tab', {'sticky': 'nswe', 'children': [
                ('Notebook.padding', {'sticky': 'nswe', 'children': [
                    ('Notebook.label', {'sticky': 'nswe'})
                ]})
            ]})
        ])
        
        self.style.configure("TNotebook.Tab",
            background=p.bg_mica,
            foreground=p.text_secondary,
            padding=[20, 12],
            font=("Segoe UI", 10),
            borderwidth=0,
            focuscolor=p.bg_mica
        )
        
        self.style.map("TNotebook.Tab",
            background=[
                ('selected', p.bg_solid),
                ('active', p.bg_card_hover)
            ],
            foreground=[
                ('selected', p.text_primary),
                ('active', p.text_primary)
            ],
            expand=[('selected', [0, 0, 0, 0])]
        )
    
    def _configure_scrollbar(self):
        """Configure Scrollbar - Minimal Windows 11 style."""
        p = self.palette
        
        # Hide arrows
        self.style.layout("Vertical.TScrollbar", [
            ('Vertical.Scrollbar.trough', {'sticky': 'ns', 'children': [
                ('Vertical.Scrollbar.thumb', {'expand': '1', 'sticky': 'nswe'})
            ]})
        ])
        
        self.style.layout("Horizontal.TScrollbar", [
            ('Horizontal.Scrollbar.trough', {'sticky': 'we', 'children': [
                ('Horizontal.Scrollbar.thumb', {'expand': '1', 'sticky': 'nswe'})
            ]})
        ])
        
        for orient in ["Vertical", "Horizontal"]:
            self.style.configure(f"{orient}.TScrollbar",
                background=p.scrollbar_thumb,
                troughcolor=p.scrollbar_track,
                borderwidth=0,
                width=8,
                arrowsize=0
            )
        
        self.style.map("TScrollbar",
            background=[
                ('active', p.scrollbar_thumb_hover),
                ('pressed', p.accent)
            ]
        )
    
    def _configure_treeview(self):
        """Configure Treeview - Windows 11 style."""
        p = self.palette
        
        self.style.layout("Treeview", [
            ('Treeview.treearea', {'sticky': 'nswe'})
        ])
        
        self.style.configure("Treeview",
            background=p.bg_solid,
            fieldbackground=p.bg_solid,
            foreground=p.text_primary,
            borderwidth=0,
            rowheight=36,
            font=("Segoe UI", 10)
        )
        
        self.style.configure("Treeview.Heading",
            background=p.bg_card,
            foreground=p.text_primary,
            borderwidth=0,
            padding=(12, 8),
            font=("Segoe UI", 9)
        )
        
        self.style.map("Treeview",
            background=[('selected', p.accent + "30")],  # 30% opacity
            foreground=[('selected', p.text_primary)]
        )
    
    def _configure_progressbar(self):
        """Configure Progressbar."""
        p = self.palette
        
        self.style.configure("Horizontal.TProgressbar",
            background=p.accent,
            troughcolor=p.border_subtle,
            borderwidth=0,
            thickness=4
        )
    
    def _configure_separator(self):
        """Configure Separator."""
        p = self.palette
        
        self.style.configure("TSeparator",
            background=p.border_subtle
        )
    
    def _configure_scale(self):
        """Configure Scale (slider)."""
        p = self.palette
        
        for orient in ["Horizontal", "Vertical"]:
            self.style.configure(f"{orient}.TScale",
                background=p.bg_solid,
                troughcolor=p.border_default,
                sliderrelief="flat"
            )
    
    def _configure_menus(self):
        """Configure menu and popup styling."""
        p = self.palette
        
        self.root.option_add('*Menu.background', p.bg_card)
        self.root.option_add('*Menu.foreground', p.text_primary)
        self.root.option_add('*Menu.activeBackground', p.accent)
        self.root.option_add('*Menu.activeForeground', '#000000')
        self.root.option_add('*Menu.font', ('Segoe UI', 10))
        self.root.option_add('*Menu.borderWidth', 0)
        
        self.root.option_add('*TCombobox*Listbox.background', p.bg_card)
        self.root.option_add('*TCombobox*Listbox.foreground', p.text_primary)
        self.root.option_add('*TCombobox*Listbox.selectBackground', p.accent)
        self.root.option_add('*TCombobox*Listbox.selectForeground', '#000000')
    
    def _apply_windows_effects(self):
        """Apply Windows dark mode and Mica/Acrylic effects."""
        try:
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            
            # Dark mode title bar
            DWMWA_USE_IMMERSIVE_DARK_MODE = 20
            value = 1 if self.dark_mode else 0
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE,
                ctypes.byref(ctypes.c_int(value)), 4
            )
            
            # Try Mica (Windows 11)
            try:
                DWMWA_SYSTEMBACKDROP_TYPE = 38
                # 2 = Mica, 3 = Acrylic, 4 = Tabbed
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, DWMWA_SYSTEMBACKDROP_TYPE,
                    ctypes.byref(ctypes.c_int(2)), 4
                )
            except OSError:
                pass
                
        except Exception as e:
            print(f"[Windows11Theme] Windows effects error: {e}")
    
    def get_widget_colors(self) -> Dict[str, str]:
        """
        Get color dictionary for custom widgets.
        Returns colors formatted for ModernButton, ModernEntry, etc.
        """
        p = self.palette
        return {
            # Buttons
            'button_bg': p.control_default,
            'button_hover': p.control_hover,
            'button_pressed': p.control_pressed,
            'button_fg': p.text_primary,
            'button_accent_bg': p.accent,
            'button_accent_fg': '#000000',

            # Entries
            'entry_bg': p.bg_input,
            'entry_focus': p.bg_input_focus,
            'entry_border': p.border_default,
            'entry_border_focus': p.border_accent,

            # Toggle
            'toggle_on': p.toggle_on,
            'toggle_off': p.toggle_off,
            'toggle_knob': p.toggle_knob,

            # Cards / surfaces
            'card_bg': p.bg_card,
            'card_bg_alt': p.bg_card_alt,
            'card_hover': p.bg_card_hover,
            'card_border': p.border_subtle,
            'panel_bg': p.bg_panel,
            'deep_bg': p.bg_deep,
            'input_bg': p.bg_input,

            # Text
            'text': p.text_primary,
            'text_muted': p.text_secondary,
            'text_muted_alt': p.text_muted_alt,
            'text_label': p.text_label,
            'text_code': p.text_code,
            'text_disabled': p.text_disabled,

            # Selection / highlighting
            'selection_bg': p.selection_bg,
            'row_changed_fg': p.row_changed_fg,
            'row_changed_bg': p.row_changed_bg,

            # Status bar
            'status_bar_bg': p.status_bar_bg,
            'status_bar_fg': p.status_bar_fg,

            # Accents
            'accent_dark': p.accent_dark,
            'accent_darker': p.accent_darker,

            # Semantic
            'success': p.success,
            'warning': p.warning,
            'error': p.error,
            'info': p.info,

            # Syntax highlighting
            'syntax_keyword': p.syntax_keyword,
            'syntax_string': p.syntax_string,
            'syntax_comment': p.syntax_comment,
            'syntax_number': p.syntax_number,
            'syntax_builtin': p.syntax_builtin,
            'syntax_function': p.syntax_function,
            'syntax_operator': p.syntax_operator,
            'syntax_address': p.syntax_address,

            # General
            'bg': p.bg_solid,
            'accent': p.accent,
            'border': p.border_default,
            'border_subtle': p.border_subtle,
        }


# Convenience functions
def apply_windows11_dark(root: tk.Tk) -> Windows11Theme:
    """Apply Windows 11 Dark theme."""
    theme = Windows11Theme(root, dark_mode=True)
    theme.apply()
    return theme


def apply_windows11_light(root: tk.Tk) -> Windows11Theme:
    """Apply Windows 11 Light theme."""
    theme = Windows11Theme(root, dark_mode=False)
    theme.apply()
    return theme
