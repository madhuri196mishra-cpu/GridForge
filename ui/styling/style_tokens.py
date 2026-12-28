# ============================================================
# File: ui/styling/style_tokens.py
# GridForge V2 — Canonical UI Style Tokens
# Author: Subhendu Mishra

# ============================================================
"""Semantic presentation tokens shared by widgets and graphics projections."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StyleTokens:
    """Immutable semantic visual vocabulary for the presentation layer."""

    window_background: str = "#171A1F"
    panel_background: str = "#20242A"
    panel_surface: str = "#262B32"
    canvas_background: str = "#FFFFFF"
    editor_background: str = "#171A1F"
    editor_foreground: str = "#E7ECF2"
    editor_border: str = "#46515D"
    list_background: str = "#171A1F"
    list_foreground: str = "#E7ECF2"
    panel_border: str = "#39414B"
    separator: str = "#303740"

    text_primary: str = "#E7ECF2"
    text_secondary: str = "#AAB4C0"
    text_muted: str = "#7D8996"
    text_disabled: str = "#5B6570"
    text_inverse: str = "#101419"
    table_background: str = "#171A1F"
    table_alternate_background: str = "#20242A"

    accent_primary: str = "#5BA7FF"
    accent_active: str = "#79BAFF"
    accent_focus: str = "#8AC4FF"
    selection_background: str = "#24527D"
    selection_border: str = "#6CB4FF"
    hover_background: str = "#2E353E"
    pressed_background: str = "#1D4568"

    state_valid: str = "#55B889"
    state_warning: str = "#D6A84B"
    state_invalid: str = "#E06B6B"
    state_info: str = "#61A9D9"
    state_placement: str = "#A87BFF"
    state_disabled: str = "#5B6570"

    engineering_bus: str = "#E6C35A"
    engineering_connection: str = "#52606D"
    engineering_line: str = "#28658F"
    engineering_cable: str = "#6E4B91"
    engineering_terminal: str = "#6CC5A0"
    engineering_protection: str = "#E08A72"
    engineering_control: str = "#7CC4C9"
    engineering_measurement: str = "#B5A7E8"

    # Generic SLD symbols are rendered on the authoritative white canvas.
    # Keep the shared stroke token dark enough for line/circle-only symbols;
    # Bus uses its separate engineering_bus role and is intentionally unchanged.
    symbol_stroke: str = "#26313B"
    # Palette-only strokes: the shelf is dark; canvas symbol colors stay unchanged.
    palette_icon_stroke: str = "#E7ECF2"
    palette_icon_hover: str = "#8AC4FF"
    palette_icon_selected: str = "#FFFFFF"
    palette_icon_disabled: str = "#7D8996"
    symbol_fill: str = "#222830"
    symbol_disabled: str = "#68737F"
    symbol_preview: str = "#A87BFF"

    canvas_grid_minor: str = "#1B2128"
    canvas_grid_major: str = "#27303A"
    canvas_snap: str = "#79BAFF"

    font_family: str = "Segoe UI"
    font_size_pt: int = 10

    # Shared UI hierarchy and density scale. Values are presentation-only;
    # workspace geometry and user-resized splitter state remain workspace-owned.
    font_size_micro_pt: int = 8
    font_size_caption_pt: int = 9
    font_size_body_pt: int = 10
    font_size_section_pt: int = 11
    font_size_title_pt: int = 13

    space_compact_px: int = 2
    space_dense_px: int = 5
    space_header_px: int = 10
    toolbar_min_height_px: int = 34
    toolbar_max_height_px: int = 42
    command_palette_min_width_px: int = 620
    getting_started_min_width_px: int = 680
    space_xs_px: int = 4
    space_sm_px: int = 6
    space_md_px: int = 8
    space_lg_px: int = 12

    control_height_px: int = 30
    toolbar_control_height_px: int = 28
    panel_header_height_px: int = 32

    # Minimum working dimensions for dense engineering controls and regions.
    tool_shelf_min_width_px: int = 112
    tool_shelf_compact_min_width_px: int = 132
    tool_shelf_search_min_width_px: int = 100
    project_state_min_width_px: int = 280
    study_input_min_width_px: int = 150
    study_protection_scenario_list_max_height_px: int = 100
    study_protection_coordination_list_max_height_px: int = 100
    study_phase_domain_fault_list_max_height_px: int = 100
    study_transient_events_min_height_px: int = 92
    control_inspector_min_width_px: int = 280
    control_inspector_max_width_px: int = 420
    control_canvas_min_width_px: int = 500
    control_cycle_time_input_max_width_px: int = 120
    control_cycle_period_input_max_width_px: int = 100
    control_execution_report_max_height_px: int = 190
    control_diagnostic_list_max_height_px: int = 110
    protection_canvas_min_height_px: int = 360
    protection_tcc_chart_min_height_px: int = 260
    protection_coordination_plot_min_height_px: int = 280
    study_chart_min_height_px: int = 240
    transient_chart_min_height_px: int = 260
    result_boundary_table_min_height_px: int = 180
    commit_diagnostics_max_height_px: int = 190


DEFAULT_STYLE_TOKENS = StyleTokens()

__all__ = ["StyleTokens", "DEFAULT_STYLE_TOKENS"]
