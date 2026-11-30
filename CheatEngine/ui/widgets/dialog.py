"""
Modern Dialogs - Custom dialogs matching the application theme.
"""

import tkinter as tk
from ui.widgets.base import RoundedFrame
from ui.widgets.button import ModernButton
from ui.widgets.entry import ModernEntry
from ui.widgets.label import ModernLabel

class ModernInputDialog(tk.Toplevel):
    """
    A modern input dialog for getting values from the user.
    """
    
    def __init__(self, parent, title, prompt, initial_value="", bg_color="#2d2d2d"):
        super().__init__(parent)
        self.title(title)
        self.bg_color = bg_color
        self.result = None
        
        # Configure window
        self.configure(bg=bg_color)
        self.resizable(False, False)
        
        # Center relative to parent
        self.transient(parent)
        self.grab_set()
        
        # Layout
        main_frame = tk.Frame(self, bg=bg_color, padx=20, pady=20)
        main_frame.pack(fill="both", expand=True)
        
        ModernLabel(main_frame, text=prompt, variant="body").pack(anchor="w", pady=(0, 10))
        
        self.entry = ModernEntry(main_frame, width=300)
        self.entry.pack(fill="x", pady=(0, 20))
        if initial_value:
            self.entry.set(str(initial_value))
        
        # Buttons
        btn_frame = tk.Frame(main_frame, bg=bg_color)
        btn_frame.pack(fill="x")
        
        ok_btn = ModernButton(btn_frame, text="OK", width=100, accent=True,
                              command=self._on_ok)
        ok_btn.pack(side="right", padx=(10, 0))
        
        cancel_btn = ModernButton(btn_frame, text="Cancel", width=100,
                                  command=self._on_cancel)
        cancel_btn.pack(side="right")
        
        # Center on screen
        self.update_idletasks()
        w = self.winfo_width()
        h = self.winfo_height()
        x = parent.winfo_rootx() + (parent.winfo_width() // 2) - (w // 2)
        y = parent.winfo_rooty() + (parent.winfo_height() // 2) - (h // 2)
        self.geometry(f"+{x}+{y}")
        
        self.entry.focus_set()
        self.bind("<Return>", lambda e: self._on_ok())
        self.bind("<Escape>", lambda e: self._on_cancel())
        
        self.wait_window(self)
        
    def _on_ok(self):
        self.result = self.entry.get()
        self.destroy()
        
    def _on_cancel(self):
        self.result = None
        self.destroy()

def ask_string(parent, title, prompt, initial_value=""):
    """Helper to show input dialog and return result."""
    dialog = ModernInputDialog(parent, title, prompt, initial_value)
    return dialog.result
