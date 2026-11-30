import struct
import ctypes
from collections import defaultdict
import time
import os
import concurrent.futures
import bisect

from core.memory_manager import MemoryManager
from utils.winapi import (
    kernel32, MEM_COMMIT, PAGE_READONLY, PAGE_READWRITE, PAGE_WRITECOPY,
    PAGE_EXECUTE_READ, PAGE_EXECUTE_READWRITE, MEMORY_BASIC_INFORMATION
)

class PointerScanner:
    # --- Smart defaults (exposed for the Advanced expander in the UI) ---
    SMART_MAX_LEVEL = 4
    SMART_MAX_OFFSET = 2048
    SMART_INCLUDE_DLLS = False
    SMART_THREADS = 8

    # Safety net for BFS queue growth
    QUEUE_TRUNCATE_LIMIT = 50000

    def __init__(self, memory_manager):
        self.mem_mgr = memory_manager
        self.stop_scan = False

        # Snapshot cache: rebuilding the snapshot is the slowest step, so we
        # cache it keyed on (process_handle, frozenset(modules.keys())). The
        # key changes when the process is re-attached or the module set shifts.
        self._snapshot_cache = None
        self._snapshot_key = None

    # ------------------------------------------------------------------
    # Snapshot cache helpers
    # ------------------------------------------------------------------
    def invalidate_snapshot(self) -> None:
        """Clear the cached pointer snapshot. Call when the process changes."""
        self._snapshot_cache = None
        self._snapshot_key = None

    def _current_snapshot_key(self):
        try:
            mods_key = frozenset(self.mem_mgr.modules.keys()) if self.mem_mgr.modules else frozenset()
        except AttributeError:
            mods_key = frozenset()
        return (self.mem_mgr.process_handle, mods_key)

    # ------------------------------------------------------------------
    # Main-exe detection
    # ------------------------------------------------------------------
    def _detect_main_exe(self):
        """
        Returns the lowercase module name of the main executable, or None
        if it can't be determined.
        Strategy:
          1) mem_mgr.process_name if exposed
          2) first module in mem_mgr.modules whose name ends with '.exe'
          3) None (caller should fall back to all modules)
        """
        # 1) explicit attribute (future-proofing)
        name = getattr(self.mem_mgr, "process_name", None)
        if name:
            return str(name).lower()

        # 2) heuristic on modules dict (Module32First lists the EXE as a module)
        try:
            mods = self.mem_mgr.modules or {}
        except AttributeError:
            mods = {}
        exe_candidates = [n for n in mods.keys() if n.lower().endswith(".exe")]
        if len(exe_candidates) == 1:
            return exe_candidates[0].lower()
        if len(exe_candidates) > 1:
            # Multiple .exe modules (rare — usually only the main exe). Pick
            # the first deterministically; callers can override with
            # include_dlls=True if they need broader bases.
            return sorted(exe_candidates)[0].lower()

        # 3) TODO: expose MemoryManager.process_name (e.g. via attach_to_process)
        # so we can avoid this heuristic. For now caller falls back to all modules.
        return None

    def _build_valid_bases(self, include_dlls):
        """
        Build the list of (mod_base, mod_end, mod_name) ranges considered
        'static' base candidates for the BFS terminator.
        """
        try:
            modules = self.mem_mgr.modules or {}
        except AttributeError:
            modules = {}

        if include_dlls or not modules:
            return [(base, base + size, name) for name, (base, size) in modules.items()]

        main_exe = self._detect_main_exe()
        if main_exe is None:
            # TODO: no way to identify main exe — fall back to all modules so
            # we still produce results. Paths through DLLs may break on restart.
            return [(base, base + size, name) for name, (base, size) in modules.items()]

        if main_exe in modules:
            base, size = modules[main_exe]
            return [(base, base + size, main_exe)]

        # Case-insensitive fallback lookup
        for name, (base, size) in modules.items():
            if name.lower() == main_exe:
                return [(base, base + size, name)]

        # Couldn't resolve — fall back to all modules
        return [(base, base + size, name) for name, (base, size) in modules.items()]

    # ------------------------------------------------------------------
    # Memory region enumeration + snapshot
    # ------------------------------------------------------------------
    def get_memory_regions(self):
        """Yields (start, size) for all readable committed regions."""
        if not self.mem_mgr.process_handle: return []

        current_address = 0
        end_address = 0x7FFFFFFF # 32-bit limit approx, or need 64 logic

        # Check architecture
        # For now assuming 64-bit primarily or consistent with memory_manager
        end_address = 0x7FFFFFFFFFFFFFFF

        mbi = MEMORY_BASIC_INFORMATION()
        sz = ctypes.sizeof(mbi)

        regions = []

        while current_address < end_address:
            if kernel32.VirtualQueryEx(self.mem_mgr.process_handle, ctypes.c_void_p(current_address), ctypes.byref(mbi), sz) == 0:
                break

            base = mbi.BaseAddress or 0
            size = mbi.RegionSize

            readable = (mbi.State == MEM_COMMIT) and \
                       (mbi.Protect & (PAGE_READONLY | PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE))

            if readable and size > 0:
                regions.append((base, size))

            current_address = base + size

        return regions

    def create_snapshot(self, progress_cb=None):
        """
        Dumps all potential pointers from memory.
        Returns a sorted list of (value, address) tuples for binary search.
        Meaning: address 'address' holds value 'value'.

        Uses a process-keyed cache so repeated scans (and the rescan UI) don't
        pay the snapshot cost twice in a row.
        """
        key = self._current_snapshot_key()
        if self._snapshot_cache is not None and self._snapshot_key == key:
            print(f"[PointerScanner] Snapshot cache hit ({len(self._snapshot_cache)} pointers)")
            if progress_cb:
                progress_cb({"status": "Using cached pointer snapshot.", "pct": 1})
            return self._snapshot_cache

        print("[PointerScanner] Snapshot cache miss — rebuilding")
        regions = self.get_memory_regions()
        pointer_map = [] # List of (value, ptr_address)

        total_size = sum(r[1] for r in regions)
        processed = 0

        # Determine strict pointer alignment
        align = 4 # 32-bit targets
        is_64bit = True # Check logic later, defaulting to 8-byte pointers for modern games

        scan_fmt = 'Q' if is_64bit else 'I'
        ptr_size = 8 if is_64bit else 4

        # Helper to scan a chunk
        def scan_region(base, size):
            local_map = []
            chunk_size = 10 * 1024 * 1024
            ptr = base
            left = size

            while left > 0 and not self.stop_scan:
                read_sz = min(left, chunk_size)
                buf = ctypes.create_string_buffer(read_sz)
                bytes_read = ctypes.c_size_t()

                if kernel32.ReadProcessMemory(self.mem_mgr.process_handle, ctypes.c_void_p(ptr), buf, read_sz, ctypes.byref(bytes_read)):
                    raw = buf.raw
                    # Efficient unpacking?
                    # Using struct.iter_unpack is fast in Py3.
                    try:
                        count = len(raw) // ptr_size
                        # Convert to list of values
                        if count > 0:
                            values = struct.unpack(f"{count}{scan_fmt}", raw[:count*ptr_size])
                            # Filter valid pointers (must point to valid memory)
                            # This detailed filtering is expensive, maybe just store all?
                            # Optimization: only store if value is in a Memory Region range?
                            # For pure speed in Python, maybe just store all and filter later.

                            for i, val in enumerate(values):
                                # Basic sanity check for pointer: > 0x10000 and < 0x7FFF...
                                if 0x10000 < val < 0x7FFFFFFFFFFF:
                                    local_map.append((val, ptr + i * ptr_size))
                    except (struct.error, OSError):
                        pass

                ptr += read_sz
                left -= read_sz
            return local_map

        # Parallel Scan
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
            futures = []
            for base, size in regions:
                futures.append(executor.submit(scan_region, base, size))

            for f in concurrent.futures.as_completed(futures):
                if self.stop_scan: break
                res = f.result()
                if res:
                    pointer_map.extend(res)

                # Rough progress (not exact due to chunking inside function)
                # Rough progress (not exact due to chunking inside function)
                if progress_cb: progress_cb({"status": "Snapshotting memory...", "pct": 1})

        # Cancel pending if stopped
        if self.stop_scan:
            executor.shutdown(wait=False)
            return []

        # Sort by Value (Destination) to allow finding "Who points to X?"
        # Sort format: (Value, Address)
        pointer_map.sort(key=lambda x: x[0])

        # Cache the freshly built snapshot
        self._snapshot_cache = pointer_map
        self._snapshot_key = key

        return pointer_map

    # ------------------------------------------------------------------
    # Core BFS scan (shared engine)
    # ------------------------------------------------------------------
    def _scan_engine(self, target_addr, max_level, max_offset, include_dlls, progress_cb):
        """
        Shared BFS engine used by both find_pointer_paths_smart and the
        backward-compat find_pointer_paths. Returns (paths, truncated, snap_size).
        """
        self.stop_scan = False

        print(f"Snapshotting memory for target {hex(target_addr)}...")
        snap = self.create_snapshot(progress_cb)
        print(f"Snapshot done. Found {len(snap)} potential pointers.")

        # Refresh modules if empty so _build_valid_bases has something to work with
        try:
            if not self.mem_mgr.modules:
                # Touch get_module_info to force the modules dict to populate.
                self.mem_mgr.get_module_info("kernel32.dll")
        except AttributeError:
            pass

        valid_bases = self._build_valid_bases(include_dlls)
        found_paths = []  # List of {module, base_offset, offsets}

        # BFS Search — search backwards: who points to current target (within offset)?
        queue = [(target_addr, [])]
        visited = set([target_addr])

        truncated = False
        truncated_notified = False
        snap_len = len(snap)

        level = 0
        while level < max_level and queue and not self.stop_scan:
            print(f"Scanning Level {level+1}, Queue size: {len(queue)}")

            if progress_cb:
                progress_cb({
                    "pct": (level / max_level) * 100,
                    "status": f"Scanning Level {level+1}...",
                    "level": f"{level+1}/{max_level}",
                    "queue": len(queue),
                    "found": len(found_paths),
                    "pointers": snap_len
                })

            next_queue = []
            batch_size = 1000

            for i, (target_val, offsets) in enumerate(queue):
                if i % batch_size == 0:
                    if self.stop_scan: break
                    if progress_cb:
                        progress_cb({
                            "pct": ((level + (i / len(queue))) / max_level) * 100,
                            "queue": len(queue) - i
                        })

                # *Ptr + Offset = target_val  =>  *Ptr = target_val - Offset
                # Pointer value must be in [target_val - max_offset, target_val]
                min_val = target_val - max_offset
                max_val = target_val

                start_idx = bisect.bisect_left(snap, (min_val, 0))
                end_idx = bisect.bisect_right(snap, (max_val, 0xFFFFFFFFFFFFFFFF))

                for k in range(start_idx, end_idx):
                    val, ptr_addr = snap[k]
                    offset = target_val - val

                    if 0 <= offset <= max_offset:
                        new_chain = [offset] + offsets

                        # Check if ptr_addr is in a static base
                        is_static = False
                        for mod_base, mod_end, mod_name in valid_bases:
                            if mod_base <= ptr_addr < mod_end:
                                rel_base = ptr_addr - mod_base
                                found_paths.append({
                                    "module": mod_name,
                                    "base_offset": rel_base,
                                    "offsets": new_chain
                                })
                                is_static = True
                                break

                        if not is_static and ptr_addr not in visited:
                            visited.add(ptr_addr)
                            next_queue.append((ptr_addr, new_chain))

            # Safety-net truncation. Surface the fact via flag + progress_cb so
            # the UI can warn the user that results may be incomplete.
            if len(next_queue) > self.QUEUE_TRUNCATE_LIMIT:
                print(f"Warning: truncating queue from {len(next_queue)} to {self.QUEUE_TRUNCATE_LIMIT}.")
                next_queue = next_queue[:self.QUEUE_TRUNCATE_LIMIT]
                truncated = True
                if progress_cb and not truncated_notified:
                    progress_cb({
                        "status": f"Queue truncated to {self.QUEUE_TRUNCATE_LIMIT} — results may be incomplete"
                    })
                    truncated_notified = True

            queue = next_queue
            level += 1

        if progress_cb:
            progress_cb({"pct": 100, "status": "Done."})

        return found_paths, truncated, snap_len

    # ------------------------------------------------------------------
    # New smart API
    # ------------------------------------------------------------------
    def find_pointer_paths_smart(
        self,
        target_addr: int,
        progress_cb=None,
        include_dlls: bool = False,
    ) -> dict:
        """
        Smart pointer scan with tuned defaults and metadata.

        Returns:
            {
                "paths":         [ {"module": str, "base_offset": int, "offsets": [int, ...]}, ... ],
                "truncated":     bool,   # True if the BFS queue was capped
                "snapshot_size": int,    # pointers in the snapshot
                "level_used":    int,
                "offset_used":   int,
            }

        Defaults: level=4, offset=2048, main exe only (include_dlls=False).
        """
        # If the process_handle changed since we cached, drop the snapshot.
        cur_handle = getattr(self.mem_mgr, "process_handle", None)
        if self._snapshot_key is not None and self._snapshot_key[0] != cur_handle:
            self.invalidate_snapshot()

        level = self.SMART_MAX_LEVEL
        offset = self.SMART_MAX_OFFSET

        paths, truncated, snap_size = self._scan_engine(
            target_addr,
            max_level=level,
            max_offset=offset,
            include_dlls=include_dlls,
            progress_cb=progress_cb,
        )

        return {
            "paths": paths,
            "truncated": truncated,
            "snapshot_size": snap_size,
            "level_used": level,
            "offset_used": offset,
        }

    def resolve_chain(
        self,
        module: str,
        base_offset: int,
        offsets: list,
        value_type: str = "Int32",
    ):
        """
        Walk a pointer chain to its current final address + value.

        Returns (final_address, value). Both None if the chain breaks at any
        step (module not loaded, read fails, etc.). Never raises.
        """
        try:
            info = self.mem_mgr.get_module_info(module)
            if not info:
                return (None, None)
            base, _size = info
            if not base:
                return (None, None)

            current = base + base_offset

            # All offsets except the last are dereferences.
            # The last offset is *added* to the final pointer value.
            if not offsets:
                final_addr = current
            else:
                for off in offsets[:-1]:
                    ptr_val = self.mem_mgr.read_data(current, "Int64")
                    if ptr_val is None:
                        return (None, None)
                    current = ptr_val + off
                # Final dereference + addition
                ptr_val = self.mem_mgr.read_data(current, "Int64")
                if ptr_val is None:
                    return (None, None)
                final_addr = ptr_val + offsets[-1]

            value = self.mem_mgr.read_data(final_addr, value_type)
            return (final_addr, value)
        except (OSError, struct.error, TypeError):
            return (None, None)

    # ------------------------------------------------------------------
    # Backward-compatible API
    # ------------------------------------------------------------------
    def find_pointer_paths(self, target_addr, max_level=5, max_offset=4096, progress_cb=None):
        """
        Backward-compat shim. Returns the bare paths list (no metadata).
        Internally routes through the shared scan engine so it still benefits
        from snapshot caching. Default behavior unchanged: include_dlls=True.
        """
        paths, _truncated, _snap_size = self._scan_engine(
            target_addr,
            max_level=max_level,
            max_offset=max_offset,
            include_dlls=True,
            progress_cb=progress_cb,
        )
        return paths

    def rescan(self, saved_paths, new_target_addr):
        """
        Validates existing paths against the new target address.
        saved_paths: List of dicts checks
        """
        valid_paths = []

        # Refresh modules just in case (bases might shift if ASLR, but relative should stay?)
        # Actually usually relative offset stays same.

        for path in saved_paths:
            mod_name = path["module"]
            rel_base = path["base_offset"]
            offsets = path["offsets"]

            try:
                # Get current module base
                base, _ = self.mem_mgr.get_module_info(mod_name)
                if not base: continue

                # Traverse
                current_addr = base + rel_base

                # Read pointer at current_addr
                # Assuming 64-bit for now as in snapshot
                ptr_val = self.mem_mgr.read_data(current_addr, "Int64")
                if ptr_val is None: continue

                pointer_ok = True
                for i, off in enumerate(offsets):
                    # Last offset is just addition, previous ones are pointer derefs
                    if i == len(offsets) - 1:
                        final_addr = ptr_val + off
                        if final_addr == new_target_addr:
                             pass # Match!
                        else:
                            pointer_ok = False
                    else:
                        # Dereference
                        next_addr = ptr_val + off
                        ptr_val = self.mem_mgr.read_data(next_addr, "Int64")
                        if ptr_val is None:
                            pointer_ok = False
                            break

                if pointer_ok:
                    valid_paths.append(path)

            except (OSError, struct.error, AttributeError, KeyError):
                # Path likely broken — module unloaded or memory unreadable
                pass

        return valid_paths
