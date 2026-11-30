"""
ModernScrollbar - Windows 11 style thin scrollbar with hover expansion.
Features smooth animations, auto-hide, and seamless integration.
"""

import tkinter as tk
from typing import Optional, Callable


class ModernScrollbar(tk.Canvas):
    """
    Windows 11 style scrollbar - thin, minimal, with hover expansion.
    
    Usage:
        scrollbar = ModernScrollbar(parent, command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
    """
    
    def __init__(self, parent,
                 orient: str = "vertical",
                 command: Callable = None,
                 # Dimensions
                 width_normal: int = 6,
                 width_hover: int = 12,
                 min_thumb_size: int = 30,
                 # Colors
                 bg_color: str = "#202020",
                 track_color: str = "#2d2d2d",
                 thumb_color: str = "#5a5a5a",
                 thumb_hover: str = "#787878",
                 thumb_active: str = "#9a9a9a",
                 # Behavior
                 auto_hide: bool = False,
                 corner_radius: int = 3,
                 **kwargs):
        
        self.orient = orient
        self.command = command
        
        self.width_normal = width_normal
        self.width_hover = width_hover
        self.min_thumb_size = min_thumb_size
        self.corner_radius = corner_radius
        
        self.bg_color = bg_color
        self.track_color = track_color
        self.thumb_color = thumb_color
        self.thumb_hover = thumb_hover
        self.thumb_active = thumb_active
        
        self.auto_hide = auto_hide
        
        # State
        self._first = 0.0
        self._last = 1.0
        self._hovering = False
        self._dragging = False
        self._drag_start = 0
        self._drag_start_first = 0.0
        self._current_width = width_normal
        self._visible = not auto_hide
        self._hide_timer = None
        
        # Determine size based on orientation
        if orient == "vertical":
            super().__init__(parent, width=width_hover, bg=bg_color,
                           highlightthickness=0, bd=0, **kwargs)
        else:
            super().__init__(parent, height=width_hover, bg=bg_color,
                           highlightthickness=0, bd=0, **kwargs)
        
        # Bindings
        self.bind('<Enter>', self._on_enter)
        self.bind('<Leave>', self._on_leave)
        self.bind('<Button-1>', self._on_click)
        self.bind('<B1-Motion>', self._on_drag)
        self.bind('<ButtonRelease-1>', self._on_release)
        self.bind('<Configure>', self._on_configure)
        
        # Mouse wheel (for when hovering the scrollbar itself)
        self.bind('<MouseWheel>', self._on_mousewheel)
        self.bind('<Button-4>', self._on_mousewheel_linux)
        self.bind('<Button-5>', self._on_mousewheel_linux)
        
        # Initial draw
        self.after(10, self._redraw)
    
    def set(self, first: float, last: float):
        """Called by the scrollable widget to update thumb position."""
        self._first = float(first)
        self._last = float(last)
        
        # Auto-hide logic
        if self.auto_hide:
            if self._first <= 0 and self._last >= 1:
                self._fade_out()
            else:
                self._fade_in()
        
        self._redraw()
    
    def _on_configure(self, event):
        """Handle resize."""
        self._redraw()
    
    def _on_enter(self, event):
        """Mouse entered scrollbar area."""
        self._hovering = True
        self._current_width = self.width_hover
        self._cancel_hide()
        self._redraw()
    
    def _on_leave(self, event):
        """Mouse left scrollbar area."""
        if not self._dragging:
            self._hovering = False
            self._current_width = self.width_normal
            self._redraw()
            
            if self.auto_hide:
                self._schedule_hide()
    
    def _on_click(self, event):
        """Handle click on scrollbar."""
        if self.orient == "vertical":
            pos = event.y
            total = self.winfo_height()
        else:
            pos = event.x
            total = self.winfo_width()
        
        # Calculate thumb bounds
        thumb_start, thumb_end = self._get_thumb_bounds(total)
        
        if thumb_start <= pos <= thumb_end:
            # Clicked on thumb - start drag
            self._dragging = True
            self._drag_start = pos
            self._drag_start_first = self._first
        else:
            # Clicked on track - jump to position
            content_size = self._last - self._first
            if content_size >= 1:
                return
            
            # Calculate new position (center thumb on click)
            click_fraction = pos / total
            new_first = click_fraction - content_size / 2
            new_first = max(0, min(1 - content_size, new_first))
            
            if self.command:
                self.command('moveto', new_first)
    
    def _on_drag(self, event):
        """Handle drag motion."""
        if not self._dragging:
            return
        
        if self.orient == "vertical":
            pos = event.y
            total = self.winfo_height()
        else:
            pos = event.x
            total = self.winfo_width()
        
        # Calculate movement as fraction
        delta_px = pos - self._drag_start
        delta_fraction = delta_px / total
        
        # Calculate new position
        content_size = self._last - self._first
        new_first = self._drag_start_first + delta_fraction
        new_first = max(0, min(1 - content_size, new_first))
        
        if self.command:
            self.command('moveto', new_first)
    
    def _on_release(self, event):
        """Handle mouse release."""
        self._dragging = False
        if not self._hovering:
            self._current_width = self.width_normal
            self._redraw()
    
    def _on_mousewheel(self, event):
        """Handle mouse wheel on Windows/Mac."""
        if self.command:
            # Scroll amount (negative = up, positive = down)
            delta = -1 if event.delta > 0 else 1
            self.command('scroll', delta, 'units')
    
    def _on_mousewheel_linux(self, event):
        """Handle mouse wheel on Linux."""
        if self.command:
            delta = -1 if event.num == 4 else 1
            self.command('scroll', delta, 'units')
    
    def _get_thumb_bounds(self, total: int) -> tuple:
        """Calculate thumb start and end positions in pixels."""
        content_size = self._last - self._first
        
        if content_size >= 1:
            # No scrolling needed
            return 0, 0
        
        # Thumb size proportional to visible content
        thumb_size = max(self.min_thumb_size, total * content_size)
        
        # Available space for thumb movement
        available = total - thumb_size
        
        # Thumb position
        thumb_start = available * self._first / (1 - content_size) if content_size < 1 else 0
        thumb_end = thumb_start + thumb_size
        
        return int(thumb_start), int(thumb_end)
    
    def _redraw(self):
        """Redraw the scrollbar."""
        self.delete('all')
        
        if not self._visible and self.auto_hide:
            return
        
        if self.orient == "vertical":
            total = self.winfo_height()
            width = self.winfo_width()
        else:
            total = self.winfo_width()
            width = self.winfo_height()
        
        if total <= 1:
            return
        
        # Get thumb bounds
        thumb_start, thumb_end = self._get_thumb_bounds(total)
        
        if thumb_start == thumb_end:
            return  # No scrollbar needed
        
        # Calculate thumb dimensions with current width
        if self.orient == "vertical":
            # Center the thumb horizontally
            x1 = (width - self._current_width) // 2
            x2 = x1 + self._current_width
            y1 = thumb_start
            y2 = thumb_end
        else:
            x1 = thumb_start
            x2 = thumb_end
            y1 = (width - self._current_width) // 2
            y2 = y1 + self._current_width
        
        # Determine color
        if self._dragging:
            color = self.thumb_active
        elif self._hovering:
            color = self.thumb_hover
        else:
            color = self.thumb_color
        
        # Draw rounded thumb
        self._draw_rounded_rect(x1, y1, x2, y2, self.corner_radius, color)
    
    def _draw_rounded_rect(self, x1, y1, x2, y2, radius, fill):
        """Draw a rounded rectangle."""
        r = min(radius, (x2 - x1) // 2, (y2 - y1) // 2)
        
        if r < 2:
            # Just draw a regular rectangle
            self.create_rectangle(x1, y1, x2, y2, fill=fill, outline='')
            return
        
        # Create rounded rectangle using polygon
        points = [
            x1 + r, y1,
            x2 - r, y1,
            x2, y1,
            x2, y1 + r,
            x2, y2 - r,
            x2, y2,
            x2 - r, y2,
            x1 + r, y2,
            x1, y2,
            x1, y2 - r,
            x1, y1 + r,
            x1, y1,
        ]
        
        self.create_polygon(points, fill=fill, outline='', smooth=True)
    
    def _fade_in(self):
        """Show the scrollbar."""
        self._visible = True
        self._cancel_hide()
        self._redraw()
    
    def _fade_out(self):
        """Hide the scrollbar."""
        self._visible = False
        self._redraw()
    
    def _schedule_hide(self):
        """Schedule auto-hide."""
        self._cancel_hide()
        self._hide_timer = self.after(1500, self._fade_out)
    
    def _cancel_hide(self):
        """Cancel scheduled hide."""
        if self._hide_timer:
            self.after_cancel(self._hide_timer)
            self._hide_timer = None


class ScrollableFrame(tk.Frame):
    """
    A frame that can be scrolled with a modern scrollbar.
    
    Usage:
        scroll_frame = ScrollableFrame(parent)
        scroll_frame.pack(fill="both", expand=True)
        
        # Add widgets to scroll_frame.content
        for i in range(50):
            tk.Label(scroll_frame.content, text=f"Item {i}").pack()
    """
    
    def __init__(self, parent,
                 bg_color: str = "#202020",
                 scrollbar_width: int = 6,
                 auto_hide_scrollbar: bool = False,
                 **kwargs):
        
        super().__init__(parent, bg=bg_color, **kwargs)
        
        self.bg_color = bg_color
        
        # Canvas for scrolling
        self.canvas = tk.Canvas(
            self,
            bg=bg_color,
            highlightthickness=0,
            bd=0
        )
        
        # Scrollbar
        self.scrollbar = ModernScrollbar(
            self,
            orient="vertical",
            command=self.canvas.yview,
            bg_color=bg_color,
            auto_hide=auto_hide_scrollbar,
            width_normal=scrollbar_width
        )
        
        # Content frame inside canvas
        self.content = tk.Frame(self.canvas, bg=bg_color)
        
        # Create window in canvas
        self.canvas_window = self.canvas.create_window(
            (0, 0),
            window=self.content,
            anchor="nw"
        )
        
        # Configure scrolling
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        
        # Layout
        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        
        # Bindings for canvas resize
        self.canvas.bind('<Configure>', self._on_canvas_configure)
        self.content.bind('<Configure>', self._on_content_configure)
        
        # Mouse wheel scrolling
        self._bind_mousewheel()
    
    def _on_canvas_configure(self, event):
        """Update canvas window width when canvas resizes."""
        self.canvas.itemconfig(self.canvas_window, width=event.width)
    
    def _on_content_configure(self, event):
        """Update scroll region when content changes."""
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
    
    def _bind_mousewheel(self):
        """Bind mouse wheel to scroll."""
        def _on_mousewheel(event):
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        
        def _on_mousewheel_linux(event):
            if event.num == 4:
                self.canvas.yview_scroll(-1, "units")
            elif event.num == 5:
                self.canvas.yview_scroll(1, "units")
        
        # Bind to canvas and content
        self.canvas.bind('<MouseWheel>', _on_mousewheel)
        self.content.bind('<MouseWheel>', _on_mousewheel)
        
        # Linux
        self.canvas.bind('<Button-4>', _on_mousewheel_linux)
        self.canvas.bind('<Button-5>', _on_mousewheel_linux)
        self.content.bind('<Button-4>', _on_mousewheel_linux)
        self.content.bind('<Button-5>', _on_mousewheel_linux)
        
        # Bind to all children
        self.content.bind('<Enter>', lambda e: self._bind_children())
    
    def _bind_children(self):
        """Bind mousewheel to all children."""
        def _on_mousewheel(event):
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        
        def bind_recursive(widget):
            try:
                widget.bind('<MouseWheel>', _on_mousewheel)
                for child in widget.winfo_children():
                    bind_recursive(child)
            except tk.TclError:
                pass
        
        bind_recursive(self.content)
    
    def scroll_to_top(self):
        """Scroll to top of content."""
        self.canvas.yview_moveto(0)
    
    def scroll_to_bottom(self):
        """Scroll to bottom of content."""
        self.canvas.yview_moveto(1)
