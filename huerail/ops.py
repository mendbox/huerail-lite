# SPDX-License-Identifier: GPL-3.0-or-later
import bmesh
import bpy
import numpy as np
from mathutils import Vector

from . import atlas, const, live, presets

material_hooks = []  # connect extra images: f(material, scene)
export_hooks = []  # save extra images next to the color atlas: f(scene, path) -> number of files


def strip_limit():
    return const.FREE_STRIPS


def ensure_material(scene):
    settings = scene.huerail
    # Held by pointer, never looked up by name: the user may rename it, an appended
    # or linked model may bring another one, and each scene has its own atlas.
    material = settings.material
    if (material is None or material.library or not material.get("huerail")
            or any(other != scene and other.huerail.material == material for other in bpy.data.scenes)):
        material = settings.material = bpy.data.materials.new(live.MATERIAL_NAME)
        material["huerail"] = True
        material.use_nodes = True
        nodes, links = material.node_tree.nodes, material.node_tree.links
        bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Roughness"].default_value = 0.8
        texture = nodes.new("ShaderNodeTexImage")
        texture.name = "HueRail Color"
        texture.extension = "EXTEND"
        texture.location = (-320, 300)
        uv = nodes.new("ShaderNodeUVMap")
        uv.name = "HueRail UV"
        uv.uv_map = live.UV_NAME
        uv.location = (-600, 300)
        links.new(uv.outputs["UV"], texture.inputs["Vector"])
        links.new(texture.outputs["Color"], bsdf.inputs["Base Color"])
    texture = material.node_tree.nodes.get("HueRail Color")
    if texture is not None:
        texture.image = settings.image
    for hook in material_hooks:
        hook(material, scene)
    return material


def material_slot(obj, material):
    materials = obj.data.materials
    index = next((i for i, slot in enumerate(materials) if slot == material), None)
    if index is None:
        if not materials:
            # Faces that are not placed must not turn into atlas faces.
            materials.append(None)
        materials.append(material)
        index = len(materials) - 1
    # A slot linked to the object would hide the material of the mesh.
    if index < len(obj.material_slots) and obj.material_slots[index].link == "OBJECT":
        obj.material_slots[index].material = material
    return index


def is_linked(obj):
    return bool(obj.data.library or obj.data.override_library)


def on_strip(obj, index):
    """True when the material slot of a face is a HueRail material."""
    slots = obj.material_slots
    material = slots[index].material if index < len(slots) else None
    return material is not None and bool(material.get("huerail"))


def target_objects(context):
    edit = context.mode == "EDIT_MESH"
    objects = context.objects_in_mode_unique_data if edit else context.selected_objects
    unique, seen = [], set()
    for obj in objects:
        if obj.type == "MESH" and obj.data not in seen and not is_linked(obj):
            seen.add(obj.data)
            unique.append(obj)
    return unique


def view_up(context):
    """The world direction that points up on screen in the 3D Viewport, None outside one."""
    region = getattr(context.space_data, "region_3d", None)
    if region is None:
        return None
    return np.array(region.view_rotation @ Vector((0.0, 1.0, 0.0)))


def columns_with_faces(scene):
    """Atlas columns that have faces on this scene's material, grey ones included."""
    material = scene.huerail.material
    used, seen = set(), set()
    if material is None:
        return used
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.data in seen:
            continue
        ours = [i for i, slot in enumerate(obj.material_slots) if slot.material == material]
        if not ours:
            continue
        mesh = obj.data
        seen.add(mesh)
        if mesh.is_editmode:
            bm = bmesh.from_edit_mesh(mesh)
            layer = bm.loops.layers.uv.get(live.UV_NAME)
            if layer is not None:
                used.update(atlas.slot_of(f.loops[0][layer].uv.x, const.COLUMNS)
                            for f in bm.faces if f.material_index in ours)
            continue
        layer = mesh.uv_layers.get(live.UV_NAME)
        if layer is None or not mesh.polygons:
            continue
        flat = np.empty(len(mesh.loops) * 2, dtype=np.float32)
        layer.uv.foreach_get("vector", flat)
        start = np.empty(len(mesh.polygons), dtype=np.int32)
        mesh.polygons.foreach_get("loop_start", start)
        index = np.empty(len(mesh.polygons), dtype=np.int32)
        mesh.polygons.foreach_get("material_index", index)
        u = flat[start[np.isin(index, ours)] * 2]
        used.update(atlas.slot_of(value, const.COLUMNS) for value in np.unique(u))
    return used


