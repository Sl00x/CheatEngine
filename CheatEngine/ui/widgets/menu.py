"""
Modern Menu - A styled context menu for the application.
Implemented as a custom Toplevel to support full theming.
"""

import tkinter as tk
from ui.widgets.base import RoundedFrame

class ModernContextMenu(tk.Toplevel):
    """
    A modern styled context menu using Toplevel.
    """
    
    def __init__(self, parent, bg_color="#252525", border_color="#3d3d3d", width=200):
        super().__init__(parent)
        self.withdraw()  # Hide initially
        
        self.bg_color = bg_color
        self.border_color = border_color
        self.width_val = width
        self.items = []
        
        # Configure window
        self.overrideredirect(True)  # No window decorations
        self.configure(bg=border_color)
        
        # Inner frame for border effect
        self.inner = tk.Frame(self, bg=bg_color)
        self.inner.pack(fill="both", expand=True, padx=1, pady=1)
        
        # Bind events to close menu
        self.bind("<FocusOut>", self.hide)
        self.bind("<Escape>", self.hide)
        
    def add_item(self, label, command, icon=None):
        """Add a command item to the menu."""
        btn = tk.Button(
            self.inner,
            text=f"  {label}",
            anchor="w",
            bg=self.bg_color,
            fg="#ffffff",
            activebackground="#3d3d3d",
            activeforeground="#ffffff",
            bd=0,
            relief="flat",
            font=("Segoe UI", 9),
            command=lambda: self._execute(command)
        )
        btn.pack(fill="x", pady=0)
        
        # Hover effect
        btn.bind("<Enter>", lambda e, b=btn: b.configure(bg="#0078d4"))
        btn.bind("<Leave>", lambda e, b=btn: b.configure(bg=self.bg_color))
        
        self.items.append(btn)
        
    def add_separator_item(self):
        """Add a separator."""
        sep = tk.Frame(self.inner, bg="#3d3d3d", height=1)
        sep.pack(fill="x", pady=4)
        
    def _execute(self, command):
        """Execute command and close menu."""
        self.hide()
        if command:
            command()
            
    def show(self, event):
        """Show the menu at event coordinates."""
        # Update geometry
        w = self.width_val
        h = sum(item.winfo_reqheight() for item in self.inner.winfo_children()) + 10
        x = event.x_root
        y = event.y_root
        
        # Adjust if off-screen (basic)
        screen_w = self.winfo_screenwidth()
        if x + w > screen_w:
            x = screen_w - w
            
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.deiconify()
        self.focus_set()
        
        # grab_set is needed to detect clicks outside
        self.grab_set()
        
        # Bind click outside
        self.bind_all("<Button-1>", self._check_click_outside)
        
    def hide(self, event=None):
        """Hide the menu."""
        self.unbind_all("<Button-1>")
        self.grab_release()
        self.withdraw()
        
    def _check_click_outside(self, event):
        """Check if click is outside the menu."""
        x, y = event.x_root, event.y_root
        bx, by = self.winfo_rootx(), self.winfo_rooty()
        bw, bh = self.winfo_width(), self.winfo_height()
        
        if not (bx <= x <= bx + bw and by <= y <= by + bh):
            self.hide()
