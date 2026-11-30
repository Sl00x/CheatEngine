"""
ModernToggle - A Windows 11 style toggle switch.
The signature element of modern UI design.
"""

import tkinter as tk
from typing import Callable, Optional
from ui.widgets.base import draw_rounded_rect, draw_circle


class ModernToggle(tk.Frame):
    """
    A modern toggle switch like Windows 11 / iOS.
    
    Usage:
        toggle = ModernToggle(parent, command=on_toggle)
        toggle.pack()
        
        # Check state
        if toggle.get():
            print("Toggle is ON")
    """
    
    def __init__(self, parent, 
                 width: int = 44, height: int = 22,
                 corner_radius: int = 11,
                 # State
                 initial_state: bool = False,
                 command: Callable[[bool], None] = None,
                 # Colors
                 bg_off: str = "#666666",
                 bg_on: str = "#60cdff",
                 bg_hover_off: str = "#777777",
                 bg_hover_on: str = "#7dd7ff",
                 knob_color: str = "#ffffff",
                 border_color: str = "#888888",
                 # Animation
                 animate: bool = True,
                 animation_speed: int = 15,
                 **kwargs):
        
        self._parent_bg = self._get_parent_bg(parent)
        super().__init__(parent, bg=self._parent_bg, **kwargs)
        
        self.width = width
        self.height = height
        self.corner_radius = corner_radius
        
        # State
        self._state = initial_state
        self.command = command
        
        # Colors
        self.bg_off = bg_off
        self.bg_on = bg_on
        self.bg_hover_off = bg_hover_off
        self.bg_hover_on = bg_hover_on
        self.knob_color = knob_color
        self.border_color = border_color
        
        # Animation
        self.animate = animate
        self.animation_speed = animation_speed
        self._animating = False
        self._knob_x = 0.0  # Normalized position (0.0 to 1.0)
        
        # Hover state
        self._hover = False
        
        # Calculate knob parameters
        self._knob_padding = 3
        self._knob_radius = (height - self._knob_padding * 2) // 2
        self._knob_min_x = self._knob_padding + self._knob_radius
        self._knob_max_x = width - self._knob_padding - self._knob_radius
        
        # Initial position
        self._knob_x = 1.0 if initial_state else 0.0
        
        # Create canvas
        self.canvas = tk.Canvas(
            self,
            width=width,
            height=height,
            bg=self._parent_bg,
            highlightthickness=0,
            bd=0
        )
        self.canvas.pack()
        
        # Draw initial state
        self._draw()
        
        # Bind events
        self.canvas.bind('<Enter>', self._on_enter)
        self.canvas.bind('<Leave>', self._on_leave)
        self.canvas.bind('<Button-1>', self._on_click)
    
    def _get_parent_bg(self, parent) -> str:
        try:
            return parent.cget('bg')
        except tk.TclError:
            return '#202020'
    
    def _get_current_bg(self) -> str:
        """Get current background color based on state."""
        if self._state:
            return self.bg_hover_on if self._hover else self.bg_on
        else:
            return self.bg_hover_off if self._hover else self.bg_off
    
    def _get_knob_center_x(self) -> float:
        """Calculate the current knob center X position."""
        return self._knob_min_x + self._knob_x * (self._knob_max_x - self._knob_min_x)
    
    def _draw(self):
        """Draw the toggle switch."""
        self.canvas.delete('all')
        
        w, h = self.width, self.height
        bg = self._get_current_bg()
        
        # Draw track (rounded rectangle)
        draw_rounded_rect(
            self.canvas, 0, 0, w, h,
            radius=self.corner_radius,
            fill=bg,
            outline=self.border_color if not self._state else bg,
            width=1
        )
        
        # Draw knob (circle)
        knob_x = self._get_knob_center_x()
        knob_y = h // 2
        
        # Knob shadow (subtle) - use slightly darker color instead of alpha
        draw_circle(
            self.canvas, knob_x + 1, knob_y + 1,
            self._knob_radius,
            fill='#1a1a1a',
            outline=''
        )
        
        # Knob
        draw_circle(
            self.canvas, knob_x, knob_y,
            self._knob_radius,
            fill=self.knob_color,
            outline=''
        )
    
    def _on_enter(self, event):
        """Handle mouse enter."""
        self._hover = True
        self._draw()
    
    def _on_leave(self, event):
        """Handle mouse leave."""
        self._hover = False
        self._draw()
    
    def _on_click(self, event):
        """Handle click - toggle state."""
        self.toggle()
    
    def toggle(self):
        """Toggle the switch state."""
        self._state = not self._state
        
        if self.animate:
            self._animate_to(1.0 if self._state else 0.0)
        else:
            self._knob_x = 1.0 if self._state else 0.0
            self._draw()
        
        if self.command:
            self.command(self._state)
    
    def _animate_to(self, target: float):
        """Animate the knob to target position."""
        if self._animating:
            return
        
        self._animating = True
        self._animate_step(target)
    
    def _animate_step(self, target: float):
        """Single step of animation."""
        diff = target - self._knob_x
        
        if abs(diff) < 0.05:
            self._knob_x = target
            self._animating = False
            self._draw()
            return
        
        # Move towards target
        self._knob_x += diff * 0.3
        self._draw()
        
        # Schedule next step
        self.after(self.animation_speed, lambda: self._animate_step(target))
    
    def get(self) -> bool:
        """Get current toggle state."""
        return self._state
    
    def set(self, state: bool, trigger_command: bool = True):
        """Set toggle state."""
        if state != self._state:
            self._state = state
            self._knob_x = 1.0 if state else 0.0
            self._draw()
            
            if trigger_command and self.command:
                self.command(self._state)
    
    def configure(self, **kwargs):
        """Configure toggle properties."""
        if 'command' in kwargs:
            self.command = kwargs.pop('command')
        if 'bg_on' in kwargs:
            self.bg_on = kwargs.pop('bg_on')
        if 'bg_off' in kwargs:
            self.bg_off = kwargs.pop('bg_off')
        
        self._draw()
        super().configure(**kwargs)
