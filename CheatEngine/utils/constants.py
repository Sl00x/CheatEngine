
VK_MAP = {
    "ALT": 0x12, "INSERT": 0x2D, "F1": 0x70, "F2": 0x71, "F3": 0x72,
    "HOME": 0x24, "END": 0x23, "UP": 0x26, "DOWN": 0x28,
    "ENTER": 0x0D, "SPACE": 0x20, "SHIFT": 0x10, "CTRL": 0x11,
    "BACKSPACE": 0x08
}

DATA_TYPES = {
    "Byte": ('B', 1), "2 Bytes": ('h', 2), "4 Bytes": ('i', 4),
    "8 Bytes": ('Q', 8), "Float": ('f', 4), "Double": ('d', 8),
    # Aliases used by the pointer scanner / variable manager. Int64 maps to the
    # unsigned 8-byte code so pointer reads stay non-negative (a signed 'q'
    # would show large pointers as negative and truncation used to read them
    # as a 4-byte int).
    "Int32": ('i', 4), "UInt32": ('I', 4),
    "Int64": ('Q', 8), "UInt64": ('Q', 8),
}

APP_ICON_B64 = """
iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAABmJLR0QA/wD/AP+gvaeTAAAACXBI
WXMAAAsTAAALEwEAmpwYAAAAB3RJTUUH5gIbBRIz02uQygAAAB1pVFh0Q29tbWVudAAAAAAAQ3Jl
YXRlZCB3aXRoIEdJTVBkLmUHAAAAqUlEQVQ4y5VTQQ6AIAxbR/Ti/3/ciwdP4mEEZVnMzJg0LaV9
bSgA+KqO7wIAqGoS2+q+BNDuR53Z+6BvF6w5a5HacU5W94M/M4hEElzJioDEC/6iZFRjBKy81OAG
Uf4E2e46A3JjK/cCDmC1M5Gq6Q0w5iFC1RshcCK7MGIuR7kXSI2t3As4gD8faTxiXor/O8AsQ+x6
L2L+WzDXh5lLF78Ff4GTJ01mXnwB+m452XwT1ycAAAAASUVORK5CYII=
"""

# Compiler Path (MinGW)
import os
import shutil

def _find_compiler():
    """Attempts to find the g++ compiler in various locations."""
    # 1. Check System PATH
    if shutil.which("g++"):
        return "g++"
    
    # 2. Check local 'mingw64' folder (Portable distribution)
    # Assumes 'mingw64' is in the same directory as the script or app root
    local_mingw = os.path.abspath("mingw64/bin/g++.exe")
    if os.path.exists(local_mingw):
        return local_mingw

    # 3. Check Known WinGet Path (Fallback for specific dev machine)
    winget_path = r"C:\Users\alexu\AppData\Local\Microsoft\WinGet\Packages\BrechtSanders.WinLibs.MCF.UCRT_Microsoft.Winget.Source_8wekyb3d8bbwe\mingw64\bin\g++.exe"
    if os.path.exists(winget_path):
        return winget_path
        
    return "g++" # Default

GPP_PATH = _find_compiler()

