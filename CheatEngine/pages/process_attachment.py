"""
Process Attachment Page - Professional Process Selector
Displays active processes with PID and icons for selection.
"""

import tkinter as tk
from tkinter import ttk
import ctypes
from ctypes import wintypes
from ui.base_page import BasePage
from ui.widgets import (
    ModernButton,
    ModernEntry,
    ModernCard,
    ModernLabel,
    ModernScrollbar
)

# Global variable for attached process PID
PID_PROCESS = None


def get_pid_process():
    """Get the currently attached process PID."""
    global PID_PROCESS
    return PID_PROCESS


def set_pid_process(pid):
    """Set the attached process PID globally."""
    global PID_PROCESS
    PID_PROCESS = pid


class ProcessAttachmentPage(BasePage):
    """
    Professional Process Attachment page.
    Lists all active processes with PID and icon for selection.
    Double-click to attach to a process.
    """
    
    def build_ui(self):
        colors = self.get_theme_colors()
        bg = self.bg_color
        
        # Main container with padding
        main_container = tk.Frame(self, bg=bg)
        main_container.pack(fill="both", expand=True, padx=40, pady=30)
        
        # ============================================================
        # HEADER
        # ============================================================
        header_frame = tk.Frame(main_container, bg=bg)
        header_frame.pack(fill="x", pady=(0, 20))
        
        ModernLabel(header_frame, text="Process Attachment", variant="title").pack(anchor="w")
        ModernLabel(header_frame, text="Select a running process to attach memory scanner", 
                   variant="subtitle").pack(anchor="w", pady=(4, 0))
        
        # ============================================================
        # CURRENT ATTACHMENT STATUS
        # ============================================================
        status_card = ModernCard(main_container, width=0, height=80, title="")
        status_card.pack(fill="x", pady=(0, 20))
        
        status_inner = tk.Frame(status_card.content, bg=status_card.bg_color)
        status_inner.pack(fill="x", pady=5)
        
        self.status_indicator = tk.Canvas(status_inner, width=12, height=12, 
                                          bg=status_card.bg_color, highlightthickness=0)
        self.status_indicator.pack(side="left", padx=(0, 10))
        self._draw_status_indicator(False)
        
        self.status_label = ModernLabel(status_inner, text="No process attached", variant="body")
        self.status_label.pack(side="left")
        
        self.detach_btn = ModernButton(status_inner, text="Detach", width=80, height=30,
                                       command=self._detach_process)
        self.detach_btn.pack(side="right", padx=(10, 0))
        self.detach_btn.set_disabled(True)
        
        # ============================================================
        # SEARCH BAR
        # ============================================================
        search_frame = tk.Frame(main_container, bg=bg)
        search_frame.pack(fill="x", pady=(0, 15))
        
        self.search_entry = ModernEntry(search_frame, placeholder="🔍 Search process by name...", 
                                        width=350)
        self.search_entry.pack(side="left")
        # Bind to the internal entry widget for dynamic search
        self.search_entry.entry.bind("<KeyRelease>", self._on_search)
        
        refresh_btn = ModernButton(search_frame, text="⟳ Refresh", width=100, height=36,
                                   command=self._refresh_processes)
        refresh_btn.pack(side="right")
        
        # ============================================================
        # PROCESS TABLE
        # ============================================================
        table_card = ModernCard(main_container, width=0, height=0, title="Running Processes")
        table_card.pack(fill="both", expand=True)
        
        # Table container
        table_container = tk.Frame(table_card.content, bg=table_card.bg_color)
        table_container.pack(fill="both", expand=True, pady=(5, 0))
        
        # Create Treeview with custom styling
        style = ttk.Style()
        style.configure("Process.Treeview",
            background=colors["card_bg"],
            foreground=colors["text"],
            fieldbackground=colors["card_bg"],
            borderwidth=0,
            rowheight=36
        )
        style.configure("Process.Treeview.Heading",
            background=colors["card_bg_alt"],
            foreground=colors["text"],
            borderwidth=0,
            font=('Segoe UI Semibold', 10)
        )
        style.map("Process.Treeview",
            background=[('selected', colors["accent_dark"])],
            foreground=[('selected', colors["text"])]
        )
        style.map("Process.Treeview.Heading",
            background=[('active', colors["border_subtle"])]
        )
        
        # Treeview
        columns = ("icon", "pid", "name")
        self.tree = ttk.Treeview(table_container, columns=columns, show="headings",
                                  style="Process.Treeview", selectmode="browse")
        
        # Define columns
        self.tree.heading("icon", text="")
        self.tree.heading("pid", text="PID")
        self.tree.heading("name", text="Process Name")
        
        self.tree.column("icon", width=40, minwidth=40, anchor="center")
        self.tree.column("pid", width=100, minwidth=80, anchor="center")
        self.tree.column("name", width=400, minwidth=200, anchor="w")
        
        # Scrollbar
        scrollbar = ModernScrollbar(table_container, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        scrollbar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        
        # Bind double-click for attachment
        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<Return>", self._on_double_click)
        
        # ============================================================
        # FOOTER INFO
        # ============================================================
        footer = tk.Frame(main_container, bg=bg)
        footer.pack(fill="x", pady=(15, 0))
        
        ModernLabel(footer, text="💡 Double-click a process to attach", variant="muted").pack(side="left")
        
        self.process_count_label = ModernLabel(footer, text="0 processes", variant="muted")
        self.process_count_label.pack(side="right")
        
        # Store all processes for filtering
        self.all_processes = []
        
        # Load processes on init
        self.after(100, self._refresh_processes)
    
    def _draw_status_indicator(self, attached):
        """Draw the status indicator circle."""
        self.status_indicator.delete("all")
        colors = self.get_theme_colors()
        color = colors["success"] if attached else colors["error"]
        self.status_indicator.create_oval(2, 2, 10, 10, fill=color, outline=color)
    
    def _get_process_icon(self, name):
        """Get an appropriate icon for the process based on its name."""
        name_lower = name.lower()
        
        # Game-related
        if any(x in name_lower for x in ['game', 'steam', 'epic', 'uplay', 'origin', 'battle.net']):
            return "🎮"
        # Browsers
        if any(x in name_lower for x in ['chrome', 'firefox', 'edge', 'opera', 'brave']):
            return "🌐"
        # Development
        if any(x in name_lower for x in ['python', 'node', 'java', 'code', 'devenv', 'studio']):
            return "💻"
        # System
        if any(x in name_lower for x in ['system', 'svchost', 'services', 'csrss', 'lsass', 'smss']):
            return "⚙️"
        # Security
        if any(x in name_lower for x in ['antivirus', 'defender', 'security', 'firewall']):
            return "🛡️"
        # Default
        return "📦"
    
    def _refresh_processes(self):
        """Refresh the process list."""
        # Clear current items
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        # Get process list from memory manager
        if hasattr(self.app, 'mem'):
            processes = self.app.mem.get_process_list()
        else:
            processes = []
        
        self.all_processes = processes
        self._display_processes(processes)
    
    def _display_processes(self, processes):
        """Display processes in the treeview."""
        # Clear current items
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        for pid, name in processes:
            icon = self._get_process_icon(name)
            self.tree.insert("", "end", values=(icon, pid, name))
        
        # Update count
        count = len(processes)
        self.process_count_label.config(text=f"{count} process{'es' if count != 1 else ''}")
    
    def _on_search(self, event=None):
        """Filter processes based on search query."""
        query = self.search_entry.get().strip().lower()
        
        if not query:
            self._display_processes(self.all_processes)
        else:
            filtered = [(pid, name) for pid, name in self.all_processes 
                       if query in name.lower() or query in str(pid)]
            self._display_processes(filtered)
    
    def _on_double_click(self, event):
        """Handle double-click to attach to process."""
        selection = self.tree.selection()
        if not selection:
            return
        
        item = selection[0]
        values = self.tree.item(item, "values")
        if len(values) >= 3:
            pid = int(values[1])
            name = values[2]
            self._attach_to_process(pid, name)
    
    def _attach_to_process(self, pid, name):
        """Attach to the selected process."""
        try:
            # Set global PID
            set_pid_process(pid)
            
            # Also attach via memory manager if available
            if hasattr(self.app, 'mem'):
                self.app.mem.attach_to_process(pid)
            
            # Update UI
            self._draw_status_indicator(True)
            self.status_label.config(text=f"Attached to: {name} (PID: {pid})")
            self.detach_btn.set_disabled(False)
            
            # Update window title
            if hasattr(self.app, 'set_title'):
                self.app.set_title(f"Python Cheat Engine - {name}")
            
            # Highlight attached row
            for item in self.tree.get_children():
                values = self.tree.item(item, "values")
                if len(values) >= 2 and int(values[1]) == pid:
                    self.tree.selection_set(item)
                    self.tree.see(item)
                    break
                    
        except Exception as e:
            # Show error
            self.status_label.config(text=f"Failed to attach: {str(e)}")
            self._draw_status_indicator(False)
    
    def _detach_process(self):
        """Detach from the current process."""
        set_pid_process(None)

        self._draw_status_indicator(False)
        self.status_label.config(text="No process attached")
        self.detach_btn.set_disabled(True)

        # Reset window title
        if hasattr(self.app, 'set_title'):
            self.app.set_title("Python Cheat Engine - Pro Edition")

        # Clear tree selection and refresh the list so dead processes drop off
        # and any new ones appear.
        self.tree.selection_remove(self.tree.selection())
        self._refresh_processes()
