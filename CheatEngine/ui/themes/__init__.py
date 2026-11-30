"""
Themes Package - Pre-built theme definitions.

Single source of truth for application theming. The Windows 11 theme is
the only live theme. ``SV_COLORS`` is provided as a thin backward-compat
shim mapping legacy short keys to the Windows 11 dark palette values.
"""

from ui.themes.windows11 import (
    Windows11Theme,
    Windows11DarkPalette,
    Windows11LightPalette,
    apply_windows11_dark,
    apply_windows11_light,
)

# Backward-compatibility dictionary using Windows 11 Dark palette values.
_palette = Windows11DarkPalette()

SV_COLORS = {
    "bg_main": _palette.bg_solid,
    "bg_sidebar": _palette.bg_card,
    "bg_input": _palette.bg_input,
    "fg_text": _palette.text_primary,
    "fg_sub": _palette.text_secondary,
    "accent": _palette.accent,
    "accent_hover": _palette.accent_hover,
    "border": _palette.border_default,
    "highlight": _palette.selection_bg,
    "error": _palette.error,
    "success": _palette.success,
    "warning": _palette.warning,
    "bg_tab_bar": _palette.bg_mica,
    "bg_tab_inactive": _palette.bg_card,
    "bg_tab_active": _palette.bg_solid,
}

__all__ = [
    "Windows11Theme",
    "Windows11DarkPalette",
    "Windows11LightPalette",
    "apply_windows11_dark",
    "apply_windows11_light",
    "SV_COLORS",
]
