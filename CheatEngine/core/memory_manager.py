import ast
import ctypes
from ctypes import wintypes
import struct
import re
import time

from utils.winapi import (
    kernel32, user32,
    PROCESS_ALL_ACCESS, MEM_COMMIT,
    PAGE_READWRITE, PAGE_READONLY, PAGE_EXECUTE_READWRITE, PAGE_WRITECOPY, PAGE_EXECUTE_READ,
    TH32CS_SNAPPROCESS, TH32CS_SNAPTHREAD, TH32CS_SNAPMODULE, TH32CS_SNAPMODULE32, THREAD_SUSPEND_RESUME,
    MEMORY_BASIC_INFORMATION, PROCESSENTRY32, MODULEENTRY32, THREADENTRY32, RECT
)
from utils.constants import DATA_TYPES
import concurrent.futures
import os
from collections import defaultdict


def _safe_arith_eval(expr):
    """Evaluate a restricted integer arithmetic expression.

    Supports + - * // % , parentheses and unary +/- over integer literals
    (decimal and 0x/0o/0b). Returns an int, or None for anything else
    (leftover names, floats, calls, division by zero, syntax errors).
    `ast.literal_eval` (used previously) does NOT evaluate binary arithmetic,
    so expressions like "base + 0x10" always resolved to None before this.
    """
    try:
        node = ast.parse(expr, mode='eval').body
    except (SyntaxError, ValueError):
        return None

    def ev(n):
        if isinstance(n, ast.BinOp):
            l = ev(n.left); r = ev(n.right)
            if l is None or r is None:
                return None
            if isinstance(n.op, ast.Add): return l + r
            if isinstance(n.op, ast.Sub): return l - r
            if isinstance(n.op, ast.Mult): return l * r
            if isinstance(n.op, (ast.Div, ast.FloorDiv)):
                return None if r == 0 else l // r
            if isinstance(n.op, ast.Mod):
                return None if r == 0 else l % r
            return None
        if isinstance(n, ast.UnaryOp):
            v = ev(n.operand)
            if v is None:
                return None
            if isinstance(n.op, ast.UAdd): return +v
            if isinstance(n.op, ast.USub): return -v
            return None
        # Integer literal (reject bool, which is a subclass of int).
        if isinstance(n, ast.Constant) and isinstance(n.value, int) and not isinstance(n.value, bool):
            return n.value
        return None

    return ev(node)


