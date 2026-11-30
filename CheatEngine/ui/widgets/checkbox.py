"""
ModernCheckbox - A rounded checkbox with smooth animations.
"""

import tkinter as tk
from typing import Callable, Optional
from ui.widgets.base import draw_rounded_rect


class ModernCheckbox(tk.Frame):
    """
    A modern checkbox with rounded corners.
    
    Usage:
        cb = ModernCheckbox(parent, text="Enable feature", command=on_check)
        cb.pack()
        
        if cb.get():
            print("Checked!")
    """
    
    def __init__(self, parent,
                 text: str = "",
                 initial_state: bool = False,
                 variable: tk.BooleanVar = None,
                 command: Callable[[bool], None] = None,
                 state: str = "normal",
                 # Size
                 box_size: int = 20,
                 corner_radius: int = 4,
                 # Colors
                 bg_color: str = None,
                 bg_checked: str = "#60cdff",
                 border_color: str = "#666666",
                 check_color: str = "#000000",
                 text_color: str = "#ffffff",
                 disabled_color: str = "#444444",
                 # Font
                 font: tuple = ("Segoe UI", 10),
                 **kwargs):
        
        # Pop any custom parameters from kwargs to avoid TclError
        if 'variable' in kwargs:
            variable = kwargs.pop('variable')
        if 'bg_color' in kwargs:
            bg_color = kwargs.pop('bg_color')
        if 'state' in kwargs:
            state = kwargs.pop('state')
        
        self._parent_bg = bg_color if bg_color else self._get_parent_bg(parent)
        super().__init__(parent, bg=self._parent_bg, **kwargs)
        
        self.text = text
        self._variable = variable
        self._checked = initial_state
        self.command = command
        self._state = state  # "normal" or "disabled"
        
        self.box_size = box_size
        self.corner_radius = corner_radius
        
        # Sync with variable if provided
        if variable:
            self._checked = variable.get()
        
        # Colors
        self.bg_unchecked = "#1f1f1f"
        self.bg_checked = bg_checked
        self.border_color = border_color
        self.check_color = check_color
        self.text_color = text_color
        self.disabled_color = disabled_color
        self.font = font
        
        # Hover state
        self._hover = False
        
        # Create layout
        self.canvas = tk.Canvas(
            self,
            width=box_size,
            height=box_size,
            bg=self._parent_bg,
            highlightthickness=0,
            bd=0
        )
        self.canvas.pack(side='left')
        
        if text:
            self.label = tk.Label(
                self,
                text=text,
                font=font,
                fg=text_color,
                bg=self._parent_bg
            )
            self.label.pack(side='left', padx=(8, 0))
            self.label.bind('<Button-1>', self._on_click)
        
        # Draw initial state
        self._draw()
        
        # Bind events
        self.canvas.bind('<Enter>', self._on_enter)
        self.canvas.bind('<Leave>', self._on_leave)
        self.canvas.bind('<Button-1>', self._on_click)
    
    @staticmethod
    def _get_parent_bg(parent) -> str:
        try:
            return parent.cget('bg')
        except tk.TclError:
            return '#202020'
    
    def configure(self, **kwargs):
        """Override configure to handle custom options."""
        if 'state' in kwargs:
            self._state = kwargs.pop('state')
            self._draw()
            
        # Pass remaining args to super
        if kwargs:
            super().configure(**kwargs)
            
    def config(self, **kwargs):
        self.configure(**kwargs)
    
    def _draw(self):
        """Draw the checkbox."""
        self.canvas.delete('all')
        
        size = self.box_size
        is_disabled = self._state == "disabled"
        
        # Determine colors
        if is_disabled:
            bg = self.disabled_color
            border = self.disabled_color
            check_fill = "#777777"
        else:
            bg = self.bg_checked if self._checked else self.bg_unchecked
            border = self.bg_checked if self._checked else self.border_color
            check_fill = self.check_color
            
            if self._hover and not self._checked:
                border = "#888888"
        
        # Update text color if disabled
        if hasattr(self, 'label'):
            self.label.configure(fg="#777777" if is_disabled else self.text_color)

        # Draw box
        draw_rounded_rect(
            self.canvas, 0, 0, size, size,
            radius=self.corner_radius,
            fill=bg,
            outline=border,
            width=2
        )
        
        # Draw checkmark if checked
        if self._checked:
            # Draw a simple checkmark using lines
            cx, cy = size // 2, size // 2
            
            # Checkmark points
            points = [
                cx - 5, cy,       # Start
                cx - 2, cy + 4,   # Bottom of check
                cx + 5, cy - 4    # End
            ]
            
            self.canvas.create_line(
                points[0], points[1],
                points[2], points[3],
                points[4], points[5],
                fill=check_fill,
                width=2,
                capstyle='round',
                joinstyle='round'
            )
    
    def _on_enter(self, event):
        if self._state == "disabled": return
        self._hover = True
        self._draw()
    
    def _on_leave(self, event):
        if self._state == "disabled": return
        self._hover = False
        self._draw()
    
    def _on_click(self, event):
        if self._state == "disabled": return
        
        self._checked = not self._checked
        self._draw()
        
        # Sync with variable if provided
        if self._variable:
            self._variable.set(self._checked)
        
        if self.command:
            self.command(self._checked)
    
    def get(self) -> bool:
        """Get current checkbox state."""
        return self._checked
    
    def set(self, checked: bool, trigger_command: bool = True):
        """Set checkbox checked state."""
        if checked != self._checked:
            self._checked = checked
            self._draw()
            
            # Sync with variable
            if self._variable:
                self._variable.set(self._checked)
            
            if trigger_command and self.command and self._state != "disabled":
                self.command(self._checked)
    
    def toggle(self):
        """Toggle the checkbox."""
        if self._state != "disabled":
            self.set(not self._checked)

