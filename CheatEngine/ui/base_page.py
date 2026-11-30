import tkinter as tk
from tkinter import ttk


class BasePage(tk.Frame):
    """
    Base class for all pages in the application.
    Uses tk.Frame (not ttk.Frame) to allow direct background configuration.
    """
    
    def __init__(self, parent, app):
        # Get background color from theme
        bg_color = "#202020"  # Default
        if hasattr(app, 'theme') and app.theme:
            try:
                bg_color = app.theme.palette.bg_solid
            except AttributeError:
                pass
        
        super().__init__(parent, bg=bg_color)
        self.app = app
        self.bg_color = bg_color
        self.build_ui()

    def build_ui(self):
        """Override this method to build the page UI"""
        tk.Label(self, text="Base Page", bg=self.bg_color, fg="#ffffff").pack()
    
    def get_theme_colors(self):
        """Get theme colors for use in page."""
        if hasattr(self.app, 'get_theme_colors'):
            return self.app.get_theme_colors()
        return {'bg': self.bg_color}
