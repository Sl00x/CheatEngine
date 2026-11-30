"""
Pointer Scan page — guided wizard flow.

States: idle → scanning → awaiting_restart → rescanning → results
        (results can loop back to awaiting_restart or to idle)

Public API (called from app.start_pointer_scan):
    PointerScanPage.begin_wizard(address, value_type=None, current_value=None)
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import threading
import json

from ui.base_page import BasePage
from ui.widgets import (
    ModernButton,
    ModernEntry,
    ModernLabel,
    SectionHeader,
    ModernCard,
    ModernProgressBar,
    ModernCheckbox,
)
from core.pointer_scanner import PointerScanner


# Live-resolve polling interval in ms while the page is in the results state.
_RESOLVE_TICK_MS = 750


class PointerScanPage(BasePage):
    """Guided wizard for building a stable pointer chain."""

    # ------------------------------------------------------------------
    # Init
    # ------------------------------------------------------------------
    def __init__(self, parent, controller):
        # State-machine and scan state — initialised before build_ui()
        # because BasePage.__init__ calls build_ui() for us.
        self.scanner = None  # lazy
        self.wizard_state = "idle"

        # Wizard payload passed in by Memory Scanner.
        self._wizard_value_type = None
        self._wizard_initial_value = None

        # Scan-result state.
        self.candidates = []           # list[dict(module, base_offset, offsets)]
        self._path_keys = []           # parallel list[tuple] for identity matching
        self.stability = {}            # dict[int, int] candidate-index -> survival count
        self._rescan_rounds = 0        # number of rescans performed
        self._scan_truncated = False

        # Resolve-tick bookkeeping.
        self._resolve_after_id = None
        self._tree_row_to_idx = {}     # Treeview iid -> candidates index

        # Status-flash bookkeeping.
        self._flash_after_id = None

        super().__init__(parent, controller)

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def build_ui(self):
        colors = self.get_theme_colors()
        # Prefer the panel-style dark used elsewhere in the app.
        self.bg_color = colors.get("panel_bg", self.bg_color)
        self.configure(bg=self.bg_color)

        # Root layout: a single column. Each state is a Frame; we pack the
        # active one and pack_forget the rest in _set_state().
        self._root = tk.Frame(self, bg=self.bg_color)
        self._root.pack(fill="both", expand=True, padx=20, pady=20)

        # Header (shared across states).
        header = SectionHeader(
            self._root,
            title="Pointer Scan",
            subtitle="Find a stable pointer that survives game restarts.",
        )
        header.pack(anchor="w", pady=(0, 16))

        # Build the four state frames once.
        self._frames = {
            "idle": self._build_idle_frame(),
            "scanning": self._build_scanning_frame(),
            "awaiting_restart": self._build_awaiting_restart_frame(),
            "rescanning": self._build_rescanning_frame(),
            "results": self._build_results_frame(),
        }

        # ModernCard uses a Canvas with a fixed height that clips its content
        # frame. Walk every card in every state frame and bind an autosizer so
        # the card grows to fit whatever is packed inside (including dynamic
        # toggles like the Advanced expander).
        for fr in self._frames.values():
            for card in self._find_cards(fr):
                self._autosize_card(card)

        # Status-flash label (sits below everything, used for "Saved" toasts).
        self._flash_var = tk.StringVar(value="")
        self._flash_label = tk.Label(
            self._root,
            textvariable=self._flash_var,
            bg=self.bg_color,
            fg=colors.get("success", "#2ecc71"),
            font=("Segoe UI", 10, "bold"),
        )
        self._flash_label.pack(anchor="w", pady=(8, 0))

        # Start in idle state.
        self._set_state("idle")

    # ---------- ModernCard autosize ----------
    def _find_cards(self, widget):
        found = []
        for child in widget.winfo_children():
            if isinstance(child, ModernCard):
                found.append(child)
            found.extend(self._find_cards(child))
        return found

    def _autosize_card(self, card):
        def resize(_event=None):
            try:
                card.content.update_idletasks()
                needed = card.content.winfo_reqheight() + card.padding * 2 + 8
                current = card.canvas.winfo_height()
                if needed > 1 and abs(needed - current) > 2:
                    card.canvas.config(height=needed)
                    card._draw()
            except tk.TclError:
                pass
        card.content.bind("<Configure>", resize, add="+")
        card.after(80, resize)

    # ---------- State frame builders ----------
    def _build_idle_frame(self):
        colors = self.get_theme_colors()
        frame = tk.Frame(self._root, bg=self.bg_color)

        card = ModernCard(frame)
        card.pack(fill="x", pady=(0, 10))

        ModernLabel(
            card.content,
            text="Target address",
            variant="subtitle",
        ).pack(anchor="w")

        self.addr_entry = ModernEntry(
            card.content,
            placeholder="e.g. 7FF6A1B2C3D4",
            height=42,
            font_size=12,
        )
        self.addr_entry.pack(fill="x", pady=(6, 14))

        # Primary action.
        self._start_btn = ModernButton(
            card.content,
            text="Find stable pointer  →",
            accent=True,
            height=44,
            font_size=11,
            command=self._start_scan,
        )
        self._start_btn.pack(fill="x", pady=(0, 14))

        # Advanced expander.
        self._advanced_open = False
        adv_header_row = tk.Frame(card.content, bg=card.bg_color)
        adv_header_row.pack(fill="x")

        self._advanced_toggle_lbl = tk.Label(
            adv_header_row,
            text="▸ Advanced",
            bg=card.bg_color,
            fg=colors.get("text_muted", "#888888"),
            font=("Segoe UI", 10, "underline"),
            cursor="hand2",
        )
        self._advanced_toggle_lbl.pack(anchor="w")
        self._advanced_toggle_lbl.bind("<Button-1>", lambda _e: self._toggle_advanced())

        # Hidden advanced body, packed/unpacked on toggle.
        self._adv_body = tk.Frame(card.content, bg=card.bg_color)

        tk.Label(
            self._adv_body,
            text=f"Max Level (default {PointerScanner.SMART_MAX_LEVEL}):",
            bg=card.bg_color,
            fg=colors.get("text", "#ffffff"),
        ).pack(anchor="w", pady=(10, 2))
        self._adv_level_entry = ModernEntry(self._adv_body)
        self._adv_level_entry.insert(0, str(PointerScanner.SMART_MAX_LEVEL))
        self._adv_level_entry.pack(fill="x", pady=(0, 8))

        tk.Label(
            self._adv_body,
            text=f"Max Offset (default {PointerScanner.SMART_MAX_OFFSET}):",
            bg=card.bg_color,
            fg=colors.get("text", "#ffffff"),
        ).pack(anchor="w", pady=(2, 2))
        self._adv_offset_entry = ModernEntry(self._adv_body)
        self._adv_offset_entry.insert(0, str(PointerScanner.SMART_MAX_OFFSET))
        self._adv_offset_entry.pack(fill="x", pady=(0, 8))

        self._adv_dlls_var = tk.BooleanVar(value=PointerScanner.SMART_INCLUDE_DLLS)
        self._adv_dlls_cb = ModernCheckbox(
            self._adv_body,
            text="Include DLLs (broader bases — paths through DLLs may break)",
            initial_state=PointerScanner.SMART_INCLUDE_DLLS,
            variable=self._adv_dlls_var,
            bg_color=card.bg_color,
        )
        self._adv_dlls_cb.pack(anchor="w", pady=(4, 4))

        # Optional "no paths" error banner, packed on demand.
        self._idle_error_card = ModernCard(frame, height=120)
        self._idle_error_msg = tk.Label(
            self._idle_error_card.content,
            text="",
            bg=self._idle_error_card.bg_color,
            fg=colors.get("error", "#f87171"),
            font=("Segoe UI", 10, "bold"),
            wraplength=600,
            justify="left",
        )
        self._idle_error_msg.pack(anchor="w", pady=(0, 8))
        ModernButton(
            self._idle_error_card.content,
            text="Try again",
            command=self._hide_idle_error,
        ).pack(anchor="w")
        # Not packed by default.

        return frame

    def _build_scanning_frame(self):
        colors = self.get_theme_colors()
        frame = tk.Frame(self._root, bg=self.bg_color)

        card = ModernCard(frame)
        card.pack(fill="x")

        ModernLabel(
            card.content,
            text="Searching for pointer paths…",
            variant="header",
        ).pack(anchor="w", pady=(0, 12))

        self._scan_status_var = tk.StringVar(value="Starting…")
        tk.Label(
            card.content,
            textvariable=self._scan_status_var,
            bg=card.bg_color,
            fg=colors.get("text_muted", "#888888"),
            font=("Segoe UI", 10),
            anchor="w",
            justify="left",
        ).pack(fill="x", pady=(0, 8))

        self._scan_progress = ModernProgressBar(card.content, height=12)
        self._scan_progress.pack(fill="x", pady=(0, 12))

        # Stats grid.
        stats = tk.Frame(card.content, bg=card.bg_color)
        stats.pack(fill="x", pady=(0, 12))
        stats.columnconfigure(1, weight=1)
        stats.columnconfigure(3, weight=1)

        def _stat(parent, row, col, label):
            tk.Label(
                parent,
                text=label,
                bg=card.bg_color,
                fg=colors.get("text_muted", "#888888"),
                font=("Segoe UI", 9),
            ).grid(row=row, column=col, sticky="w", padx=(0, 6))
            v = tk.Label(
                parent,
                text="—",
                bg=card.bg_color,
                fg=colors.get("text", "#ffffff"),
                font=("Segoe UI", 9, "bold"),
            )
            v.grid(row=row, column=col + 1, sticky="w", padx=(0, 16))
            return v

        self._stat_level = _stat(stats, 0, 0, "Level")
        self._stat_queue = _stat(stats, 0, 2, "Queue")
        self._stat_pointers = _stat(stats, 1, 0, "Pointers")
        self._stat_found = _stat(stats, 1, 2, "Paths found")

        ModernButton(
            card.content,
            text="Stop",
            command=self._stop_scan,
        ).pack(anchor="w")

        return frame

    def _build_awaiting_restart_frame(self):
        colors = self.get_theme_colors()
        frame = tk.Frame(self._root, bg=self.bg_color)

        card = ModernCard(frame)
        card.pack(fill="x")

        # Prominent banner.
        ModernLabel(
            card.content,
            text="Restart the game now.",
            variant="header",
        ).pack(anchor="w", pady=(0, 6))

        tk.Label(
            card.content,
            text=(
                "Once the game has loaded back up, find your value again "
                "and enter the new address below. We'll keep only the paths "
                "that still resolve to it."
            ),
            bg=card.bg_color,
            fg=colors.get("text_muted", "#888888"),
            font=("Segoe UI", 10),
            wraplength=640,
            justify="left",
        ).pack(anchor="w", pady=(0, 16))

        tk.Label(
            card.content,
            text="New address (hex)",
            bg=card.bg_color,
            fg=colors.get("text", "#ffffff"),
            font=("Segoe UI", 10),
        ).pack(anchor="w")

        self._rescan_entry = ModernEntry(
            card.content,
            placeholder="e.g. 7FF6A1B2C3D4",
            height=40,
            font_size=11,
        )
        self._rescan_entry.pack(fill="x", pady=(6, 14))

        btn_row = tk.Frame(card.content, bg=card.bg_color)
        btn_row.pack(fill="x", pady=(0, 8))

        ModernButton(
            btn_row,
            text="Continue  →",
            accent=True,
            height=42,
            command=self._start_rescan,
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))

        self._skip_link = tk.Label(
            card.content,
            text="Skip rescan and see candidates now",
            bg=card.bg_color,
            fg=colors.get("text_muted", "#888888"),
            font=("Segoe UI", 9, "underline"),
            cursor="hand2",
        )
        self._skip_link.pack(anchor="w", pady=(6, 0))
        self._skip_link.bind("<Button-1>", lambda _e: self._skip_rescan())

        return frame

    def _build_rescanning_frame(self):
        colors = self.get_theme_colors()
        frame = tk.Frame(self._root, bg=self.bg_color)

        card = ModernCard(frame)
        card.pack(fill="x")

        ModernLabel(
            card.content,
            text="Verifying which paths survived the restart…",
            variant="header",
        ).pack(anchor="w", pady=(0, 12))

        tk.Label(
            card.content,
            text="This usually takes a few seconds.",
            bg=card.bg_color,
            fg=colors.get("text_muted", "#888888"),
            font=("Segoe UI", 10),
        ).pack(anchor="w")

        return frame

    def _build_results_frame(self):
        colors = self.get_theme_colors()
        frame = tk.Frame(self._root, bg=self.bg_color)

        # Header line with counter.
        top_row = tk.Frame(frame, bg=self.bg_color)
        top_row.pack(fill="x", pady=(0, 6))
        self._results_top_row = top_row

        self._results_count_var = tk.StringVar(value="0 candidates")
        tk.Label(
            top_row,
            textvariable=self._results_count_var,
            bg=self.bg_color,
            fg=colors.get("text", "#ffffff"),
            font=("Segoe UI", 11, "bold"),
        ).pack(side="left")

        tk.Label(
            top_row,
            text="  top results recommended.",
            bg=self.bg_color,
            fg=colors.get("text_muted", "#888888"),
            font=("Segoe UI", 10),
        ).pack(side="left")

        # Optional truncation warning banner.
        self._truncation_banner = tk.Label(
            frame,
            text="⚠  Queue was capped — some paths may be missing.",
            bg="#3a2e0a",
            fg=colors.get("warning", "#fbbf24"),
            font=("Segoe UI", 10, "bold"),
            anchor="w",
            padx=12,
            pady=6,
        )
        # Not packed by default.

        # Treeview.
        tree_container = tk.Frame(frame, bg=self.bg_color)
        tree_container.pack(fill="both", expand=True, pady=(8, 8))

        columns = ("stability", "path", "resolved")
        self._tree = ttk.Treeview(
            tree_container,
            columns=columns,
            show="headings",
            selectmode="browse",
        )
        self._tree.heading("stability", text="Stability")
        self._tree.heading("path", text="Path")
        self._tree.heading("resolved", text="Resolved")

        self._tree.column("stability", width=110, anchor="w")
        self._tree.column("path", width=420, anchor="w")
        self._tree.column("resolved", width=180, anchor="w")

        vsb = ttk.Scrollbar(tree_container, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=vsb.set)
        self._tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        # Right-click context menu (use tk.Menu — simple and reliable).
        self._row_menu = tk.Menu(self._tree, tearoff=0)
        self._row_menu.add_command(
            label="Save to Variables…",
            command=self._save_selected_to_variables,
        )
        self._tree.bind("<Button-3>", self._show_row_menu)

        # Bottom action bar.
        action_row = tk.Frame(frame, bg=self.bg_color)
        action_row.pack(fill="x", pady=(8, 0))

        ModernButton(
            action_row,
            text="Run another verification round",
            command=self._another_verification,
        ).pack(side="left", padx=(0, 6))

        ModernButton(
            action_row,
            text="Start over",
            command=self._start_over,
        ).pack(side="left", padx=(0, 6))

        # Save/Load — secondary controls, kept available.
        ModernButton(
            action_row,
            text="Save results",
            command=self._save_results_to_file,
        ).pack(side="right", padx=(6, 0))

        ModernButton(
            action_row,
            text="Load results",
            command=self._load_results_from_file,
        ).pack(side="right", padx=(6, 0))

        return frame

    # ------------------------------------------------------------------
    # State machine
    # ------------------------------------------------------------------
    def _set_state(self, new_state):
        """Switch which state-frame is visible. Cancels resolve-tick if leaving results."""
        if new_state not in self._frames:
            return

        # Hide all.
        for name, frame in self._frames.items():
            frame.pack_forget()

        self.wizard_state = new_state
        self._frames[new_state].pack(fill="both", expand=True)

        # Manage the live resolve loop.
        if new_state == "results":
            self._schedule_resolve_tick()
        # If leaving results, _resolve_tick() will self-cancel on next fire.

    # ------------------------------------------------------------------
    # Public entry point (called by app.start_pointer_scan)
    # ------------------------------------------------------------------
    def begin_wizard(self, address, value_type=None, current_value=None):
        """
        Pre-fill the address and kick off the scan with smart defaults.
        Called by ui/app.py when the user clicks 'Find stable pointer'
        from the Memory Scanner.
        """
        self._wizard_value_type = value_type
        self._wizard_initial_value = current_value

        # Reset to idle, prefill the address, then auto-launch.
        self._set_state("idle")
        self._hide_idle_error()

        try:
            addr_int = int(address)
        except (TypeError, ValueError):
            addr_int = 0

        self.addr_entry.delete(0, "end")
        self.addr_entry.insert(0, hex(addr_int)[2:])  # no "0x" prefix

        # Brief delay so the user sees the prefilled address before the UI swaps.
        self.after(50, self._start_scan)

    # ------------------------------------------------------------------
    # Helpers — scanner & theme
    # ------------------------------------------------------------------
    def _ensure_scanner(self):
        if self.scanner is None:
            mem_mgr = getattr(self.app, "mem", None)
            if mem_mgr is None:
                messagebox.showerror(
                    "Pointer Scan",
                    "No process attached. Attach to a process first.",
                )
                return None
            self.scanner = PointerScanner(mem_mgr)
        return self.scanner

    # ------------------------------------------------------------------
    # Advanced expander
    # ------------------------------------------------------------------
    def _toggle_advanced(self):
        self._advanced_open = not self._advanced_open
        if self._advanced_open:
            self._advanced_toggle_lbl.configure(text="▾ Advanced")
            self._adv_body.pack(fill="x", pady=(8, 0))
        else:
            self._advanced_toggle_lbl.configure(text="▸ Advanced")
            self._adv_body.pack_forget()

    def _advanced_overrides(self):
        """
        Return (max_level, max_offset, include_dlls, use_smart).
        use_smart=True means: nothing was customised; call the smart API.
        """
        # Defaults.
        default_level = PointerScanner.SMART_MAX_LEVEL
        default_offset = PointerScanner.SMART_MAX_OFFSET
        default_dlls = PointerScanner.SMART_INCLUDE_DLLS

        # If advanced was never opened, definitely smart mode.
        if not self._advanced_open:
            return (default_level, default_offset, default_dlls, True)

        level_str = self._adv_level_entry.get().strip()
        offset_str = self._adv_offset_entry.get().strip()
        dlls = bool(self._adv_dlls_var.get())

        # Detect non-default by comparing strings against the constant.
        level_overridden = bool(level_str) and level_str != str(default_level)
        offset_overridden = bool(offset_str) and offset_str != str(default_offset)
        dlls_overridden = dlls != default_dlls

        use_smart = not (level_overridden or offset_overridden or dlls_overridden)

        # Parse values; on bad input, fall back to defaults.
        try:
            level = int(level_str) if level_str else default_level
        except ValueError:
            level = default_level
        try:
            offset = int(offset_str) if offset_str else default_offset
        except ValueError:
            offset = default_offset

        return (level, offset, dlls, use_smart)

    # ------------------------------------------------------------------
    # Idle-state error banner
    # ------------------------------------------------------------------
    def _show_idle_error(self, msg):
        self._idle_error_msg.configure(text=msg)
        self._idle_error_card.pack(fill="x", pady=(10, 0))

    def _hide_idle_error(self):
        self._idle_error_card.pack_forget()

    # ------------------------------------------------------------------
    # Scan flow (state: idle -> scanning -> ...)
    # ------------------------------------------------------------------
    def _start_scan(self):
        addr_str = self.addr_entry.get().strip()
        if not addr_str:
            messagebox.showerror("Pointer Scan", "Enter a target address.")
            return

        # Accept "0x..." or bare hex.
        try:
            target = int(addr_str, 16)
        except ValueError:
            messagebox.showerror("Pointer Scan", "Invalid hex address.")
            return

        scanner = self._ensure_scanner()
        if scanner is None:
            return

        # Reset stats labels.
        self._scan_status_var.set("Starting…")
        self._scan_progress.value = 0
        self._stat_level.configure(text="—")
        self._stat_queue.configure(text="—")
        self._stat_pointers.configure(text="—")
        self._stat_found.configure(text="—")

        # Clear stop flag and switch states.
        scanner.stop_scan = False
        self._set_state("scanning")

        level, offset, include_dlls, use_smart = self._advanced_overrides()

        threading.Thread(
            target=self._scan_worker,
            args=(target, level, offset, include_dlls, use_smart),
            daemon=True,
        ).start()

    def _scan_worker(self, target, level, offset, include_dlls, use_smart):
        scanner = self.scanner  # already ensured

        def progress_cb(data):
            # Capture by closure; marshal to UI thread.
            self.after(0, self._on_scan_progress, data)

        try:
            if use_smart:
                result = scanner.find_pointer_paths_smart(
                    target,
                    progress_cb=progress_cb,
                    include_dlls=include_dlls,
                )
                paths = result["paths"]
                truncated = result.get("truncated", False)
            else:
                paths = scanner.find_pointer_paths(
                    target,
                    max_level=level,
                    max_offset=offset,
                    progress_cb=progress_cb,
                )
                # Backward-compat shim doesn't return truncated flag — assume False.
                truncated = False
        except Exception as e:  # noqa: BLE001 — surface unexpected errors via UI
            self.after(0, self._on_scan_error, str(e))
            return

        self.after(0, self._on_scan_complete, paths, truncated)

    def _on_scan_progress(self, data):
        if self.wizard_state != "scanning":
            return
        if isinstance(data, (int, float)):
            self._scan_progress.value = float(data)
            self._scan_status_var.set(f"Scanning… {int(data)}%")
            return
        if not isinstance(data, dict):
            return
        if "pct" in data:
            try:
                self._scan_progress.value = float(data["pct"])
            except (TypeError, ValueError):
                pass
        if "status" in data:
            self._scan_status_var.set(str(data["status"]))
        if "level" in data:
            self._stat_level.configure(text=str(data["level"]))
        if "queue" in data:
            self._stat_queue.configure(text=str(data["queue"]))
        if "pointers" in data:
            try:
                self._stat_pointers.configure(text=f"{int(data['pointers']):,}")
            except (TypeError, ValueError):
                self._stat_pointers.configure(text=str(data["pointers"]))
        if "found" in data:
            self._stat_found.configure(text=str(data["found"]))

    def _on_scan_error(self, message):
        self._set_state("idle")
        self._show_idle_error(f"Scan failed: {message}")

    def _on_scan_complete(self, paths, truncated):
        # If the user hit Stop and we got nothing, just return to idle quietly.
        was_stopped = bool(self.scanner and self.scanner.stop_scan)
        if not paths:
            self._set_state("idle")
            if was_stopped:
                self._show_idle_error("Scan stopped — no paths collected yet.")
            else:
                self._show_idle_error(
                    "No paths found. Try expanding Max Offset in Advanced, "
                    "or enable 'Include DLLs'."
                )
            return

        # Persist candidates and seed stability at 1 (everyone survived round 0).
        self.candidates = list(paths)
        self._path_keys = [self._path_key(p) for p in self.candidates]
        self.stability = {i: 1 for i in range(len(self.candidates))}
        self._rescan_rounds = 0
        self._scan_truncated = bool(truncated)

        self._set_state("awaiting_restart")

    def _stop_scan(self):
        if self.scanner is not None:
            self.scanner.stop_scan = True
        # The worker will eventually return; on returning with empty paths
        # we'll show the "no paths" banner in idle.

    # ------------------------------------------------------------------
    # Rescan flow (state: awaiting_restart -> rescanning -> results)
    # ------------------------------------------------------------------
    def _start_rescan(self):
        new_addr_str = self._rescan_entry.get().strip()
        if not new_addr_str:
            messagebox.showerror("Pointer Scan", "Enter the new address.")
            return
        try:
            new_target = int(new_addr_str, 16)
        except ValueError:
            messagebox.showerror("Pointer Scan", "Invalid hex address.")
            return

        scanner = self._ensure_scanner()
        if scanner is None:
            return

        # Process has likely been re-attached; the snapshot is stale.
        scanner.invalidate_snapshot()

        self._set_state("rescanning")
        threading.Thread(
            target=self._rescan_worker,
            args=(new_target,),
            daemon=True,
        ).start()

    def _rescan_worker(self, new_target):
        scanner = self.scanner
        try:
            survivors = scanner.rescan(self.candidates, new_target)
        except Exception as e:  # noqa: BLE001
            self.after(0, self._on_rescan_error, str(e))
            return
        self.after(0, self._on_rescan_complete, survivors)

    def _on_rescan_error(self, message):
        messagebox.showerror("Pointer Scan", f"Rescan failed: {message}")
        # Stay on results with whatever we already have, if anything.
        self._enter_results()

    def _on_rescan_complete(self, survivors):
        # Match survivors back to original indices via path-tuple equality.
        survivor_keys = {self._path_key(p) for p in survivors}

        new_candidates = []
        new_keys = []
        new_stability = {}
        for old_idx, key in enumerate(self._path_keys):
            if key in survivor_keys:
                old_score = self.stability.get(old_idx, 0)
                new_idx = len(new_candidates)
                new_candidates.append(self.candidates[old_idx])
                new_keys.append(key)
                new_stability[new_idx] = old_score + 1

        self.candidates = new_candidates
        self._path_keys = new_keys
        self.stability = new_stability
        self._rescan_rounds += 1

        self._enter_results()

    def _skip_rescan(self):
        """Jump straight to results without filtering."""
        self._enter_results()

    # ------------------------------------------------------------------
    # Results state
    # ------------------------------------------------------------------
    def _enter_results(self):
        self._populate_results_tree()
        self._set_state("results")

    def _populate_results_tree(self):
        # Clear.
        self._tree.delete(*self._tree.get_children())
        self._tree_row_to_idx.clear()

        rounds_total = 1 + self._rescan_rounds
        self._results_count_var.set(
            f"{len(self.candidates)} candidate paths —"
        )

        # Truncation banner — sits just below the header row.
        self._truncation_banner.pack_forget()
        if self._scan_truncated:
            self._truncation_banner.pack(
                fill="x", pady=(4, 4),
                after=self._results_top_row,
            )

        # Sort candidate indices by stability score descending.
        order = sorted(
            range(len(self.candidates)),
            key=lambda i: self.stability.get(i, 0),
            reverse=True,
        )

        for idx in order:
            path = self.candidates[idx]
            score = self.stability.get(idx, 0)
            check_marks = "✓" * min(score, 6)
            stability_text = f"{check_marks} ({score}/{rounds_total})"

            path_text = self._format_path(path)

            iid = self._tree.insert(
                "", "end",
                values=(stability_text, path_text, "…"),
            )
            self._tree_row_to_idx[iid] = idx

    def _format_path(self, path):
        module = path.get("module", "?")
        base_offset = int(path.get("base_offset", 0))
        offsets = path.get("offsets", [])
        parts = [f"{module} + {hex(base_offset)}"]
        for o in offsets:
            try:
                parts.append(f"+{hex(int(o))}")
            except (TypeError, ValueError):
                parts.append(f"+{o}")
        return "  →  ".join(parts)

    def _another_verification(self):
        # Clear the rescan entry and re-enter the awaiting_restart state.
        try:
            self._rescan_entry.delete(0, "end")
        except tk.TclError:
            pass
        self._set_state("awaiting_restart")

    def _start_over(self):
        self.candidates = []
        self._path_keys = []
        self.stability = {}
        self._rescan_rounds = 0
        self._scan_truncated = False
        self._tree.delete(*self._tree.get_children())
        self._tree_row_to_idx.clear()
        self._set_state("idle")
        self._hide_idle_error()

    # ------------------------------------------------------------------
    # Live "Resolved" column polling
    # ------------------------------------------------------------------
    def _schedule_resolve_tick(self):
        # Cancel any pending tick before scheduling a fresh one.
        if self._resolve_after_id is not None:
            try:
                self.after_cancel(self._resolve_after_id)
            except tk.TclError:
                pass
            self._resolve_after_id = None
        self._resolve_after_id = self.after(_RESOLVE_TICK_MS, self._resolve_tick)

    def _resolve_tick(self):
        self._resolve_after_id = None
        if self.wizard_state != "results":
            return  # don't reschedule; state machine will restart us when needed

        scanner = self.scanner
        if scanner is None or not self.candidates:
            self._schedule_resolve_tick()
            return

        value_type = self._wizard_value_type or "Int32"

        # Iterate over rows; if the tree changed mid-iteration, bail gracefully.
        try:
            iids = list(self._tree.get_children())
        except tk.TclError:
            return

        for iid in iids:
            idx = self._tree_row_to_idx.get(iid)
            if idx is None or idx >= len(self.candidates):
                continue
            path = self.candidates[idx]
            try:
                final_addr, _value = scanner.resolve_chain(
                    path["module"],
                    int(path["base_offset"]),
                    list(path.get("offsets", [])),
                    value_type=value_type,
                )
            except (KeyError, TypeError, ValueError):
                final_addr = None

            text = hex(final_addr) if final_addr else "??"
            try:
                # Preserve the other two columns; only update "resolved".
                cur = self._tree.item(iid, "values")
                if cur and len(cur) >= 3 and cur[2] != text:
                    self._tree.item(iid, values=(cur[0], cur[1], text))
            except tk.TclError:
                continue

        self._schedule_resolve_tick()

    # ------------------------------------------------------------------
    # Right-click "Save to Variables…"
    # ------------------------------------------------------------------
    def _show_row_menu(self, event):
        iid = self._tree.identify_row(event.y)
        if not iid:
            return
        self._tree.selection_set(iid)
        try:
            self._row_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._row_menu.grab_release()

    def _save_selected_to_variables(self):
        sel = self._tree.selection()
        if not sel:
            return
        iid = sel[0]
        idx = self._tree_row_to_idx.get(iid)
        if idx is None or idx >= len(self.candidates):
            return

        if not hasattr(self.app, "add_pointer_to_variables"):
            messagebox.showerror(
                "Pointer Scan",
                "Variable Manager not available.",
            )
            return

        path = self.candidates[idx]
        default_name = f"ptr_{path.get('module', 'mod').split('.')[0]}_{idx}"
        name = simpledialog.askstring(
            "Save to Variables",
            "Variable name:",
            initialvalue=default_name,
            parent=self,
        )
        if not name:
            return

        try:
            self.app.add_pointer_to_variables(
                name,
                path["module"],
                int(path["base_offset"]),
                list(path.get("offsets", [])),
                value_type=self._wizard_value_type or "Int32",
            )
        except Exception as e:  # noqa: BLE001 — show to user, don't crash
            messagebox.showerror("Pointer Scan", f"Save failed: {e}")
            return

        self._flash_status(f"Saved '{name}' ✓")

    def _flash_status(self, message, duration_ms=2500):
        self._flash_var.set(message)
        if self._flash_after_id is not None:
            try:
                self.after_cancel(self._flash_after_id)
            except tk.TclError:
                pass
        self._flash_after_id = self.after(duration_ms, lambda: self._flash_var.set(""))

    # ------------------------------------------------------------------
    # Save / Load file helpers (preserved for backward compat)
    # ------------------------------------------------------------------
    def _save_results_to_file(self):
        if not self.candidates:
            messagebox.showinfo("Pointer Scan", "Nothing to save.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON Files", "*.json")],
        )
        if not path:
            return
        try:
            payload = {
                "value_type": self._wizard_value_type,
                "rescan_rounds": self._rescan_rounds,
                "truncated": self._scan_truncated,
                "candidates": self.candidates,
                "stability": {str(k): v for k, v in self.stability.items()},
            }
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            self._flash_status("Saved results to file ✓")
        except OSError as e:
            messagebox.showerror("Pointer Scan", f"Save failed: {e}")

    def _load_results_from_file(self):
        path = filedialog.askopenfilename(filetypes=[("JSON Files", "*.json")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            messagebox.showerror("Pointer Scan", f"Load failed: {e}")
            return

        # Accept both the new dict format and the legacy bare-list format.
        if isinstance(payload, list):
            candidates = payload
            stability = {i: 1 for i in range(len(candidates))}
            rounds = 0
            truncated = False
            value_type = None
        elif isinstance(payload, dict):
            candidates = payload.get("candidates", [])
            stability_raw = payload.get("stability", {})
            try:
                stability = {int(k): int(v) for k, v in stability_raw.items()}
            except (TypeError, ValueError):
                stability = {i: 1 for i in range(len(candidates))}
            rounds = int(payload.get("rescan_rounds", 0) or 0)
            truncated = bool(payload.get("truncated", False))
            value_type = payload.get("value_type")
        else:
            messagebox.showerror("Pointer Scan", "Unrecognised file format.")
            return

        if not candidates:
            messagebox.showinfo("Pointer Scan", "File contained no candidates.")
            return

        self.candidates = candidates
        self._path_keys = [self._path_key(p) for p in self.candidates]
        # Fill any missing stability scores with 1.
        self.stability = {
            i: stability.get(i, 1) for i in range(len(self.candidates))
        }
        self._rescan_rounds = rounds
        self._scan_truncated = truncated
        if value_type:
            self._wizard_value_type = value_type

        self._enter_results()
        self._flash_status(f"Loaded {len(self.candidates)} paths ✓")

    # ------------------------------------------------------------------
    # Path-identity helper
    # ------------------------------------------------------------------
    @staticmethod
    def _path_key(path):
        """Hashable identity for a path dict — used to match rescan survivors."""
        try:
            offsets = tuple(int(o) for o in path.get("offsets", []))
        except (TypeError, ValueError):
            offsets = tuple(path.get("offsets", []))
        return (
            path.get("module"),
            int(path.get("base_offset", 0)),
            offsets,
        )
