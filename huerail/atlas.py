# SPDX-License-Identifier: GPL-3.0-or-later
"""Atlas pixels and placement math. numpy only, no bpy."""
import numpy as np

EMPTY = (0.5, 0.5, 0.5)  # unused columns: a stray UV is visible but not loud


def column_u(slot, columns):
    return (slot + 0.5) / columns


def slot_of(u, columns):
    return min(columns - 1, max(0, int(u * columns)))


def v_range(size, pad):
    """V of the first and last texel centre that carry the gradient."""
    return (pad + 0.5) / size, (size - pad - 0.5) / size


def build(strips, size, columns, pad, empty=EMPTY):
    """strips: iterable of (slot, [(position, (r, g, b)), ...]).

    Values are interpolated as given (colors are sRGB). Row 0 is V = 0.
    Padding rows repeat the end values.
    """
    v0, v1 = v_range(size, pad)
    t = np.clip(((np.arange(size) + 0.5) / size - v0) / (v1 - v0), 0.0, 1.0)
    pixels = np.ones((size, size, 4), dtype=np.float32)
    pixels[:, :, :3] = empty
    for slot, stops in strips:
        if not stops:
            continue
        stops = sorted(stops, key=lambda s: s[0])
        positions = [s[0] for s in stops]
        left = slot * size // columns
        right = (slot + 1) * size // columns
        for channel in range(3):
            values = np.interp(t, positions, [s[1][channel] for s in stops])
            pixels[:, left:right, channel] = values[:, None]
    return pixels


def scale(values, low, high):
    """0..1 position of each value inside the given bounds."""
    span = high - low
    if span <= 1e-9:
        return np.full(len(values), 0.5)
    return np.clip((values - low) / span, 0.0, 1.0)
