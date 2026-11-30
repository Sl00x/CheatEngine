import threading
import time
from utils.winapi import *

THREAD_ALL_ACCESS = 0x001F03FF

class DebugManager:
    def __init__(self):
        self.pid = None
        self.debugging = False
        self.debug_thread = None
        self.breakpoints = {}  # addr -> (type, length, callback)
        self.threads = []
        self._stop_event = threading.Event()
        
    def start_debugger(self, pid, callback=None):
        """Start debugging a process."""
        if self.debugging:
            return False
            
        self.pid = pid
        self._callback = callback
        self.debugging = True
        self._stop_event.clear()
        
        # Start debug loop in a separate thread because WaitForDebugEvent blocks
        self.debug_thread = threading.Thread(target=self._debug_loop)
        self.debug_thread.daemon = True
        self.debug_thread.start()
        return True
        
    def stop_debugger(self):
        """Stop debugging."""
        if not self.debugging:
            return
            
        self.debugging = False
        self._stop_event.set()
        
        # We need to stop the debug loop.
        # Since WaitForDebugEvent is blocking, we might need to force it or wait for a timeout
        # Ideally, we used DebugActiveProcessStop, but that must be called from the same thread?
        # Actually DebugActiveProcessStop can be called from anywhere.
        
        try:
            kernel32.DebugActiveProcessStop(self.pid)
        except OSError:
            pass
            
    def add_hardware_breakpoint(self, address, bp_type, length, callback=None):
        """
        Add a hardware breakpoint.
        bp_type: 0=Execute, 1=Write, 2=IO, 3=Read/Write
        length: 1, 2, 4 bytes
        """
        self.breakpoints[address] = (bp_type, length, callback)
        self._apply_breakpoints()
        
    def remove_hardware_breakpoint(self, address):
        if address in self.breakpoints:
            del self.breakpoints[address]
            self._apply_breakpoints()
            
    def _debug_loop(self):
        """Main debug loop."""
        if not kernel32.DebugActiveProcess(self.pid):
            if self._callback:
                self._callback("error", f"Failed to attach to PID {self.pid}")
            self.debugging = False
            return
            
        de = DEBUG_EVENT()
        continue_status = DBG_CONTINUE
        
        while self.debugging and not self._stop_event.is_set():
            if kernel32.WaitForDebugEvent(ctypes.byref(de), 100): # 100ms timeout
                
                code = de.dwDebugEventCode
                
                if code == CREATE_PROCESS_DEBUG_EVENT:
                    pass
                elif code == CREATE_THREAD_DEBUG_EVENT:
                    if de.dwThreadId not in self.threads:
                        self.threads.append(de.dwThreadId)
                        # Apply breakpoints to new thread
                        self._set_dr7_for_thread(de.dwThreadId)
                        
                elif code == EXIT_THREAD_DEBUG_EVENT:
                    if de.dwThreadId in self.threads:
                        self.threads.remove(de.dwThreadId)
                        
                elif code == EXCEPTION_DEBUG_EVENT:
                    exc_code = de.u.Exception.ExceptionRecord.ExceptionCode
                    exc_addr = de.u.Exception.ExceptionRecord.ExceptionAddress
                    
                    if exc_code == EXCEPTION_SINGLE_STEP:
                        # Hardware breakpoint hit!
                        self._handle_breakpoint(de.dwThreadId, exc_addr)
                        continue_status = DBG_CONTINUE
                    elif exc_code == EXCEPTION_BREAKPOINT:
                        continue_status = DBG_CONTINUE
                    else:
                        continue_status = DBG_EXCEPTION_NOT_HANDLED
                
                else:
                    continue_status = DBG_CONTINUE
                
                kernel32.ContinueDebugEvent(de.dwProcessId, de.dwThreadId, continue_status)
            else:
                # Timeout, check if we need to stop
                pass
                
    def _apply_breakpoints(self):
        """Apply breakpoints to all known threads."""
        # This is tricky because we need to open each thread and set context
        # We can scan for threads in the process
        self._update_thread_list()
        for tid in self.threads:
            self._set_dr7_for_thread(tid)
            
    def _update_thread_list(self):
        """Refresh list of threads in the process."""
        hSnap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
        te = THREADENTRY32()
        te.dwSize = ctypes.sizeof(THREADENTRY32)
        
        new_threads = []
        if kernel32.Thread32First(hSnap, ctypes.byref(te)):
            while True:
                if te.th32OwnerProcessID == self.pid:
                    new_threads.append(te.th32ThreadID)
                if not kernel32.Thread32Next(hSnap, ctypes.byref(te)):
                    break
        kernel32.CloseHandle(hSnap)
        self.threads = new_threads

    def _set_dr7_for_thread(self, tid):
        """Set debug registers for a specific thread."""
        hThread = kernel32.OpenThread(THREAD_ALL_ACCESS, False, tid)
        if not hThread:
            return
            
        ctx = CONTEXT64()
        ctx.ContextFlags = CONTEXT_DEBUG_REGISTERS
        
        if kernel32.GetThreadContext(hThread, ctypes.byref(ctx)):
            # Clear existing logic
            ctx.Dr0 = 0
            ctx.Dr1 = 0
            ctx.Dr2 = 0
            ctx.Dr3 = 0
            ctx.Dr7 = 0
            
            # Map up to 4 breakpoints
            idx = 0
            for addr, (bp_type, length, _) in self.breakpoints.items():
                if idx == 0: ctx.Dr0 = addr
                elif idx == 1: ctx.Dr1 = addr
                elif idx == 2: ctx.Dr2 = addr
                elif idx == 3: ctx.Dr3 = addr
                else: break
                
                # Set Dr7 bits
                # L0=1, G0=0 (local enable)
                ctx.Dr7 |= (1 << (idx * 2))
                
                # RW/Len fields
                # Bits 16-31: 4 bits per reg (LEN:2, RW:2)
                # Shift = 16 + (idx * 4)
                
                # RW: 00=Exec, 01=Write, 11=RW
                rw_val = bp_type
                
                # Len: 00=1, 01=2, 11=4 (10=8 for x64)
                if length == 1: len_val = 0
                elif length == 2: len_val = 1
                elif length == 4: len_val = 3
                elif length == 8: len_val = 2
                else: len_val = 3
                
                shift = 16 + (idx * 4)
                ctx.Dr7 |= (rw_val << (shift + 0)) # RW is low 2 bits
                ctx.Dr7 |= (len_val << (shift + 2)) # Len is high 2 bits
                
                idx += 1
                
            kernel32.SetThreadContext(hThread, ctypes.byref(ctx))
            
        kernel32.CloseHandle(hThread)
        
    def _handle_breakpoint(self, tid, addr):
        """Handle hardware breakpoint hit."""
        # Get context to find RIP
        hThread = kernel32.OpenThread(THREAD_ALL_ACCESS, False, tid)
        if not hThread:
            return
            
        ctx = CONTEXT64()
        ctx.ContextFlags = CONTEXT_ALL
        
        if kernel32.GetThreadContext(hThread, ctypes.byref(ctx)):
            rip = ctx.Rip
            
            # Notify callback
            # We want to know WHAT instruction triggered it.
            # RIP usually points to the NEXT instruction after the one that caused the exception (for faults/traps)
            # For HW breakpoints on execution (fault), RIP points to the instruction.
            # For HW breakpoints on access (trap), RIP points to the NEXT instruction.
            
            # Since we are doing access/write watch, it's a trap. RIP is after the instruction.
            # We might want to try to disassemble backwards or just report RIP.
            
            # Find which breakpoint was hit
            # We can check Dr6, but for now just report to all relevant callbacks
            
            for bp_addr, (bp_type, length, cb) in self.breakpoints.items():
                if cb:
                    cb(tid, ctx, bp_addr)
                    
        kernel32.CloseHandle(hThread)
