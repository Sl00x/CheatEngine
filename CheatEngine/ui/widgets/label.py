"""
ModernLabel - A styled label component.
"""

import tkinter as tk
from typing import Optional


class ModernLabel(tk.Label):
    """
    A styled label with predefined variants.
    
    Usage:
        title = ModernLabel(parent, text="Hello", variant="title")
        subtitle = ModernLabel(parent, text="Subtitle", variant="subtitle")
    """
    
    VARIANTS = {
        'title': {
            'font': ('Segoe UI', 24, 'bold'),
            'fg': '#ffffff'
        },
        'header': {
            'font': ('Segoe UI', 16, 'bold'),
            'fg': '#ffffff'
        },
        'body': {
            'font': ('Segoe UI', 11),
            'fg': '#ffffff'
        },
        'subtitle': {
            'font': ('Segoe UI', 11),
            'fg': '#888888'
        },
        'muted': {
            'font': ('Segoe UI', 9),
            'fg': '#666666'
        },
        'accent': {
            'font': ('Segoe UI', 11, 'bold'),
            'fg': '#60cdff'
        },
        'success': {
            'font': ('Segoe UI', 11),
            'fg': '#4ade80'
        },
        'warning': {
            'font': ('Segoe UI', 11),
            'fg': '#fbbf24'
        },
        'error': {
            'font': ('Segoe UI', 11),
            'fg': '#f87171'
        }
    }
    
    def __init__(self, parent, text: str = "", variant: str = 'body',
                 bg: str = None, **kwargs):
        
        # Get parent background if not specified
        if bg is None:
            bg = self._get_parent_bg(parent)
        
        # Get variant styling
        styling = self.VARIANTS.get(variant, self.VARIANTS['body']).copy()
        
        # Allow overrides
        if 'font' in kwargs:
            styling['font'] = kwargs.pop('font')
        if 'fg' in kwargs:
            styling['fg'] = kwargs.pop('fg')
        
        super().__init__(parent, text=text, bg=bg, **styling, **kwargs)
    
    def _get_parent_bg(self, parent) -> str:
        try:
            return parent.cget('bg')
        except tk.TclError:
            return '#202020'


class SectionHeader(tk.Frame):
    """
    A section header with title and optional subtitle.
    """
    
    def __init__(self, parent, title: str, subtitle: str = None, **kwargs):
        bg = self._get_parent_bg(parent)
        super().__init__(parent, bg=bg, **kwargs)
        
        title_label = ModernLabel(self, text=title, variant='header')
        title_label.pack(anchor='w')
        
        if subtitle:
            subtitle_label = ModernLabel(self, text=subtitle, variant='subtitle')
            subtitle_label.pack(anchor='w')
    
    def _get_parent_bg(self, parent) -> str:
        try:
            return parent.cget('bg')
        except tk.TclError:
            return '#202020'
