"""
Base utilities for custom Canvas-based widgets.
Provides drawing functions and base classes for modern UI components.
"""

import tkinter as tk
from typing import Tuple, Optional


def draw_rounded_rect(canvas: tk.Canvas, x1: int, y1: int, x2: int, y2: int, 
                      radius: int = 10, **kwargs) -> int:
    """
    Draw a rounded rectangle on a canvas.
    
    Args:
        canvas: The canvas to draw on
        x1, y1: Top-left corner
        x2, y2: Bottom-right corner
        radius: Corner radius
        **kwargs: Additional canvas options (fill, outline, width, etc.)
    
    Returns:
        The canvas item ID
    """
    # Clamp radius to half the smallest dimension
    max_radius = min(abs(x2 - x1), abs(y2 - y1)) // 2
    radius = min(radius, max_radius)
    
    # Create points for a smooth rounded rectangle
    points = [
        x1 + radius, y1,
        x2 - radius, y1,
        x2, y1,
        x2, y1 + radius,
        x2, y2 - radius,
        x2, y2,
        x2 - radius, y2,
        x1 + radius, y2,
        x1, y2,
        x1, y2 - radius,
        x1, y1 + radius,
        x1, y1,
    ]
    
    return canvas.create_polygon(points, smooth=True, **kwargs)


def draw_circle(canvas: tk.Canvas, x: int, y: int, radius: int, **kwargs) -> int:
    """Draw a circle on a canvas."""
    return canvas.create_oval(x - radius, y - radius, x + radius, y + radius, **kwargs)


class RoundedFrame(tk.Canvas):
    """
    A frame with rounded corners, implemented as a Canvas.
    
    This serves as the base for many modern widgets.
    """
    
    def __init__(self, parent, width: int = 200, height: int = 100,
                 corner_radius: int = 10, bg_color: str = "#2d2d2d",
                 border_color: str = None, border_width: int = 0,
                 **kwargs):
        """
        Create a rounded frame.
        
        Args:
            parent: Parent widget
            width: Frame width
            height: Frame height
            corner_radius: Corner radius in pixels
            bg_color: Background color
            border_color: Border color (None for no border)
            border_width: Border width
        """
        # Extract highlightthickness if provided, default to 0
        kwargs.setdefault('highlightthickness', 0)
        kwargs.setdefault('bd', 0)
        
        super().__init__(parent, width=width, height=height, 
                        bg=self._get_parent_bg(parent), **kwargs)
        
        self.corner_radius = corner_radius
        self.bg_color = bg_color
        self.border_color = border_color
        self.border_width = border_width
        self._width = width
        self._height = height
        
        # Draw initial background
        self._bg_rect = None
        self._draw_background()
        
        # Redraw on resize
        self.bind('<Configure>', self._on_resize)
    
    def _get_parent_bg(self, parent) -> str:
        """Get parent's background color for transparency effect."""
        try:
            return parent.cget('bg')
        except tk.TclError:
            return '#1e1e1e'
    
    def _draw_background(self):
        """Draw the rounded rectangle background."""
        self.delete('bg')
        
        # Draw border first (if specified)
        if self.border_color and self.border_width > 0:
            draw_rounded_rect(
                self, 0, 0, self._width, self._height,
                radius=self.corner_radius,
                fill=self.border_color,
                outline='',
                tags='bg'
            )
            # Draw inner background
            bw = self.border_width
            draw_rounded_rect(
                self, bw, bw, self._width - bw, self._height - bw,
                radius=max(0, self.corner_radius - bw),
                fill=self.bg_color,
                outline='',
                tags='bg'
            )
        else:
            draw_rounded_rect(
                self, 0, 0, self._width, self._height,
                radius=self.corner_radius,
                fill=self.bg_color,
                outline='',
                tags='bg'
            )
        
        # Lower background below other items
        self.tag_lower('bg')
    
    def _on_resize(self, event):
        """Handle resize events."""
        self._width = event.width
        self._height = event.height
        self._draw_background()
    
    def configure_style(self, bg_color: str = None, border_color: str = None,
                       corner_radius: int = None):
        """Update the style of this frame."""
        if bg_color:
            self.bg_color = bg_color
        if border_color:
            self.border_color = border_color
        if corner_radius is not None:
            self.corner_radius = corner_radius
        self._draw_background()


class ModernWidgetBase(tk.Frame):
    """
    Base class for modern widgets that need complex layouts.
    Uses a Canvas internally for custom drawing.
    """
    
    def __init__(self, parent, width: int = 100, height: int = 40, **kwargs):
        self._parent_bg = self._get_parent_bg(parent)
        super().__init__(parent, bg=self._parent_bg, **kwargs)
        
        self.width = width
        self.height = height
        
        # Main canvas for drawing
        self.canvas = tk.Canvas(
            self, 
            width=width, 
            height=height,
            bg=self._parent_bg,
            highlightthickness=0,
            bd=0
        )
        self.canvas.pack(fill='both', expand=True)
        
        # Track state
        self._hover = False
        self._pressed = False
        self._disabled = False
        
        # Bind events
        self.canvas.bind('<Enter>', self._on_enter)
        self.canvas.bind('<Leave>', self._on_leave)
        self.canvas.bind('<Button-1>', self._on_press)
        self.canvas.bind('<ButtonRelease-1>', self._on_release)
    
    def _get_parent_bg(self, parent) -> str:
        try:
            return parent.cget('bg')
        except tk.TclError:
            try:
                return parent.cget('background')
            except tk.TclError:
                return '#202020'
    
    def _on_enter(self, event):
        if not self._disabled:
            self._hover = True
            self._redraw()
    
    def _on_leave(self, event):
        self._hover = False
        self._pressed = False
        self._redraw()
    
    def _on_press(self, event):
        if not self._disabled:
            self._pressed = True
            self._redraw()
    
    def _on_release(self, event):
        # A command fired from a subclass release may have destroyed us;
        # never redraw a widget that no longer exists.
        if not self.winfo_exists():
            return
        self._pressed = False
        self._redraw()
    
    def _redraw(self):
        """Override in subclasses to redraw the widget."""
        pass
    
    def set_disabled(self, disabled: bool):
        """Enable or disable the widget."""
        self._disabled = disabled
        self._redraw()
