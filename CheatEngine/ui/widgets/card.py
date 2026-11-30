"""
ModernCard - A Windows 11 style card container with rounded corners and elevation.
"""

import tkinter as tk
from typing import Optional
from ui.widgets.base import draw_rounded_rect


class ModernCard(tk.Frame):
    """
    A modern card container with rounded corners and optional shadow.
    
    Usage:
        card = ModernCard(parent, title="Settings")
        label = tk.Label(card.content, text="Content here")
        label.pack()
    """
    
    def __init__(self, parent,
                 width: int = 300, height: int = None,
                 corner_radius: int = 8,
                 # Title
                 title: str = None,
                 title_font: tuple = ("Segoe UI", 12, "bold"),
                 # Colors
                 bg_color: str = "#2d2d2d",
                 title_color: str = "#ffffff",
                 border_color: str = "#3d3d3d",
                 # Padding
                 padding: int = 16,
                 **kwargs):
        
        self._parent_bg = self._get_parent_bg(parent)
        super().__init__(parent, bg=self._parent_bg, **kwargs)
        
        self.width_val = width
        self.height_val = height
        self.corner_radius = corner_radius
        self.title_text = title
        self.title_font = title_font
        self.bg_color = bg_color
        self.title_color = title_color
        self.border_color = border_color
        self.padding = padding
        
        # Main canvas for drawing the card background
        self.canvas = tk.Canvas(
            self,
            width=width,
            height=height or 100,
            bg=self._parent_bg,
            highlightthickness=0,
            bd=0
        )
        self.canvas.pack(fill='both', expand=True)
        
        # Content frame (where actual content goes)
        self.content = tk.Frame(self.canvas, bg=bg_color)
        self.inner_frame = self.content  # Alias for compatibility
        self._content_window = None
        
        # Title label (if provided)
        self._title_label = None
        if title:
            self._title_label = tk.Label(
                self.content,
                text=title,
                font=title_font,
                fg=title_color,
                bg=bg_color,
                anchor='w'
            )
            self._title_label.pack(fill='x', pady=(0, 12))
        
        # Draw initial state
        self._draw()
        
        # Bind resize
        self.canvas.bind('<Configure>', self._on_configure)
    
    def _get_parent_bg(self, parent) -> str:
        try:
            return parent.cget('bg')
        except tk.TclError:
            return '#202020'
    
    def _draw(self):
        """Draw the card background."""
        self.canvas.delete('bg')
        
        w = self.canvas.winfo_width() or self.width_val
        h = self.canvas.winfo_height() or (self.height_val or 100)
        
        # Draw shadow (offset dark rectangle) - solid dark color
        draw_rounded_rect(
            self.canvas, 3, 3, w - 1, h - 1,
            radius=self.corner_radius,
            fill='#151515',
            outline='',
            tags='bg'
        )
        
        # Draw border
        draw_rounded_rect(
            self.canvas, 0, 0, w - 4, h - 4,
            radius=self.corner_radius,
            fill=self.border_color,
            outline='',
            tags='bg'
        )
        
        # Draw inner background
        draw_rounded_rect(
            self.canvas, 1, 1, w - 5, h - 5,
            radius=max(0, self.corner_radius - 1),
            fill=self.bg_color,
            outline='',
            tags='bg'
        )
        
        self.canvas.tag_lower('bg')
        
        # Position content frame
        if self._content_window:
            self.canvas.delete(self._content_window)
        
        self._content_window = self.canvas.create_window(
            self.padding, self.padding,
            window=self.content,
            anchor='nw',
            width=w - self.padding * 2 - 4,
            height=h - self.padding * 2 - 4
        )
    
    def _on_configure(self, event):
        """Handle resize."""
        self._draw()
    
    def set_title(self, title: str):
        """Update the card title."""
        if self._title_label:
            self._title_label.configure(text=title)


class ModernListCard(ModernCard):
    """
    A card designed for list items with hover effects.
    Click to select, shows hover state.
    """
    
    def __init__(self, parent,
                 icon: str = None,  # Emoji or text
                 text: str = "",
                 subtext: str = None,
                 command = None,
                 # Colors
                 bg_color: str = "#2d2d2d",
                 bg_hover: str = "#3d3d3d",
                 bg_selected: str = "#404040",
                 **kwargs):
        
        kwargs.setdefault('padding', 12)
        kwargs.setdefault('corner_radius', 6)
        super().__init__(parent, bg_color=bg_color, **kwargs)
        
        self.text_str = text
        self.subtext_str = subtext
        self.icon_str = icon
        self.command = command
        self.bg_hover = bg_hover
        self.bg_selected = bg_selected
        self._original_bg = bg_color
        self._selected = False
        self._hover = False
        
        # Build content
        row = tk.Frame(self.content, bg=bg_color)
        row.pack(fill='x', expand=True)
        
        if icon:
            icon_label = tk.Label(row, text=icon, font=("Segoe UI", 16),
                                 fg="#ffffff", bg=bg_color)
            icon_label.pack(side='left', padx=(0, 12))
        
        text_frame = tk.Frame(row, bg=bg_color)
        text_frame.pack(side='left', fill='both', expand=True)
        
        self._text_label = tk.Label(text_frame, text=text, font=("Segoe UI", 11),
                                   fg="#ffffff", bg=bg_color, anchor='w')
        self._text_label.pack(fill='x')
        
        if subtext:
            self._subtext_label = tk.Label(text_frame, text=subtext, font=("Segoe UI", 9),
                                          fg="#888888", bg=bg_color, anchor='w')
            self._subtext_label.pack(fill='x')
        
        # Arrow indicator
        arrow = tk.Label(row, text="›", font=("Segoe UI", 16),
                        fg="#666666", bg=bg_color)
        arrow.pack(side='right')
        
        # Bind events
        self.canvas.bind('<Enter>', self._on_enter)
        self.canvas.bind('<Leave>', self._on_leave)
        self.canvas.bind('<Button-1>', self._on_click)
    
    def _update_colors(self):
        """Update colors based on state."""
        if self._selected:
            bg = self.bg_selected
        elif self._hover:
            bg = self.bg_hover
        else:
            bg = self._original_bg
        
        self.bg_color = bg
        self._draw()
        
        # Update child backgrounds
        for child in self.content.winfo_children():
            try:
                child.configure(bg=bg)
                for subchild in child.winfo_children():
                    try:
                        subchild.configure(bg=bg)
                    except tk.TclError:
                        pass
            except tk.TclError:
                pass
    
    def _on_enter(self, event):
        self._hover = True
        self._update_colors()
    
    def _on_leave(self, event):
        self._hover = False
        self._update_colors()
    
    
    def _on_click(self, event):
        if self.command:
            self.command()


class SectionHeader(tk.Frame):
    """
    A standard Windows 11 section header with text and optional icon.
    """
    def __init__(self, parent, text: str, icon: str = None, bg_color: str = "#202020", fg_color: str = "#ffffff"):
        super().__init__(parent, bg=bg_color)
        
        container = tk.Frame(self, bg=bg_color)
        container.pack(fill='x', pady=(0, 5))
        
        if icon:
            tk.Label(container, text=icon, font=("Segoe UI Emoji", 12), 
                    bg=bg_color, fg=fg_color).pack(side='left', padx=(0, 8))
            
        tk.Label(container, text=text, font=("Segoe UI", 10, "bold"), 
                bg=bg_color, fg=fg_color).pack(side='left')

