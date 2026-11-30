"""
ModernNavigation - Windows 11 Settings style sidebar navigation.
Features vertical tabs with icons, accent indicator, and hover effects.
"""

import tkinter as tk
from typing import Callable, List, Tuple, Optional
from ui.widgets.base import draw_rounded_rect


class NavItem:
    """Represents a single navigation item."""
    def __init__(self, id: str, text: str, icon: str = "", page = None):
        self.id = id
        self.text = text
        self.icon = icon  # Emoji or text character
        self.page = page  # Associated page widget


class ModernNavigation(tk.Frame):
    """
    Windows 11 Settings style sidebar navigation.
    
    Usage:
        nav = ModernNavigation(parent, on_select=switch_page)
        nav.add_item("home", "Accueil", "🏠")
        nav.add_item("settings", "Paramètres", "⚙️")
        nav.select("home")
    """
    
    def __init__(self, parent,
                 width: int = 280,
                 item_height: int = 40,
                 on_select: Callable[[str], None] = None,
                 # Colors
                 bg_color: str = "#202020",
                 item_bg: str = "#202020",
                 item_hover: str = "#2a2a2a",
                 item_selected: str = "#2d2d2d",
                 text_color: str = "#ffffff",
                 text_muted: str = "#9d9d9d",
                 accent_color: str = "#60cdff",
                 # Font
                 font: tuple = ("Segoe UI", 11),
                 icon_font: tuple = ("Segoe UI", 14),
                 **kwargs):
        
        super().__init__(parent, bg=bg_color, width=width, **kwargs)
        
        self.width_val = width
        self.item_height = item_height
        self.on_select = on_select
        
        # Colors
        self.bg_color = bg_color
        self.item_bg = item_bg
        self.item_hover = item_hover
        self.item_selected = item_selected
        self.text_color = text_color
        self.text_muted = text_muted
        self.accent_color = accent_color
        
        # Fonts
        self.font = font
        self.icon_font = icon_font
        
        # Items
        self._items: List[NavItem] = []
        self._item_widgets: dict = {}
        self._selected_id: Optional[str] = None
        
        # Container for items
        self.container = tk.Frame(self, bg=bg_color)
        self.container.pack(fill="both", expand=True, pady=8)
        
        # Prevent width shrinking
        self.pack_propagate(False)
    
    def add_item(self, id: str, text: str, icon: str = "", page = None):
        """Add a navigation item."""
        item = NavItem(id, text, icon, page)
        self._items.append(item)
        self._create_item_widget(item)
        return item
    
    def add_separator(self, height: int = 16):
        """Add a visual separator."""
        sep = tk.Frame(self.container, bg=self.bg_color, height=height)
        sep.pack(fill="x")
    
    def add_header(self, text: str):
        """Add a section header."""
        header = tk.Label(
            self.container,
            text=text.upper(),
            font=("Segoe UI", 9, "bold"),
            fg=self.text_muted,
            bg=self.bg_color,
            anchor="w",
            padx=16
        )
        header.pack(fill="x", pady=(16, 8))
    
    def _create_item_widget(self, item: NavItem):
        """Create the widget for a nav item."""
        # Main frame for the item
        frame = tk.Frame(
            self.container,
            bg=self.item_bg,
            height=self.item_height,
            cursor="hand2"
        )
        frame.pack(fill="x", padx=8, pady=2)
        frame.pack_propagate(False)
        
        # Canvas for custom drawing (accent bar)
        canvas = tk.Canvas(
            frame,
            width=self.width_val - 16,
            height=self.item_height,
            bg=self.item_bg,
            highlightthickness=0,
            bd=0
        )
        canvas.pack(fill="both", expand=True)
        
        # Draw icon
        icon_x = 20
        if item.icon:
            canvas.create_text(
                icon_x, self.item_height // 2,
                text=item.icon,
                font=self.icon_font,
                fill=self.text_color,
                anchor="w",
                tags="icon"
            )
        
        # Draw text
        text_x = 50 if item.icon else 20
        canvas.create_text(
            text_x, self.item_height // 2,
            text=item.text,
            font=self.font,
            fill=self.text_color,
            anchor="w",
            tags="text"
        )
        
        # Store reference
        self._item_widgets[item.id] = {
            'frame': frame,
            'canvas': canvas,
            'item': item
        }
        
        # Bind events
        canvas.bind('<Enter>', lambda e, i=item.id: self._on_hover(i, True))
        canvas.bind('<Leave>', lambda e, i=item.id: self._on_hover(i, False))
        canvas.bind('<Button-1>', lambda e, i=item.id: self.select(i))
    
    def _on_hover(self, item_id: str, hovering: bool):
        """Handle hover state."""
        if item_id not in self._item_widgets:
            return
        
        widget = self._item_widgets[item_id]
        canvas = widget['canvas']
        frame = widget['frame']
        
        if item_id == self._selected_id:
            # Selected items don't change on hover
            return
        
        bg = self.item_hover if hovering else self.item_bg
        canvas.configure(bg=bg)
        frame.configure(bg=bg)
    
    def select(self, item_id: str):
        """Select a navigation item."""
        if item_id not in self._item_widgets:
            return
        
        # Deselect previous
        if self._selected_id and self._selected_id in self._item_widgets:
            self._update_item_style(self._selected_id, selected=False)
        
        # Select new
        self._selected_id = item_id
        self._update_item_style(item_id, selected=True)
        
        # Callback
        if self.on_select:
            self.on_select(item_id)
    
    def _update_item_style(self, item_id: str, selected: bool):
        """Update the visual style of an item."""
        if item_id not in self._item_widgets:
            return
        
        widget = self._item_widgets[item_id]
        canvas = widget['canvas']
        frame = widget['frame']
        
        # Delete old accent bar
        canvas.delete('accent')
        
        if selected:
            bg = self.item_selected
            
            # Draw accent bar on the left
            bar_width = 3
            bar_height = self.item_height - 16
            bar_y = (self.item_height - bar_height) // 2
            
            draw_rounded_rect(
                canvas,
                4, bar_y,
                4 + bar_width, bar_y + bar_height,
                radius=2,
                fill=self.accent_color,
                outline='',
                tags='accent'
            )
            
            # Update text color to primary
            canvas.itemconfigure('text', fill=self.text_color)
            canvas.itemconfigure('icon', fill=self.accent_color)
        else:
            bg = self.item_bg
            canvas.itemconfigure('text', fill=self.text_muted)
            canvas.itemconfigure('icon', fill=self.text_muted)
        
        canvas.configure(bg=bg)
        frame.configure(bg=bg)
    
    def get_selected(self) -> Optional[str]:
        """Get the currently selected item ID."""
        return self._selected_id
    
    def get_item(self, item_id: str) -> Optional[NavItem]:
        """Get an item by ID."""
        if item_id in self._item_widgets:
            return self._item_widgets[item_id]['item']
        return None


