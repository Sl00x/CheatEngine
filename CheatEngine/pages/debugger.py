"""
Debugger Page - Professional debugging and reverse engineering tools.
Memory Viewer, Disassembler, Breakpoints, What writes/accesses.
"""

import tkinter as tk
from tkinter import messagebox, simpledialog
import ctypes
from ctypes import wintypes
import struct
import threading
from ui.base_page import BasePage
from ui.widgets import ModernButton, ModernLabel, ModernEntry, SectionHeader

# Windows API Constants
PROCESS_ALL_ACCESS = 0x1F0FFF
PAGE_EXECUTE_READWRITE = 0x40
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000

# Debug constants
DEBUG_PROCESS = 0x00000001
DEBUG_ONLY_THIS_PROCESS = 0x00000002
EXCEPTION_DEBUG_EVENT = 1
CREATE_THREAD_DEBUG_EVENT = 2
CREATE_PROCESS_DEBUG_EVENT = 3
EXIT_THREAD_DEBUG_EVENT = 4
EXIT_PROCESS_DEBUG_EVENT = 5
LOAD_DLL_DEBUG_EVENT = 6
UNLOAD_DLL_DEBUG_EVENT = 7
OUTPUT_DEBUG_STRING_EVENT = 8
RIP_EVENT = 9

EXCEPTION_SINGLE_STEP = 0x80000004
EXCEPTION_BREAKPOINT = 0x80000003
EXCEPTION_ACCESS_VIOLATION = 0xC0000005

DBG_CONTINUE = 0x00010002
DBG_EXCEPTION_NOT_HANDLED = 0x80010001

# Hardware breakpoint types
DR7_BREAK_ON_EXEC = 0
DR7_BREAK_ON_WRITE = 1
DR7_BREAK_ON_IO = 2
DR7_BREAK_ON_RW = 3

# Win32 structures
class CONTEXT64(ctypes.Structure):
    _fields_ = [
        ("P1Home", ctypes.c_ulonglong),
        ("P2Home", ctypes.c_ulonglong),
        ("P3Home", ctypes.c_ulonglong),
        ("P4Home", ctypes.c_ulonglong),
        ("P5Home", ctypes.c_ulonglong),
        ("P6Home", ctypes.c_ulonglong),
        ("ContextFlags", wintypes.DWORD),
        ("MxCsr", wintypes.DWORD),
        ("SegCs", wintypes.WORD),
        ("SegDs", wintypes.WORD),
        ("SegEs", wintypes.WORD),
        ("SegFs", wintypes.WORD),
        ("SegGs", wintypes.WORD),
        ("SegSs", wintypes.WORD),
        ("EFlags", wintypes.DWORD),
        ("Dr0", ctypes.c_ulonglong),
        ("Dr1", ctypes.c_ulonglong),
        ("Dr2", ctypes.c_ulonglong),
        ("Dr3", ctypes.c_ulonglong),
        ("Dr6", ctypes.c_ulonglong),
        ("Dr7", ctypes.c_ulonglong),
        ("Rax", ctypes.c_ulonglong),
        ("Rcx", ctypes.c_ulonglong),
        ("Rdx", ctypes.c_ulonglong),
        ("Rbx", ctypes.c_ulonglong),
        ("Rsp", ctypes.c_ulonglong),
        ("Rbp", ctypes.c_ulonglong),
        ("Rsi", ctypes.c_ulonglong),
        ("Rdi", ctypes.c_ulonglong),
        ("R8", ctypes.c_ulonglong),
        ("R9", ctypes.c_ulonglong),
        ("R10", ctypes.c_ulonglong),
        ("R11", ctypes.c_ulonglong),
        ("R12", ctypes.c_ulonglong),
        ("R13", ctypes.c_ulonglong),
        ("R14", ctypes.c_ulonglong),
        ("R15", ctypes.c_ulonglong),
        ("Rip", ctypes.c_ulonglong),
        ("FltSave", ctypes.c_byte * 512),
        ("VectorRegister", ctypes.c_byte * 256),
        ("VectorControl", ctypes.c_ulonglong),
        ("DebugControl", ctypes.c_ulonglong),
        ("LastBranchToRip", ctypes.c_ulonglong),
        ("LastBranchFromRip", ctypes.c_ulonglong),
        ("LastExceptionToRip", ctypes.c_ulonglong),
        ("LastExceptionFromRip", ctypes.c_ulonglong),
    ]

