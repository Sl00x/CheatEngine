"""
Memory Scanner Page - Professional Memory Scanning Interface
Provides exact value scan, unknown value scan, and pattern search capabilities.
"""

import tkinter as tk
from tkinter import ttk, messagebox
import threading
from ui.base_page import BasePage
from ui.widgets import (
    ModernButton,
    ModernEntry,
    ModernLabel,
    ModernScrollbar,
    ModernCheckbox,
    SectionHeader,
    ModernContextMenu,
    ModernProgressBar,
    ask_string
)
from pages.process_attachment import get_pid_process
from core.cheat_table import CheatTable

# Scan types
SCAN_TYPES = [
    "Exact Value",
    "Unknown Initial Value",
    "Increased Value",
    "Decreased Value",
    "Changed Value",
    "Unchanged Value",
    "Value Between",
    "Bigger Than",
    "Smaller Than"
]

# Value types with their struct format and size
VALUE_TYPES = [
    ("Byte", 1),
    ("2 Bytes", 2),
    ("4 Bytes", 4),
    ("8 Bytes", 8),
    ("Float", 4),
    ("Double", 8),
    ("String", 0),
    ("Array of Bytes", 0)
]


class MemoryScannerPage(BasePage):
    """
    Professional Memory Scanner page.
    Features exact value scan, unknown scan, and various value types.
    """
    
    def build_ui(self):
        colors = self.get_theme_colors()
        bg = self.bg_color
        card_bg = colors["card_bg"]
        
        # Main container
        main_container = tk.Frame(self, bg=bg)
        main_container.pack(fill="both", expand=True, padx=40, pady=30)
        
        # ============================================================
        # HEADER
        # ============================================================
        header_frame = tk.Frame(main_container, bg=bg)
        header_frame.pack(fill="x", pady=(0, 20))
        
        ModernLabel(header_frame, text="Memory Scanner", variant="title").pack(anchor="w")
        ModernLabel(header_frame, text="Scan process memory for values and patterns", 
                   variant="subtitle").pack(anchor="w", pady=(4, 0))
        
        # ============================================================
        # CONNECTION STATUS BAR
        # ============================================================
        self.status_bar = tk.Frame(main_container, bg=bg)
        self.status_bar.pack(fill="x", pady=(0, 15))
        
        status_left = tk.Frame(self.status_bar, bg=bg)
        status_left.pack(side="left")
        
        self.conn_indicator = tk.Canvas(status_left, width=10, height=10, bg=bg, highlightthickness=0)
        self.conn_indicator.pack(side="left", padx=(0, 8))
        
        self.conn_label = ModernLabel(status_left, text="Not attached", variant="muted")
        self.conn_label.pack(side="left")
        
        self._update_connection_status()
        
        # ============================================================
        # TWO-COLUMN LAYOUT
        # ============================================================
        content_frame = tk.Frame(main_container, bg=bg)
        content_frame.pack(fill="both", expand=True)
        
        # Left column - Scan controls (scrollable)
        left_column = tk.Frame(content_frame, bg=bg, width=340)
        left_column.pack(side="left", fill="y", padx=(0, 20))
        left_column.pack_propagate(False)
        
        # Create scrollable left panel
        left_canvas = tk.Canvas(left_column, bg=bg, highlightthickness=0)
        left_scrollbar = ModernScrollbar(left_column, orient="vertical", command=left_canvas.yview)
        left_scrollable = tk.Frame(left_canvas, bg=bg)
        
        left_scrollable.bind("<Configure>", lambda e: left_canvas.configure(scrollregion=left_canvas.bbox("all")))
        left_canvas.create_window((0, 0), window=left_scrollable, anchor="nw", width=320)
        left_canvas.configure(yscrollcommand=left_scrollbar.set)
        
        left_scrollbar.pack(side="right", fill="y")
        left_canvas.pack(side="left", fill="both", expand=True)
        
        # Mouse wheel scroll
        # Mouse wheel scroll
        def _on_mousewheel(event):
            # Only scroll if content is not fully visible
            if left_canvas.yview() != (0.0, 1.0):
                left_canvas.yview_scroll(int(-1*(event.delta/120)), "units")
            
        def _bind_mousewheel(event):
            left_canvas.bind_all("<MouseWheel>", _on_mousewheel)
            
        def _unbind_mousewheel(event):
            left_canvas.unbind_all("<MouseWheel>")

        # Only bind scroll when hovering over the left panel
        left_column.bind("<Enter>", _bind_mousewheel)
        left_column.bind("<Leave>", _unbind_mousewheel)
        
        # Safety: unbind on destroy
        left_column.bind("<Destroy>", _unbind_mousewheel)
        
        # Right column - Results
        right_column = tk.Frame(content_frame, bg=bg)
        right_column.pack(side="left", fill="both", expand=True)
        
        # ============================================================
        # SCAN OPTIONS (Left Column) - Using regular frames with bg color
        # ============================================================
        scan_section = tk.Frame(left_scrollable, bg=card_bg, padx=16, pady=16)
        scan_section.pack(fill="x", pady=(0, 15))
        
        # Add rounded corners effect
        self._add_section_border(scan_section, card_bg)
        
        SectionHeader(scan_section, title="Scan Options").pack(anchor="w", pady=(0, 12))
        
        # Value to scan
        ModernLabel(scan_section, text="Value", variant="muted").pack(anchor="w")
        self.value_entry = ModernEntry(scan_section, placeholder="Enter value to scan...", width=290)
        self.value_entry.pack(fill="x", pady=(5, 12))
        
        # Scan type dropdown
        ModernLabel(scan_section, text="Scan Type", variant="muted").pack(anchor="w")
        
        self.scan_type_var = tk.StringVar(value="Exact Value")
        scan_type_combo = ttk.Combobox(scan_section, textvariable=self.scan_type_var, 
                                        values=SCAN_TYPES, state="readonly", width=35)
        scan_type_combo.pack(fill="x", pady=(5, 12))
        self._style_combobox(scan_type_combo)
        
        # Value type dropdown
        ModernLabel(scan_section, text="Value Type", variant="muted").pack(anchor="w")
        
        self.value_type_var = tk.StringVar(value="4 Bytes")
        value_type_combo = ttk.Combobox(scan_section, textvariable=self.value_type_var,
                                         values=[vt[0] for vt in VALUE_TYPES], state="readonly", width=35)
        value_type_combo.pack(fill="x", pady=(5, 0))
        self._style_combobox(value_type_combo)
        
        # ============================================================
        # SCAN OPTIONS ADVANCED
        # ============================================================
        options_section = tk.Frame(left_scrollable, bg=card_bg, padx=16, pady=16)
        options_section.pack(fill="x", pady=(0, 15))
        
        self._add_section_border(options_section, card_bg)
        
        SectionHeader(options_section, title="Advanced Options").pack(anchor="w", pady=(0, 12))
        
        # Memory range
        ModernLabel(options_section, text="Memory Range", variant="muted").pack(anchor="w")
        
        range_row = tk.Frame(options_section, bg=card_bg)
        range_row.pack(fill="x", pady=(5, 12))
        
        self.start_addr_entry = ModernEntry(range_row, placeholder="Start: 0000000000000000", width=160)
        self.start_addr_entry.pack(side="left")
        
        ModernLabel(range_row, text=" → ", variant="muted").pack(side="left")
        
        self.end_addr_entry = ModernEntry(range_row, placeholder="End: 7FFFFFFFFFFFFFFF", width=160)
        self.end_addr_entry.pack(side="left")
        
        # Alignment
        ModernLabel(options_section, text="Alignment", variant="muted").pack(anchor="w")
        
        align_row = tk.Frame(options_section, bg=card_bg)
        align_row.pack(fill="x", pady=(5, 12))
        
        self.align_var = tk.StringVar(value="4")
        for val in ["1", "2", "4", "8"]:
            rb = tk.Radiobutton(align_row, text=val, variable=self.align_var, value=val,
                               bg=card_bg, fg=colors["text"], selectcolor=colors["accent_dark"],
                               activebackground=card_bg, activeforeground=colors["text"],
                               font=("Segoe UI", 9))
            rb.pack(side="left", padx=(0, 15))
        
        # Checkboxes
        self.writable_only = ModernCheckbox(options_section, text="Writable memory only", initial_state=True)
        self.writable_only.pack(anchor="w", pady=3)
        
        self.fast_scan = ModernCheckbox(options_section, text="Fast scan (aligned only)", initial_state=True)
        self.fast_scan.pack(anchor="w", pady=3)
        
        # ============================================================
        # SCAN BUTTONS
        # ============================================================
        btn_section = tk.Frame(left_scrollable, bg=bg)
        btn_section.pack(fill="x", pady=(0, 15))
        
        btn_row = tk.Frame(btn_section, bg=bg)
        btn_row.pack(fill="x")
        
        self.first_scan_btn = ModernButton(btn_row, text="🔍 First Scan", accent=True,
                                           width=150, height=42, command=self._first_scan)
        self.first_scan_btn.pack(side="left", padx=(0, 10))
        
        self.next_scan_btn = ModernButton(btn_row, text="↻ Next Scan",
                                          width=150, height=42, command=self._next_scan)
        self.next_scan_btn.pack(side="left")
        self.next_scan_btn.set_disabled(True)
        
        # New scan button
        self.new_scan_btn = ModernButton(btn_section, text="🗑 New Scan",
                                         width=310, height=38, command=self._new_scan)
        self.new_scan_btn.pack(fill="x", pady=(10, 0))
        
        # ============================================================
        # MEMORY WRITER
        # ============================================================
        writer_section = tk.Frame(left_scrollable, bg=card_bg, padx=16, pady=16)
        writer_section.pack(fill="x", pady=(0, 15))
        
        self._add_section_border(writer_section, card_bg)
        
        SectionHeader(writer_section, title="Memory Writer").pack(anchor="w", pady=(0, 12))
        
        # Address Input
        ModernLabel(writer_section, text="Address", variant="muted").pack(anchor="w")
        self.writer_addr_entry = ModernEntry(writer_section, placeholder="0x00000000", width=290)
        self.writer_addr_entry.pack(fill="x", pady=(5, 12))
        
        # Type Selection
        ModernLabel(writer_section, text="Type", variant="muted").pack(anchor="w")
        self.writer_type_var = tk.StringVar(value="4 Bytes")
        writer_type_combo = ttk.Combobox(writer_section, textvariable=self.writer_type_var,
                                         values=[vt[0] for vt in VALUE_TYPES], state="readonly", width=35)
        writer_type_combo.pack(fill="x", pady=(5, 12))
        self._style_combobox(writer_type_combo)
        
        # Value Input
        ModernLabel(writer_section, text="Value", variant="muted").pack(anchor="w")
        self.writer_value_entry = ModernEntry(writer_section, placeholder="Value to write", width=290)
        self.writer_value_entry.pack(fill="x", pady=(5, 12))
        
        # Action Buttons
        writer_btn_row = tk.Frame(writer_section, bg=card_bg)
        writer_btn_row.pack(fill="x", pady=(5, 12))
        
        ModernButton(writer_btn_row, text="Read", width=120, height=32, 
                    command=self._read_memory_writer).pack(side="left", padx=(0, 10))
                    
        ModernButton(writer_btn_row, text="Write", width=120, height=32, 
                    command=self._write_memory_writer, accent=True).pack(side="left")
        
        # Result Label
        self.writer_result_label = ModernLabel(writer_section, text="Address Value: -", variant="default")
        self.writer_result_label.pack(anchor="w", pady=(5, 0))

        # ============================================================
        # PROGRESS BAR
        # ============================================================
        progress_section = tk.Frame(left_scrollable, bg=card_bg, padx=16, pady=12)
        progress_section.pack(fill="x")
        
        self._add_section_border(progress_section, card_bg)
        
        self.progress_label = ModernLabel(progress_section, text="Ready", variant="muted")
        self.progress_label.pack(anchor="w")
        
        self.progress_bar = ModernProgressBar(progress_section)
        self.progress_bar.pack(fill="x", pady=(8, 0))
        
        # ============================================================
        # RESULTS TABLE (Right Column)
        # ============================================================
        results_section = tk.Frame(right_column, bg=card_bg)
        results_section.pack(fill="both", expand=True)
        
        self._add_section_border(results_section, card_bg)
        
        # Results header
        results_header = tk.Frame(results_section, bg=card_bg, padx=16, pady=12)
        results_header.pack(fill="x")
        
        SectionHeader(results_header, title="Found Addresses").pack(side="left")
        
        self.results_count_label = ModernLabel(results_header, text="0 results", variant="muted")
        self.results_count_label.pack(side="left", padx=(15, 0))
        
        add_selected_btn = ModernButton(results_header, text="+ Add Selected", 
                                        width=110, height=30, command=self._add_to_table)
        add_selected_btn.pack(side="right")
        
        add_all_btn = ModernButton(results_header, text="+ Add All",
                                   width=85, height=30, command=self._add_all_to_table)
        add_all_btn.pack(side="right", padx=(0, 10))
        
        # Results treeview
        table_frame = tk.Frame(results_section, bg=card_bg, padx=16)
        table_frame.pack(fill="both", expand=True, pady=(0, 16))
        
        # Style treeview
        style = ttk.Style()
        style.configure("Scanner.Treeview",
            background=colors["card_bg_alt"],
            foreground=colors["text"],
            fieldbackground=colors["card_bg_alt"],
            borderwidth=0,
            rowheight=32
        )
        style.configure("Scanner.Treeview.Heading",
            background=colors["input_bg"],
            foreground=colors["text"],
            borderwidth=0,
            font=('Segoe UI Semibold', 10)
        )
        style.map("Scanner.Treeview",
            background=[('selected', colors["accent_dark"])],
            foreground=[('selected', colors["text"])]
        )
        
        columns = ("address", "value", "previous", "type")
        self.results_tree = ttk.Treeview(table_frame, columns=columns, show="headings",
                                          style="Scanner.Treeview", selectmode="extended")
        
        self.results_tree.heading("address", text="Address")
        self.results_tree.heading("value", text="Current Value")
        self.results_tree.heading("previous", text="Previous Value")
        self.results_tree.heading("type", text="Type")
        
        self.results_tree.column("address", width=150, anchor="w")
        self.results_tree.column("value", width=120, anchor="center")
        self.results_tree.column("previous", width=120, anchor="center")
        self.results_tree.column("type", width=100, anchor="center")
        
        scrollbar = ModernScrollbar(table_frame, orient="vertical", command=self.results_tree.yview)
        self.results_tree.configure(yscrollcommand=scrollbar.set)
        
        scrollbar.pack(side="right", fill="y")
        self.results_tree.pack(side="left", fill="both", expand=True)
        
        # Double-click to add
        self.results_tree.bind("<Double-1>", lambda e: self._add_to_table())
        
        # ============================================================
        # SAVED ADDRESSES TABLE
        # ============================================================
        saved_section = tk.Frame(right_column, bg=card_bg)
        saved_section.pack(fill="x", pady=(15, 0))
        
        self._add_section_border(saved_section, card_bg)
        
        saved_header = tk.Frame(saved_section, bg=card_bg, padx=16, pady=12)
        saved_header.pack(fill="x")
        
        SectionHeader(saved_header, title="Saved Addresses").pack(side="left")
        
        saved_table_frame = tk.Frame(saved_section, bg=card_bg, padx=16)
        saved_table_frame.pack(fill="x", pady=(0, 16))
        
        saved_columns = ("description", "address", "type", "value")
        self.saved_tree = ttk.Treeview(saved_table_frame, columns=saved_columns, show="headings",
                                        style="Scanner.Treeview", selectmode="extended", height=5)
        
        self.saved_tree.heading("description", text="Description")
        self.saved_tree.heading("address", text="Address")
        self.saved_tree.heading("type", text="Type")
        self.saved_tree.heading("value", text="Value")
        
        self.saved_tree.column("description", width=200, anchor="w")
        self.saved_tree.column("address", width=150, anchor="w")
        self.saved_tree.column("type", width=100, anchor="center")
        self.saved_tree.column("value", width=100, anchor="center")
        
        saved_scrollbar = ModernScrollbar(saved_table_frame, orient="vertical", command=self.saved_tree.yview)
        self.saved_tree.configure(yscrollcommand=saved_scrollbar.set)
        
        saved_scrollbar.pack(side="right", fill="y")
        self.saved_tree.pack(side="left", fill="both", expand=True)
        
        # Double-click to edit value
        self.saved_tree.bind("<Double-1>", lambda e: self._edit_selected_value())
        
        # Configure tag for changed values (red highlight)
        self.results_tree.tag_configure("changed", foreground=colors["row_changed_fg"], background=colors["row_changed_bg"])
        self.results_tree.tag_configure("normal", foreground=colors["text"], background=colors["card_bg_alt"])

        # Store scan results
        self.current_results = []
        self.is_scanning = False
        self.value_cache = {}  # Cache: item_id -> last_value
        self.current_value_type = "4 Bytes"  # Track current scan type
        
        # Initialize Cheat Table integration
        self.cheat_table = CheatTable.get_instance()
        self.cheat_table.add_listener(self._refresh_saved_table)
        
        # Context Menu for Results Tree
        self.results_context_menu = ModernContextMenu(self)
        self.results_context_menu.add_item("📋 Copy Address", self._copy_result_address)
        self.results_context_menu.add_item("📋 Copy All Addresses", self._copy_all_addresses)
        self.results_context_menu.add_separator_item()
        self.results_context_menu.add_item("Find stable pointer for this", self._find_stable_pointer_for_result)
        self.results_context_menu.add_separator_item()
        self.results_context_menu.add_item("+ Add to Saved", self._add_to_table)
        self.results_context_menu.add_item("🏷️ Set as Variable", self._set_result_as_variable)
        
        # Context Menu for Saved Addresses
        self.context_menu = ModernContextMenu(self)
        self.context_menu.add_item("📋 Copy Address", self._copy_saved_address)
        self.context_menu.add_item("✎ Change Value", self._edit_selected_value)
        self.context_menu.add_item("✎ Rename / Describe", self._rename_selected_address)
        self.context_menu.add_separator_item()
        self.context_menu.add_item("🏷️ Set as Variable", self._set_saved_as_variable)
        self.context_menu.add_item("🗑 Delete Address", self._delete_selected_address)

        # Bind right click for results tree
        self.results_tree.bind("<Button-3>", self._show_results_context_menu)

        # Bind right click for saved tree
        self.saved_tree.bind("<Button-3>", self._show_context_menu)

        
        # Initial load of saved table
        self._refresh_saved_table()
        
        # Auto-update connection status
        self._schedule_status_update()
        
        # Start real-time value updates
        self._schedule_value_updates()


    
    def _add_section_border(self, frame, bg_color):
        """Add a subtle border effect to sections."""
        colors = self.get_theme_colors()
        frame.configure(highlightbackground=colors["border_subtle"], highlightthickness=1, bg=bg_color)

    def _style_combobox(self, combo):
        """Apply dark styling to combobox."""
        colors = self.get_theme_colors()
        style = ttk.Style()
        style.configure("Dark.TCombobox",
            fieldbackground=colors["input_bg"],
            background=colors["input_bg"],
            foreground=colors["text"],
            arrowcolor=colors["text"],
            selectbackground=colors["accent_dark"]
        )
        style.map("Dark.TCombobox",
            fieldbackground=[('readonly', colors["input_bg"])],
            selectbackground=[('readonly', colors["accent_dark"])]
        )
        combo.configure(style="Dark.TCombobox")
    
    def _update_connection_status(self):
        """Update the connection status indicator."""
        pid = get_pid_process()
        self.conn_indicator.delete("all")
        colors = self.get_theme_colors()

        if pid:
            color = colors["success"]
            self.conn_label.config(text=f"Attached to PID: {pid}")
        else:
            color = colors["error"]
            self.conn_label.config(text="Not attached - Go to Process Attachment")

        self.conn_indicator.create_oval(1, 1, 9, 9, fill=color, outline=color)
    
    def _schedule_value_updates(self):
        """Schedule periodic real-time value updates."""
        self._update_result_values()
        self.after(500, self._schedule_value_updates)  # Update every 500ms
    
    def _update_result_values(self):
        """Update values in Found Addresses table in real-time."""
        if self.is_scanning or not hasattr(self.app, 'mem'):
            return
        
        if not self.app.mem or not self.app.mem.process_handle:
            return
        
        value_type = self.current_value_type
        items = self.results_tree.get_children()
        
        # Limit updates for performance (first 100 visible items)
        for item in items[:100]:
            try:
                values = self.results_tree.item(item, "values")
                if not values or len(values) < 4:
                    continue
                
                address_str = values[0]
                old_value_str = values[1]
                item_type = values[3]
                
                # Parse address
                addr = int(address_str, 16)
                
                # Read current value
                if item_type == "AOB":
                    data = self.app.mem.read_bytes(addr, 8)
                    if data:
                        new_value = " ".join(f"{b:02X}" for b in data)
                    else:
                        continue
                else:
                    new_val = self.app.mem.read_data(addr, value_type)
                    if new_val is None:
                        continue
                    new_value = str(new_val)
                
                # Check if value changed
                cached_value = self.value_cache.get(item)
                
                if cached_value is not None and new_value != cached_value:
                    # Value changed! Highlight in red
                    self.results_tree.item(item, values=(
                        address_str,
                        new_value,
                        cached_value,  # Previous value
                        item_type
                    ), tags=("changed",))
                elif new_value != old_value_str:
                    # Update value but don't highlight (first update)
                    self.results_tree.item(item, values=(
                        address_str,
                        new_value,
                        old_value_str if old_value_str != "-" else new_value,
                        item_type
                    ), tags=("normal",))
                else:
                    # No change, ensure normal tag
                    current_tags = self.results_tree.item(item, "tags")
                    if "changed" in current_tags:
                        self.results_tree.item(item, tags=("normal",))
                
                # Update cache
                self.value_cache[item] = new_value
                
            except Exception:
                pass  # Skip on error
    
    def _schedule_status_update(self):
        """Schedule periodic status updates."""
        self._update_connection_status()
        self.after(2000, self._schedule_status_update)
    
    def _first_scan(self):
        """Perform the first memory scan."""
        if self.is_scanning:
            return
        
        pid = get_pid_process()
        if not pid:
            self.progress_label.config(text="⚠ No process attached!")
            return
        
        value_str = self.value_entry.get().strip()
        scan_type = self.scan_type_var.get()
        value_type = self.value_type_var.get()
        
        # Validate input
        if scan_type == "Exact Value" and not value_str:
            self.progress_label.config(text="⚠ Enter a value to scan!")
            return
        
        # Parse memory range
        try:
            start_str = self.start_addr_entry.get().strip()
            end_str = self.end_addr_entry.get().strip()
            
            # Use resolve_address if available, otherwise fallback
            start_addr = 0x0000000000000000
            end_addr = 0x7FFFFFFFFFFFFFFF
            
            if hasattr(self.app, 'mem'):
                if start_str:
                    res = self.app.mem.resolve_address(start_str)
                    if res is not None: start_addr = res
                if end_str:
                    res = self.app.mem.resolve_address(end_str)
                    if res is not None: end_addr = res
            else:
                # Fallback for unconnected state (though scan requires connection)
                if start_str: start_addr = int(start_str, 16)
                if end_str: end_addr = int(end_str, 16)
                
        except ValueError:
            start_addr = 0x0000000000000000
            end_addr = 0x7FFFFFFFFFFFFFFF
        
        alignment = int(self.align_var.get())
        
        # Start scan in thread
        self.is_scanning = True
        self.first_scan_btn.set_disabled(True)
        self.progress_label.config(text="Scanning...")
        self.progress_bar["value"] = 0
        
        # Update current value type for real-time updates
        self.current_value_type = value_type
        
        # Clear previous results and cache
        for item in self.results_tree.get_children():
            self.results_tree.delete(item)
        self.current_results = []
        self.value_cache = {}  # Clear cache

        
        # Check if AOB/Pattern scan
        if value_type == "Array of Bytes":
            # AOB Pattern Scan - format: "48 8B 05 ?? ?? ?? ??"
            pattern = value_str
            
            def aob_thread():
                try:
                    if hasattr(self.app, 'mem') and self.app.mem.process_handle:
                        def progress_cb(percent):
                            self.after(0, lambda: self._update_progress(percent))
                        
                        results = self.app.mem.aob_scan_all(
                            pattern, start_addr, end_addr,
                            find_all=True, progress_cb=progress_cb
                        )
                        
                        self.after(0, lambda: self._aob_scan_complete(results, pattern))
                    else:
                        self.after(0, lambda: self._scan_error("Memory manager not ready"))
                except Exception as e:
                    self.after(0, lambda: self._scan_error(str(e)))
            
            threading.Thread(target=aob_thread, daemon=True).start()
            return
        
        # Parse value for regular scans
        try:
            if value_type in ["Float", "Double"]:
                target_value = float(value_str)
            elif value_type == "String":
                target_value = value_str
            else:
                target_value = int(value_str, 0)  # Supports hex with 0x prefix
        except ValueError:
            self.progress_label.config(text="⚠ Invalid value format!")
            self.is_scanning = False
            self.first_scan_btn.set_disabled(False)
            return
        
        def scan_thread():
            try:
                if hasattr(self.app, 'mem') and self.app.mem.process_handle:
                    def progress_cb(percent):
                        self.after(0, lambda: self._update_progress(percent))
                    
                    def result_cb(addresses):
                        self.after(0, lambda: self._add_scan_results(addresses, value_type))
                    
                    results = self.app.mem.scan_memory(
                        target_value, start_addr, end_addr, value_type,
                        ro=not self.writable_only.get(),
                        align=alignment,
                        cb=result_cb,
                        progress_cb=progress_cb
                    )
                    
                    self.after(0, lambda: self._scan_complete(results, value_type))
                else:
                    self.after(0, lambda: self._scan_error("Memory manager not ready"))
            except Exception as e:
                self.after(0, lambda: self._scan_error(str(e)))
        
        threading.Thread(target=scan_thread, daemon=True).start()
    
    def _aob_scan_complete(self, results, pattern):
        """Handle AOB scan completion."""
        self.is_scanning = False
        self.first_scan_btn.set_disabled(False)
        self.next_scan_btn.set_disabled(True)  # No next scan for AOB
        
        self.current_results = results
        self.progress_bar["value"] = 100
        self.progress_label.config(text=f"Found {len(results)} pattern matches")
        self.results_count_label.config(text=f"{len(results)} results")
        
        # Populate tree
        for item in self.results_tree.get_children():
            self.results_tree.delete(item)
        
        for addr in results[:1000]:  # Limit display
            # Show first bytes at address
            bytes_str = "?"
            if hasattr(self.app, 'mem'):
                data = self.app.mem.read_bytes(addr, 8)
                if data:
                    bytes_str = " ".join(f"{b:02X}" for b in data)
            
            self.results_tree.insert("", "end", values=(
                f"0x{addr:016X}",
                bytes_str,
                "-",
                "AOB"
            ))

    
    def _update_progress(self, percent):
        """Update progress bar."""
        self.progress_bar["value"] = percent
        self.progress_label.config(text=f"Scanning... {percent:.1f}%")
    
    def _add_scan_results(self, addresses, value_type):
        """Add scan results to the tree (called from thread)."""
        for addr in addresses[:100]:  # Limit display
            self.current_results.append(addr)
            value = "?"
            if hasattr(self.app, 'mem'):
                val = self.app.mem.read_data(addr, value_type)
                value = str(val) if val is not None else "?"
            
            self.results_tree.insert("", "end", values=(
                f"0x{addr:08X}",
                value,
                "-",
                value_type
            ))
        
        self.results_count_label.config(text=f"{len(self.current_results)} results")
    
    def _scan_complete(self, results, value_type):
        """Handle scan completion."""
        self.is_scanning = False
        self.first_scan_btn.set_disabled(False)
        self.next_scan_btn.set_disabled(False)
        
        self.current_results = results
        self.progress_bar["value"] = 100
        self.progress_label.config(text=f"Found {len(results)} addresses")
        self.results_count_label.config(text=f"{len(results)} results")
        
        # Populate tree (limit to first 1000 for performance)
        for item in self.results_tree.get_children():
            self.results_tree.delete(item)
        
        for addr in results[:1000]:
            value = "?"
            if hasattr(self.app, 'mem'):
                val = self.app.mem.read_data(addr, value_type)
                value = str(val) if val is not None else "?"
            
            self.results_tree.insert("", "end", values=(
                f"0x{addr:08X}",
                value,
                "-",
                value_type
            ))
    
    def _scan_error(self, error):
        """Handle scan error."""
        self.is_scanning = False
        self.first_scan_btn.set_disabled(False)
        self.progress_label.config(text=f"⚠ Error: {error}")
        self.progress_bar["value"] = 0
    
    def _next_scan(self):
        """Perform next scan on current results."""
        if not self.current_results or self.is_scanning:
            return
        
        value_str = self.value_entry.get().strip()
        value_type = self.value_type_var.get()
        
        try:
            if value_type in ["Float", "Double"]:
                target_value = float(value_str)
            elif value_type == "String":
                target_value = value_str
            else:
                target_value = int(value_str, 0)
        except ValueError:

            self.progress_label.config(text="⚠ Invalid value!")
            return
        
        self.is_scanning = True
        self.next_scan_btn.set_disabled(True)
        self.progress_label.config(text="Narrowing results...")
        
        def scan_thread():
            try:
                if hasattr(self.app, 'mem'):
                    results = self.app.mem.scan_next(self.current_results, target_value, value_type)
                    self.after(0, lambda: self._scan_complete(results, value_type))
                else:
                    self.after(0, lambda: self._scan_error("Not attached"))
            except Exception as e:
                self.after(0, lambda: self._scan_error(str(e)))
        
        threading.Thread(target=scan_thread, daemon=True).start()
    
    def _new_scan(self):
        """Start a new scan (clear results)."""
        self.current_results = []
        self.value_cache = {}  # Clear cache
        for item in self.results_tree.get_children():
            self.results_tree.delete(item)
        
        self.next_scan_btn.set_disabled(True)
        self.progress_label.config(text="Ready")
        self.progress_bar["value"] = 0
        self.results_count_label.config(text="0 results")
        self.value_entry.set("")

    
    def _add_to_table(self):
        """Add selected addresses to saved table."""
        selection = self.results_tree.selection()
        for item in selection:
            values = self.results_tree.item(item, "values")
            if values:
                self.cheat_table.add_entry(
                    address=values[0],
                    type_name=values[3],
                    description="No description",
                    value=values[1]
                )
    
    def _add_all_to_table(self):
        """Add all visible results to saved table."""
        for item in self.results_tree.get_children()[:50]:
            values = self.results_tree.item(item, "values")
            if values:
                self.cheat_table.add_entry(
                    address=values[0],
                    type_name=values[3],
                    description="No description",
                    value=values[1]
                )

    
    def _read_memory_writer(self):
        """Read value from specific address for Memory Writer."""
        addr_str = self.writer_addr_entry.get().strip()
        value_type = self.writer_type_var.get()
        
        if not addr_str:
            self.writer_result_label.config(text="⚠ Enter an address")
            return
            
        try:
            addr = None
            if hasattr(self.app, 'mem'):
                addr = self.app.mem.resolve_address(addr_str)
            
            if addr is None:
                try:
                    addr = int(addr_str, 16)
                except (ValueError, TypeError):
                    self.writer_result_label.config(text="⚠ Invalid address or expression")
                    return
        except ValueError:
            self.writer_result_label.config(text="⚠ Invalid address format")
            return
            
        if not hasattr(self.app, 'mem') or not self.app.mem or not self.app.mem.process_handle:
            self.writer_result_label.config(text="⚠ Not attached")
            return
            
        try:
            val = self.app.mem.read_data(addr, value_type)
            if val is not None:
                self.writer_result_label.config(text=f"Address Value: {val} ({value_type})")
                # Also update the value entry to match
                self.writer_value_entry.delete(0, tk.END)
                self.writer_value_entry.insert(0, str(val))
            else:
                self.writer_result_label.config(text="⚠ Read failed (None)")
        except Exception as e:
            self.writer_result_label.config(text=f"⚠ Error: {str(e)}")

    def _write_memory_writer(self):
        """Write value to specific address for Memory Writer."""
        addr_str = self.writer_addr_entry.get().strip()
        value_str = self.writer_value_entry.get().strip()
        value_type = self.writer_type_var.get()
        
        if not addr_str or not value_str:
            self.writer_result_label.config(text="⚠ Enter address and value")
            return
            
        try:
            addr = None
            if hasattr(self.app, 'mem'):
                addr = self.app.mem.resolve_address(addr_str)
            
            if addr is None:
                try:
                    addr = int(addr_str, 16)
                except (ValueError, TypeError):
                    self.writer_result_label.config(text="⚠ Invalid address or expression")
                    return
        except ValueError:
            self.writer_result_label.config(text="⚠ Invalid address format")
            return
            
        if not hasattr(self.app, 'mem') or not self.app.mem or not self.app.mem.process_handle:
            self.writer_result_label.config(text="⚠ Not attached")
            return
            
        try:
            # Convert value based on type
            if value_type in ["Float", "Double"]:
                val_to_write = float(value_str)
            elif value_type == "String":
                val_to_write = value_str
            elif value_type == "Array of Bytes":
                # Expecting space separated hex
                val_to_write = bytes.fromhex(value_str.replace(" ", ""))
            else:
                val_to_write = int(value_str, 0)
                
            success = self.app.mem.write_data(addr, val_to_write, value_type)
            
            if success:
                self.writer_result_label.config(text=f"Successfully wrote: {val_to_write}")
                # Trigger a read to confirm
                self.after(100, self._read_memory_writer)
            else:
                self.writer_result_label.config(text="⚠ Write failed")
                
        except ValueError:
            self.writer_result_label.config(text="⚠ Invalid value format")
        except Exception as e:
            self.writer_result_label.config(text=f"⚠ Error: {str(e)}")

    def _show_context_menu(self, event):
        """Show context menu on saved table."""
        item = self.saved_tree.identify_row(event.y)
        if item:
            # Select the item if not selected
            if item not in self.saved_tree.selection():
                self.saved_tree.selection_set(item)
            self.context_menu.show(event)
            
    def _refresh_saved_table(self):
        """Refresh saved table from CheatTable data."""
        # Clear current items
        for item in self.saved_tree.get_children():
            self.saved_tree.delete(item)
        
        entries = self.cheat_table.get_entries()
        for entry in entries:
            self.saved_tree.insert("", "end", values=(
                entry.description,
                entry.address,
                entry.type_name,
                entry.value
            ))

    def _rename_selected_address(self):
        """Rename selected address(es)."""
        selection = self.saved_tree.selection()
        if not selection:
            return
            
        first_item = selection[0]
        idx = self.saved_tree.index(first_item)
        entries = self.cheat_table.get_entries()
        if idx >= len(entries): return
        
        current_desc = entries[idx].description
        new_desc = ask_string(self, "Rename Address", "Enter new description:", current_desc)
        
        if new_desc:
            # Snapshot the target indices BEFORE mutating the cheat table:
            # update_entry() notifies listeners which rebuilds saved_tree and
            # invalidates these item ids, so re-reading index(item) mid-loop
            # would raise TclError ("Item ... not found").
            target_indices = []
            for item in selection:
                try:
                    target_indices.append(self.saved_tree.index(item))
                except tk.TclError:
                    continue

            for idx in target_indices:
                self.cheat_table.update_entry(idx, description=new_desc)

    def _edit_selected_value(self):
        """Edit value of selected address(es)."""
        selection = self.saved_tree.selection()
        if not selection:
            return
            
        # Get first item for default value
        first_item = selection[0]
        idx = self.saved_tree.index(first_item)
        entries = self.cheat_table.get_entries()
        if idx >= len(entries): return
        
        entry = entries[idx]
        current_val = entry.value
        
        count = len(selection)
        prompt = f"Enter new value for {entry.address}:"
        if count > 1:
            prompt = f"Enter new value for {count} addresses:"
        
        # Ask for new value
        new_val_str = ask_string(self, "Change Value", prompt, current_val)
        
        if new_val_str is not None:
            # Snapshot the target indices BEFORE writing: the first successful
            # write calls update_entry(), which notifies listeners and rebuilds
            # saved_tree with fresh item ids. Re-reading index(item) mid-loop on
            # the now-stale selection ids raises TclError ("Item ... not found")
            # and, being outside the try below, would crash the whole callback
            # whenever more than one row was selected.
            target_indices = []
            for item in selection:
                try:
                    target_indices.append(self.saved_tree.index(item))
                except tk.TclError:
                    continue

            # Apply to all selected items
            for idx in target_indices:
                if idx >= len(entries): continue

                entry = entries[idx]
                address_str = entry.address
                val_type = entry.type_name
                
                try:
                    # Write memory
                    if hasattr(self.app, 'mem'):
                        # Resolve just in case user edited address manually in file to an expression? 
                        # But here we are writing VALUE. The address comes from table.
                        # Wait, user might have renamed address in table to an expression? 
                        # No, address is stored as string hex usually.
                        # But let's support resolving the address from the entry just in case.
                        addr = self.app.mem.resolve_address(address_str)
                        if addr is None:
                            print(f"Failed to resolve address {address_str}")
                            continue

                        if self.app.mem.write_data(addr, new_val_str, val_type):
                            # Update CheatTable
                            self.cheat_table.update_entry(idx, value=new_val_str)
                        else:
                            print(f"Failed to write memory at {address_str}")
                except Exception as e:
                    print(f"Error writing memory at {address_str}: {e}")
                
    def _delete_selected_address(self):
        """Delete selected address from saved list."""
        selection = self.saved_tree.selection()
        indices = [self.saved_tree.index(item) for item in selection]
        indices.sort(reverse=True)  # Remove from end to avoid shifting issues
        
        for idx in indices:
            self.cheat_table.remove_entry(idx)

    
    def _show_results_context_menu(self, event):
        """Show context menu on results table."""
        item = self.results_tree.identify_row(event.y)
        if item:
            if item not in self.results_tree.selection():
                self.results_tree.selection_set(item)
            self.results_context_menu.show(event)
    
    def _copy_result_address(self):
        """Copy selected result address to clipboard."""
        selection = self.results_tree.selection()
        if not selection:
            return
        
        addresses = []
        for item in selection:
            values = self.results_tree.item(item, "values")
            if values:
                addresses.append(values[0])  # Address column
        
        if addresses:
            self.clipboard_clear()
            self.clipboard_append("\n".join(addresses))
            self.progress_label.config(text=f"📋 Copied {len(addresses)} address(es)")

    def _set_result_as_variable(self):
        """Set selected result address as a variable."""
        selection = self.results_tree.selection()
        if not selection:
            return
        
        # Get first item 
        item = selection[0]
        values = self.results_tree.item(item, "values")
        if not values: return
        addr_str = values[0]
        try:
            addr = int(addr_str, 16)
        except (ValueError, TypeError):
            return

        # Prompt for name
        name = ask_string(self, "Set Variable", f"Enter variable name for {addr_str}:")
        if name:
            # Check for existing logic or ask for expression? 
            # Ideally we just set the variable to the address string
            # But user might want to set it to an expression based on this address?
            # For now, just set it to the address string (hex)
            if hasattr(self.app, 'mem'):
                self.app.mem.set_variable(name, addr_str)
                self.progress_label.config(text=f"🏷️ Variable '{name}' set to {addr_str}")

    def _find_stable_pointer_for_result(self):
        """Hand the selected scan result off to the Pointer Scan page's wizard."""
        selection = self.results_tree.selection()
        if not selection:
            return

        # Use first selected row (pointer scan only operates on one address)
        item = selection[0]
        values = self.results_tree.item(item, "values")
        if not values:
            return

        addr_str = values[0]
        current_value = values[1] if len(values) > 1 else None

        # Parse hex address defensively (with or without 0x prefix)
        try:
            address = int(addr_str.replace("0x", "").strip(), 16)
        except (ValueError, AttributeError):
            messagebox.showinfo("Invalid address format",
                                f"Could not parse address: {addr_str}")
            return

        # Determine value type from the current scan settings
        value_type = getattr(self, "current_value_type", None)
        if not value_type and hasattr(self, "value_type_var"):
            try:
                value_type = self.value_type_var.get()
            except Exception:
                value_type = None

        if hasattr(self.app, "start_pointer_scan"):
            self.app.start_pointer_scan(address, value_type=value_type,
                                        current_value=current_value)
        else:
            messagebox.showinfo("Pointer Scan",
                                "Pointer Scan integration not available.")

    def _set_saved_as_variable(self):
        """Set selected saved address as a variable."""
        selection = self.saved_tree.selection()
        if not selection:
            return
        
        item = selection[0]
        values = self.saved_tree.item(item, "values")
        if not values: return
        
        # saved values: description, address, type, value
        addr_str = values[1]
        
        # Don't try to parse int here, just let it be a string (could be an expression)
        
        name = ask_string(self, "Set Variable", f"Enter variable name for {addr_str}:")
        if name:
            if hasattr(self.app, 'mem'):
                self.app.mem.set_variable(name, addr_str)
                self.progress_label.config(text=f"🏷️ Variable '{name}' set to {addr_str}")
    
    def _copy_all_addresses(self):
        """Copy all visible addresses to clipboard."""
        addresses = []
        for item in self.results_tree.get_children():
            values = self.results_tree.item(item, "values")
            if values:
                addresses.append(values[0])
        
        if addresses:
            self.clipboard_clear()
            self.clipboard_append("\n".join(addresses))
            self.progress_label.config(text=f"📋 Copied {len(addresses)} address(es)")
    
    def _copy_saved_address(self):
        """Copy selected saved address to clipboard."""
        selection = self.saved_tree.selection()
        if not selection:
            return
        
        addresses = []
        for item in selection:
            values = self.saved_tree.item(item, "values")
            if values:
                addresses.append(values[1])  # Address column (index 1 for saved)
        
        if addresses:
            self.clipboard_clear()
            self.clipboard_append("\n".join(addresses))
            self.progress_label.config(text=f"📋 Copied {len(addresses)} address(es)")