def new_strip(scene, colors=None, name=None, recolored=None):
    """Add a strip in a free column. None when the atlas is full.

    When every free column has grey faces on it, the strip takes one of them
    and its name is added to the list "recolored"."""
    settings = scene.huerail
    used = {strip.slot for strip in settings.strips}
    # Take a column no strip had before, so faces of a removed strip stay grey.
    free = max(settings.next_slot, max(used, default=-1) + 1)
    if len(settings.strips) >= strip_limit():
        return None
    takes_over = False
    if free >= const.COLUMNS:
        # All columns were used once: reuse one that no face sits on.
        spare = [s for s in range(const.COLUMNS) if s not in used]
        if not spare:
            return None
        faces = columns_with_faces(scene)
        free = next((s for s in spare if s not in faces), None)
        if free is None:
            free, takes_over = spare[0], True
    settings.next_slot = max(settings.next_slot, free + 1)  # never goes back
    settings.next_uid += 1
    strip = settings.strips.add()
    strip.slot = free
    strip.uid = settings.next_uid
    strip.name = name or "Strip %d" % (free + 1)
    if takes_over and recolored is not None:
        recolored.append(strip.name)
    for position, color in colors or ((0.0, (0.18, 0.2, 0.3)), (1.0, (0.75, 0.8, 0.9))):
        stop = strip.stops.add()
        stop.position = position
        stop.color = color
    settings.active = len(settings.strips) - 1
    return strip


def warn_recolored(operator, recolored):
    if recolored:
        operator.report({"WARNING"}, "%s now colors grey faces left by a removed strip: "
                                     "no empty column is left" % ", ".join(recolored))


class _StripOperator:
    @classmethod
    def poll(cls, context):
        settings = context.scene.huerail
        return 0 <= settings.active < len(settings.strips)


class HUERAIL_OT_add_strip(bpy.types.Operator):
    bl_idname = "huerail.add_strip"
    bl_label = "Add Strip"
    bl_description = "Add a gradient strip"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        recolored = []
        if new_strip(context.scene, recolored=recolored) is None:
            self.report({"WARNING"}, "All %d strips are used" % strip_limit())
            return {"CANCELLED"}
        live.rebuild(context.scene)
        warn_recolored(self, recolored)
        return {"FINISHED"}


class HUERAIL_OT_duplicate_strip(_StripOperator, bpy.types.Operator):
    bl_idname = "huerail.duplicate_strip"
    bl_label = "Duplicate Strip"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.huerail
        source = settings.strips[settings.active]
        colors = [(s.position, tuple(s.color)) for s in source.stops]
        values = (source.roughness, source.metallic, source.emission)
        name = source.name + " copy"
        recolored = []
        strip = new_strip(context.scene, colors, name, recolored)
        if strip is None:
            self.report({"WARNING"}, "All %d strips are used" % strip_limit())
            return {"CANCELLED"}
        strip.roughness, strip.metallic, strip.emission = values
        live.rebuild(context.scene)
        warn_recolored(self, recolored)
        return {"FINISHED"}


class HUERAIL_OT_remove_strip(_StripOperator, bpy.types.Operator):
    bl_idname = "huerail.remove_strip"
    bl_label = "Remove Strip"
    bl_description = "Remove the strip. Faces on it turn grey until placed again"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.huerail
        settings.strips.remove(settings.active)
        settings.active = max(0, min(settings.active, len(settings.strips) - 1))
        live.rebuild(context.scene)
        return {"FINISHED"}


class HUERAIL_OT_move_strip(_StripOperator, bpy.types.Operator):
    bl_idname = "huerail.move_strip"
    bl_label = "Move Strip"
    bl_description = "Reorder the list. Placed faces keep their colors"
    bl_options = {"REGISTER", "UNDO"}

    step: bpy.props.IntProperty()

    def execute(self, context):
        settings = context.scene.huerail
        target = settings.active + self.step
        if not 0 <= target < len(settings.strips):
            return {"CANCELLED"}
        settings.strips.move(settings.active, target)
        settings.active = target
        return {"FINISHED"}


class HUERAIL_OT_add_stop(_StripOperator, bpy.types.Operator):
    bl_idname = "huerail.add_stop"
    bl_label = "Add Stop"
    bl_description = "Add a color in the widest gap of the strip"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.huerail
        stops = settings.strips[settings.active].stops
        if len(stops) >= const.MAX_STOPS:
            self.report({"WARNING"}, "A strip holds %d colors at most" % const.MAX_STOPS)
            return {"CANCELLED"}
        ordered = sorted(((s.position, tuple(s.color)) for s in stops))
        gaps = list(zip(ordered, ordered[1:]))
        position, color = 0.5, (0.5, 0.5, 0.5)
        if gaps:
            (p0, c0), (p1, c1) = max(gaps, key=lambda g: g[1][0] - g[0][0])
            position = (p0 + p1) * 0.5
            color = tuple((a + b) * 0.5 for a, b in zip(c0, c1))
        stop = stops.add()
        stop.position = position
        stop.color = color
        live.rebuild(context.scene)
        return {"FINISHED"}


