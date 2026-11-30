"""
ModernEntry - A modern text input with rounded corners.
Mimics Windows 11 input field styling.
"""

import tkinter as tk
from typing import Optional
from ui.widgets.base import draw_rounded_rect


class ModernEntry(tk.Frame):
    """
    A modern entry widget with rounded corners and focus effects.
    
    Usage:
        entry = ModernEntry(parent, placeholder="Enter text...")
        entry.pack()
        value = entry.get()
    """
    
    def __init__(self, parent, width: int = 200, height: int = 36,
                 corner_radius: int = 4,
                 placeholder: str = "",
                 # Colors
                 bg_color: str = "#1f1f1f",
                 bg_focus: str = "#2a2a2a",
                 fg_color: str = "#ffffff",
                 placeholder_color: str = "#888888",
                 border_color: str = "#454545",
                 border_focus: str = "#60cdff",
                 # Font
                 font_family: str = "Segoe UI",
                 font_size: int = 10,
                 # Text variable
                 textvariable: tk.StringVar = None,
                 show: str = None,
                 **kwargs):
        
        self._parent_bg = self._get_parent_bg(parent)
        super().__init__(parent, bg=self._parent_bg, **kwargs)
        
        self.width = width
        self.height = height
        self.corner_radius = corner_radius
        self.placeholder = placeholder
        
        # Colors
        self.bg_color = bg_color
        self.bg_focus = bg_focus
        self.fg_color = fg_color
        self.placeholder_color = placeholder_color
        self.border_color = border_color
        self.border_focus = border_focus
        
        # Font
        self.font = (font_family, font_size)
        
        # State
        self._focused = False
        self._showing_placeholder = bool(placeholder)
        
        # Create canvas for rounded background
        self.canvas = tk.Canvas(
            self,
            width=width,
            height=height,
            bg=self._parent_bg,
            highlightthickness=0,
            bd=0
        )
        self.canvas.pack(fill='both', expand=True)
        
        # Create the actual entry widget (placed on canvas)
        entry_kwargs = {
            'font': self.font,
            'bg': bg_color,
            'fg': fg_color,
            'insertbackground': fg_color,
            'relief': 'flat',
            'bd': 0,
            'highlightthickness': 0
        }
        if textvariable:
            entry_kwargs['textvariable'] = textvariable
        if show:
            entry_kwargs['show'] = show
            
        self.entry = tk.Entry(self.canvas, **entry_kwargs)
        
        # Position entry inside the rounded frame
        self._entry_padding = 12
        self._entry_window = None
        
        # Initial draw
        self._draw()
        
        # Bind events
        self.entry.bind('<FocusIn>', self._on_focus_in)
        self.entry.bind('<FocusOut>', self._on_focus_out)
        self.canvas.bind('<Button-1>', lambda e: self.entry.focus_set())
        self.canvas.bind('<Configure>', self._on_configure)
        
        # Setup placeholder
        if placeholder:
            self._show_placeholder()
    
    def _get_parent_bg(self, parent) -> str:
        try:
            return parent.cget('bg')
        except tk.TclError:
            return '#202020'
    
    def _draw(self):
        """Draw the entry background."""
        self.canvas.delete('bg')
        
        w, h = self.width, self.height
        bg = self.bg_focus if self._focused else self.bg_color
        border = self.border_focus if self._focused else self.border_color
        
        # Draw border (slightly larger rounded rect)
        draw_rounded_rect(
            self.canvas, 0, 0, w, h,
            radius=self.corner_radius,
            fill=border,
            outline='',
            tags='bg'
        )
        
        # Draw inner background
        bw = 1 if not self._focused else 2
        draw_rounded_rect(
            self.canvas, bw, bw, w - bw, h - bw,
            radius=max(0, self.corner_radius - bw),
            fill=bg,
            outline='',
            tags='bg'
        )
        
        self.canvas.tag_lower('bg')
        
        # Update entry background
        self.entry.configure(bg=bg)
        
        # Position entry
        if self._entry_window:
            self.canvas.delete(self._entry_window)
        
        self._entry_window = self.canvas.create_window(
            self._entry_padding, h // 2,
            window=self.entry,
            anchor='w',
            width=w - self._entry_padding * 2,
            height=h - 10
        )
    
    def _on_configure(self, event):
        """Handle resize."""
        self.width = event.width
        self.height = event.height
        self._draw()
    
    def _on_focus_in(self, event):
        """Handle focus in."""
        self._focused = True
        self._draw()
        if self._showing_placeholder:
            self._hide_placeholder()
    
    def _on_focus_out(self, event):
        """Handle focus out."""
        self._focused = False
        self._draw()
        if not self.entry.get() and self.placeholder:
            self._show_placeholder()
    
    def _show_placeholder(self):
        """Show placeholder text."""
        self._showing_placeholder = True
        self.entry.delete(0, tk.END)
        self.entry.insert(0, self.placeholder)
        self.entry.configure(fg=self.placeholder_color)
    
    def _hide_placeholder(self):
        """Hide placeholder text."""
        if self._showing_placeholder:
            self._showing_placeholder = False
            self.entry.delete(0, tk.END)
            self.entry.configure(fg=self.fg_color)
    
    def get(self) -> str:
        """Get the current entry value."""
        if self._showing_placeholder:
            return ""
        return self.entry.get()
    
    def set(self, value: str):
        """Set the entry value."""
        self._hide_placeholder()
        self.entry.delete(0, tk.END)
        self.entry.insert(0, value)
    
    def delete(self, first, last=None):
        """Delete text from entry."""
        self.entry.delete(first, last)
    
    def insert(self, index, string):
        """Insert text into entry."""
        if self._showing_placeholder:
            self._hide_placeholder()
        self.entry.insert(index, string)
    
    def focus_set(self):
        """Set focus to the entry."""
        self.entry.focus_set()
    
    def configure(self, **kwargs):
        """Configure entry properties."""
        if 'placeholder' in kwargs:
            self.placeholder = kwargs.pop('placeholder')
        super().configure(**kwargs)


class ModernPassword(ModernEntry):
    """A password entry with hidden characters."""
    
    def __init__(self, parent, **kwargs):
        kwargs.setdefault('show', '●')
        super().__init__(parent, **kwargs)


class ModernSearchEntry(ModernEntry):
    """A search entry with icon."""
    
    def __init__(self, parent, **kwargs):
        kwargs.setdefault('placeholder', 'Search...')
        super().__init__(parent, **kwargs)
        
        # Add search icon (🔍)
        self._search_icon = self.canvas.create_text(
            self._entry_padding - 2, self.height // 2,
            text="🔍",
            fill="#888888",
            font=("Segoe UI", 10),
            anchor='e'
        )
        
        # Adjust entry padding
        self._entry_padding = 35
        self._draw()
