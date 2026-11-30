"""
Modern Progress Bar - A styled progress bar using Canvas.
"""

import tkinter as tk
from ui.widgets.base import RoundedFrame

class ModernProgressBar(tk.Canvas):
    """
    A custom progress bar with rounded corners and smooth animation capabilities.
    """
    
    def __init__(self, parent, width=300, height=10, bg="#3d3d3d", fg="#0078d4", 
                 value=0, maximum=100, **kwargs):
        super().__init__(parent, width=width, height=height, bg=parent.cget('bg'), 
                         highlightthickness=0, bd=0, **kwargs)
        
        self.width_val = width
        self.height_val = height
        self.bg_color = bg
        self.fg_color = fg
        self._value = value
        self._maximum = maximum
        
        self.bind('<Configure>', self._on_resize)
        self._draw()
        
    def _draw(self):
        """Draw the progress bar."""
        self.delete("all")
        
        w = self.winfo_width() or self.width_val
        h = self.winfo_height() or self.height_val
        
        # Background track
        self._draw_rounded_rect(0, 0, w, h, self.bg_color)
        
        # Progress fill
        if self._value > 0:
            fill_width = (self._value / self._maximum) * w
            if fill_width > 0:
                # Ensure fill isn't wider than creating weird corners if very small
                # For simplicity in this version, we act as a simple rect but could be rounded
                # If fill is small, rounded rect might look odd if radius > width
                
                # Draw rounded fill
                self._draw_rounded_rect(0, 0, fill_width, h, self.fg_color)
                
    def _draw_rounded_rect(self, x, y, w, h, color, radius=None):
        """Draw a rounded rectangle."""
        if radius is None:
            radius = h // 2
            
        points = [
            x + radius, y,
            x + w - radius, y,
            x + w, y,
            x + w, y + radius,
            x + w, y + h - radius,
            x + w, y + h,
            x + w - radius, y + h,
            x + radius, y + h,
            x, y + h,
            x, y + h - radius,
            x, y + radius,
            x, y
        ]
        
        return self.create_polygon(points, smooth=True, fill=color)

    def _on_resize(self, event):
        self._draw()
        
    @property
    def value(self):
        return self._value
    
    @value.setter
    def value(self, val):
        self._value = max(0, min(val, self._maximum))
        self._draw()
        
    def __setitem__(self, key, value):
        if key == 'value':
            self.value = value
        
    def __getitem__(self, key):
        if key == 'value':
            return self.value