class ModernTabView(tk.Frame):
    """
    A complete tab view with sidebar navigation and content area.
    Combines ModernNavigation with a content switcher.
    
    Usage:
        tabs = ModernTabView(parent)
        tabs.add_tab("home", "Accueil", "🏠", HomeFrame)
        tabs.add_tab("settings", "Paramètres", "⚙️", SettingsFrame)
        tabs.pack(fill="both", expand=True)
    """
    
    def __init__(self, parent,
                 nav_width: int = 280,
                 bg_color: str = "#202020",
                 content_bg: str = "#202020",
                 **kwargs):
        
        super().__init__(parent, bg=bg_color, **kwargs)
        
        self.nav_width = nav_width
        self.bg_color = bg_color
        self.content_bg = content_bg
        
        self._pages = {}
        self._current_page = None
        
        # Navigation sidebar
        self.nav = ModernNavigation(
            self,
            width=nav_width,
            on_select=self._on_nav_select,
            bg_color=bg_color
        )
        self.nav.pack(side="left", fill="y")
        
        # Content area
        self.content = tk.Frame(self, bg=content_bg)
        self.content.pack(side="left", fill="both", expand=True)
    
    def add_tab(self, id: str, text: str, icon: str = "", page_class = None, **page_kwargs):
        """Add a tab with associated page."""
        # Create page instance
        if page_class:
            page = page_class(self.content, **page_kwargs)
        else:
            page = tk.Frame(self.content, bg=self.content_bg)
        
        self._pages[id] = page
        
        # Add nav item
        self.nav.add_item(id, text, icon, page)
        
        # Auto-select first item
        if len(self._pages) == 1:
            self.select(id)
        
        return page
    
    def _on_nav_select(self, item_id: str):
        """Handle navigation selection."""
        self.select(item_id)
    
    def select(self, id: str):
        """Select and display a tab."""
        if id not in self._pages:
            return
        
        # Hide current
        if self._current_page:
            self._current_page.pack_forget()
        
        # Show new
        self._current_page = self._pages[id]
        self._current_page.pack(fill="both", expand=True)
        
        # Update nav
        self.nav.select(id)
    
    def get_page(self, id: str):
        """Get a page by ID."""
        return self._pages.get(id)
