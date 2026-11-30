import ctypes
from ctypes import wintypes
import os
import time
from contextlib import contextmanager

# Constants
PROCESS_ALL_ACCESS = 0x1F0FFF
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04
PAGE_EXECUTE_READWRITE = 0x40

kernel32 = ctypes.windll.kernel32

def inject_dll(pid, dll_path):
    """
    Injects a DLL into the target process.
    """
    if not os.path.exists(dll_path):
        print(f"DLL not found: {dll_path}")
        return False

    print(f"Injecting into PID {pid}...")
    
    # helper for void_p
    def PVOID(x):
        return ctypes.c_void_p(x)

    dll_path_bytes = os.path.abspath(dll_path).encode('ascii')

    kernel32.GetProcAddress.argtypes = [wintypes.HMODULE, wintypes.LPCSTR]
    kernel32.GetProcAddress.restype = wintypes.LPVOID

    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD

    kernel32.VirtualFreeEx.argtypes = [wintypes.HANDLE, wintypes.LPVOID, ctypes.c_size_t, wintypes.DWORD]
    kernel32.VirtualFreeEx.restype = wintypes.BOOL

    # Open Process
    print("Opening Process...")
    try:
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        h_process = kernel32.OpenProcess(PROCESS_ALL_ACCESS, False, pid)
        if not h_process:
            print(f"Failed to open process {pid}. Error: {ctypes.get_last_error()}")
            return False
    except Exception as e:
        print(f"OpenProcess failed: {e}")
        return False

    try:
        # Allocate Memory
        print("Allocating Memory...")
        
        # VirtualAllocEx
        kernel32.VirtualAllocEx.argtypes = [wintypes.HANDLE, wintypes.LPVOID, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
        kernel32.VirtualAllocEx.restype = wintypes.LPVOID # Returns int or None usually
        
        arg_address = kernel32.VirtualAllocEx(h_process, None, len(dll_path_bytes) + 1, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
        
        if not arg_address:
            print(f"Failed to allocate memory. Error: {ctypes.get_last_error()}")
            return False
        
        print(f"Allocated at: {hex(arg_address) if arg_address else 'None'}")

        # Write Process Memory
        print("Writing Memory...")
        
        # Use c_void_p for address arguments explicitly to avoid large int overflow issues
        kernel32.WriteProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.LPCVOID, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
        kernel32.WriteProcessMemory.restype = wintypes.BOOL
        
        written = ctypes.c_size_t(0)
        # Cast arg_address to c_void_p explicitly
        if not kernel32.WriteProcessMemory(h_process, ctypes.c_void_p(arg_address), dll_path_bytes, len(dll_path_bytes), ctypes.byref(written)):
            print(f"Failed to write memory. Error: {ctypes.get_last_error()}")
            return False

        # Get LoadLibraryA
        print("Getting LoadLibraryA...")
        # Get address directly from ctypes kernel32 object
        load_lib_addr = ctypes.cast(kernel32.LoadLibraryA, ctypes.c_void_p).value
        
        if not load_lib_addr:
             print(f"Failed to find LoadLibraryA. Error: {ctypes.get_last_error()}")
             return False
        
        print(f"LoadLibraryA at: {hex(load_lib_addr)}")

        # Create Remote Thread
        print("Creating Remote Thread...")
        
        # CreateRemoteThread
        kernel32.CreateRemoteThread.argtypes = [wintypes.HANDLE, wintypes.LPVOID, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.LPDWORD]
        kernel32.CreateRemoteThread.restype = wintypes.HANDLE
        
        thread_id = wintypes.DWORD(0)
        # Cast addresses to c_void_p
        h_thread = kernel32.CreateRemoteThread(h_process, None, 0, ctypes.c_void_p(load_lib_addr), ctypes.c_void_p(arg_address), 0, ctypes.byref(thread_id))
        
        if not h_thread:
            print(f"Failed to create remote thread. Error: {ctypes.get_last_error()}")
            return False
            
        print("Waiting for thread...")

            
        kernel32.WaitForSingleObject(h_thread, 0xFFFFFFFF)
        
        # Cleanup
        kernel32.VirtualFreeEx(h_process, arg_address, 0, MEM_RELEASE)
        kernel32.CloseHandle(h_thread)
        return True

    finally:
        kernel32.CloseHandle(h_process)


# ---------------------------------------------------------------------------
# Hook IPC pipe helpers (used by the new hook_new.dll mode-aware injector)
# ---------------------------------------------------------------------------

class HookPipe:
    """Bidirectional connection to the hook DLL's named pipe.

    The DLL exposes a duplex named pipe (e.g. ``\\\\.\\pipe\\pyngine_hook``) which
    speaks a simple line-delimited text protocol. This wrapper opens the pipe
    in binary read/write mode and provides blocking helpers.
    """

    def __init__(self, name):
        self.name = name  # e.g. "pyngine_hook" (no leading slashes)
        self._f = None    # opened file handle in 'r+b' mode

    def connect(self, timeout_s=5.0):
        """Try to open the pipe, retrying until ``timeout_s`` elapses.

        Returns True on success, False on timeout.
        """
        path = rf"\\.\pipe\{self.name}"
        deadline = time.time() + timeout_s
        last_err = None
        while time.time() < deadline:
            try:
                # 'r+b' so we can both read replies and write commands.
                # buffering=0 → unbuffered, so flush() isn't strictly required,
                # but we still flush() defensively in write_line().
                self._f = open(path, 'r+b', buffering=0)
                return True
            except OSError as e:
                last_err = e
                time.sleep(0.1)
        if last_err is not None:
            print(f"[HookPipe] connect({self.name}) timed out: {last_err}")
        return False

    def write_line(self, msg):
        """Send a single line (newline appended). Returns True/False."""
        if not self._f:
            return False
        try:
            data = (msg.rstrip('\n') + '\n').encode('utf-8', errors='replace')
            self._f.write(data)
            self._f.flush()
            return True
        except OSError as e:
            print(f"[HookPipe] write failed: {e}")
            return False

    def read_line(self):
        """Blocking read of one line. Returns ``str`` or ``None`` if closed."""
        if not self._f:
            return None
        try:
            line = self._f.readline()
            if not line:
                return None
            return line.decode('utf-8', errors='replace').rstrip('\r\n')
        except OSError as e:
            print(f"[HookPipe] read failed: {e}")
            return None

    def close(self):
        if self._f:
            try:
                self._f.close()
            except OSError:
                pass
            self._f = None

    @property
    def is_open(self):
        return self._f is not None


def open_pipe(name, timeout_s=5.0):
    """Convenience constructor: builds a :class:`HookPipe` and connects.

    Returns the connected ``HookPipe`` on success, ``None`` on timeout.
    """
    p = HookPipe(name)
    if p.connect(timeout_s):
        return p
    return None