CONTEXT_AMD64 = 0x00100000
CONTEXT_CONTROL = CONTEXT_AMD64 | 0x0001
CONTEXT_INTEGER = CONTEXT_AMD64 | 0x0002
CONTEXT_SEGMENTS = CONTEXT_AMD64 | 0x0004
CONTEXT_DEBUG_REGISTERS = CONTEXT_AMD64 | 0x0010
CONTEXT_FULL = CONTEXT_CONTROL | CONTEXT_INTEGER


class DebuggerPage(BasePage):
    """Professional debugging and reverse engineering tools."""
    
    # x86-64 opcode table (simplified)
    OPCODES = {
        0x50: ("PUSH", "RAX"), 0x51: ("PUSH", "RCX"), 0x52: ("PUSH", "RDX"),
        0x53: ("PUSH", "RBX"), 0x54: ("PUSH", "RSP"), 0x55: ("PUSH", "RBP"),
        0x56: ("PUSH", "RSI"), 0x57: ("PUSH", "RDI"),
        0x58: ("POP", "RAX"), 0x59: ("POP", "RCX"), 0x5A: ("POP", "RDX"),
        0x5B: ("POP", "RBX"), 0x5C: ("POP", "RSP"), 0x5D: ("POP", "RBP"),
        0x5E: ("POP", "RSI"), 0x5F: ("POP", "RDI"),
        0x90: ("NOP", ""),
        0xC3: ("RET", ""),
        0xCC: ("INT3", ""),
        0xE8: ("CALL", "rel32"),
        0xE9: ("JMP", "rel32"),
        0xEB: ("JMP", "rel8"),
        0x74: ("JZ", "rel8"), 0x75: ("JNZ", "rel8"),
        0x7C: ("JL", "rel8"), 0x7D: ("JGE", "rel8"),
        0x7E: ("JLE", "rel8"), 0x7F: ("JG", "rel8"),
        0xB8: ("MOV", "EAX, imm32"),
        0x8B: ("MOV", "r32, r/m32"),
        0x89: ("MOV", "r/m32, r32"),
        0x83: ("ADD/SUB/CMP", "r/m32, imm8"),
        0x31: ("XOR", "r32, r32"),
        0x33: ("XOR", "r32, r/m32"),
    }
    
    def build_ui(self):
        colors = self.get_theme_colors()
        bg = self.bg_color
        card_bg = colors["panel_bg"]
        
        # State
        self.process_handle = None
        self.process_id = None
        self.breakpoints = []
        self.access_log = []
        self.debug_thread = None
        self.debugging = False
        
        # Main container with tabs
        main = tk.Frame(self, bg=bg)
        main.pack(fill="both", expand=True, padx=15, pady=15)
        
        # Header
        header = tk.Frame(main, bg=bg)
        header.pack(fill="x", pady=(0, 10))
        
        ModernLabel(header, text="🔧 Debugger & Reverse Engineering", variant="title").pack(side="left")
        
        # Process info
        self.process_label = ModernLabel(header, text="No process attached", variant="muted")
        self.process_label.pack(side="right", padx=10)
        
        # Tab buttons
        tab_bar = tk.Frame(main, bg=bg)
        tab_bar.pack(fill="x", pady=(0, 10))
        
        self.tabs = {}
        tab_names = [("memory", "📋 Memory Viewer"), ("disasm", "🔍 Disassembler"), 
                     ("debugger", "🐛 Debugger"), ("breakpoints", "⏸️ Breakpoints")]
        
        for tab_id, tab_name in tab_names:
            btn = tk.Button(tab_bar, text=tab_name, bg=colors["card_bg"], fg=colors["text_muted"],
                           activebackground=colors["border_subtle"], activeforeground=colors["text"],
                           relief="flat", font=("Segoe UI", 10), padx=15, pady=8,
                           cursor="hand2", command=lambda t=tab_id: self._switch_tab(t))
            btn.pack(side="left", padx=2)
            self.tabs[tab_id] = btn
        
        # Content area
        self.content = tk.Frame(main, bg=bg)
        self.content.pack(fill="both", expand=True)
        
        # Create all tab frames
        self.tab_frames = {}
        self._create_memory_tab()
        self._create_disasm_tab()
        self._create_debugger_tab()
        self._create_breakpoints_tab()
        
        # Show first tab
        self._switch_tab("memory")
        
        # Try to get attached process from app
        self.after(500, self._check_attached_process)
    
    def _switch_tab(self, tab_id):
        """Switch to a different tab."""
        colors = self.get_theme_colors()
        # Hide all frames
        for frame in self.tab_frames.values():
            frame.pack_forget()

        # Update button styles
        for tid, btn in self.tabs.items():
            if tid == tab_id:
                btn.config(bg=colors["accent_dark"], fg=colors["text"])
            else:
                btn.config(bg=colors["card_bg"], fg=colors["text_muted"])

        # Show selected frame
        if tab_id in self.tab_frames:
            self.tab_frames[tab_id].pack(fill="both", expand=True)
    
    def _create_memory_tab(self):
        """Create Memory Viewer tab."""
        colors = self.get_theme_colors()
        frame = tk.Frame(self.content, bg=colors["panel_bg"])
        self.tab_frames["memory"] = frame
        frame.configure(highlightbackground=colors["border_subtle"], highlightthickness=1)

        # Controls
        controls = tk.Frame(frame, bg=colors["card_bg_alt"], padx=10, pady=8)
        controls.pack(fill="x")

        tk.Label(controls, text="Address:", bg=colors["card_bg_alt"], fg=colors["text_label"],
                font=("Segoe UI", 10)).pack(side="left")

        self.mem_address = ModernEntry(controls, width=150, placeholder="0x00000000")
        self.mem_address.pack(side="left", padx=5)

        tk.Label(controls, text="Size:", bg=colors["card_bg_alt"], fg=colors["text_label"],
                font=("Segoe UI", 10)).pack(side="left", padx=(10, 0))

        self.mem_size = ModernEntry(controls, width=80, placeholder="256")
        self.mem_size.pack(side="left", padx=5)

        ModernButton(controls, text="Read", width=80, command=self._read_memory).pack(side="left", padx=5)
        ModernButton(controls, text="Refresh", width=80, command=self._read_memory).pack(side="left", padx=5)

        # Memory view split - Hex | ASCII | Disasm
        view_container = tk.Frame(frame, bg=colors["panel_bg"])
        view_container.pack(fill="both", expand=True, padx=5, pady=5)

        # Left: Hex dump
        hex_frame = tk.Frame(view_container, bg=colors["deep_bg"])
        hex_frame.pack(side="left", fill="both", expand=True, padx=(0, 2))

        tk.Label(hex_frame, text="Hex Dump", bg=colors["card_bg_alt"], fg=colors["text_label"],
                font=("Segoe UI Semibold", 9), pady=4).pack(fill="x")

        self.hex_text = tk.Text(hex_frame, bg=colors["deep_bg"], fg=colors["syntax_function"],
                                font=("Consolas", 10), wrap="none", padx=10, pady=5,
                                insertbackground=colors["text"], highlightthickness=0)
        self.hex_text.pack(fill="both", expand=True)

        # Right: ASCII representation
        ascii_frame = tk.Frame(view_container, bg=colors["deep_bg"], width=200)
        ascii_frame.pack(side="left", fill="y", padx=(2, 0))
        ascii_frame.pack_propagate(False)

        tk.Label(ascii_frame, text="ASCII", bg=colors["card_bg_alt"], fg=colors["text_label"],
                font=("Segoe UI Semibold", 9), pady=4).pack(fill="x")

        self.ascii_text = tk.Text(ascii_frame, bg=colors["deep_bg"], fg=colors["syntax_builtin"],
                                  font=("Consolas", 10), wrap="none", padx=10, pady=5,
                                  highlightthickness=0)
        self.ascii_text.pack(fill="both", expand=True)
    
    def _create_disasm_tab(self):
        """Create Disassembler tab."""
        colors = self.get_theme_colors()
        frame = tk.Frame(self.content, bg=colors["panel_bg"])
        self.tab_frames["disasm"] = frame
        frame.configure(highlightbackground=colors["border_subtle"], highlightthickness=1)

        # Controls
        controls = tk.Frame(frame, bg=colors["card_bg_alt"], padx=10, pady=8)
        controls.pack(fill="x")

        tk.Label(controls, text="Address:", bg=colors["card_bg_alt"], fg=colors["text_label"],
                font=("Segoe UI", 10)).pack(side="left")

        self.disasm_address = ModernEntry(controls, width=150, placeholder="0x00000000")
        self.disasm_address.pack(side="left", padx=5)

        tk.Label(controls, text="Instructions:", bg=colors["card_bg_alt"], fg=colors["text_label"],
                font=("Segoe UI", 10)).pack(side="left", padx=(10, 0))

        self.disasm_count = ModernEntry(controls, width=60, placeholder="50")
        self.disasm_count.pack(side="left", padx=5)

        ModernButton(controls, text="Disassemble", width=100, command=self._disassemble).pack(side="left", padx=5)

        # Disassembly view
        disasm_container = tk.Frame(frame, bg=colors["deep_bg"])
        disasm_container.pack(fill="both", expand=True, padx=5, pady=5)

        # Column headers
        header_frame = tk.Frame(disasm_container, bg=colors["card_bg_alt"])
        header_frame.pack(fill="x")

        tk.Label(header_frame, text="Address", bg=colors["card_bg_alt"], fg=colors["text_muted_alt"],
                font=("Consolas", 9), width=18, anchor="w").pack(side="left")
        tk.Label(header_frame, text="Bytes", bg=colors["card_bg_alt"], fg=colors["text_muted_alt"],
                font=("Consolas", 9), width=25, anchor="w").pack(side="left")
        tk.Label(header_frame, text="Instruction", bg=colors["card_bg_alt"], fg=colors["text_muted_alt"],
                font=("Consolas", 9), anchor="w").pack(side="left", fill="x", expand=True)

        # Scrollable disassembly
        scroll = tk.Scrollbar(disasm_container)
        scroll.pack(side="right", fill="y")

        self.disasm_text = tk.Text(disasm_container, bg=colors["deep_bg"], fg=colors["text_code"],
                                   font=("Consolas", 10), wrap="none", padx=5, pady=5,
                                   highlightthickness=0, yscrollcommand=scroll.set)
        self.disasm_text.pack(fill="both", expand=True)
        scroll.config(command=self.disasm_text.yview)

        # Configure tags for syntax highlighting
        self.disasm_text.tag_configure("address", foreground=colors["syntax_address"])
        self.disasm_text.tag_configure("bytes", foreground=colors["syntax_comment"])
        self.disasm_text.tag_configure("opcode", foreground=colors["syntax_keyword"])
        self.disasm_text.tag_configure("operand", foreground=colors["syntax_string"])
    
    def _create_debugger_tab(self):
        """Create Debugger tab with What writes/accesses."""
        colors = self.get_theme_colors()
        frame = tk.Frame(self.content, bg=colors["panel_bg"])
        self.tab_frames["debugger"] = frame
        frame.configure(highlightbackground=colors["border_subtle"], highlightthickness=1)

        # Top controls
        controls = tk.Frame(frame, bg=colors["card_bg_alt"], padx=10, pady=8)
        controls.pack(fill="x")

        tk.Label(controls, text="Watch Address:", bg=colors["card_bg_alt"], fg=colors["text_label"],
                font=("Segoe UI", 10)).pack(side="left")

        self.watch_address = ModernEntry(controls, width=150, placeholder="0x00000000")
        self.watch_address.pack(side="left", padx=5)

        tk.Label(controls, text="Size:", bg=colors["card_bg_alt"], fg=colors["text_label"],
                font=("Segoe UI", 10)).pack(side="left", padx=(10, 0))

        self.watch_size = ModernEntry(controls, width=50, placeholder="4")
        self.watch_size.pack(side="left", padx=5)

        # Action buttons
        btn_frame = tk.Frame(controls, bg=colors["card_bg_alt"])
        btn_frame.pack(side="left", padx=10)

        self.writes_btn = tk.Button(btn_frame, text="🔴 What writes?", bg=colors["error"], fg="white",
                                   font=("Segoe UI", 9), relief="flat", padx=10, pady=4,
                                   cursor="hand2", command=self._what_writes)
        self.writes_btn.pack(side="left", padx=2)

        self.accesses_btn = tk.Button(btn_frame, text="🟡 What accesses?", bg=colors["warning"], fg="white",
                                     font=("Segoe UI", 9), relief="flat", padx=10, pady=4,
                                     cursor="hand2", command=self._what_accesses)
        self.accesses_btn.pack(side="left", padx=2)

        self.stop_btn = tk.Button(btn_frame, text="⏹ Stop", bg=colors["border_subtle"], fg="white",
                                 font=("Segoe UI", 9), relief="flat", padx=10, pady=4,
                                 cursor="hand2", command=self._stop_debug, state="disabled")
        self.stop_btn.pack(side="left", padx=2)

        # Status
        self.debug_status = tk.Label(controls, text="Not debugging", bg=colors["card_bg_alt"], fg=colors["syntax_comment"],
                                    font=("Segoe UI", 9))
        self.debug_status.pack(side="right")

        # Results area
        results_frame = tk.Frame(frame, bg=colors["deep_bg"])
        results_frame.pack(fill="both", expand=True, padx=5, pady=5)

        # Headers
        header = tk.Frame(results_frame, bg=colors["card_bg_alt"])
        header.pack(fill="x")

        tk.Label(header, text="Instruction Address", bg=colors["card_bg_alt"], fg=colors["text_muted_alt"],
                font=("Consolas", 9), width=20, anchor="w").pack(side="left")
        tk.Label(header, text="Type", bg=colors["card_bg_alt"], fg=colors["text_muted_alt"],
                font=("Consolas", 9), width=10, anchor="w").pack(side="left")
        tk.Label(header, text="Instruction", bg=colors["card_bg_alt"], fg=colors["text_muted_alt"],
                font=("Consolas", 9), width=30, anchor="w").pack(side="left")
        tk.Label(header, text="Count", bg=colors["card_bg_alt"], fg=colors["text_muted_alt"],
                font=("Consolas", 9), anchor="w").pack(side="left")

        # Scrollable results
        scroll = tk.Scrollbar(results_frame)
        scroll.pack(side="right", fill="y")

        self.debug_results = tk.Listbox(results_frame, bg=colors["deep_bg"], fg=colors["text_code"],
                                        font=("Consolas", 10), highlightthickness=0,
                                        selectbackground=colors["selection_bg"], selectforeground=colors["text"],
                                        yscrollcommand=scroll.set)
        self.debug_results.pack(fill="both", expand=True)
        scroll.config(command=self.debug_results.yview)
        
        # Context menu on results
        self.debug_results.bind("<Double-Button-1>", self._show_instruction_details)
    
    def _create_breakpoints_tab(self):
        """Create Breakpoints tab with registers."""
        colors = self.get_theme_colors()
        frame = tk.Frame(self.content, bg=colors["panel_bg"])
        self.tab_frames["breakpoints"] = frame
        frame.configure(highlightbackground=colors["border_subtle"], highlightthickness=1)

        # Split view: Breakpoints list | Registers
        paned = tk.PanedWindow(frame, orient="horizontal", bg=colors["panel_bg"], sashwidth=4)
        paned.pack(fill="both", expand=True, padx=5, pady=5)

        # Left: Breakpoints
        bp_frame = tk.Frame(paned, bg=colors["deep_bg"])
        paned.add(bp_frame, width=400)

        # Controls
        bp_controls = tk.Frame(bp_frame, bg=colors["card_bg_alt"], padx=10, pady=8)
        bp_controls.pack(fill="x")

        tk.Label(bp_controls, text="Address:", bg=colors["card_bg_alt"], fg=colors["text_label"],
                font=("Segoe UI", 10)).pack(side="left")

        self.bp_address = ModernEntry(bp_controls, width=150, placeholder="0x00000000")
        self.bp_address.pack(side="left", padx=5)

        ModernButton(bp_controls, text="Add BP", width=70, command=self._add_breakpoint).pack(side="left", padx=2)
        ModernButton(bp_controls, text="Remove", width=70, command=self._remove_breakpoint).pack(side="left", padx=2)

        # Breakpoints list
        tk.Label(bp_frame, text="Active Breakpoints", bg=colors["card_bg_alt"], fg=colors["text_label"],
                font=("Segoe UI Semibold", 9), pady=4).pack(fill="x")

        self.bp_list = tk.Listbox(bp_frame, bg=colors["deep_bg"], fg=colors["error"],
                                  font=("Consolas", 10), highlightthickness=0,
                                  selectbackground=colors["selection_bg"], selectforeground=colors["text"])
        self.bp_list.pack(fill="both", expand=True, padx=5, pady=5)

        # Right: Registers
        reg_frame = tk.Frame(paned, bg=colors["deep_bg"])
        paned.add(reg_frame)

        tk.Label(reg_frame, text="CPU Registers", bg=colors["card_bg_alt"], fg=colors["text_label"],
                font=("Segoe UI Semibold", 9), pady=4).pack(fill="x")

        # Registers display
        reg_container = tk.Frame(reg_frame, bg=colors["deep_bg"], padx=10, pady=10)
        reg_container.pack(fill="both", expand=True)

        self.register_labels = {}
        registers = [
            ("RAX", "RBX", "RCX", "RDX"),
            ("RSI", "RDI", "RBP", "RSP"),
            ("R8", "R9", "R10", "R11"),
            ("R12", "R13", "R14", "R15"),
            ("RIP", "RFLAGS", "", "")
        ]

        for row_idx, row_regs in enumerate(registers):
            for col_idx, reg in enumerate(row_regs):
                if not reg:
                    continue

                reg_item = tk.Frame(reg_container, bg=colors["deep_bg"])
                reg_item.grid(row=row_idx, column=col_idx, padx=5, pady=3, sticky="w")

                tk.Label(reg_item, text=reg, bg=colors["deep_bg"], fg=colors["syntax_address"],
                        font=("Consolas", 10, "bold"), width=6).pack(side="left")

                val_label = tk.Label(reg_item, text="0000000000000000", bg=colors["deep_bg"], fg=colors["syntax_function"],
                                    font=("Consolas", 10))
                val_label.pack(side="left")
                self.register_labels[reg] = val_label

        # Flags display
        flags_frame = tk.Frame(reg_container, bg=colors["card_bg_alt"], padx=5, pady=5)
        flags_frame.grid(row=5, column=0, columnspan=4, pady=(10, 0), sticky="ew")

        tk.Label(flags_frame, text="Flags:", bg=colors["card_bg_alt"], fg=colors["text_muted_alt"],
                font=("Segoe UI", 9)).pack(side="left")

        self.flags_labels = {}
        for flag in ["CF", "ZF", "SF", "OF", "PF", "AF"]:
            flbl = tk.Label(flags_frame, text=flag, bg=colors["card_bg_alt"], fg=colors["border_subtle"],
                           font=("Consolas", 9, "bold"), padx=4)
            flbl.pack(side="left", padx=2)
            self.flags_labels[flag] = flbl
    
    def _check_attached_process(self):
        """Check if a process is attached via the app - called periodically."""
        attached = False
        
        # Try to get from self.app.mem (same as ProcessAttachmentPage)
        if hasattr(self, 'app') and hasattr(self.app, 'mem'):
            mm = self.app.mem
            if mm and mm.process_handle:
                self.process_handle = mm.process_handle
                self.process_id = mm.pid
                self.process_label.config(text=f"✅ Attached: PID {self.process_id}")
                attached = True
        
        # Also try via global PID_PROCESS
        if not attached:
            try:
                from pages.process_attachment import get_pid_process
                pid = get_pid_process()
                if pid:
                    self.process_id = pid
                    self.process_label.config(text=f"✅ PID {pid} (use app.mem)")
                    attached = True
            except Exception:
                pass
        
        if not attached:
            self.process_handle = None
            self.process_id = None
            self.process_label.config(text="No process attached")
        
        # Schedule next check
        self.after(1000, self._check_attached_process)


    
    def _read_memory(self):
        """Read and display memory at address."""
        if not self.process_handle:
            messagebox.showerror("Error", "No process attached!")
            return
        
        try:
            addr_str = self.mem_address.get().strip()
            
            # Resolve address
            address = None
            if hasattr(self, 'app') and hasattr(self.app, 'mem'):
                address = self.app.mem.resolve_address(addr_str)
            
            if address is None:
                # Fallback
                if addr_str.startswith("0x"):
                    address = int(addr_str, 16)
                else:
                    address = int(addr_str)
            
            size_str = self.mem_size.get().strip() or "256"
            size = int(size_str)
            size = min(size, 4096)  # Limit to 4KB
            
            # Read memory
            buffer = ctypes.create_string_buffer(size)
            bytes_read = ctypes.c_size_t()
            
            kernel32 = ctypes.windll.kernel32
            success = kernel32.ReadProcessMemory(
                self.process_handle, 
                ctypes.c_void_p(address),
                buffer, size, 
                ctypes.byref(bytes_read)
            )
            
            if not success:
                messagebox.showerror("Error", f"Failed to read memory at 0x{address:X}")
                return
            
            data = buffer.raw[:bytes_read.value]
            
            # Display hex dump
            self.hex_text.delete("1.0", "end")
            self.ascii_text.delete("1.0", "end")
            
            for i in range(0, len(data), 16):
                chunk = data[i:i+16]
                addr = address + i
                
                # Hex line
                hex_line = f"{addr:016X}  "
                hex_line += " ".join(f"{b:02X}" for b in chunk[:8])
                hex_line += "  "
                hex_line += " ".join(f"{b:02X}" for b in chunk[8:16])
                hex_line = hex_line.ljust(67)
                
                self.hex_text.insert("end", hex_line + "\n")
                
                # ASCII line
                ascii_line = ""
                for b in chunk:
                    if 32 <= b <= 126:
                        ascii_line += chr(b)
                    else:
                        ascii_line += "."
                
                self.ascii_text.insert("end", ascii_line + "\n")
                
        except Exception as e:
            messagebox.showerror("Error", str(e))
    
    def _disassemble(self):
        """Disassemble code at address."""
        if not self.process_handle:
            messagebox.showerror("Error", "No process attached!")
            return
        
        try:
            addr_str = self.disasm_address.get().strip()
            
            # Resolve address
            address = None
            if hasattr(self, 'app') and hasattr(self.app, 'mem'):
                address = self.app.mem.resolve_address(addr_str)
            
            if address is None:
                if addr_str.startswith("0x"):
                    address = int(addr_str, 16)
                else:
                    address = int(addr_str)
            
            count_str = self.disasm_count.get().strip() or "50"
            count = int(count_str)
            
            # Read memory (estimate bytes needed)
            buffer = ctypes.create_string_buffer(count * 15)  # Max ~15 bytes per instruction
            bytes_read = ctypes.c_size_t()
            
            kernel32 = ctypes.windll.kernel32
            kernel32.ReadProcessMemory(
                self.process_handle,
                ctypes.c_void_p(address),
                buffer, len(buffer.raw),
                ctypes.byref(bytes_read)
            )
            
            data = buffer.raw[:bytes_read.value]
            
            # Simple disassembly
            self.disasm_text.delete("1.0", "end")
            
            offset = 0
            instr_count = 0
            
            while offset < len(data) and instr_count < count:
                addr = address + offset
                byte = data[offset]
                
                # Lookup opcode
                if byte in self.OPCODES:
                    opcode, operand = self.OPCODES[byte]
                    instr_len = 1
                    
                    # Handle instructions with immediate values
                    if operand == "rel32" and offset + 5 <= len(data):
                        rel = struct.unpack("<i", data[offset+1:offset+5])[0]
                        target = addr + 5 + rel
                        operand = f"0x{target:X}"
                        instr_len = 5
                    elif operand == "rel8" and offset + 2 <= len(data):
                        rel = struct.unpack("<b", data[offset+1:offset+2])[0]
                        target = addr + 2 + rel
                        operand = f"0x{target:X}"
                        instr_len = 2
                    elif operand == "imm32" and offset + 5 <= len(data):
                        imm = struct.unpack("<I", data[offset+1:offset+5])[0]
                        operand = f"0x{imm:X}"
                        instr_len = 5
                else:
                    opcode = "DB"
                    operand = f"0x{byte:02X}"
                    instr_len = 1
                
                # Get raw bytes
                raw_bytes = " ".join(f"{data[offset+i]:02X}" for i in range(min(instr_len, 8)))
                
                # Format line
                line = f"0x{addr:016X}  {raw_bytes:24}  {opcode:8} {operand}\n"
                self.disasm_text.insert("end", line)
                
                offset += instr_len
                instr_count += 1
                
        except Exception as e:
            messagebox.showerror("Error", str(e))
    
    def _what_writes(self):
        """Set hardware breakpoint to find what writes to address."""
        self._start_debug(bp_type=1) # 1 = DR7_BREAK_ON_WRITE
    
    def _what_accesses(self):
        """Set hardware breakpoint to find what accesses address."""
        self._start_debug(bp_type=3) # 3 = DR7_BREAK_ON_RW
    
    def _start_debug(self, bp_type=1):
        """Start debugging with hardware breakpoint."""
        if not self.process_id:
            messagebox.showerror("Error", "No process attached!")
            return
            
        try:
            addr_str = self.watch_address.get().strip()
            
            # Resolve address
            address = None
            # Need to access app.mem from here to resolve variables
            if hasattr(self, 'app') and hasattr(self.app, 'mem'):
                address = self.app.mem.resolve_address(addr_str)
                
            if address is None:
                if addr_str.startswith("0x"):
                    address = int(addr_str, 16)
                else:
                    address = int(addr_str)
            
            size_str = self.watch_size.get().strip() or "4"
            size = int(size_str)
            
            # Initialize DebugManager if needed
            if not hasattr(self, 'debug_manager'):
                from core.debug_manager import DebugManager
                self.debug_manager = DebugManager()
            
            self.debugging = True
            
            mode_str = "Write" if bp_type == 1 else "Read/Write"
            self.debug_status.config(text=f"Watching 0x{address:X} ({mode_str})...", fg=self.get_theme_colors()["error"])
            self.stop_btn.config(state="normal")
            self.writes_btn.config(state="disabled")
            self.accesses_btn.config(state="disabled")
            
            # Clear previous results
            self.debug_results.delete(0, "end")
            self.access_log = []
            
            # Callback for debug events
            def on_debug_event(tid, ctx, bp_addr):
                # This runs in debug thread, need to schedule UI update
                rip = ctx.Rip
                self.after(0, lambda: self._add_debug_result(rip, bp_addr, bp_type))
            
            # Start debugger
            if not self.debug_manager.start_debugger(self.process_id):
                messagebox.showerror("Error", "Failed to start debugger (Already running?)")
                return
                
            # Add breakpoint
            self.debug_manager.add_hardware_breakpoint(address, bp_type, size, on_debug_event)
            
        except Exception as e:
            messagebox.showerror("Error", str(e))
            self._stop_debug()
            
    def _add_debug_result(self, rip, addr, bp_type):
        """Add debug result to list (UI thread)."""
        # Read instruction at RIP
        # Note: RIP usually points to NEXT instruction for traps (HW BP on access)
        # But for faults (HW BP on exec), it points to current.
        # Intel manual says data breakpoints are traps, so RIP is after instruction.
        # We need to disassemble backwards to find the instruction that caused it? 
        # Or just show the RIP.
        
        # Simple approach: Show RIP and disassemble around it
        
        # Check if already logged
        if rip in [x[0] for x in self.access_log]:
            # Update count
            for i, (logged_rip, count) in enumerate(self.access_log):
                if logged_rip == rip:
                    self.access_log[i] = (logged_rip, count + 1)
                    # Update listbox text
                    current_text = self.debug_results.get(i)
                    # "0x... | Type | Instr | Count: N"
                    parts = current_text.split("Count:")
                    new_text = f"{parts[0]}Count: {count + 1}"
                    self.debug_results.delete(i)
                    self.debug_results.insert(i, new_text)
                    return

        # New entry
        self.access_log.append((rip, 1))
        
        # Disassemble at RIP (approximate)
        # Ideally we read bytes before RIP too, but that's hard to guess instruction boundary.
        # We will just show "Instruction at 0x..." and user can disassemble
        
        action = "Writes" if bp_type == 1 else "Accesses"
        self.debug_results.insert("end", f"0x{rip:016X} | {action} | (See Disassembler) | Count: 1")

    
    def _stop_debug(self):
        """Stop debugging."""
        if hasattr(self, 'debug_manager'):
            self.debug_manager.stop_debugger()
            
        self.debugging = False
        self.debug_status.config(text="Not debugging", fg=self.get_theme_colors()["syntax_comment"])
        self.stop_btn.config(state="disabled")
        self.writes_btn.config(state="normal")
        self.accesses_btn.config(state="normal")
    
    def _show_instruction_details(self, event):
        """Show details about selected instruction."""
        selection = self.debug_results.curselection()
        if not selection:
            return
        
        item = self.debug_results.get(selection[0])
        messagebox.showinfo("Instruction Details", item)
    
    def _add_breakpoint(self):
        """Add a breakpoint."""
        try:
            addr_str = self.bp_address.get().strip()
            
            # Resolve address
            address = None
            if hasattr(self, 'app') and hasattr(self.app, 'mem'):
                address = self.app.mem.resolve_address(addr_str)
            
            if address is None:
                if addr_str.startswith("0x"):
                    address = int(addr_str, 16)
                else:
                    address = int(addr_str)
            
            if address not in self.breakpoints:
                self.breakpoints.append(address)
                self.bp_list.insert("end", f"0x{address:016X}")
                
        except Exception as e:
            messagebox.showerror("Error", str(e))
    
    def _remove_breakpoint(self):
        """Remove selected breakpoint."""
        selection = self.bp_list.curselection()
        if selection:
            idx = selection[0]
            self.breakpoints.pop(idx)
            self.bp_list.delete(idx)
    
    def _update_registers(self, context):
        """Update registers display from CONTEXT structure."""
        reg_map = {
            "RAX": context.Rax, "RBX": context.Rbx, "RCX": context.Rcx, "RDX": context.Rdx,
            "RSI": context.Rsi, "RDI": context.Rdi, "RBP": context.Rbp, "RSP": context.Rsp,
            "R8": context.R8, "R9": context.R9, "R10": context.R10, "R11": context.R11,
            "R12": context.R12, "R13": context.R13, "R14": context.R14, "R15": context.R15,
            "RIP": context.Rip, "RFLAGS": context.EFlags
        }
        
        for reg, val in reg_map.items():
            if reg in self.register_labels:
                self.register_labels[reg].config(text=f"{val:016X}")
        
        # Update flags
        eflags = context.EFlags
        flag_bits = {
            "CF": eflags & 0x0001,
            "PF": eflags & 0x0004,
            "AF": eflags & 0x0010,
            "ZF": eflags & 0x0040,
            "SF": eflags & 0x0080,
            "OF": eflags & 0x0800
        }
        
        colors = self.get_theme_colors()
        for flag, set_bit in flag_bits.items():
            if flag in self.flags_labels:
                color = colors["syntax_function"] if set_bit else colors["border_subtle"]
                self.flags_labels[flag].config(fg=color)
