# SPDX-License-Identifier: GPL-3.0-or-later
"""HueRail: color low poly models with live gradient strips. Mendbox Studio."""
try:
    import bpy
except ImportError:  # atlas.py is also tested under system Python
    bpy = None

if bpy is not None:
    from . import live, ops, props, ui, upsell

    classes = props.classes + upsell.classes + ops.classes + ui.classes

    def register():
        if hasattr(bpy.types, "HUERAIL_PT_panel"):
            raise RuntimeError("HueRail and HueRail Lite cannot both be enabled. Disable one of them")
        for cls in classes:
            bpy.utils.register_class(cls)
        bpy.types.Scene.huerail = bpy.props.PointerProperty(type=props.HueRailSettings)
        live.register()

    def unregister():
        live.unregister()
        del bpy.types.Scene.huerail
        for cls in reversed(classes):
            bpy.utils.unregister_class(cls)
