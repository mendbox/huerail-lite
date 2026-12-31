# SPDX-License-Identifier: GPL-3.0-or-later
"""Ready gradients. Only the names of the full version's presets are listed, for the menu."""

READY = (
    ("Grass", ("#2f5d2a", "#6fae3c", "#c5e06a")),
    ("Foliage", ("#173d2c", "#2f7a46", "#8cc152")),
    ("Bark", ("#2b1b12", "#5c3a23", "#94653f")),
    ("Stone", ("#3b4049", "#6f7884", "#b6bec6")),
    ("Water", ("#0d3b66", "#1f8ac0", "#8fe3e8")),
    ("Sand", ("#9a7445", "#d6b272", "#f5e3ae")),
)

PAID_NAMES = ("Sky", "Sunset", "Skin", "Skin Dark", "Leather", "Cloth Blue", "Cloth Red",
              "Metal", "Gold", "Copper", "Fire", "Snow", "Soil", "Brick", "Night", "Magic")

FREE_COUNT = len(READY)

extra = []  # more presets can be added here: (name, hex codes)


def all_presets():
    return READY + tuple(extra)


def stops(codes):
    return [(i / (len(codes) - 1), tuple(int(c[j:j + 2], 16) / 255 for j in (1, 3, 5)))
            for i, c in enumerate(codes)]