class MemoryManager:
    def __init__(self):
        self.process_handle = None; self.pid = None; self.target_hwnd = None; self.modules = {}
        self.variables = {}  # User-defined variables (name -> address)

    def set_variable(self, name, address):
        """Set a user-defined variable."""
        self.variables[name] = address

    def get_variable(self, name):
        """Get a user-defined variable."""
        return self.variables.get(name)

    def resolve_address(self, addr_str, depth=0):
        """
        Resolve an address string which may contain hex, decimal, variables, and arithmetic.
        Recursive resolution for variables defined as expressions.
        """
        if not addr_str: return None
        if depth > 10: return None # Prevent infinite recursion

        addr_str = str(addr_str).strip()
        
        # Simple integer/hex check
        try:
            return int(addr_str, 0)
        except ValueError:
            pass
            
        try:
            # 1. Replace variables with their values (which might be expressions themselves)
            sorted_vars = sorted(self.variables.keys(), key=len, reverse=True)
            
            # We need to be careful. If a variable "a" is "b+10", and "b" is "0x100"
            # We should resolve "b" first? Or just substitute string?
            # Strategy: Substitute all known variables in the string. 
            # If the result still contains non-math characters, try to resolve those?
            # Actually, `self.variables` stores THE EXPRESSION STRING now, not just int.
            
            expr = addr_str
            for var_name in sorted_vars:
                if var_name in expr:
                    # Recursive resolve of the variable's content
                    var_content = self.variables[var_name]
                    # If content is int, use str(int). If str, substitute and let eval handle or recurse?
                    # Better: Resolve the variable's content to an int FIRST.
                    var_val = self.resolve_address(var_content, depth + 1)
                    if var_val is not None:
                        expr = expr.replace(var_name, str(var_val))
                    
            # 2. Safe eval (restricted integer arithmetic, not literal_eval,
            #    which cannot evaluate "+ - * /").
            allowed_chars = set("0123456789abcdefABCDEFxXoObB+-*/%() ")
            if not all(c in allowed_chars for c in expr):
                return None

            result = _safe_arith_eval(expr)
            return int(result) if result is not None else None
        except (ValueError, SyntaxError, TypeError):
            return None


    def get_process_list(self):
        pl = []; hSnap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if hSnap == -1: return pl
        pe32 = PROCESSENTRY32(); pe32.dwSize = ctypes.sizeof(PROCESSENTRY32)
        if not kernel32.Process32First(hSnap, ctypes.byref(pe32)): kernel32.CloseHandle(hSnap); return pl
        while True:
            try: name = pe32.szExeFile.decode('utf-8', 'ignore')
            except Exception: name = "Unknown"
            pl.append((pe32.th32ProcessID, name))
            if not kernel32.Process32Next(hSnap, ctypes.byref(pe32)): break
        kernel32.CloseHandle(hSnap); pl.sort(key=lambda x: x[1].lower()); return pl

    def get_module_info(self, mod_name):
        if not self.pid: return None, 0
        mod_name = mod_name.lower()
        if mod_name in self.modules: return self.modules[mod_name]
        hSnap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, self.pid)
        if hSnap == -1: return None, 0
        me32 = MODULEENTRY32(); me32.dwSize = ctypes.sizeof(MODULEENTRY32)
        found = (None, 0)
        if kernel32.Module32First(hSnap, ctypes.byref(me32)):
            while True:
                try:
                    name = me32.szModule.decode('utf-8', 'ignore').lower()
                    addr = ctypes.cast(me32.modBaseAddr, ctypes.c_void_p).value
                    self.modules[name] = (addr, me32.modBaseSize)
                    if name == mod_name: found = (addr, me32.modBaseSize)
                except Exception: pass
                if not kernel32.Module32Next(hSnap, ctypes.byref(me32)): break
        kernel32.CloseHandle(hSnap); return found

    def get_module_base(self, mod): return self.get_module_info(mod)[0]

    def find_window_for_pid(self, pid):
        self.target_hwnd = None
        def cb(hwnd, _):
            p = wintypes.DWORD(); user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
            if p.value == pid and user32.IsWindowVisible(hwnd): self.target_hwnd = hwnd; return False
            return True
        user32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(cb), 0)
        return self.target_hwnd

    def get_window_rect(self):
        if not self.target_hwnd: return None
        r = RECT(); user32.GetWindowRect(self.target_hwnd, ctypes.byref(r))
        return (r.left, r.top, r.right - r.left, r.bottom - r.top)

    def attach_to_process(self, pid):
        self.pid = int(pid); self.modules = {}
        self.process_handle = kernel32.OpenProcess(PROCESS_ALL_ACCESS, False, self.pid)
        if not self.process_handle: raise Exception(f"Failed to open PID {self.pid}")
        self.find_window_for_pid(self.pid); return True

    def read_bytes(self, addr, ln):
        if not self.process_handle: return None
        buf = ctypes.create_string_buffer(ln); read = ctypes.c_size_t()
        if kernel32.ReadProcessMemory(self.process_handle, ctypes.c_void_p(addr), buf, ln, ctypes.byref(read)): return buf.raw
        return None

    def write_bytes(self, addr, data):
        if not self.process_handle: return False
        buf = ctypes.create_string_buffer(data); written = ctypes.c_size_t()
        return kernel32.WriteProcessMemory(self.process_handle, ctypes.c_void_p(addr), buf, len(data), ctypes.byref(written))

    def read_data(self, addr, type_name):
        if not self.process_handle: return None
        
        if type_name == "String":
            # Read up to 64 characters for string
            buf = ctypes.create_string_buffer(64)
            read = ctypes.c_size_t()
            if kernel32.ReadProcessMemory(self.process_handle, ctypes.c_void_p(addr), buf, 64, ctypes.byref(read)):
                try:
                    # Decode until null terminator or end
                    data = buf.raw
                    null_idx = data.find(b'\x00')
                    if null_idx != -1:
                        data = data[:null_idx]
                    return data.decode('utf-8', 'ignore')
                except Exception:
                    return ""
            return None

        code, size = DATA_TYPES.get(type_name, ('i', 4))
        buf = ctypes.create_string_buffer(size); read = ctypes.c_size_t()
        if kernel32.ReadProcessMemory(self.process_handle, ctypes.c_void_p(addr), buf, size, ctypes.byref(read)):
            try:
                val = struct.unpack(code, buf)[0]
                return round(val, 4) if type_name in ["Float", "Double"] else val
            except struct.error: return None
        return None

    def write_data(self, addr, val, type_name):
        if not self.process_handle: return False
        
        if type_name == "String":
            try:
                data = val.encode('utf-8') if isinstance(val, str) else str(val).encode('utf-8')
                # Add null terminator? Usually yes.
                data += b'\x00'
                size = len(data)
            except (AttributeError, UnicodeEncodeError):
                return False
        elif type_name in ("Array of Bytes", "AOB"):
            # Write a raw byte pattern (space-separated hex, or a bytes object).
            try:
                if isinstance(val, (bytes, bytearray)):
                    data = bytes(val)
                else:
                    s = str(val).replace(" ", "")
                    if "?" in s:  # wildcards are not writable
                        return False
                    data = bytes.fromhex(s)
            except (ValueError, TypeError):
                return False
            if not data:
                return False
            size = len(data)
        else:
            info = DATA_TYPES.get(type_name)
            if info is None:
                return False  # unknown type: don't silently write a wrong-width value
            code, size = info
            try:
                if type_name in ("Float", "Double"):
                    data = struct.pack(code, float(val))
                else:
                    # Accept the same inputs as the scanner: decimal, 0x/0o/0b
                    # hex, negatives, and '100.0'-style floats for integer rows.
                    if isinstance(val, str):
                        s = val.strip().replace(" ", "")
                        try:
                            ival = int(s, 0)
                        except ValueError:
                            ival = int(float(s))
                    else:
                        ival = int(val)
                    mask = (1 << (size * 8)) - 1
                    if ival < -(1 << (size * 8 - 1)) or ival > mask:
                        return False  # genuinely out of range for this width
                    ival &= mask  # normalize negatives to two's complement
                    unsigned_code = {1: 'B', 2: 'H', 4: 'I', 8: 'Q'}[size]
                    data = struct.pack(unsigned_code, ival)
            except (ValueError, TypeError, struct.error, KeyError):
                return False

        buf = ctypes.create_string_buffer(data); written = ctypes.c_size_t()
        return kernel32.WriteProcessMemory(self.process_handle, ctypes.c_void_p(addr), buf, size, ctypes.byref(written))


    def aob_scan(self, mod, pattern, rel_off=None, extra=0):
        base, size = self.get_module_info(mod)
        if not base or size == 0: return None
        parts = pattern.split()
        reg_pat = b"".join([b"." if "?" in p else re.escape(bytes.fromhex(p)) for p in parts])
        
        CHUNK = 50 * 1024 * 1024; ptr = base; left = size
        while left > 0:
            ln = min(left, CHUNK); data = self.read_bytes(ptr, ln + len(parts))
            if data:
                m = re.search(reg_pat, data)
                if m:
                    f_addr = ptr + m.start()
                    if rel_off is not None:
                        off_raw = self.read_bytes(f_addr + rel_off, 4)
                        if off_raw: return f_addr + extra + struct.unpack("i", off_raw)[0]
                    return f_addr
            ptr += ln; left -= ln
        return None

    def aob_scan_all(self, pattern, start=0, end=0x7FFFFFFFFFFFFFFF, find_all=True, progress_cb=None):
        """
        Scan all readable memory for an Array of Bytes (AOB) pattern.
        Pattern format: "48 8B 05 ?? ?? ?? ??" where ?? is wildcard.
        Also supports: "gGameMan 48 8B..." (ignoring first word if invalid hex)
        Returns list of addresses where pattern was found.
        """
        if not self.process_handle: return []
        
        # Split by spaces
        raw_parts = pattern.replace("-", " ").replace("  ", " ").strip().split()
        if not raw_parts: return []
        
        parts = []
        # Filter and sanitize parts
        for i, p in enumerate(raw_parts):
            # Check if hex or wildcard
            is_wildcard = "?" in p
            is_hex = False
            try:
                int(p, 16)
                is_hex = True
            except ValueError:
                pass
            
            if is_wildcard or is_hex:
                parts.append(p)
            elif i == 0:
                # Ignore first part if it's a label (e.g. "gGameMan")
                continue
            else:
                # Invalid part in middle of pattern? 
                # Be permissive, maybe it's a comment or weird formatting
                pass
        
        if not parts: return []

        # Build regex pattern: ?? becomes . (any byte), else escape literal byte
        try:
            reg_pat = b"".join([b"." if "?" in p else re.escape(bytes.fromhex(p)) for p in parts])
        except ValueError:
            return []  # Invalid pattern
        
        pattern_len = len(parts)
        results = []
        
        # Collect all readable memory regions
        regions = []
        current_address = start
        mbi = MEMORY_BASIC_INFORMATION()
        sz = ctypes.sizeof(mbi)
        
        while current_address < end:
            if kernel32.VirtualQueryEx(self.process_handle, ctypes.c_void_p(current_address), ctypes.byref(mbi), sz) == 0:
                break
            
            base_addr = mbi.BaseAddress
            if base_addr is None: base_addr = 0
            region_size = mbi.RegionSize
            next_region_addr = base_addr + region_size
            
            # Check if region is readable
            readable = (mbi.State == MEM_COMMIT) and (mbi.Protect & (PAGE_READONLY | PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE))
            
            if readable and region_size > 0:
                scan_start = max(current_address, base_addr)
                scan_end = min(end, next_region_addr)
                scan_size = scan_end - scan_start
                if scan_size > 0:
                    regions.append((scan_start, scan_size))
            
            current_address = next_region_addr
        
        if not regions:
            if progress_cb: progress_cb(100)
            return []
        
        # Scan each region
        total_regions = len(regions)
        
        # Helper for scanning a single chunk
        def scan_region_chunk(args):
            r_start, r_size = args
            chunk_results = []
            
            CHUNK = 10 * 1024 * 1024  # 10MB chunks
            ptr = r_start
            left = r_size
            
            while left > 0:
                read_size = min(left, CHUNK)
                # Read slightly more to handle patterns straddling chunks
                read_buf_size = read_size + pattern_len - 1
                data = self.read_bytes(ptr, read_buf_size)
                
                if data:
                    for m in re.finditer(reg_pat, data):
                        # Ensure match is within this chunk's effective range (not just the overlap)
                        if m.start() < read_size:
                            found_addr = ptr + m.start()
                            chunk_results.append(found_addr)
                            if not find_all and chunk_results:
                                return chunk_results
                
                ptr += read_size
                left -= read_size
                if not find_all and chunk_results: break
            
            return chunk_results

        # Execute in parallel
        # We process regions in parallel
        processed_count = 0
        max_workers = min(32, (os.cpu_count() or 4) * 2)
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_region = {executor.submit(scan_region_chunk, r): r for r in regions}
            
            for future in concurrent.futures.as_completed(future_to_region):
                processed_count += 1
                if progress_cb and total_regions > 0:
                    progress_cb((processed_count / total_regions) * 100)
                    
                try:
                    data = future.result()
                    if data:
                        results.extend(data)
                        if not find_all:
                            # We found at least one, and we only wanted one (if implemented upstream to stop)
                            # But here we just return all found so far
                            pass
                except Exception:
                    pass
                    
        return sorted(list(set(results)))


    def scan_memory(self, val, start, end, type_name, ro=False, align=4, cb=None, progress_cb=None):
        """
        Multi-threaded memory scanner.
        Splits the memory range into chunks and scans them in parallel.
        """
        # Collect all valid memory regions first
        regions = []
        current_address = start
        mbi = MEMORY_BASIC_INFORMATION()
        sz = ctypes.sizeof(mbi)
        
        # Pre-calculate target bytes
        # Pre-calculate target bytes
        if type_name == "String":
            # Handle String type
            try:
                if isinstance(val, str):
                    target = val.encode('utf-8')
                else:
                    target = str(val).encode('utf-8')
            except (AttributeError, UnicodeEncodeError):
                return []
        else:
            # Handle numeric types
            code, _ = DATA_TYPES.get(type_name, ('i', 4))
            try:
                if type_name == "Float":
                    target = struct.pack(code, float(val))
                elif type_name == "Double":
                    target = struct.pack(code, float(val))
                else:
                    target = struct.pack(code, int(val))
            except (ValueError, TypeError, struct.error):
                return []


        while current_address < end:
            if kernel32.VirtualQueryEx(self.process_handle, ctypes.c_void_p(current_address), ctypes.byref(mbi), sz) == 0:
                break
            
            base_addr = mbi.BaseAddress
            if base_addr is None: base_addr = 0
            region_size = mbi.RegionSize
            next_region_addr = base_addr + region_size
            
            scan_start = max(current_address, base_addr)
            scan_end = min(end, next_region_addr)
            eff_sz = scan_end - scan_start
            
            writable = (mbi.Protect & PAGE_READWRITE) or (mbi.Protect & PAGE_WRITECOPY) or (mbi.Protect & PAGE_EXECUTE_READWRITE)
            readable = (mbi.Protect & PAGE_READONLY) or (mbi.Protect & PAGE_EXECUTE_READ)
            should_scan = (mbi.State == MEM_COMMIT) and (writable or (ro and readable))
            
            if should_scan and eff_sz > 0:
                regions.append((scan_start, eff_sz))
                
            current_address = next_region_addr
        
        if not regions:
            if progress_cb: progress_cb(100)
            return []

        # Worker function for threading
        def scan_chunk(start_addr, size):
            found_local = []
            sptr = start_addr
            left = size
            chunk_size = 5 * 1024 * 1024 # 5MB chunks for individual reads
            
            while left > 0:
                csz = min(left, chunk_size)
                buf = ctypes.create_string_buffer(csz)
                rd = ctypes.c_size_t()
                
                if kernel32.ReadProcessMemory(self.process_handle, ctypes.c_void_p(sptr), buf, csz, ctypes.byref(rd)):
                    raw = buf.raw
                    off = 0
                    while True:
                        idx = raw.find(target, off)
                        if idx == -1: break
                        f_addr = sptr + idx
                        if f_addr % align == 0:
                            found_local.append(f_addr)
                        off = idx + 1
                
                sptr += csz
                left -= csz
            return found_local

        # Execute in parallel
        found = []
        total_regions = len(regions)
        processed_count = 0
        
        # Use max workers based on CPU count
        max_workers = min(32, (os.cpu_count() or 4) * 2)
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_region = {executor.submit(scan_chunk, r[0], r[1]): r for r in regions}
            
            for future in concurrent.futures.as_completed(future_to_region):
                processed_count += 1
                if progress_cb and total_regions > 0:
                    progress_cb((processed_count / total_regions) * 100)
                    
                try:
                    data = future.result()
                    if data:
                        found.extend(data)
                        if cb: cb(data) # Partial update callback
                except Exception as e:
                    pass
                    
        return sorted(found)

    def scan_next(self, current, val, type_name):
        """
        Optimized 'Next Scan' using batched memory reading.
        Groups addresses by 4KB pages to reduce ReadProcessMemory syscalls.
        """
        res = []
        is_flt = type_name in ["Float", "Double"]
        is_str = type_name == "String"
        eps = 0.001
        
        target_bytes = b""
        size = 0
        code = 'i'
        
        if is_str:
            target_bytes = val.encode('utf-8') if isinstance(val, str) else str(val).encode('utf-8')
            size = len(target_bytes)
        else:
            code, size = DATA_TYPES.get(type_name, ('i', 4))
        
        # Group addresses by page (4096 bytes)
        pages = defaultdict(list)
        for addr in current:
            page_base = addr & ~0xFFF
            pages[page_base].append(addr)
            
        for page_base, addrs in pages.items():
            # Determine read range for this page
            min_offset = min(a - page_base for a in addrs)
            max_offset = max(a - page_base for a in addrs) + size
            read_size = max_offset - min_offset
            
            buf = ctypes.create_string_buffer(read_size)
            read = ctypes.c_size_t()
            
            if kernel32.ReadProcessMemory(self.process_handle, ctypes.c_void_p(page_base + min_offset), buf, read_size, ctypes.byref(read)):
                raw = buf.raw
                for addr in addrs:
                    offset = (addr - page_base) - min_offset
                    if offset + size <= len(raw):
                        try:
                            if is_str:
                                # Compare raw bytes for string
                                val_at_addr = raw[offset:offset+size]
                                if val_at_addr == target_bytes:
                                    res.append(addr)
                            else:
                                # Extract numeric value
                                v = struct.unpack(code, raw[offset:offset+size])[0]
                                if is_flt:
                                    if abs(v - val) < eps: res.append(addr)
                                elif v == val:
                                    res.append(addr)
                        except struct.error:
                            pass

                            
        return res

    def suspend_process(self): self._thread_op(kernel32.SuspendThread)
    def resume_process(self): self._thread_op(kernel32.ResumeThread)
    
    def _thread_op(self, func):
        if not self.pid: return
        hSnap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
        te = THREADENTRY32(); te.dwSize = ctypes.sizeof(THREADENTRY32)
        if kernel32.Thread32First(hSnap, ctypes.byref(te)):
            while True:
                if te.th32OwnerProcessID == self.pid:
                    hT = kernel32.OpenThread(THREAD_SUSPEND_RESUME, False, te.th32ThreadID)
                    if hT: func(hT); kernel32.CloseHandle(hT)
                if not kernel32.Thread32Next(hSnap, ctypes.byref(te)): break
        kernel32.CloseHandle(hSnap)