class HUERAIL_OT_remove_stop(_StripOperator, bpy.types.Operator):
    bl_idname = "huerail.remove_stop"
    bl_label = "Remove Stop"
    bl_options = {"REGISTER", "UNDO"}

    index: bpy.props.IntProperty()

    def execute(self, context):
        settings = context.scene.huerail
        stops = settings.strips[settings.active].stops
        if len(stops) <= 2 or not 0 <= self.index < len(stops):
            return {"CANCELLED"}
        stops.remove(self.index)
        live.rebuild(context.scene)
        return {"FINISHED"}


class HUERAIL_OT_add_preset(bpy.types.Operator):
    bl_idname = "huerail.add_preset"
    bl_label = "Add Preset"
    bl_description = "Add a ready gradient as a new strip"
    bl_options = {"REGISTER", "UNDO"}

    index: bpy.props.IntProperty()

    def execute(self, context):
        table = presets.all_presets()
        if not 0 <= self.index < len(table):
            return {"CANCELLED"}
        name, codes = table[self.index]
        recolored = []
        if new_strip(context.scene, presets.stops(codes), name, recolored) is None:
            self.report({"WARNING"}, "All %d strips are used" % strip_limit())
            return {"CANCELLED"}
        live.rebuild(context.scene)
        warn_recolored(self, recolored)
        return {"FINISHED"}


class HUERAIL_OT_reverse_stops(_StripOperator, bpy.types.Operator):
    bl_idname = "huerail.reverse_stops"
    bl_label = "Reverse"
    bl_description = "Turn the gradient of the strip upside down"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.huerail
        stops = settings.strips[settings.active].stops
        # The order turns over too, so two colors at one position keep their sides.
        ordered = sorted(((s.position, tuple(s.color)) for s in stops), key=lambda s: s[0])
        for stop, (position, color) in zip(stops, reversed(ordered)):
            stop.position, stop.color = 1.0 - position, color
        live.rebuild(context.scene)
        return {"FINISHED"}


class HUERAIL_OT_distribute_stops(_StripOperator, bpy.types.Operator):
    bl_idname = "huerail.distribute_stops"
    bl_label = "Distribute"
    bl_description = "Space the colors of the strip evenly"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.huerail
        stops = settings.strips[settings.active].stops
        ordered = sorted(stops, key=lambda s: s.position)
        for number, stop in enumerate(ordered):
            stop.position = number / max(1, len(ordered) - 1)
        live.rebuild(context.scene)
        return {"FINISHED"}


