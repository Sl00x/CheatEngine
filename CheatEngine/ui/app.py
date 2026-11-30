import tkinter as tk
from tkinter import ttk

from core.memory_manager import MemoryManager
from ui.themes.windows11 import Windows11Theme
from ui.widgets.navigation import ModernNavigation
from ui.widgets.window_frame import BorderlessWindow
from ui.widgets.window_effects import apply_glassmorphism
from utils.constants import APP_ICON_B64


class CheatToolApp:
    """
    Main application shell with Windows 11 theming, 
    borderless window, and sidebar navigation.
    """
    
    def __init__(self, root, use_external_theme=False, use_sidebar=True, borderless=True):
        self.root = root
        self.theme = None
        self.effects = None
        self.use_sidebar = use_sidebar
        self.borderless = borderless
        self.window_frame = None
        
        # Apply Windows 11 Dark Theme first
        if not use_external_theme:
            self.theme = Windows11Theme(self.root, dark_mode=True)
            self.theme.apply()
        
        p = self.theme.palette if self.theme else None
        bg = p.bg_solid if p else "#202020"
        accent = p.accent if p else "#60cdff"
        
        # Setup window
        if borderless:
            # Borderless window with custom title bar
            self.window_frame = BorderlessWindow(
                root,
                title="Python Cheat Engine - Pro Edition",
                icon="🎮",
                bg_color=bg,
                accent_color=accent,
                min_width=900,
                min_height=600
            )
            # Content goes into the borderless window's content frame
            self.app_container = self.window_frame.get_content_frame()
        else:
            # Standard window
            root.title("Python Cheat Engine - Pro Edition")
            root.geometry("1200x800")
            root.minsize(900, 600)
            self.app_container = root
            
            # Apply window effects
            if not use_external_theme:
                self.effects = apply_glassmorphism(root, bg_color=bg)
        
        # Set initial geometry (for borderless)
        if borderless:
            # Center on screen
            screen_w = root.winfo_screenwidth()
            screen_h = root.winfo_screenheight()
            win_w, win_h = 1200, 800
            x = (screen_w - win_w) // 2
            y = (screen_h - win_h) // 2
            root.geometry(f"{win_w}x{win_h}+{x}+{y}")
        
        self.mem = MemoryManager()
        
        # App icon
        try:
            self.icon_img = tk.PhotoImage(data=APP_ICON_B64)
        except tk.TclError:
            self.icon_img = None
        
        # Create main layout
        self._create_layout()
        
        self.pages = {}
        self._page_configs = []
        self._current_page = None

    def _create_layout(self):
        """Create the main application layout."""
        p = self.theme.palette if self.theme else None
        bg = p.bg_solid if p else "#202020"
        
        if self.use_sidebar:
            # Windows 11 style with sidebar navigation
            self.main_frame = tk.Frame(self.app_container, bg=bg)
            self.main_frame.pack(fill="both", expand=True)
            
            # Sidebar navigation
            self.nav = ModernNavigation(
                self.main_frame,
                width=260,
                on_select=self._on_nav_select,
                bg_color=bg,
                item_bg=bg,
                item_hover=p.bg_card_hover if p else "#2a2a2a",
                item_selected=p.bg_card if p else "#2d2d2d",
                accent_color=p.accent if p else "#60cdff"
            )
            self.nav.pack(side="left", fill="y")
            
            # Separator line
            sep = tk.Frame(self.main_frame, bg=p.border_subtle if p else "#3d3d3d", width=1)
            sep.pack(side="left", fill="y")
            
            # Content area
            self.content_frame = tk.Frame(self.main_frame, bg=bg)
            self.content_frame.pack(side="left", fill="both", expand=True)
            
            self.nb = None
        else:
            # Traditional notebook mode
            self.main_frame = ttk.Frame(self.app_container)
            self.main_frame.pack(fill="both", expand=True)
            
            self.nb = ttk.Notebook(self.main_frame)
            self.nb.pack(fill="both", expand=True)
            
            self.nav = None
            self.content_frame = None

    def add_page(self, PageClass, title, icon=""):
        """Add a page to the application."""
        if self.use_sidebar:
            # Create page in content frame
            page = PageClass(self.content_frame, self)
            page_id = title.lower().replace(" ", "_")
            
            self.pages[page_id] = page
            self._page_configs.append({
                'id': page_id,
                'title': title,
                'icon': icon,
                'page': page
            })
            
            # Add to navigation
            self.nav.add_item(page_id, title, icon)
            
            # Auto-select first page
            if len(self.pages) == 1:
                self.select_page(page_id)
        else:
            # Traditional notebook mode
            page = PageClass(self.nb, self)
            self.nb.add(page, text=f" {icon} {title}" if icon else title)
            self.pages[title] = page
    
    def _on_nav_select(self, page_id: str):
        """Handle navigation selection - called by nav widget."""
        self._show_page(page_id)
    
    def _show_page(self, page_id: str):
        """Show a specific page."""
        if page_id not in self.pages:
            return
        
        # Hide current
        if self._current_page:
            self._current_page.pack_forget()
        
        # Show new
        self._current_page = self.pages[page_id]
        self._current_page.pack(fill="both", expand=True)
    
    def select_page(self, page_id: str):
        """Public method to select a page (updates nav too)."""
        self._show_page(page_id)
        if self.nav:
            self.nav.select(page_id)

    def _find_page_by_class(self, page_cls):
        """Find a registered page instance by its class. Returns (page_id, page) or (None, None)."""
        for page_id, page in self.pages.items():
            if isinstance(page, page_cls):
                return page_id, page
        return None, None

    def start_pointer_scan(
        self,
        address: int,
        value_type=None,
        current_value: object = None,
    ) -> None:
        """
        Switch to the Pointer Scan page and begin the guided wizard.
        Falls back to prefilling addr_entry if begin_wizard isn't available.
        """
        # Lazy import to avoid circular dependency
        from pages.pointer_scan import PointerScanPage

        page_id, page = self._find_page_by_class(PointerScanPage)
        if page is None:
            print("[app] start_pointer_scan called but PointerScanPage not registered")
            return

        # Switch to the page using the canonical nav-driven mechanism
        self.select_page(page_id)

        # Prefer the guided wizard if available
        if hasattr(page, "begin_wizard"):
            page.begin_wizard(address, value_type, current_value)
            return

        # Fallback: prefill the address entry so the existing UI works
        if hasattr(page, "addr_entry"):
            page.addr_entry.delete(0, "end")
            page.addr_entry.insert(0, hex(address))

    def add_pointer_to_variables(
        self,
        name: str,
        module: str,
        base_offset: int,
        offsets: list,
        value_type: str = "Int32",
    ) -> None:
        """
        Hand the pointer path to the Variable Manager page.
        Silently no-ops if the page or method isn't available.
        """
        # Lazy import to avoid circular dependency
        from pages.variable_manager import VariableManagerPage

        page_id, page = self._find_page_by_class(VariableManagerPage)
        if page is None:
            print("[app] add_pointer_to_variables called but VariableManagerPage not registered")
            return

        if not hasattr(page, "add_pointer_variable"):
            print("[app] add_pointer_to_variables called but VariableManagerPage has no add_pointer_variable method")
            return

        page.add_pointer_variable(name, module, base_offset, offsets, value_type)

    def get_theme_colors(self):
        """Get theme colors for custom widgets."""
        if self.theme:
            return self.theme.get_widget_colors()
        return {}
    
    def set_title(self, title: str):
        """Set window title."""
        if self.window_frame:
            self.window_frame.set_title(title)
        else:
            self.root.title(title)
