# SPDX-License-Identifier: GPL-3.0-or-later
"""Image lifecycle: properties are the source of truth, the images are rebuilt from them."""
import time

import bpy
from bpy.app.handlers import persistent

from . import atlas, const

IMAGE_NAME = "HueRail Atlas"
MATERIAL_NAME = "HueRail"
UV_NAME = "HueRail"
INTERVAL = 1.0 / 30.0

stats = {"rebuilds": 0, "seconds": 0.0, "max": 0.0}
extra = []  # the paid edition adds builders for its own images: f(scene)


def sized_image(image, name, size, data=False):
    """Return image (created or resized as needed)."""
    if image is None:
        image = bpy.data.images.new(name, size, size, alpha=True)
        if data:
            image.colorspace_settings.name = "Non-Color"
    elif tuple(image.size) != (size, size):
        image.scale(size, size)
    return image


def write(image, pixels):
    image.pixels.foreach_set(pixels.ravel())
    image.update()


def strip_data(scene):
    return [(strip.slot, [(s.position, tuple(s.color)) for s in strip.stops])
            for strip in scene.huerail.strips]


def rebuild(scene):
    start = time.perf_counter()
    settings = scene.huerail
    if not settings.strips and settings.image is None:
        return None
    size = int(settings.size)
    image = settings.image = sized_image(settings.image, IMAGE_NAME, size)
    write(image, atlas.build(strip_data(scene), size, const.COLUMNS, const.PAD))
    material = settings.material
    if material is not None and not material.library and material.use_nodes:
        node = material.node_tree.nodes.get("HueRail Color")
        if node is not None and node.image != image:  # the image was deleted and made again
            node.image = image
    for build in extra:
        build(scene)
    spent = time.perf_counter() - start
    stats["rebuilds"] += 1
    stats["seconds"] += spent
    stats["max"] = max(stats["max"], spent)
    return image


def redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {"VIEW_3D", "IMAGE_EDITOR"}:
                area.tag_redraw()


_dirty = set()
_last = 0.0


def _flush():
    global _last
    _last = time.perf_counter()
    names = set(_dirty)
    _dirty.clear()
    for name in names:
        scene = bpy.data.scenes.get(name)
        if scene:
            rebuild(scene)
    redraw()
    return None


def mark_dirty(scene):
    """Coalesce property updates into at most one rebuild per INTERVAL."""
    _dirty.add(scene.name)
    if not bpy.app.timers.is_registered(_flush):
        wait = max(0.0, _last + INTERVAL - time.perf_counter())
        bpy.app.timers.register(_flush, first_interval=wait)


@persistent
def refresh(*_args):
    # Undo does not restore image pixels, so build them again from the properties.
    # The current scene comes last: a copied scene shares its images with the original.
    current = bpy.context.scene
    for scene in sorted(bpy.data.scenes, key=lambda s: s == current):
        rebuild(scene)


@persistent
def _before_save(*_args):
    refresh()
    for scene in bpy.data.scenes:
        settings = scene.huerail
        for image in (settings.image, settings.surface, settings.glow):
            if image is not None and (image.is_dirty or image.packed_file is None):
                image.pack()


HANDLERS = (("undo_post", refresh), ("redo_post", refresh), ("load_post", refresh),
            ("save_pre", _before_save))


def register():
    for name, function in HANDLERS:
        getattr(bpy.app.handlers, name).append(function)


def unregister():
    for name, function in HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if function in handlers:
            handlers.remove(function)
    if bpy.app.timers.is_registered(_flush):
        bpy.app.timers.unregister(_flush)
