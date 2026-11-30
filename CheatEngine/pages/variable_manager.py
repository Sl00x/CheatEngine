"""
Variable Manager Page - Manage user-defined variables and expressions.
"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from ui.base_page import BasePage
from ui.widgets import ModernButton, ModernLabel, ModernEntry, SectionHeader
import re
import struct

# Polling interval (ms) for re-resolving pointer-variable chains.
_POINTER_REFRESH_INTERVAL_MS = 750


class VariableManagerPage(BasePage):
    """Manage user-defined variables and expressions."""

    # Pointer variables live in their own dict (independent of
    # MemoryManager.variables, which stores name -> expression strings).
    # Schema per entry:
    #   {
    #       "module": str,
    #       "base_offset": int,
    #       "offsets": list[int],
    #       "value_type": str,        # e.g. "Int32"
    #       "address": int | None,    # last resolved address (None if broken)
    #       "value": object | None,   # last read value (None if broken)
    #   }
    # Initialized in build_ui (which is the real "init" hook for BasePage).

    def build_ui(self):
        colors = self.get_theme_colors()
        bg = self.bg_color

        # Pointer-variable state.
        self._pointer_vars = {}          # name -> dict (see schema above)
        self._pointer_scanner = None     # lazily-instantiated PointerScanner
        self._pointer_poll_id = None     # after() id for the refresh loop
        
        # Main container with split view
        main = tk.PanedWindow(self, orient="horizontal", bg=bg, sashwidth=4, sashrelief="flat")
        main.pack(fill="both", expand=True, padx=15, pady=15)
        
        # --- LEFT PANE: Variable List ---
        left_pane = tk.Frame(main, bg=bg)
        main.add(left_pane, width=400)
        
        # Header for list
        list_header = tk.Frame(left_pane, bg=bg)
        list_header.pack(fill="x", pady=(0, 10))
        ModernLabel(list_header, text="📚 Stored Variables", variant="subtitle").pack(side="left")
        
        # Toolbar
        toolbar = tk.Frame(left_pane, bg=bg)
        toolbar.pack(fill="x", pady=(0, 5))
        
        ModernButton(toolbar, text="🔄 Refresh", width=80, command=self._refresh_list).pack(side="left", padx=2)
        ModernButton(toolbar, text="🗑 Delete", width=80, command=self._delete_variable, bg_color=colors["error"]).pack(side="right", padx=2)

        # Treeview Container
        list_container = tk.Frame(left_pane, bg=colors["panel_bg"])
        list_container.pack(fill="both", expand=True)
        list_container.configure(highlightbackground=colors["border_subtle"], highlightthickness=1)
        
        columns = ("name", "expression", "resolved")
        self.tree = ttk.Treeview(list_container, columns=columns, show="headings", selectmode="browse")
        
        self.tree.heading("name", text="Name", anchor="w")
        self.tree.heading("expression", text="Expression", anchor="w")
        self.tree.heading("resolved", text="Value", anchor="w")
        
        self.tree.column("name", width=120)
        self.tree.column("expression", width=180)
        self.tree.column("resolved", width=100)
        
        scroll = ttk.Scrollbar(list_container, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        
        # --- RIGHT PANE: Editor ---
        right_pane = tk.Frame(main, bg=bg)
        main.add(right_pane)
        
        # Editor Container (Card style)
        editor_card = tk.Frame(right_pane, bg=colors["card_bg_alt"], padx=20, pady=20)
        editor_card.pack(fill="x", padx=(15, 0), anchor="n")
        editor_card.configure(highlightbackground=colors["border_subtle"], highlightthickness=1)

        ModernLabel(editor_card, text="✏️ Edit Variable", variant="subtitle").pack(anchor="w", pady=(0, 15))

        # Name Input
        tk.Label(editor_card, text="Variable Name", bg=colors["card_bg_alt"], fg=colors["text_muted"], font=("Segoe UI", 9)).pack(anchor="w")
        self.var_name_entry = ModernEntry(editor_card)
        self.var_name_entry.pack(fill="x", pady=(5, 15))

        # Expression Input
        tk.Label(editor_card, text="Expression / Value", bg=colors["card_bg_alt"], fg=colors["text_muted"], font=("Segoe UI", 9)).pack(anchor="w")
        self.var_expr_entry = ModernEntry(editor_card)
        self.var_expr_entry.pack(fill="x", pady=(5, 5))

        # Helper text
        help_frame = tk.Frame(editor_card, bg=colors["card_bg_alt"])
        help_frame.pack(fill="x", pady=(0, 15))
        tk.Label(help_frame, text="Examples: ", bg=colors["card_bg_alt"], fg=colors["syntax_comment"], font=("Segoe UI", 9, "bold")).pack(side="left")
        tk.Label(help_frame, text="0x100, base + 0x10, health_ptr + 4", bg=colors["card_bg_alt"], fg=colors["text_muted_alt"], font=("Segoe UI", 9)).pack(side="left")

        # Preview Result
        preview_frame = tk.Frame(editor_card, bg=colors["panel_bg"], padx=10, pady=10)
        preview_frame.pack(fill="x", pady=(0, 15))
        preview_frame.configure(highlightbackground=colors["border_subtle"], highlightthickness=1)

        tk.Label(preview_frame, text="Preview:", bg=colors["panel_bg"], fg=colors["text_muted"], font=("Segoe UI", 9)).pack(side="left")
        self.preview_label = tk.Label(preview_frame, text="-", bg=colors["panel_bg"], fg=colors["syntax_function"], font=("Consolas", 10, "bold"))
        self.preview_label.pack(side="right")

        # Action Buttons
        btn_frame = tk.Frame(editor_card, bg=colors["card_bg_alt"])
        btn_frame.pack(fill="x", pady=(10, 0))

        ModernButton(btn_frame, text="💾 Save Variable", command=self._save_variable, bg_color=colors["accent_dark"]).pack(side="right")
        ModernButton(btn_frame, text="❌ Clear", command=self._clear_editor, bg_color=colors["border_subtle"]).pack(side="right", padx=10)

        # Style Treeview
        style = ttk.Style()
        style.configure("Treeview",
                       background=colors["deep_bg"], fieldbackground=colors["deep_bg"], foreground=colors["text_code"],
                       font=("Segoe UI", 10), rowheight=28)
        style.configure("Treeview.Heading",
                       background=colors["card_bg_alt"], foreground="black", font=("Segoe UI", 9, "bold"))
        style.map("Treeview", background=[("selected", colors["selection_bg"])])
        
        # Bindings
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Delete>", self._delete_variable)
        
        # Live preview logic (optional: bind KeyRelease on expr entry)
        self.var_expr_entry.bind("<KeyRelease>", self._update_preview)
        
        # Tag styling for pointer-variable rows (subtle differentiation).
        self.tree.tag_configure(
            "pointer_var",
            foreground=colors.get("syntax_function", colors.get("text_code", "#9cdcfe")),
        )

        # Initial load
        self.after(100, self._refresh_list)
        # Start the pointer-variable resolution loop. It self-reschedules.
        self.after(_POINTER_REFRESH_INTERVAL_MS, self._pointer_refresh_tick)

    def _save_variable(self):
        """Add or update a variable."""
        name = self.var_name_entry.get().strip()
        expr = self.var_expr_entry.get().strip()
        
        if not name:
            messagebox.showwarning("Input Error", "Please enter a variable name.")
            return
            
        if not expr:
            messagebox.showwarning("Input Error", "Please enter an expression or value.")
            return
            
        if not hasattr(self.app, 'mem'):
            messagebox.showerror("Error", "Memory Manager not initialized.")
            return

        # Check if name is valid
        if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', name):
            messagebox.showwarning("Input Error", "Invalid variable name. Use alphanumeric characters and underscores only.")
            return

        # Don't let a direct-address variable collide with an existing
        # pointer variable's name (they share the displayed list).
        if name in self._pointer_vars:
            messagebox.showwarning(
                "Name Conflict",
                f"'{name}' is already used by a pointer variable.",
            )
            return

        # Store in MemoryManager
        self.app.mem.set_variable(name, expr)
        self._refresh_list()
        self._clear_editor() # Optional: clear after save?
        
    def _refresh_list(self):
        """Refresh the variables list."""
        if not hasattr(self.app, 'mem'): return

        # Save selection
        selected = self.tree.selection()
        selected_name = None
        if selected:
            selected_name = self.tree.item(selected[0], "values")[0]

        # Clear current
        for i in self.tree.get_children():
            self.tree.delete(i)

        # Direct-address (expression) variables
        vars_dict = self.app.mem.variables

        for name, expr in vars_dict.items():
            # Try to resolve
            resolved = self.app.mem.resolve_address(expr)
            resolved_str = f"0x{resolved:X}" if resolved is not None else "???"

            self.tree.insert("", "end", values=(name, expr, resolved_str))

        # Pointer variables (module + base_offset + offsets chain).
        for name, entry in self._pointer_vars.items():
            expr_str = self._format_pointer_expression(entry)
            value_str = self._format_pointer_value(entry)
            self.tree.insert(
                "", "end",
                values=(name, expr_str, value_str),
                tags=("pointer_var",),
            )

        # Restore selection if possible
        # (Simplified implementation)
            
    def _delete_variable(self, event=None):
        """Delete selected variable."""
        selection = self.tree.selection()
        if not selection: return

        item = selection[0]
        values = self.tree.item(item, "values")
        name = values[0]

        # Pointer-variable row?
        if name in self._pointer_vars:
            del self._pointer_vars[name]
            self._refresh_list()
            self._clear_editor()
            return

        if hasattr(self.app, 'mem'):
            if name in self.app.mem.variables:
                del self.app.mem.variables[name]
                self._refresh_list()
                self._clear_editor()

    def _on_select(self, event):
        """Load selected variable into edit fields."""
        selection = self.tree.selection()
        if not selection: return

        item = selection[0]
        values = self.tree.item(item, "values")

        # Pointer variables are not editable via the expression editor;
        # leave the editor untouched so we don't clobber whatever the
        # user was typing.
        if values[0] in self._pointer_vars:
            return

        self.var_name_entry.delete(0, tk.END)
        self.var_name_entry.insert(0, values[0])

        self.var_expr_entry.delete(0, tk.END)
        self.var_expr_entry.insert(0, values[1])

        self._update_preview()
        
    def _clear_editor(self):
        """Clear the editor fields."""
        self.var_name_entry.delete(0, tk.END)
        self.var_expr_entry.delete(0, tk.END)
        self.preview_label.config(text="-")
        self.tree.selection_remove(self.tree.selection())

    def _update_preview(self, event=None):
        """Update the resolved value preview."""
        expr = self.var_expr_entry.get().strip()
        if not expr:
            self.preview_label.config(text="-")
            return

        if hasattr(self.app, 'mem'):
            res = self.app.mem.resolve_address(expr)
            if res is not None:
                self.preview_label.config(text=f"0x{res:X}")
            else:
                self.preview_label.config(text="Invalid")

    # ------------------------------------------------------------------
    # Pointer variables (programmatic API).
    # ------------------------------------------------------------------

    def add_pointer_variable(
        self,
        name,
        module,
        base_offset,
        offsets,
        value_type="Int32",
    ):
        """
        Add a pointer variable that resolves to a live address every
        refresh tick via `module + base_offset` walked through `offsets`.

        Called from the UI thread only (e.g. PointerScanPage's "Save to
        Variables" action, dispatched via app.add_pointer_to_variables).
        If `name` already exists (either as a direct-address variable or
        another pointer variable), a numeric suffix is appended.
        """
        # De-duplicate the name across BOTH dictionaries.
        existing_names = set(self._pointer_vars.keys())
        if hasattr(self.app, 'mem'):
            existing_names.update(self.app.mem.variables.keys())

        unique_name = name
        if unique_name in existing_names:
            i = 2
            while f"{name} ({i})" in existing_names:
                i += 1
            unique_name = f"{name} ({i})"

        entry = {
            "module": str(module),
            "base_offset": int(base_offset),
            "offsets": [int(o) for o in (offsets or [])],
            "value_type": str(value_type) if value_type else "Int32",
            "address": None,
            "value": None,
        }
        self._pointer_vars[unique_name] = entry

        # Resolve once immediately so the new row has a value on insert.
        self._resolve_pointer_entry(entry)
        self._refresh_list()

    def write_pointer_variable(self, name, value):
        """
        Write `value` to a pointer variable's currently-resolved address.
        Silently no-ops if the chain is unresolved or the name is unknown.
        Returns True on success, False otherwise.
        """
        entry = self._pointer_vars.get(name)
        if entry is None: return False
        addr = entry.get("address")
        if addr is None: return False
        if not hasattr(self.app, 'mem'): return False
        return bool(self.app.mem.write_data(addr, value, entry["value_type"]))

    # ------------------------------------------------------------------
    # Pointer variables (internal: resolution + display).
    # ------------------------------------------------------------------

    def _get_pointer_scanner(self):
        """Lazily build and cache a PointerScanner bound to app.mem."""
        if not hasattr(self.app, 'mem') or self.app.mem is None:
            return None
        if self._pointer_scanner is None:
            try:
                from core.pointer_scanner import PointerScanner
                self._pointer_scanner = PointerScanner(self.app.mem)
            except ImportError:
                return None
        return self._pointer_scanner

    def _resolve_pointer_entry(self, entry):
        """
        Resolve a single pointer entry in place. Updates entry["address"]
        and entry["value"] (set to None on failure).
        Prefers PointerScanner.resolve_chain if available; otherwise
        walks the chain locally via mem.read_data(..., "Int64").
        """
        entry["address"] = None
        entry["value"] = None

        if not hasattr(self.app, 'mem') or self.app.mem is None:
            return
        mem = self.app.mem
        if not getattr(mem, "process_handle", None):
            return  # not attached to any process

        module = entry["module"]
        base_offset = entry["base_offset"]
        offsets = entry["offsets"]
        value_type = entry["value_type"]

        scanner = self._get_pointer_scanner()
        resolve_chain = getattr(scanner, "resolve_chain", None) if scanner else None

        if callable(resolve_chain):
            try:
                addr, val = resolve_chain(module, base_offset, offsets, value_type)
                entry["address"] = addr
                entry["value"] = val
                return
            except (AttributeError, OSError, struct.error, ValueError, TypeError):
                # Fall through to the local walker below.
                pass

        # ---- Fallback: walk the chain locally. ----
        base = mem.get_module_base(module)
        if not base:
            return
        try:
            addr = base + int(base_offset)
            # Each offset (except the last) dereferences as a pointer-sized
            # value and adds the offset to the result. The last offset is
            # added to the final pointer to form the value's address.
            for i, off in enumerate(offsets):
                if i == len(offsets) - 1:
                    addr = addr + int(off)
                    break
                ptr = mem.read_data(addr, "Int64")
                if ptr is None or ptr == 0:
                    return
                addr = int(ptr) + int(off)

            entry["address"] = addr
            value = mem.read_data(addr, value_type)
            entry["value"] = value
        except (AttributeError, OSError, struct.error, ValueError, TypeError):
            entry["address"] = None
            entry["value"] = None

    def _format_pointer_expression(self, entry):
        """
        Build the string shown in the 'Expression' column for pointer
        variables: e.g. `game.exe+0x1234[+0x10,+0x20] -> 0xDEADBEEF`
        or `game.exe+0x1234[+0x10] -> ??` when unresolved.
        """
        module = entry["module"]
        base_off = entry["base_offset"]
        offsets = entry["offsets"]
        addr = entry["address"]

        offsets_part = ""
        if offsets:
            offsets_part = "[" + ",".join(f"+0x{o:X}" for o in offsets) + "]"

        resolved_part = f"0x{addr:X}" if addr is not None else "??"
        return f"{module}+0x{base_off:X}{offsets_part} -> {resolved_part}"

    def _format_pointer_value(self, entry):
        """Format the value column for a pointer variable."""
        if entry["address"] is None:
            return "--"
        val = entry["value"]
        if val is None:
            return "--"
        return str(val)

    def _pointer_refresh_tick(self):
        """Periodic re-resolution of every pointer variable."""
        try:
            if self._pointer_vars:
                for entry in self._pointer_vars.values():
                    self._resolve_pointer_entry(entry)
                self._update_pointer_rows_in_place()
        finally:
            # Self-reschedule unless the widget has been destroyed.
            try:
                self._pointer_poll_id = self.after(
                    _POINTER_REFRESH_INTERVAL_MS,
                    self._pointer_refresh_tick,
                )
            except tk.TclError:
                # Widget destroyed; stop the loop.
                self._pointer_poll_id = None

    def _update_pointer_rows_in_place(self):
        """
        Update only the pointer-variable rows in the Treeview without
        clearing/repopulating the whole list (avoids disturbing the
        user's selection in the direct-address rows).
        """
        try:
            for item_id in self.tree.get_children():
                values = self.tree.item(item_id, "values")
                if not values:
                    continue
                name = values[0]
                entry = self._pointer_vars.get(name)
                if entry is None:
                    continue
                self.tree.item(
                    item_id,
                    values=(
                        name,
                        self._format_pointer_expression(entry),
                        self._format_pointer_value(entry),
                    ),
                )
        except tk.TclError:
            pass
