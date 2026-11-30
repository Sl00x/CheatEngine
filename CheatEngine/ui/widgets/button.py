"""
ModernButton - A beautiful rounded button with hover effects.
Mimics Windows 11 button styling.
"""

import tkinter as tk
from typing import Callable, Optional
from ui.widgets.base import draw_rounded_rect, ModernWidgetBase


class ModernButton(ModernWidgetBase):
    """
    A modern button with rounded corners and smooth hover effects.
    
    Usage:
        btn = ModernButton(parent, text="Click Me", command=my_function)
        btn.pack()
    """
    
    def __init__(self, parent, text: str = "Button", command: Callable = None,
                 width: int = 120, height: int = 36,
                 corner_radius: int = 4,
                 # Icon
                 icon: str = None,
                 # Colors
                 bg_color: str = "#3d3d3d",
                 bg_hover: str = "#4d4d4d",
                 bg_pressed: str = "#2d2d2d",
                 fg_color: str = "#ffffff",
                 border_color: str = "#5d5d5d",
                 # Accent variant
                 accent: bool = False,
                 accent_color: str = "#60cdff",
                 accent_hover: str = "#7dd7ff",
                 accent_pressed: str = "#40b8f0",
                 # Font
                 font_family: str = "Segoe UI",
                 font_size: int = 10,
                 **kwargs):
        
        # Pop icon from kwargs if present to avoid TclError if passed in kwargs
        if 'icon' in kwargs:
            icon = kwargs.pop('icon')
        
        # Pop state from kwargs - tk.Frame doesn't accept it
        initial_state = kwargs.pop('state', 'normal')

        super().__init__(parent, width=width, height=height, **kwargs)
        
        self.text = text
        self.icon = icon
        self.command = command
        self.corner_radius = corner_radius
        
        # Handle initial disabled state
        if initial_state == 'disabled':
            self._disabled = True
        
        # Colors
        self.bg_color = bg_color
        self.bg_hover = bg_hover
        self.bg_pressed = bg_pressed
        self.fg_color = fg_color
        self.border_color = border_color
        
        # Accent mode
        self.accent = accent
        self.accent_color = accent_color
        self.accent_hover = accent_hover
        self.accent_pressed = accent_pressed
        
        # Font
        self.font = (font_family, font_size)
        
        # Canvas items
        self._bg_id = None
        self._text_id = None
        self._icon_id = None
        
        # Initial draw
        self._redraw()
    
    def _get_current_bg(self) -> str:
        """Get the current background color based on state."""
        if self._disabled:
            return "#2a2a2a"
        
        if self.accent:
            if self._pressed:
                return self.accent_pressed
            elif self._hover:
                return self.accent_hover
            else:
                return self.accent_color
        else:
            if self._pressed:
                return self.bg_pressed
            elif self._hover:
                return self.bg_hover
            else:
                return self.bg_color
    
    def _get_current_fg(self) -> str:
        """Get the current foreground color based on state."""
        if self._disabled:
            return "#666666"
        if self.accent:
            return "#000000"  # Dark text on accent
        return self.fg_color
    
    def _redraw(self):
        """Redraw the button."""
        # Guard against redrawing after the canvas was destroyed (e.g. a
        # command callback tore down this widget's window).
        if not self.canvas.winfo_exists():
            return

        w, h = self.width, self.height
        bg = self._get_current_bg()
        fg = self._get_current_fg()
        
        # Draw rounded background
        self._bg_id = draw_rounded_rect(
            self.canvas, 1, 1, w - 1, h - 1,
            radius=self.corner_radius,

            fill=bg,
            outline=self.border_color if not self.accent else bg,
            width=1
        )
        
        # Calculate text position
        text_x = w // 2
        
        # Draw icon if present
        if self.icon:
            # Shift text right, icon left
            icon_font = ("Segoe UI Emoji", int(self.font[1] * 1.2))
            # Rough estimation
            offset = 10
            
            self._icon_id = self.canvas.create_text(
                w // 2 - 20, h // 2,
                text=self.icon,
                fill=fg,
                font=icon_font,
                anchor='center'
            )
            text_x += 10 # Shift text right
            
        # Draw text centered (or shifted)
        self._text_id = self.canvas.create_text(
            text_x, h // 2,
            text=self.text,
            fill=fg,
            font=self.font,
            anchor='center'
        )
    
    def _on_release(self, event):
        """Handle button release - trigger command.

        Reset the visuals FIRST (while the widget still exists), then run the
        command. The command may destroy this widget (e.g. a modal dialog's
        OK/Cancel button calls self.destroy()); if we redrew afterwards we'd
        call create_polygon on a destroyed canvas -> TclError on every click.
        """
        fire = (not self._disabled) and self._hover and (self.command is not None)
        super()._on_release(event)
        if fire:
            self.command()
    
    def configure(self, **kwargs):
        """Configure button properties."""
        if 'text' in kwargs:
            self.text = kwargs.pop('text')
        if 'icon' in kwargs:
            self.icon = kwargs.pop('icon')
        if 'command' in kwargs:
            self.command = kwargs.pop('command')
        if 'accent' in kwargs:
            self.accent = kwargs.pop('accent')
        if 'bg_color' in kwargs:
            self.bg_color = kwargs.pop('bg_color')
        if 'fg_color' in kwargs:
            self.fg_color = kwargs.pop('fg_color')
        if 'state' in kwargs:
            state = kwargs.pop('state')
            self._disabled = (state == 'disabled')
        
        self._redraw()
        super().configure(**kwargs)
    
    def set_text(self, text: str):
        """Update button text."""
        self.text = text
        self._redraw()


class AccentButton(ModernButton):
    """A button with accent coloring (primary action button)."""
    
    def __init__(self, parent, **kwargs):
        kwargs.setdefault('accent', True)
        super().__init__(parent, **kwargs)


class GhostButton(ModernButton):
    """A transparent button with only text and border on hover."""
    
    def __init__(self, parent, **kwargs):
        kwargs.setdefault('bg_color', 'transparent')
        kwargs.setdefault('bg_hover', '#3a3a3a')  # Subtle hover
        kwargs.setdefault('bg_pressed', '#4a4a4a')  # Pressed state
        kwargs.setdefault('border_color', 'transparent')
        super().__init__(parent, **kwargs)
    
    def _get_current_bg(self) -> str:
        if self._pressed:
            return self.bg_pressed
        elif self._hover:
            return self.bg_hover
        else:
            return self._parent_bg  # Transparent
    
    def _redraw(self):
        if not self.canvas.winfo_exists():
            return
        self.canvas.delete('all')

        w, h = self.width, self.height
        bg = self._get_current_bg()
        fg = self._get_current_fg()
        
        # Only draw background on hover/press
        if self._hover or self._pressed:
            draw_rounded_rect(
                self.canvas, 1, 1, w - 1, h - 1,
                radius=self.corner_radius,
                fill=bg,
                outline=''
            )
        
        # Draw text
        self.canvas.create_text(
            w // 2, h // 2,
            text=self.text,
            fill=fg,
            font=self.font,
            anchor='center'
        )
