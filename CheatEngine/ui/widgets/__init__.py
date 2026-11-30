"""
Modern Widgets Package - Windows 11 Style Custom Widgets

This package provides Canvas-based widgets with:
- Rounded corners
- Smooth animations
- Modern toggle switches
- Cards with shadows
- And more...

Usage:
    from ui.widgets import ModernButton, ModernEntry, ModernToggle, ModernCard
"""

from ui.widgets.base import RoundedFrame, draw_rounded_rect
from ui.widgets.button import ModernButton, AccentButton, GhostButton
from ui.widgets.entry import ModernEntry, ModernPassword, ModernSearchEntry
from ui.widgets.toggle import ModernToggle
from ui.widgets.card import ModernCard, ModernListCard
from ui.widgets.checkbox import ModernCheckbox
from ui.widgets.label import ModernLabel, SectionHeader
from ui.widgets.navigation import ModernNavigation, ModernTabView, NavItem
from ui.widgets.menu import ModernContextMenu
from ui.widgets.scrollbar import ModernScrollbar, ScrollableFrame
from ui.widgets.dialog import ask_string, ModernInputDialog
from ui.widgets.progressbar import ModernProgressBar

__all__ = [
    'RoundedFrame',
    'draw_rounded_rect',
    'ModernButton',
    'AccentButton',
    'GhostButton',
    'ModernEntry',
    'ModernPassword',
    'ModernSearchEntry',
    'ModernToggle',
    'ModernCard',
    'ModernListCard',
    'ModernCheckbox',
    'ModernLabel',
    'SectionHeader',
    'ModernNavigation',
    'ModernTabView',
    'NavItem',
    'ModernScrollbar',
    'ScrollableFrame',
    'ModernContextMenu',
    'ask_string',
    'ModernInputDialog',
    'ModernProgressBar'
]