class HUERAIL_OT_place(_StripOperator, bpy.types.Operator):
    bl_idname = "huerail.place"
    bl_label = "Place on Strip"
    bl_description = ("Put the selected faces (Edit Mode) or all faces of the selected "
                      "objects on the active strip")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return super().poll(context) and context.mode in {"OBJECT", "EDIT_MESH"}

    def execute(self, context):
        settings = context.scene.huerail
        edit = context.mode == "EDIT_MESH"
        unique = target_objects(context)
        blocked = [o for o in unique
                   if o.data.uv_layers.get(live.UV_NAME) is None and len(o.data.uv_layers) >= 8]
        if edit:  # mesh.uv_layers is empty in Edit Mode
            blocked = []
            for obj in unique:
                layers = bmesh.from_edit_mesh(obj.data).loops.layers.uv
                if layers.get(live.UV_NAME) is None and len(layers) >= 8:
                    blocked.append(obj)
        if blocked:
            self.report({"ERROR"}, "%s already has 8 UV maps, remove one first" % blocked[0].name)
            return {"CANCELLED"}

        jobs = []
        for obj in unique:
            points = self.selected_points(obj, edit)
            if len(points):
                jobs.append((obj, points))
        if settings.direction == "VIEW" and view_up(context) is None:
            self.report({"WARNING"}, "View Up needs a 3D Viewport: run it from the HueRail panel")
            return {"CANCELLED"}
        if not jobs:
            if any(o.type == "MESH" and is_linked(o) for o in context.selected_objects):
                self.report({"WARNING"}, "This mesh is linked from another file: make it local first")
                return {"CANCELLED"}
            self.report({"WARNING"}, "Select faces or mesh objects first")
            return {"CANCELLED"}

        strip = settings.strips[settings.active]
        u = atlas.column_u(strip.slot, const.COLUMNS)
        image = live.rebuild(context.scene)
        v0, v1 = atlas.v_range(image.size[1], const.PAD)
        material = ensure_material(context.scene)
        for obj, points in jobs:
            measure = self.measure(context, settings, points)
            d = measure(points)
            low, high = d.min(), d.max()
            slot = material_slot(obj, material)

            def uvs(world):
                t = atlas.scale(measure(world), low, high)
                if settings.flip:
                    t = 1.0 - t
                t = settings.range_min + t * (settings.range_max - settings.range_min)
                return v0 + t * (v1 - v0)

            if edit:
                self.write_edit(obj, u, uvs, slot)
            else:
                self.write_object(obj, u, uvs, slot)
        shared = [o for o, _ in jobs if o.data.users > 1]
        if shared:
            self.report({"WARNING"}, "%s shares its mesh: all its copies changed too" % shared[0].name)
        skipped = 0 if edit else sum(o.type == "MESH" and is_linked(o)
                                     for o in context.selected_objects)
        if skipped:
            self.report({"WARNING"}, "%d linked %s skipped: make local first"
                        % (skipped, "object" if skipped == 1 else "objects"))
        live.redraw()
        return {"FINISHED"}

    @staticmethod
    def measure(context, settings, points):
        """What grows from the bottom of the strip to the top, as a function of world points."""
        if settings.direction == "RADIAL":
            cursor = np.array(context.scene.cursor.location)
            return lambda p: np.linalg.norm(p - cursor, axis=1)
        axis = np.array({"X": (1, 0, 0), "Y": (0, 1, 0)}.get(settings.direction, (0, 0, 1)), float)
        if settings.direction == "VIEW":
            axis = view_up(context)
        elif settings.direction == "CURSOR":
            centre = (points.min(axis=0) + points.max(axis=0)) * 0.5
            vector = context.scene.cursor.location - Vector(centre)
            if vector.length > 1e-6:
                axis = np.array(vector.normalized())
        return lambda p: p @ axis

    @staticmethod
    def world(obj, local):
        matrix = np.array(obj.matrix_world)
        return local @ matrix[:3, :3].T + matrix[:3, 3]

    def selected_points(self, obj, edit):
        if edit:
            bm = bmesh.from_edit_mesh(obj.data)
            local = [v.co[:] for f in bm.faces if f.select for v in f.verts]
        else:
            flat = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
            obj.data.vertices.foreach_get("co", flat)
            local = flat.reshape(-1, 3) if obj.data.polygons else []
        if not len(local):
            return np.empty((0, 3))
        return self.world(obj, np.asarray(local, float))

    def write_edit(self, obj, u, uvs, slot):
        bm = bmesh.from_edit_mesh(obj.data)
        layer = bm.loops.layers.uv.get(live.UV_NAME) or bm.loops.layers.uv.new(live.UV_NAME)
        faces = [f for f in bm.faces if f.select]
        loops = [loop for f in faces for loop in f.loops]
        world = self.world(obj, np.array([loop.vert.co[:] for loop in loops], float))
        for loop, v in zip(loops, uvs(world)):
            loop[layer].uv = (u, v)
        for face in faces:
            face.material_index = slot
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)

    def write_object(self, obj, u, uvs, slot):
        mesh = obj.data
        if mesh.uv_layers.get(live.UV_NAME) is None:
            mesh.uv_layers.new(name=live.UV_NAME, do_init=False)
        flat = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", flat)
        index = np.empty(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get("vertex_index", index)
        world = self.world(obj, flat.reshape(-1, 3).astype(float)[index])
        out = np.empty((len(mesh.loops), 2), dtype=np.float32)
        out[:, 0] = u
        out[:, 1] = uvs(world)
        mesh.uv_layers[live.UV_NAME].uv.foreach_set("vector", out.ravel())
        mesh.polygons.foreach_set("material_index",
                                  np.full(len(mesh.polygons), slot, dtype=np.int32))
        mesh.update()


class HUERAIL_OT_pick(bpy.types.Operator):
    bl_idname = "huerail.pick"
    bl_label = "Pick Strip"
    bl_description = "Make the strip of the active face the active strip"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.type == "MESH" and bool(context.scene.huerail.strips)

    def execute(self, context):
        obj = context.active_object
        u = None
        if obj.mode == "EDIT":
            bm = bmesh.from_edit_mesh(obj.data)
            layer = bm.loops.layers.uv.get(live.UV_NAME)
            face = bm.faces.active or next((f for f in bm.faces if f.select), None)
            if layer is not None and face is not None and on_strip(obj, face.material_index):
                u = face.loops[0][layer].uv.x
        else:
            layer = obj.data.uv_layers.get(live.UV_NAME)
            if layer is not None and obj.data.polygons:
                polygon = obj.data.polygons[max(0, obj.data.polygons.active)]
                if on_strip(obj, polygon.material_index):
                    u = layer.uv[polygon.loop_start].vector.x
        settings = context.scene.huerail
        if u is not None:
            slot = atlas.slot_of(u, const.COLUMNS)
            for index, strip in enumerate(settings.strips):
                if strip.slot == slot:
                    settings.active = index
                    self.report({"INFO"}, "Strip: " + strip.name)
                    return {"FINISHED"}
        self.report({"WARNING"}, "This face is not on a HueRail strip")
        return {"CANCELLED"}


class HUERAIL_OT_select_strip(_StripOperator, bpy.types.Operator):
    bl_idname = "huerail.select_strip"
    bl_label = "Select Faces of Strip"
    bl_description = "Select all faces that use the active strip (Edit Mode)"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return super().poll(context) and context.mode == "EDIT_MESH"

    def execute(self, context):
        settings = context.scene.huerail
        slot = settings.strips[settings.active].slot
        count = 0
        context.tool_settings.mesh_select_mode = (False, False, True)
        for obj in context.objects_in_mode_unique_data:
            bm = bmesh.from_edit_mesh(obj.data)
            layer = bm.loops.layers.uv.get(live.UV_NAME)
            for face in bm.faces:
                face.select = False
            for edge in bm.edges:
                edge.select = False
            for vert in bm.verts:
                vert.select = False
            if layer is not None:
                for face in bm.faces:
                    if (not face.hide and on_strip(obj, face.material_index)
                            and atlas.slot_of(face.loops[0][layer].uv.x, const.COLUMNS) == slot):
                        face.select_set(True)
                        count += 1
            bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        self.report({"INFO"}, "%d %s selected" % (count, "face" if count == 1 else "faces"))
        return {"FINISHED"}


class HUERAIL_OT_single_user(bpy.types.Operator):
    bl_idname = "huerail.single_user"
    bl_label = "Make Mesh Single User"
    bl_description = "Give each selected object its own mesh, so it can be colored alone"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and bool(context.selected_objects)

    def execute(self, context):
        for obj in context.selected_objects:
            if obj.type == "MESH" and obj.data.users > 1:
                obj.data = obj.data.copy()
        return {"FINISHED"}


class HUERAIL_OT_export(bpy.types.Operator):
    bl_idname = "huerail.export"
    bl_label = "Export Atlas PNG"
    bl_description = "Save the color atlas as a PNG file"

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.png", options={"HIDDEN"})
    check_existing: bpy.props.BoolProperty(default=True, options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return bool(context.scene.huerail.strips)

    def invoke(self, context, event):
        self.filepath = "huerail_atlas.png"
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def check(self, context):
        # Keeps the extension in the file browser, so its overwrite warning sees the real file.
        if self.filepath.lower().endswith(".png"):
            return False
        self.filepath += ".png"
        return True

    def execute(self, context):
        path = bpy.path.abspath(self.filepath)
        if not path.lower().endswith(".png"):
            path += ".png"
        scene = context.scene
        size = int(scene.huerail.size)
        pixels = atlas.build(live.strip_data(scene), size, const.COLUMNS, const.PAD)
        try:
            save_png(pixels, size, path)
            live.rebuild(scene)
            for hook in export_hooks:
                hook(scene, path)
        except (OSError, RuntimeError) as error:
            self.report({"ERROR"}, "Could not save: %s" % error)
            return {"CANCELLED"}
        self.report({"INFO"}, "Saved " + path)
        return {"FINISHED"}


def save_png(pixels, size, path):
    image = bpy.data.images.new("HueRail Export", size, size, alpha=True)
    try:
        image.pixels.foreach_set(pixels.ravel())
        image.filepath_raw = path
        image.file_format = "PNG"
        image.save()
    finally:
        bpy.data.images.remove(image)


classes = (HUERAIL_OT_add_strip, HUERAIL_OT_duplicate_strip, HUERAIL_OT_remove_strip,
           HUERAIL_OT_move_strip, HUERAIL_OT_add_stop, HUERAIL_OT_remove_stop,
           HUERAIL_OT_add_preset, HUERAIL_OT_reverse_stops, HUERAIL_OT_distribute_stops,
           HUERAIL_OT_place, HUERAIL_OT_pick, HUERAIL_OT_select_strip,
           HUERAIL_OT_single_user, HUERAIL_OT_export)
