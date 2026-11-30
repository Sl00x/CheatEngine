"""
Script Editor Page - Professional Lua Script Editor with autocomplete.
"""

import tkinter as tk
from tkinter import filedialog, messagebox
import re
import os
from ui.base_page import BasePage
from ui.widgets import (
    ModernButton,
    ModernLabel,
    SectionHeader,
    ModernScrollbar,
)
from core.cheat_table import CheatTable
from ui.widgets.node_editor import NodeEditor
from tkinter import ttk


class ScriptEditorPage(BasePage):
    """Professional Lua script editor with syntax highlighting and autocomplete."""
    
    # Lua keywords for syntax highlighting
    LUA_KEYWORDS = [
        'and', 'break', 'do', 'else', 'elseif', 'end', 'false', 'for', 
        'function', 'goto', 'if', 'in', 'local', 'nil', 'not', 'or', 
        'repeat', 'return', 'then', 'true', 'until', 'while'
    ]
    
    # Built-in functions
    LUA_BUILTINS = [
        'print', 'tonumber', 'tostring', 'type', 'pairs', 'ipairs',
        'next', 'select', 'unpack', 'pcall', 'xpcall', 'error',
        'assert', 'collectgarbage', 'dofile', 'loadfile', 'loadstring',
        'require', 'setmetatable', 'getmetatable', 'rawget', 'rawset',
        'string', 'table', 'math', 'io', 'os', 'debug'
    ]
    
    # Custom game/hook functions
    HOOK_FUNCTIONS = [
        'readMemory', 'writeMemory', 'readFloat', 'writeFloat',
        'readInt', 'writeInt', 'readString', 'allocate', 'deallocate',
        'getAddress', 'setAddress', 'freeze', 'unfreeze',
        'menu_open', 'menu_x', 'menu_y', 'draw_text', 'draw_rect',
        'scanAOB', 'getProcessBase', 'getModuleBase'
    ]
    
    def build_ui(self):
        colors = self.get_theme_colors()
        bg = self.bg_color
        card_bg = colors["panel_bg"]  # VS Code dark theme
        editor_bg = colors["panel_bg"]
        
        # State
        self.current_file = None
        self.autocomplete_window = None
        self.autocomplete_items = []
        self.autocomplete_selected = 0
        
        # Main container
        main_container = tk.Frame(self, bg=bg)
        main_container.pack(fill="both", expand=True, padx=20, pady=20)
        
        # Header
        header_frame = tk.Frame(main_container, bg=bg)
        header_frame.pack(fill="x", pady=(0, 15))
        
        ModernLabel(header_frame, text="Script Editor", variant="title").pack(side="left")
        
        # Toolbar
        toolbar = tk.Frame(header_frame, bg=bg)
        toolbar.pack(side="right")
        
        ModernButton(toolbar, text="📄 New", width=70, command=self._new_file).pack(side="left", padx=2)
        ModernButton(toolbar, text="📂 Open", width=70, command=self._open_file).pack(side="left", padx=2)
        ModernButton(toolbar, text="💾 Save", width=70, command=self._save_file).pack(side="left", padx=2)
        ModernButton(toolbar, text="💾 Save As", width=80, command=self._save_as).pack(side="left", padx=2)
        ModernButton(toolbar, text="▶️ Run", width=70, accent=True, command=self._run_script).pack(side="left", padx=(10, 2))
        
        # Main content area - split view
        content_frame = tk.Frame(main_container, bg=bg)
        content_frame.pack(fill="both", expand=True)
        
        # Left panel - Saved Addresses
        left_panel = tk.Frame(content_frame, bg=card_bg, width=350)
        left_panel.pack(side="left", fill="y", padx=(0, 10))
        left_panel.pack_propagate(False)
        left_panel.configure(highlightbackground=colors["border_subtle"], highlightthickness=1)

        # Addresses header
        addr_header = tk.Frame(left_panel, bg=colors["card_bg"], padx=10, pady=8)
        addr_header.pack(fill="x")

        tk.Label(addr_header, text="📍 Saved Addresses", bg=colors["card_bg"], fg=colors["text_label"],
                font=("Segoe UI Semibold", 10)).pack(anchor="w")
        
        # Addresses list
        self.addresses_frame = tk.Frame(left_panel, bg=card_bg)
        self.addresses_frame.pack(fill="both", expand=True, padx=5, pady=5)
        
        # Scrollable list
        self.addresses_canvas = tk.Canvas(self.addresses_frame, bg=card_bg, highlightthickness=0)
        self.addresses_scrollbar = tk.Scrollbar(self.addresses_frame, orient="vertical", 
                                                 command=self.addresses_canvas.yview)
        self.addresses_list = tk.Frame(self.addresses_canvas, bg=card_bg)
        
        self.addresses_canvas.configure(yscrollcommand=self.addresses_scrollbar.set)
        self.addresses_scrollbar.pack(side="right", fill="y")
        self.addresses_canvas.pack(side="left", fill="both", expand=True)
        self.addresses_canvas.create_window((0, 0), window=self.addresses_list, anchor="nw")
        
        self.addresses_list.bind("<Configure>", 
            lambda e: self.addresses_canvas.configure(scrollregion=self.addresses_canvas.bbox("all")))
        
        # Refresh button
        refresh_btn = tk.Button(left_panel, text="🔄 Refresh Addresses",
                               bg=colors["card_bg"], fg=colors["text_muted"], relief="flat",
                               font=("Segoe UI", 9), cursor="hand2",
                               command=self._load_addresses)
        refresh_btn.pack(fill="x", padx=5, pady=5)

        # Right panel - Editor Area
        right_panel = tk.Frame(content_frame, bg=card_bg)
        right_panel.pack(side="left", fill="both", expand=True)
        right_panel.configure(highlightbackground=colors["border_subtle"], highlightthickness=1)

        # File tab bar - #252526 is the VS Code-specific tab bar shade (one-off)
        self.tab_bar = tk.Frame(right_panel, bg="#252526", height=35)
        self.tab_bar.pack(fill="x")
        self.tab_bar.pack_propagate(False)

        # Tabs container
        self.tabs_frame = tk.Frame(self.tab_bar, bg="#252526")
        self.tabs_frame.pack(side="left", fill="y")

        # Tab Buttons
        self.lua_tab = tk.Label(self.tabs_frame, text="untitled.lua",
                               bg=colors["panel_bg"], fg=colors["text"], cursor="hand2",
                               font=("Segoe UI", 10), padx=15, pady=5)
        self.lua_tab.pack(side="left", fill="y", padx=1)

        self.blua_tab = tk.Label(self.tabs_frame, text="untitled.blua",
                                bg=colors["card_bg"], fg=colors["text_muted_alt"], cursor="hand2",
                                font=("Segoe UI", 10), padx=15, pady=5)
        self.blua_tab.pack(side="left", fill="y", padx=1)
        
        self.lua_tab.bind("<Button-1>", lambda e: self._switch_to_lua())
        self.blua_tab.bind("<Button-1>", lambda e: self._switch_to_blua())
        
        # Content Container
        self.content_area = tk.Frame(right_panel, bg=editor_bg)
        self.content_area.pack(fill="both", expand=True)
        
        # --- VIEW 1: LUA TEXT EDITOR ---
        self.lua_view = tk.Frame(self.content_area, bg=editor_bg)
        self.lua_view.pack(fill="both", expand=True)
        
        # Line numbers
        self.line_numbers = tk.Text(self.lua_view, width=4, padx=5, pady=5,
                                    bg=editor_bg, fg=colors["text_muted_alt"],
                                    font=("Consolas", 11), relief="flat")
        self.line_numbers.pack(side="left", fill="y")
        self.line_numbers.configure(state="disabled")

        # Text Editor
        self.editor = tk.Text(self.lua_view, wrap="none", undo=True,
                              bg=editor_bg, fg=colors["text_code"],
                              font=("Consolas", 11), relief="flat",
                              insertbackground="white")
        self.editor.pack(side="left", fill="both", expand=True)
        
        # Scrollbars for Editor
        y_scroll = ModernScrollbar(self.lua_view, orient="vertical", command=self._on_scroll)
        x_scroll = ModernScrollbar(self.lua_view, orient="horizontal", command=self.editor.xview)
        
        self.editor.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        
        y_scroll.pack(side="right", fill="y")
        x_scroll.pack(side="bottom", fill="x")
        
        # Editor Bindings
        self.editor.bind("<KeyRelease>", self._on_key_release)
        self.editor.bind("<Control-MouseWheel>", self._on_control_scroll)
        self.editor.bind("<Control-space>", self._show_autocomplete)
        self.editor.bind("<Button-1>", self._hide_autocomplete)
        self.editor.bind("<<Modified>>", self._on_editor_change)

        # --- VIEW 2: NODE EDITOR ---
        self.blua_view = tk.Frame(self.content_area, bg=colors["panel_bg"])
        # Don't pack initially
        
        self.node_editor = NodeEditor(self.blua_view)
        self.node_editor.pack(fill="both", expand=True)
        
        # Configure syntax highlighting tags
        self._setup_syntax_tags()
        
        # Cheat Table Integration
        self.cheat_table = CheatTable.get_instance()
        self.cheat_table.add_listener(self._load_addresses)
        try:
            self._load_addresses()
        except (tk.TclError, AttributeError):
            pass # Avoid error if UI not fully ready
        
        # Bind events
        self.editor.bind("<KeyRelease>", self._on_key_release)
        self.editor.bind("<Key>", self._on_key_press)
        self.editor.bind("<Tab>", self._on_tab)
        self.editor.bind("<Control-s>", lambda e: self._save_file())
        self.editor.bind("<Control-o>", lambda e: self._open_file())
        self.editor.bind("<Control-n>", lambda e: self._new_file())
        self.editor.bind("<Control-space>", self._show_autocomplete)
        self.editor.bind("<Escape>", self._hide_autocomplete)
        
        # Zoom bindings
        self.font_size = 11
        self.editor.bind("<Control-MouseWheel>", self._on_zoom_scroll)
        self.editor.bind("<Control-plus>", lambda e: self._zoom_in())
        self.editor.bind("<Control-equal>", lambda e: self._zoom_in())  # For + without Shift
        self.editor.bind("<Control-minus>", lambda e: self._zoom_out())
        self.editor.bind("<Control-0>", lambda e: self._zoom_reset())

        
        # Status bar
        self.status_bar = tk.Frame(right_panel, bg=colors["status_bar_bg"], height=22)
        self.status_bar.pack(fill="x", side="bottom")
        self.status_bar.pack_propagate(False)

        self.status_label = tk.Label(self.status_bar, text="Ln 1, Col 1",
                                     bg=colors["status_bar_bg"], fg=colors["status_bar_fg"],
                                     font=("Segoe UI", 9), padx=10)
        self.status_label.pack(side="right")

        self.lang_label = tk.Label(self.status_bar, text="Lua",
                                   bg=colors["status_bar_bg"], fg=colors["status_bar_fg"],
                                   font=("Segoe UI", 9), padx=10)
        self.lang_label.pack(side="left")
        
        # Initial content
        self._insert_template()
        self._update_line_numbers()
        self._load_addresses()
    
    def _setup_syntax_tags(self):
        """Configure syntax highlighting colors."""
        colors = self.get_theme_colors()
        # Keywords - purple
        self.editor.tag_configure("keyword", foreground=colors["syntax_keyword"])
        # Strings - orange
        self.editor.tag_configure("string", foreground=colors["syntax_string"])
        # Comments - green
        self.editor.tag_configure("comment", foreground=colors["syntax_comment"])
        # Numbers - light green
        self.editor.tag_configure("number", foreground=colors["syntax_number"])
        # Built-in functions - yellow
        self.editor.tag_configure("builtin", foreground=colors["syntax_builtin"])
        # Hook functions - cyan
        self.editor.tag_configure("hookfunc", foreground=colors["syntax_function"])
        # Operators
        self.editor.tag_configure("operator", foreground=colors["syntax_operator"])
    
    def _highlight_syntax(self):
        """Apply syntax highlighting to the editor content."""
        content = self.editor.get("1.0", "end-1c")
        
        # Remove all tags
        for tag in ["keyword", "string", "comment", "number", "builtin", "hookfunc"]:
            self.editor.tag_remove(tag, "1.0", "end")
        
        # Highlight keywords
        for word in self.LUA_KEYWORDS:
            self._highlight_pattern(rf'\b{word}\b', "keyword")
        
        # Highlight built-ins
        for word in self.LUA_BUILTINS:
            self._highlight_pattern(rf'\b{word}\b', "builtin")
        
        # Highlight hook functions
        for word in self.HOOK_FUNCTIONS:
            self._highlight_pattern(rf'\b{word}\b', "hookfunc")
        
        # Highlight numbers
        self._highlight_pattern(r'\b\d+\.?\d*\b', "number")
        self._highlight_pattern(r'\b0x[0-9a-fA-F]+\b', "number")
        
        # Highlight strings
        self._highlight_pattern(r'"[^"]*"', "string")
        self._highlight_pattern(r"'[^']*'", "string")
        
        # Highlight comments (single line)
        self._highlight_pattern(r'--.*$', "comment")
        
        # Cheat Table Integration
        self.cheat_table = CheatTable.get_instance()
        self.cheat_table.add_listener(self._load_addresses)
        self._load_addresses()
        
        # Multi-line comments --[[ ... ]]
        self._highlight_pattern(r'--\[\[.*?\]\]', "comment")
    
    def _highlight_pattern(self, pattern, tag):
        """Highlight all occurrences of a pattern."""
        content = self.editor.get("1.0", "end-1c")
        for match in re.finditer(pattern, content, re.MULTILINE):
            start = f"1.0+{match.start()}c"
            end = f"1.0+{match.end()}c"
            self.editor.tag_add(tag, start, end)
    
    def _update_line_numbers(self):
        """Update line numbers display."""
        self.line_numbers.config(state="normal")
        self.line_numbers.delete("1.0", "end")
        
        lines = self.editor.get("1.0", "end-1c").split("\n")
        line_nums = "\n".join(str(i) for i in range(1, len(lines) + 1))
        self.line_numbers.insert("1.0", line_nums)
        self.line_numbers.config(state="disabled")
    
    def _sync_scroll(self, *args):
        """Sync scrolling between editor and line numbers."""
        self.editor.yview(*args)
        self.line_numbers.yview(*args)
    
    def _on_editor_scroll(self, *args):
        """Handle editor scroll."""
        self.line_numbers.yview_moveto(args[0])
        return True
    
    def _on_key_release(self, event):
        """Handle key release - update highlighting and line numbers."""
        self._highlight_syntax()
        self._update_line_numbers()
        self._update_status()
        
        # Auto-show autocomplete for certain triggers
        if event.char and event.char.isalpha():
            self._check_autocomplete()
    
    def _on_key_press(self, event):
        """Handle key press events."""
        pass
    
    def _on_tab(self, event):
        """Handle tab key - autocomplete or insert spaces."""
        if self.autocomplete_window and self.autocomplete_items:
            word = self.autocomplete_items[self.autocomplete_selected]['word']
            self._insert_autocomplete(word)
            return "break"
        self.editor.insert("insert", "    ")
        return "break"

    
    def _update_status(self):
        """Update status bar with cursor position and zoom level."""
        pos = self.editor.index("insert")
        line, col = pos.split(".")
        zoom_pct = int((self.font_size / 11) * 100)
        self.status_label.config(text=f"Ln {line}, Col {int(col) + 1}  |  {zoom_pct}%")
    
    def _on_zoom_scroll(self, event):
        """Handle Ctrl+MouseWheel for zoom."""
        if event.delta > 0:
            self._zoom_in()
        else:
            self._zoom_out()
        return "break"
    
    def _zoom_in(self):
        """Increase font size."""
        if self.font_size < 32:
            self.font_size += 1
            self._apply_zoom()
    
    def _zoom_out(self):
        """Decrease font size."""
        if self.font_size > 8:
            self.font_size -= 1
            self._apply_zoom()
    
    def _zoom_reset(self):
        """Reset zoom to default."""
        self.font_size = 11
        self._apply_zoom()
    
    def _apply_zoom(self):
        """Apply zoom level to editor and line numbers."""
        self.editor.configure(font=("Consolas", self.font_size))
        self.line_numbers.configure(font=("Consolas", self.font_size))
        self._update_line_numbers()
        self._update_status()

    
    def _check_autocomplete(self):
        """Check if autocomplete should be shown."""
        # Get current word
        pos = self.editor.index("insert")
        line_start = f"{pos.split('.')[0]}.0"
        line_text = self.editor.get(line_start, pos)
        
        # Find current word
        match = re.search(r'(\w+)$', line_text)
        if match and len(match.group(1)) >= 2:
            self._show_autocomplete(None)
    
    def _show_autocomplete(self, event):
        """Show autocomplete popup with Windows 11 style."""
        colors = self.get_theme_colors()
        # Get current word being typed
        pos = self.editor.index("insert")
        line_start = f"{pos.split('.')[0]}.0"
        line_text = self.editor.get(line_start, pos)
        
        match = re.search(r'(\w+)$', line_text)
        if not match:
            return
        
        self.autocomplete_prefix = match.group(1)
        prefix_lower = self.autocomplete_prefix.lower()
        
        # Find matching completions
        all_words = self.LUA_KEYWORDS + self.LUA_BUILTINS + self.HOOK_FUNCTIONS
        matches = [w for w in all_words if w.lower().startswith(prefix_lower) and w.lower() != prefix_lower]
        
        if not matches:
            self._hide_autocomplete(None)
            return
        
        # Close existing popup
        self._hide_autocomplete(None)
        
        # Get cursor position
        bbox = self.editor.bbox("insert")
        if not bbox:
            return
        
        x, y, _, h = bbox
        
        # Create Windows 11 style popup with rounded appearance
        self.autocomplete_window = tk.Toplevel(self)
        self.autocomplete_window.wm_overrideredirect(True)
        
        # Try to make window transparent for rounded effect
        try:
            self.autocomplete_window.wm_attributes("-transparentcolor", "magenta")
        except tk.TclError:
            pass
        
        self.autocomplete_window.configure(bg="magenta")  # Transparent bg
        self.autocomplete_window.wm_geometry(f"+{self.editor.winfo_rootx() + x}+{self.editor.winfo_rooty() + y + h + 5}")
        self.autocomplete_window.wm_attributes("-topmost", True)
        
        # Create rounded frame using Canvas
        menu_width = 250
        item_count = min(len(matches), 10)
        menu_height = 8 + (item_count * 32)  # padding + items
        
        canvas = tk.Canvas(self.autocomplete_window, width=menu_width, height=menu_height,
                          bg="magenta", highlightthickness=0)
        canvas.pack()
        
        # Draw rounded rectangle background
        radius = 8
        x1, y1, x2, y2 = 0, 0, menu_width, menu_height
        
        # Create rounded rectangle path
        points = [
            x1+radius, y1,
            x2-radius, y1,
            x2, y1, x2, y1+radius,
            x2, y2-radius,
            x2, y2, x2-radius, y2,
            x1+radius, y2,
            x1, y2, x1, y2-radius,
            x1, y1+radius,
            x1, y1, x1+radius, y1
        ]
        canvas.create_polygon(points, fill=colors["card_bg_alt"], outline=colors["border_subtle"], smooth=True)

        # Inner frame for items
        inner = tk.Frame(canvas, bg=colors["card_bg_alt"])
        canvas.create_window(4, 4, window=inner, anchor="nw", width=menu_width-8, height=menu_height-8)

        
        # Store items for keyboard navigation
        self.autocomplete_items = []
        self.autocomplete_selected = 0
        
        # Get icon for item type
        def get_icon(word):
            if word in self.LUA_KEYWORDS:
                return "🟣"  # Purple for keywords
            elif word in self.HOOK_FUNCTIONS:
                return "🔵"  # Blue for hook functions
            else:
                return "🟡"  # Yellow for builtins
        
        # Create menu items
        for i, word in enumerate(matches[:10]):
            item_frame = tk.Frame(inner, bg=colors["card_bg_alt"], cursor="hand2")
            item_frame.pack(fill="x", pady=1)

            # Icon
            icon_label = tk.Label(item_frame, text=get_icon(word),
                                 bg=colors["card_bg_alt"], fg=colors["text"],
                                 font=("Segoe UI", 9), padx=8)
            icon_label.pack(side="left")

            # Text
            text_label = tk.Label(item_frame, text=word,
                                 bg=colors["card_bg_alt"], fg=colors["text"],
                                 font=("Segoe UI", 10), anchor="w", padx=5, pady=4)
            text_label.pack(side="left", fill="x", expand=True)
            
            # Store reference
            self.autocomplete_items.append({
                'frame': item_frame,
                'icon': icon_label,
                'text': text_label,
                'word': word
            })
            
            # Hover effects
            def on_enter(e, idx=i, frame=item_frame, icon=icon_label, text=text_label):
                self._select_autocomplete_item(idx)
            
            def on_click(e, w=word):
                self._insert_autocomplete(w)
            
            item_frame.bind("<Enter>", on_enter)
            item_frame.bind("<Button-1>", on_click)
            icon_label.bind("<Enter>", on_enter)
            icon_label.bind("<Button-1>", on_click)
            text_label.bind("<Enter>", on_enter)
            text_label.bind("<Button-1>", on_click)
        
        # Highlight first item
        self._select_autocomplete_item(0)
        
        # Bind Tab and navigation keys on the editor
        self.editor.bind("<Tab>", self._on_autocomplete_tab)
        self.editor.bind("<Return>", self._on_autocomplete_enter)
        self.editor.bind("<Down>", self._on_autocomplete_down)
        self.editor.bind("<Up>", self._on_autocomplete_up)
        self.editor.bind("<Escape>", self._hide_autocomplete)
    
    def _select_autocomplete_item(self, index):
        """Select an autocomplete item visually."""
        if not self.autocomplete_items:
            return

        colors = self.get_theme_colors()
        # Deselect previous
        if hasattr(self, 'autocomplete_selected') and self.autocomplete_selected < len(self.autocomplete_items):
            old = self.autocomplete_items[self.autocomplete_selected]
            old['frame'].configure(bg=colors["card_bg_alt"])
            old['icon'].configure(bg=colors["card_bg_alt"])
            old['text'].configure(bg=colors["card_bg_alt"], fg=colors["text"])

        # Select new
        self.autocomplete_selected = index % len(self.autocomplete_items)
        new = self.autocomplete_items[self.autocomplete_selected]
        new['frame'].configure(bg=colors["accent_dark"])
        new['icon'].configure(bg=colors["accent_dark"])
        new['text'].configure(bg=colors["accent_dark"], fg=colors["text"])
    
    def _on_autocomplete_tab(self, event):
        """Handle Tab key - insert selected autocomplete item."""
        if self.autocomplete_window and self.autocomplete_items:
            word = self.autocomplete_items[self.autocomplete_selected]['word']
            self._insert_autocomplete(word)
            return "break"
        else:
            # Default tab behavior
            self.editor.insert("insert", "    ")
            return "break"
    
    def _on_autocomplete_enter(self, event):
        """Handle Enter key - insert selected item or newline."""
        if self.autocomplete_window and self.autocomplete_items:
            word = self.autocomplete_items[self.autocomplete_selected]['word']
            self._insert_autocomplete(word)
            return "break"
        # Allow normal Enter behavior
        return None
    
    def _on_autocomplete_down(self, event):
        """Move selection down."""
        if self.autocomplete_window and self.autocomplete_items:
            self._select_autocomplete_item(self.autocomplete_selected + 1)
            return "break"
        return None
    
    def _on_autocomplete_up(self, event):
        """Move selection up."""
        if self.autocomplete_window and self.autocomplete_items:
            self._select_autocomplete_item(self.autocomplete_selected - 1)
            return "break"
        return None
    
    def _insert_autocomplete(self, word):
        """Insert the autocomplete word and close popup."""
        if hasattr(self, 'autocomplete_prefix'):
            self.editor.delete(f"insert-{len(self.autocomplete_prefix)}c", "insert")
        self.editor.insert("insert", word)
        self._hide_autocomplete(None)
        self._highlight_syntax()
    
    def _hide_autocomplete(self, event):
        """Hide autocomplete popup and restore bindings."""
        if self.autocomplete_window:
            self.autocomplete_window.destroy()
            self.autocomplete_window = None
            self.autocomplete_items = []
            
            # Restore default Tab behavior
            self.editor.bind("<Tab>", lambda e: self._default_tab())
            self.editor.unbind("<Return>")
            self.editor.unbind("<Down>")
            self.editor.unbind("<Up>")
    
    def _default_tab(self):
        """Default tab behavior - insert spaces."""
        self.editor.insert("insert", "    ")
        return "break"

    
    def _insert_template(self):
        """Insert a template script."""
        template = '''
-- Lua Script for Pyngine Hook

-- Example: Read and modify memory
function OnFrame()
    -- Your code here
end

-- Example: Draw on screen
function OnKeyPess(key)
    key = char(key)
    if key == 9 then
        print("Tab key pressed!")
    end
end
'''
        self.editor.insert("1.0", template)
        self._highlight_syntax()
    
    def _load_addresses(self):
        """Load saved addresses from scanner or memory manager."""
        colors = self.get_theme_colors()
        # Clear existing
        for widget in self.addresses_list.winfo_children():
            widget.destroy()

        # Try to get addresses from app state
        try:
            # Access parent app's saved addresses
            addresses = []

            # Check if there's a saved addresses file
            saved_file = os.path.join(os.getcwd(), "saved_addresses.txt")
            if os.path.exists(saved_file):
                with open(saved_file, "r") as f:
                    for line in f:
                        if line.strip():
                            parts = line.strip().split("|")
                            if len(parts) >= 2:
                                addresses.append({"name": parts[0], "address": parts[1]})

            if not addresses:
                # Show placeholder
                tk.Label(self.addresses_list, text="No saved addresses.\nUse Scanner to find and save.",
                        bg=colors["panel_bg"], fg=colors["text_muted_alt"], font=("Segoe UI", 9),
                        justify="center").pack(pady=20)
                return

            for addr in addresses:
                self._add_address_item(addr["name"], addr["address"])

        except Exception as e:
            tk.Label(self.addresses_list, text=f"Error: {e}",
                    bg=colors["panel_bg"], fg=colors["error"], font=("Segoe UI", 9)).pack(pady=20)

    def _add_address_item(self, name, address):
        """Add an address item to the list."""
        colors = self.get_theme_colors()
        item = tk.Frame(self.addresses_list, bg=colors["card_bg"], padx=8, pady=6)
        item.pack(fill="x", pady=2)

        tk.Label(item, text=name, bg=colors["card_bg"], fg=colors["text_label"],
                font=("Segoe UI", 9, "bold")).pack(anchor="w")

        addr_label = tk.Label(item, text=address, bg=colors["card_bg"], fg=colors["syntax_function"],
                             font=("Consolas", 9), cursor="hand2")
        addr_label.pack(anchor="w")
        
        # Click to insert into editor
        def insert_address(e):
            self.editor.insert("insert", address)
            self._highlight_syntax()
        
        addr_label.bind("<Button-1>", insert_address)
    
    def _new_file(self):
        """Create new file."""
        if self.editor.edit_modified():
            if not messagebox.askyesno("Unsaved Changes", "Discard unsaved changes?"):
                return
        
        self.editor.delete("1.0", "end")
        self._insert_template()
        self.current_file = None
        self.file_label.config(text="untitled.lua")
        self.editor.edit_modified(False)
    
    def _open_file(self):
        """Open a Lua file."""
        filepath = filedialog.askopenfilename(
            title="Open Lua Script",
            filetypes=[("Lua Scripts", "*.lua"), ("All Files", "*.*")]
        )
        if filepath:
            with open(filepath, "r") as f:
                self.editor.delete("1.0", "end")
                self.editor.insert("1.0", f.read())
            
            self.current_file = filepath
            self.file_label.config(text=os.path.basename(filepath))
            self._highlight_syntax()
            self._update_line_numbers()
            self.editor.edit_modified(False)
    
    def _save_file(self):
        """Save current file."""
        if self.current_file:
            with open(self.current_file, "w") as f:
                f.write(self.editor.get("1.0", "end-1c"))
            self.editor.edit_modified(False)
            messagebox.showinfo("Saved", f"Saved to {self.current_file}")
        else:
            self._save_as()
    
    def _save_as(self):
        """Save file with dialog."""
        filepath = filedialog.asksaveasfilename(
            title="Save Lua Script",
            defaultextension=".lua",
            filetypes=[("Lua Scripts", "*.lua"), ("All Files", "*.*")]
        )
        if filepath:
            with open(filepath, "w") as f:
                f.write(self.editor.get("1.0", "end-1c"))
            
            self.current_file = filepath
            self.file_label.config(text=os.path.basename(filepath))
            self.editor.edit_modified(False)
            messagebox.showinfo("Saved", f"Saved to {filepath}")
    
    def _run_script(self):
        """Send script to the hook for execution."""
        script = self.editor.get("1.0", "end-1c")
        
        # Save to temporary file
        try:
            import os
            temp_path = os.path.abspath("pyngine_run.lua")
            
            with open(temp_path, "w") as f:
                f.write(script)
                
            # Send via pipe if available
            pipe_path = r'\\.\pipe\pyngine_hook'
            with open(pipe_path, 'wb', buffering=0) as pipe:
                # Send DOFILE command with absolute path
                cmd = f"DOFILE:{temp_path}\n".encode('ascii')
                pipe.write(cmd)
            
            messagebox.showinfo("Script Sent", f"Script executed successfully via {os.path.basename(temp_path)}!")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to send script: {e}\n\nMake sure the hook is injected.")

    def _load_addresses(self):
        """Load addresses from CheatTable into the sidebar."""
        colors = self.get_theme_colors()
        # Clear existing
        for widget in self.addresses_list.winfo_children():
            widget.destroy()

        entries = self.cheat_table.get_entries()
        if not entries:
            tk.Label(self.addresses_list, text="No saved addresses",
                    bg=colors["card_bg"], fg=colors["text_muted_alt"]).pack(pady=10)
            return

        for entry in entries:
            var_name = self._get_var_name(entry)
            is_active = self._is_var_in_editor(var_name)

            bg_color = colors["accent_darker"] if is_active else colors["card_bg"]

            frame = tk.Frame(self.addresses_list, bg=bg_color, pady=4, padx=5)
            frame.pack(fill="x", padx=2, pady=1)

            # Icon/Type
            icon = "📝" if entry.type_name == "String" else "🔢"
            tk.Label(frame, text=icon, bg=bg_color, fg=colors["text_muted_alt"]).pack(side="left", padx=2)

            # Description
            lbl = tk.Label(frame, text=entry.description, bg=bg_color, fg=colors["text"], anchor="w", cursor="hand2")
            lbl.pack(side="left", fill="x", expand=True)

            # Value/Addr
            tk.Label(frame, text=f"({entry.value})", bg=bg_color, fg=colors["text_muted_alt"], font=("Consolas", 8)).pack(side="right", padx=2)
            
            # Click event
            callback = lambda e, en=entry, fr=frame: self._toggle_address_variable(en, fr)
            frame.bind("<Button-1>", callback)
            lbl.bind("<Button-1>", callback)
            for child in frame.winfo_children():
                 child.bind("<Button-1>", callback)

    def _get_var_name(self, entry):
        """Generate variable name from description."""
        var_name = "".join(c for c in entry.description if c.isalnum() or c == '_')
        if not var_name or var_name[0].isdigit():
            var_name = "var_" + var_name
        return var_name

    def _is_var_in_editor(self, var_name):
        """Check if variable declaration exists in editor."""
        content = self.editor.get("1.0", "end-1c")
        pattern = f"local\\s+{re.escape(var_name)}\\s+="
        return re.search(pattern, content) is not None

    def _toggle_address_variable(self, entry, frame_widget):
        """Toggle address variable in Lua script."""
        var_name = self._get_var_name(entry)
        content = self.editor.get("1.0", "end-1c")
        
        # Check if exists
        pattern = re.compile(f"^local\\s+{re.escape(var_name)}\\s+=.*$", re.MULTILINE)
        match = pattern.search(content)
        
        is_active = False
        
        if match:
            # Remove it (find line coordinates)
            lines = content.split('\n')
            for i, line in enumerate(lines):
                if pattern.match(line):
                     # Tkinter text widget lines are 1-indexed
                     self.editor.delete(f"{i+1}.0", f"{i+2}.0")
                     break
            
            is_active = False
            if hasattr(self, 'status_label'):
                self.status_label.config(text=f"Variable '{var_name}' removed")
        else:
            # Add it
            try:
                addr_val = int(entry.address, 0)
                addr_hex = f"0x{addr_val:X}"
                line = f"local {var_name} = {addr_hex} -- {entry.description}\n"

                self.editor.insert("1.0", line)
                is_active = True
                if hasattr(self, 'status_label'):
                    self.status_label.config(text=f"Variable '{var_name}' added")
            except (ValueError, TypeError, AttributeError, tk.TclError):
                pass
        
        
        # Update UI highlight
        colors = self.get_theme_colors()
        bg_color = colors["accent_darker"] if is_active else colors["card_bg"]

        frame_widget.configure(bg=bg_color)
        for child in frame_widget.winfo_children():
            child.configure(bg=bg_color)

    def _on_scroll(self, *args):
        """Sync scroll between editor and line numbers."""
        self.editor.yview(*args)
        self.line_numbers.yview(*args)

    def _switch_to_lua(self):
        """Switch to text editor view."""
        colors = self.get_theme_colors()
        # Sync from Nodes -> Lua
        script = self.node_editor.to_lua()
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", script)
        self._highlight_syntax()

        self.blua_view.pack_forget()
        self.lua_view.pack(fill="both", expand=True)

        self.lua_tab.config(bg=colors["panel_bg"], fg=colors["text"])
        self.blua_tab.config(bg=colors["card_bg"], fg=colors["text_muted_alt"])

    def _switch_to_blua(self):
        """Switch to visual node editor view."""
        colors = self.get_theme_colors()
        # Sync from Lua -> Nodes
        current_script = self.editor.get("1.0", "end-1c")
        self.node_editor.from_lua(current_script)

        self.lua_view.pack_forget()
        self.blua_view.pack(fill="both", expand=True)

        self.blua_tab.config(bg=colors["panel_bg"], fg=colors["text"])
        self.lua_tab.config(bg=colors["card_bg"], fg=colors["text_muted_alt"])

    def _on_editor_change(self, event=None):
        """Handle editor content changes."""
        if self.editor.edit_modified():
            self.editor.edit_modified(False)
            # Re-apply highlights on change
            self._highlight_syntax()

    def _on_control_scroll(self, event):
        """Handle zoom with Ctrl+Scroll."""
        # TODO: Implement zoom
        return "break"

    def _setup_syntax_tags(self):
        """Configure syntax highlighting tags."""
        colors = self.get_theme_colors()
        font_family = "Consolas"
        font_size = 11

        # Keywords: Blue
        self.editor.tag_configure("keyword", foreground=colors["syntax_address"])
        # Builtins: Teal
        self.editor.tag_configure("builtin", foreground=colors["syntax_function"])
        # Strings: Orange
        self.editor.tag_configure("string", foreground=colors["syntax_string"])
        # Numbers: Light Green
        self.editor.tag_configure("number", foreground=colors["syntax_number"])
        # Comments: Green
        self.editor.tag_configure("comment", foreground=colors["syntax_comment"])
        # Functions: Yellow
        self.editor.tag_configure("function", foreground=colors["syntax_builtin"])

    def _on_key_release(self, event):
        """Handle syntax highlighting and autocomplete triggers."""
        self._highlight_syntax()
        
        if event.keysym in ["Up", "Down", "Left", "Right", "Return", "BackSpace"]:
            self._hide_autocomplete()

    def _highlight_syntax(self):
        """Apply syntax highlighting to current view."""
        # Clear existing tags
        for tag in ["keyword", "builtin", "string", "number", "comment", "function"]:
            self.editor.tag_remove(tag, "1.0", "end")
            
        content = self.editor.get("1.0", "end-1c")
        
        # Highlight Keywords
        for kw in self.LUA_KEYWORDS:
             self._highlight_pattern(r'\b' + kw + r'\b', "keyword")
             
        # Highlight Builtins
        for func in self.LUA_BUILTINS:
            self._highlight_pattern(r'\b' + func + r'\b', "builtin")
            
        # Highlight Hook Functions
        for func in self.HOOK_FUNCTIONS:
            self._highlight_pattern(r'\b' + func + r'\b', "function")

        # Numbers
        self._highlight_pattern(r'\b\d+\.?\d*\b', "number")
        self._highlight_pattern(r'\b0x[0-9a-fA-F]+\b', "number")
        
        # Strings
        self._highlight_pattern(r'"[^"]*"', "string")
        self._highlight_pattern(r"'[^']*'", "string")
        
        # Comments
        self._highlight_pattern(r'--.*$', "comment")

    def _highlight_pattern(self, pattern, tag):
        """Highlight all occurrences of a pattern."""
        content = self.editor.get("1.0", "end-1c")
        try:
            for match in re.finditer(pattern, content, re.MULTILINE):
                start = f"1.0+{match.start()}c"
                end = f"1.0+{match.end()}c"
                self.editor.tag_add(tag, start, end)
        except tk.TclError: pass

    def _show_autocomplete(self, event=None):
        """Show autocomplete window."""
        pass # Placeholder

    def _hide_autocomplete(self, event=None):
        """Hide autocomplete window."""
        if self.autocomplete_window:
            self.autocomplete_window.destroy()
            self.autocomplete_window = None




