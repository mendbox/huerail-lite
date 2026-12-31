# SPDX-License-Identifier: GPL-3.0-or-later
import bpy

from . import const, feedback, ops, presets, upsell


class HUERAIL_UL_strips(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_property):
        row = layout.row(align=True)
        row.prop(item, "name", text="", emboss=False)
        swatches = row.row(align=True)
        swatches.ui_units_x = 4
        for stop in sorted(item.stops, key=lambda s: s.position):
            swatches.prop(stop, "color", text="")


class HUERAIL_MT_presets(bpy.types.Menu):
    bl_idname = "HUERAIL_MT_presets"
    bl_label = "Add Preset"

    def draw(self, context):
        row = self.layout.row()
        names = [name for name, _ in presets.all_presets()]
        if const.UPSELL:
            names += presets.PAID_NAMES
        half = (len(names) + 1) // 2
        for start in (0, half):
            column = row.column()
            for index in range(start, min(start + half, len(names))):
                if index < len(presets.all_presets()):
                    column.operator("huerail.add_preset", text=names[index]).index = index
                else:
                    column.operator("huerail.locked", text=names[index],
                                    icon="LOCKED").feature = "More Preset Strips"


class HUERAIL_PT_panel(bpy.types.Panel):
    bl_idname = "HUERAIL_PT_panel"
    bl_label = "HueRail"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "HueRail"

    @feedback.below
    def draw(self, context):
        layout = self.layout
        settings = context.scene.huerail
        row = layout.row()
        row.template_list("HUERAIL_UL_strips", "", settings, "strips", settings, "active", rows=5)
        column = row.column(align=True)
        column.operator("huerail.add_strip", text="", icon="ADD")
        column.operator("huerail.remove_strip", text="", icon="REMOVE")
        column.operator("huerail.duplicate_strip", text="", icon="DUPLICATE")
        column.separator()
        column.operator("huerail.move_strip", text="", icon="TRIA_UP").step = -1
        column.operator("huerail.move_strip", text="", icon="TRIA_DOWN").step = 1
        layout.menu("HUERAIL_MT_presets", icon="COLOR")
        if not 0 <= settings.active < len(settings.strips):
            layout.label(text="Add a strip to start", icon="INFO")
            return

        box = layout.box()
        stops = settings.strips[settings.active].stops
        for index, stop in sorted(enumerate(stops), key=lambda pair: pair[1].position):
            row = box.row(align=True)
            row.prop(stop, "color", text="")
            row.prop(stop, "position", text="")
            row.operator("huerail.remove_stop", text="", icon="X").index = index
        box.operator("huerail.add_stop", icon="ADD")
        row = box.row(align=True)
        row.operator("huerail.reverse_stops", icon="ARROW_LEFTRIGHT")
        row.operator("huerail.distribute_stops", icon="ALIGN_JUSTIFY")

        column = layout.column()
        column.prop(settings, "direction")
        row = column.row(align=True)
        row.prop(settings, "range_min")
        row.prop(settings, "range_max")
        column.prop(settings, "flip")
        big = column.row()
        big.scale_y = 1.4
        big.operator("huerail.place", icon="UV")
        row = column.row(align=True)
        row.operator("huerail.pick", icon="EYEDROPPER")
        row.operator("huerail.select_strip", text="Select Faces", icon="FACESEL")

        obj = context.active_object
        if obj and obj.type == "MESH" and obj.data.users > 1:
            layout.label(text="This mesh is shared by %d objects" % obj.data.users, icon="LINKED")
            layout.operator("huerail.single_user")
        shading = getattr(context.space_data, "shading", None)
        if shading and shading.type in {"SOLID", "WIREFRAME"}:
            layout.label(text="Colors show in Material Preview", icon="INFO")
            layout.prop_enum(shading, "type", "MATERIAL", text="Switch to Material Preview")

        layout.prop(settings, "size")
        layout.operator("huerail.export", icon="EXPORT")
        upsell.draw_locked(layout, ("Color Variants", "One Gradient Across Objects",
                                    "Import and Paste Colors", "Adjust All Colors",
                                    "Roughness, Metallic, Glow", "Bake to Vertex Colors",
                                    "32 Strips Instead of %d" % ops.const.FREE_STRIPS))


classes = (HUERAIL_UL_strips, HUERAIL_MT_presets, HUERAIL_PT_panel)
