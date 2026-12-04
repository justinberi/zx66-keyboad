"""Write a KiCad .kicad_pro with the zx66 design rules (from the EasyEDA project, JLC/PCBWay 2-layer capable)."""
import json, sys, os

RULES = {
    "min_clearance": 0.1,
    "min_connection": 0.0,
    "min_copper_edge_clearance": 0.2,
    "min_hole_clearance": 0.2,
    "min_hole_to_hole": 0.25,
    "min_microvia_diameter": 0.2,
    "min_microvia_drill": 0.1,
    "min_resolved_spokes": 1,
    "min_silk_clearance": 0.0,
    "min_text_height": 0.5,
    "min_text_thickness": 0.08,
    "min_through_hole_diameter": 0.3,
    "min_track_width": 0.127,
    "min_via_annular_width": 0.13,
    "min_via_diameter": 0.5,
    "solder_mask_to_copper_clearance": 0.0,
    "use_height_for_length_calcs": True,
}

SEVERITIES = {
    # cosmetic findings inherited from the EasyEDA footprints; still reported as warnings
    "silk_over_copper": "warning",
    "silk_overlap": "warning",
    "silk_edge_clearance": "warning",
    "text_height": "warning",
    "lib_footprint_issues": "warning",
    "lib_footprint_mismatch": "warning",
    "footprint_type_mismatch": "ignore",
}


def write_pro(path, sheet_name=None, extra_classes=None, rules_override=None):
    name = os.path.splitext(os.path.basename(path))[0]
    classes = [{
        "name": "Default",
        "clearance": 0.1,
        "track_width": 0.254,
        "via_diameter": 0.61,
        "via_drill": 0.305,
        "microvia_diameter": 0.3,
        "microvia_drill": 0.1,
        "diff_pair_gap": 0.15,
        "diff_pair_width": 0.2,
        "diff_pair_via_gap": 0.25,
        "line_style": 0,
        "pcb_color": "rgba(0, 0, 0, 0.000)",
        "schematic_color": "rgba(0, 0, 0, 0.000)",
        "wire_width": 6,
        "bus_width": 12,
        "priority": 2147483647,
    }]
    if extra_classes:
        classes += extra_classes
    d = {
        "board": {
            "design_settings": {
                "defaults": {
                    "board_outline_line_width": 0.1,
                    "copper_line_width": 0.2,
                    "copper_text_size_h": 1.5, "copper_text_size_v": 1.5,
                    "copper_text_thickness": 0.3,
                    "silk_line_width": 0.15,
                    "silk_text_size_h": 1.0, "silk_text_size_v": 1.0,
                    "silk_text_thickness": 0.15,
                },
                "diff_pair_dimensions": [],
                "drc_exclusions": [],
                "rule_severities": SEVERITIES,
                "rules": dict(RULES, **(rules_override or {})),
                "track_widths": [0.0, 0.2, 0.254, 0.381, 0.5],
                "via_dimensions": [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.61, "drill": 0.305}],
                "zones_allow_external_fillets": False,
            },
            "layer_presets": [],
        },
        "boards": [],
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
        "meta": {"filename": os.path.basename(path), "version": 3},
        "net_settings": {"classes": classes, "meta": {"version": 4},
                         "net_colors": None, "netclass_assignments": None, "netclass_patterns": []},
        "pcbnew": {"last_paths": {}, "page_layout_descr_file": ""},
        "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
        "sheets": [[ "00000000-0000-0000-0000-000000000000", sheet_name or "Root"]] if False else [],
        "text_variables": {},
    }
    with open(path, 'w') as f:
        json.dump(d, f, indent=2)


if __name__ == '__main__':
    write_pro(sys.argv[1])
