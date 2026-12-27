"""Seat the lower karst profile in a sloping terrain without changing its crown."""

import math


def seat_footing(rings, ground_height):
    for sector, point in enumerate(rings[0]):
        x, y, z = point
        ground = ground_height(x, y)
        buried = min(z, ground - 1.8)
        shift = buried - z
        for index, weight in enumerate((1, .48, .16)):
            px, py, pz = rings[index][sector]
            rings[index][sector] = (px, py, pz + shift * weight)


def outer_ground(x, y):
    return -12 + 2.2 * math.sin(x * .043 + y * .061) + 1.3 * math.cos(y * .079)
