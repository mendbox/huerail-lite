# SPDX-License-Identifier: GPL-3.0-or-later
"""The same properties in both editions, so a file moves between them without loss."""
import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       FloatVectorProperty, IntProperty, PointerProperty, StringProperty)

from . import const, live


def _changed(self, context):
    live.mark_dirty(self.id_data)


class HueRailStop(bpy.types.PropertyGroup):
    position: FloatProperty(name="Position", default=0.0, min=0.0, max=1.0,
                            subtype="FACTOR", update=_changed)
    color: FloatVectorProperty(name="Color", subtype="COLOR_GAMMA", size=3,
                               min=0.0, max=1.0, default=(0.5, 0.5, 0.5), update=_changed)


class HueRailStrip(bpy.types.PropertyGroup):
    name: StringProperty(name="Name", default="Strip")
    # Column in the atlas. Fixed for the life of the strip, so reordering or
    # deleting other strips never moves existing UVs.
    slot: IntProperty()
    uid: IntProperty()  # never reused: variants are keyed by it
    stops: CollectionProperty(type=HueRailStop)
    roughness: FloatProperty(name="Roughness", default=0.8, min=0.0, max=1.0,
                             subtype="FACTOR", update=_changed)
    metallic: FloatProperty(name="Metallic", default=0.0, min=0.0, max=1.0,
                            subtype="FACTOR", update=_changed)
    emission: FloatProperty(name="Glow", description="How much of the strip color is emitted",
                            default=0.0, min=0.0, max=1.0, subtype="FACTOR", update=_changed)


class HueRailVariant(bpy.types.PropertyGroup):
    name: StringProperty(name="Name", default="Variant")
    data: StringProperty()  # JSON of all strip colors


class HueRailSettings(bpy.types.PropertyGroup):
    strips: CollectionProperty(type=HueRailStrip)
    active: IntProperty(name="Active Strip")
    next_uid: IntProperty()
    next_slot: IntProperty()
    material: PointerProperty(type=bpy.types.Material)  # this scene's own material
    variants: CollectionProperty(type=HueRailVariant)
    variant: IntProperty(name="Variant")
    image: PointerProperty(type=bpy.types.Image)
    surface: PointerProperty(type=bpy.types.Image)
    glow: PointerProperty(type=bpy.types.Image)
    size: EnumProperty(name="Atlas Size", default="512",
                       items=[("512", "512 px", ""), ("1024", "1024 px", "")], update=_changed)
    direction: EnumProperty(name="Direction", default="Z", items=[
        ("Z", "Height", "Bottom to top in world space"),
        ("X", "X Axis", "Along world X"),
        ("Y", "Y Axis", "Along world Y"),
        ("CURSOR", "To 3D Cursor", "From the model centre towards the 3D cursor"),
        # New items go at the end only: files store the number of the item.
        ("RADIAL", "Radial", "By distance from the 3D cursor"),
        ("VIEW", "View Up", "From the bottom to the top of the current view"),
    ])
    range_min: FloatProperty(name="From", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                             description="Where on the strip the lowest point goes")
    range_max: FloatProperty(name="To", default=1.0, min=0.0, max=1.0, subtype="FACTOR",
                             description="Where on the strip the highest point goes")
    flip: BoolProperty(name="Flip")


classes = (HueRailStop, HueRailStrip, HueRailVariant, HueRailSettings)
