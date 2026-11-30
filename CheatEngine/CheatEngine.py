import tkinter as tk
from ui.app import CheatToolApp
from pages.process_attachment import ProcessAttachmentPage
from pages.memory_scanner import MemoryScannerPage
from pages.pointer_scan import PointerScanPage
from pages.hook_injector import HookInjectorPage
from pages.script_editor import ScriptEditorPage
from pages.debugger import DebuggerPage
from pages.variable_manager import VariableManagerPage

if __name__ == "__main__":
    root = tk.Tk()
    
    app = CheatToolApp(root, borderless=True)
    
    # Add pages
    app.add_page(ProcessAttachmentPage, "Process List", "💻")
    app.add_page(MemoryScannerPage, "Memory Scanner", "🔍")
    app.add_page(PointerScanPage, "Pointer Scan", "🔗")
    app.add_page(DebuggerPage, "Debugger", "🔧")
    app.add_page(VariableManagerPage, "Variables", "🏷️")
    app.add_page(HookInjectorPage, "Hook Injector", "⚙️")
    app.add_page(ScriptEditorPage, "Script Editor", "📝")
    
    root.mainloop()
